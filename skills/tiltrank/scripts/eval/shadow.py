#!/usr/bin/env python3
"""Shadow evaluation: shared-error diagnostics and the phase 14c grid (#45).

Everything here is diagnostic. Nothing in this module decides a user-facing
recommendation; `run_grid` is a simulation whose numbers describe how a single
judge's *shared* error moves `rubric.rank_choices`, not how accurate the tool is
on any real decision. Keep it that way until an eval shows better decisions.

Three separate quantities, deliberately not merged:

* `smaa_rank_frequencies` — SMAA-2-style rank acceptability under a declared
  scenario set. A frequency is "in how many of these worlds was this option
  rank k", not "the probability this option is right".
* `shared_shift_stress` — what survives when one judge's error is *shared*
  across criteria and pushes the leader up by a band. Independence-assuming
  resampling cannot see that error, so the stress is applied jointly to the top
  option against every rival and the verdict is recomputed.
* `collapse_duplicate_criteria` — duplicate evidence is collapsed before any
  aggregation, so four proxies for one axis cannot outvote one real axis.
  Works on plain 1-5 probe scores: these examples stay outside the production
  anchor schema in `rubric.LEVELS`.

Python >=3.10, stdlib only.
"""

from __future__ import annotations

import math
import random
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

import rubric  # noqa: E402  (path set above so eval/ works standalone)

# The synthetic grid's truth: Beta is better by 0.2 on every criterion, on the
# latent scale the anchor thresholds [-0.5, 0.5] discretise to 20/60/90.
GRID_TRUTH = {"Alpha": -0.1, "Beta": 0.1}
GRID_RHOS = (0.0, 0.5, 0.6, 0.7)
GRID_DELTAS = (0.0, 0.6, 0.8, 1.0)
# Delta is a shift on the 1-unit latent scale: 0.6 is a bit over half an anchor
# band, 1.0 a full one. 0.1 is the true per-option offset.
_OFFSETS = {"Alpha": lambda delta: delta - 0.1, "Beta": lambda delta: 0.1}


def _labelled(choice: Mapping[str, object]) -> dict:
    return {
        "id": rubric.option_id(choice),
        "label": rubric.sanitise_label(choice.get("label", "")),
    }


class _Entries(list):
    """A list of `{id, label}` reports that also answers label/id membership.

    `"Out" in report["excluded"]` is the question a caller actually asks, and
    an option is identified by either its label or its opaque id. Keeping the
    dicts means the fields are still there for anything that wants them.
    """

    def __contains__(self, item: object) -> bool:
        if isinstance(item, str):
            return any(entry["label"] == item or entry["id"] == item for entry in self)
        return super().__contains__(item)


def smaa_rank_frequencies(
    options: Sequence[str], scenarios: Sequence[Mapping[str, float | int]]
) -> dict[str, list[Fraction]]:
    """Per-option frequency of each rank, rank 1 first, over the scenario set.

    Ties are broken by option name so every frequency vector is a partition of
    the sample. A rank frequency is a property of *this* declared scenario set
    and its weight sample — not a confidence, and not comparable across
    different scenario sets.
    """
    options = list(options)
    scenarios = list(scenarios)
    if not options:
        raise ValueError("options must not be empty")
    if not scenarios:
        raise ValueError("scenarios must not be empty")
    counts = {opt: [0] * len(options) for opt in options}
    for scenario in scenarios:
        missing = [o for o in options if o not in scenario]
        if missing:
            raise ValueError(f"scenario is missing an option: {missing}")
        order = sorted(options, key=lambda o: (-scenario[o], o))
        for rank, opt in enumerate(order):
            counts[opt][rank] += 1
    n = len(scenarios)
    return {opt: [Fraction(c, n) for c in row] for opt, row in counts.items()}


def _lower_band(value: object) -> object:
    """One anchor band down, clipped at the floor (unknown stays unknown)."""
    if value is None:
        return None
    return float(rubric.LEVELS[max(rubric.LEVELS.index(int(value)) - 1, 0)])


def _lowered(choices: list[dict], top_label: str) -> list[dict]:
    """Copies of `choices` with the top option's ratings one band lower."""
    lowered: list[dict] = []
    for choice in choices:
        copy = dict(choice)
        if rubric.sanitise_label(copy.get("label", "")) == top_label:
            copy["scores"] = {
                criterion: _lower_band(value)
                for criterion, value in dict(copy.get("scores") or {}).items()
            }
        lowered.append(copy)
    return lowered


def shared_shift_stress(
    choices: list[dict],
    weights: Mapping[str, float] | None = None,
    requirements: object = None,
) -> dict:
    """Re-run the verdict after jointly lowering the leader by one band.

    Independence-assuming weight/rating resampling cannot see a judge whose
    error is shared across every criterion of the option it likes, so the stress
    is applied jointly: every score of the current leader drops one anchor band
    (clipped at the floor) and the verdict is recomputed against every rival at
    once. `retained` counts a verdict that is still Separated with the same
    leader; `abstention` is a separation the project did not survive.

    Hard exclusions are preserved exactly — an option gated out before scoring
    is still excluded, and its ratings are never part of the stress.

    A stress rerun that cannot produce a verdict (e.g. collapsing to a tie
    across every survivor is Undetermined, not Separated) counts as not
    retained: a separation is only retained when it is still one.
    """
    choices = [dict(c) for c in choices]
    verdict = rubric.rank_choices(choices, weights, requirements)
    by_label = {rubric.sanitise_label(c.get("label", "")): c for c in choices}
    eligible = _Entries(_labelled(by_label[r.label]) for r in verdict.ranked)
    excluded = _Entries(_labelled(by_label[r.label]) for r in verdict.excluded)

    separated = 1 if verdict.band == "Separated" else 0
    retained = 0
    top = verdict.recommended
    if top is not None and len(verdict.ranked) > 1:
        stressed = _lowered(choices, top.label)
        try:
            again = rubric.rank_choices(stressed, weights, requirements)
        except ValueError:
            again = None
        if again is not None and again.band == "Separated":
            if again.recommended is not None and again.recommended.label == top.label:
                retained = 1

    total = len(choices)
    return {
        "separated": separated,
        "retained": retained,
        "abstention": separated - retained,
        "coverage": round(len(eligible) / total, 4) if total else 0.0,
        "eligible": eligible,
        "excluded": excluded,
    }


def _group_key(group: Sequence[str]) -> str:
    return "+".join(group)


def collapse_duplicate_criteria(
    choices: list[dict],
    weights: Mapping[str, object],
    groups: list[list[str]],
    equal_axes: bool = True,
) -> dict:
    """Collapse criteria that are proxies for one axis, then total the choices.

    Each group becomes one axis whose score is the mean of its members, so four
    restatements of the same evidence average instead of summing. With
    `equal_axes` the group weights are equal (the duplicated axis can no longer
    outvote a single one); otherwise each group keeps the summed weight of its
    members, which is the arithmetic-only comparison.

    `groups` must partition `weights` exactly once: a criterion left out or
    listed twice silently changes what the decision is about. A missing or
    unknown member score raises rather than imputing a value — collapsing is a
    diagnostic, and inventing the missing input would fake its conclusion.
    """
    groups = [list(group) for group in groups]
    if not groups or any(not group for group in groups):
        raise ValueError("groups must be a non-empty list of non-empty groups")
    covered = [c for group in groups for c in group]
    if len(set(covered)) != len(covered):
        raise ValueError(f"groups list a criterion more than once: {covered}")
    if set(covered) != set(weights):
        raise ValueError(
            f"groups must cover exactly the weighted criteria: "
            f"missed {sorted(set(weights) - set(covered))}, "
            f"unknown {sorted(set(covered) - set(weights))}"
        )

    keys = [_group_key(group) for group in groups]
    if equal_axes:
        new_weights: dict[str, Fraction] = {
            key: Fraction(1, len(groups)) for key in keys
        }
    else:
        new_weights = {
            key: sum((Fraction(weights[c]) for c in group), Fraction(0))
            for key, group in zip(keys, groups)
        }

    totals: dict[str, Fraction] = {}
    for choice in choices:
        label = rubric.sanitise_label(choice.get("label", ""))
        scores = choice.get("scores")
        if not isinstance(scores, dict):
            raise ValueError(f"{label!r}: 'scores' must be an object")
        total = Fraction(0)
        for key, group in zip(keys, groups):
            values = []
            for criterion in group:
                if criterion not in scores:
                    raise ValueError(f"{label!r}: missing score for {criterion!r}")
                value = scores[criterion]
                if value is None:
                    raise ValueError(
                        f"{label!r}: {criterion!r} is unknown; collapsing cannot "
                        "average a value nobody established"
                    )
                values.append(Fraction(value))
            mean = sum(values, Fraction(0)) / len(values)
            total += new_weights[key] * mean
        totals[label] = total

    return {
        "weights": new_weights,
        "totals": totals,
        "groups": {key: group for key, group in zip(keys, groups)},
    }


def _rating(value: float) -> int:
    """Anchor midpoint for a latent value against the [-0.5, 0.5] thresholds."""
    if value < -0.5:
        return rubric.LEVELS[0]
    if value < 0.5:
        return rubric.LEVELS[1]
    return rubric.LEVELS[2]


def _band(alpha: tuple[int, ...], beta: tuple[int, ...], cache: dict) -> str | None:
    """Leader among Separated verdicts only; None when the band is not Separated.

    Equality on the first criterion already forces Undetermined in
    `rank_choices` (a hard requirement every survivor passes cannot separate
    them on fit), so that shortcut is exact and skips most of the cache.
    """
    key = (alpha, beta)
    if key in cache:
        return cache[key]
    if alpha[0] == beta[0]:
        leader = None
    else:
        choices = [
            dict(
                label=name,
                scores=dict(zip(rubric.DEFAULT_WEIGHTS, ratings)),
                evidence=90,
            )
            for name, ratings in zip(("Alpha", "Beta"), (alpha, beta))
        ]
        verdict = rubric.rank_choices(
            choices,
            requirements=[
                dict(id="speed", kind="soft", source="user", text="fast", quote="fast")
            ],
        )
        leader = verdict.ranked[0].label if verdict.band == "Separated" else None
    cache[key] = leader
    return leader


def _z_draws(seed: int, decisions: int) -> list[list[list[float]]]:
    """`decisions` x 2 options x 4 independent standard normals.

    The first axis is the shared one (one draw reused across all criteria of
    that option); the remaining three are independent axis errors. Antithetic
    pairs halve the draws needed: each base draw is followed by its negation, so
    the 2,000-decision rate has the variance of a much larger independent
    sample while every decision is still one Gaussian error vector. The sign
    flip is symmetric in the model, so the expectation is unchanged.
    """
    rng = random.Random(seed)
    # ceil: an odd count keeps its last decision from the pair it started.
    base = (decisions + 1) // 2
    draws = [
        [[rng.gauss(0.0, 1.0) for _ in range(4)] for _ in range(2)] for _ in range(base)
    ]
    out: list[list[list[float]]] = []
    for decision in draws:
        out.append(decision)
        out.append([[-value for value in option] for option in decision])
    return out[:decisions]


def run_grid(seed: int = 2026, decisions: int = 2000) -> dict:
    """The 2,000-decision shared-error grid, pure stdlib, deterministic.

    Two options whose truth differs by 0.2 on every criterion, scored on three
    criteria by one judge with a shared per-option error component `rho` and a
    directional shift `delta` favouring the *worse* option. Ratings are
    discretised to the production anchor levels by `_rating`, and the band is
    cached by rating pair: the verdict depends only on the two rating tuples,
    so at most 27 x 27 pairs are ever scored no matter how many decisions run.

    Reported per cell: `wrong_among_separated` (the conditional error rate among
    decisions the tool would have separated), `wrong_and_separated_among_all`
    (the joint rate, which is what a user actually meets), `abstention` (the
    fraction that never reaches a separated verdict), `regret` (mean 0/1 utility
    loss, counting an abstention as a loss), and the separated count.

    This is a synthetic stress result, not an accuracy estimate: it says the
    shared-error model can make a separated verdict wrong, which is why these
    numbers live in shadow evaluation rather than in user output.
    """
    if decisions < 1:
        raise ValueError("decisions must be at least 1")
    z = _z_draws(seed, decisions)
    cache: dict = {}
    cells: list[dict] = []
    for rho in GRID_RHOS:
        shared_weight, independent_weight = math.sqrt(rho), math.sqrt(1 - rho)
        for delta in GRID_DELTAS:
            wrong = separated = correct = 0
            for decision in z:
                ratings = []
                for name, option in zip(("Alpha", "Beta"), decision):
                    offset = _OFFSETS[name](delta)
                    errors = [
                        shared_weight * option[0] + independent_weight * axis + offset
                        for axis in option[1:]
                    ]
                    ratings.append(tuple(_rating(error) for error in errors))
                leader = _band(ratings[0], ratings[1], cache)
                if leader is None:
                    continue
                separated += 1
                if leader == "Alpha":
                    wrong += 1
                else:
                    correct += 1
            cells.append(
                {
                    "rho": float(rho),
                    "delta": float(delta),
                    "n": decisions,
                    "separated": separated,
                    "wrong_among_separated": wrong / separated if separated else 0.0,
                    "wrong_and_separated_among_all": wrong / decisions,
                    "abstention": 1 - separated / decisions,
                    "regret": 1 - correct / decisions,
                }
            )
    return {
        "n": decisions,
        "seed": seed,
        "truth": dict(GRID_TRUTH),
        "levels": list(rubric.LEVELS),
        "cells": cells,
    }
