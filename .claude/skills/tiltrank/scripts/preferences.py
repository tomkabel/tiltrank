#!/usr/bin/env python3
"""Preference uncertainty and worst-case-regret clarification (Phase 14b, #45).

A single declared weight vector is a point estimate of a preference nobody
measured. This module keeps the uncertainty explicit instead of pretending the
number is a fact:

* `feasible_weight_vertices` enumerates the corners of the *feasible* weight
  polytope (each weight inside a declared range, all weights summing to one)
  rather than the whole simplex. The corners are enough: a linear utility is
  optimised at a vertex, so regret over the box is attained at one.
* `weighted_utility_scenarios` turns those vertices into the utility vectors
  the regret/clarification functions consume: one scenario per vertex, keyed
  by choice label, using only the criteria whose ranges were declared.
* `worst_case_regret` is minimax regret over those scenarios — the loss of
  picking an option when a different one would have been best, maximised over
  the scenarios, then minimised over the options. Regret is measured in the
  caller's utility units and is never a probability of being right.
* `plan_clarification` spends the existing single clarification round on the
  question with the smallest residual worst-case regret. A question that does
  not move the decision (every answer leaves the same scenarios, or the
  residual equals the baseline) is skipped instead of being asked for show.
* `apply_clarification` narrows the scenario set to the branch the user chose.
  A deferral never invents a preference: the scenarios come back unchanged and
  `unresolved` is True.

Python >=3.10, stdlib only. Nothing here is fed back into `rubric.py`; the
verdict stays number-free for the user.
"""

from __future__ import annotations

from fractions import Fraction
from itertools import product
from typing import Mapping, Sequence

# Answers that mean "I am not telling you", not "one of these branches".
# Matching is on casefolded, whitespace-collapsed text, so "Defer" and
# "  can't   tell " both count. An unrecognised answer is deferred too: the
# clarifying question must not become a way to smuggle in a preference.
DEFERRED_ANSWERS = frozenset(
    {
        "",
        "defer",
        "deferred",
        "unsure",
        "not sure",
        "unknown",
        "decline",
        "declined",
        "cant tell",
        "cannot tell",
        "can not tell",
        "skip",
        "no preference",
    }
)


def _number(value: object, what: str) -> Fraction:
    """Exact rational of a declared bound; floats are taken at face value."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Fraction)):
        raise ValueError(f"{what}: expected a number, got {value!r}")
    return Fraction(value)


def feasible_weight_vertices(
    ranges: Mapping[str, tuple[object, object]],
) -> list[dict[str, Fraction]]:
    """Corners of `{w : sum(w) == 1, lo_i <= w_i <= hi_i}` for every criterion.

    Enumerates every assignment of the declared bounds to n-1 criteria and
    solves the last weight as the residual. A vertex is kept when the residual
    lies inside its own declared range, so a residual outside [lo, hi] is a
    corner of the box that the sum constraint cuts off, not a feasible weight.

    Weights are Fractions so a vertex sums to exactly one: a float residual
    would otherwise make "which corner is this?" depend on rounding. An empty
    or infeasible box returns `[]` rather than raising — "no weight vector is
    consistent with what you told me" is a real answer.
    """
    names = sorted(ranges)
    if not names:
        return []
    lo: dict[str, Fraction] = {}
    hi: dict[str, Fraction] = {}
    for name in names:
        bounds = ranges[name]
        if len(bounds) != 2:
            raise ValueError(f"{name!r}: expected a (lo, hi) pair, got {bounds!r}")
        lo[name] = _number(bounds[0], f"{name!r} lower bound")
        hi[name] = _number(bounds[1], f"{name!r} upper bound")
        if lo[name] > hi[name]:
            return []
    if sum(lo.values(), Fraction(0)) > 1 or sum(hi.values(), Fraction(0)) < 1:
        return []

    vertices: list[dict[str, Fraction]] = []
    seen: set[tuple[Fraction, ...]] = set()
    for free in range(len(names)):
        others = [n for n in names if n != names[free]]
        for combo in product(*[(lo[n], hi[n]) for n in others]):
            residual = 1 - sum(combo, Fraction(0))
            if residual < lo[names[free]] or residual > hi[names[free]]:
                continue
            weight = dict(zip(others, combo))
            weight[names[free]] = residual
            key = tuple(weight[n] for n in names)
            if key in seen:
                continue
            seen.add(key)
            vertices.append({n: weight[n] for n in names})
    return vertices


def weighted_utility_scenarios(
    choices: Sequence[Mapping[str, object]],
    weight_ranges: Mapping[str, tuple[object, object]],
) -> list[dict[str, float]]:
    """One utility vector per feasible weight vertex, keyed by choice label.

    This is the bridge from a declared preference box to the scenario list that
    :func:`worst_case_regret` and :func:`plan_clarification` consume. Only the
    criteria named in ``weight_ranges`` enter the utility; each choice's score
    on those criteria multiplies the vertex weight. A vertex is a corner of
    `{w : sum(w) == 1, lo <= w <= hi}`, so a linear utility reaches its extreme
    there — enumerating the corners is enough, no sampling is involved.

    Scores are the caller's utility units (the rubric anchor levels, for
    example), never probabilities. A missing or null score raises rather than
    being imputed: a scenario built on an invented utility would fabricate the
    regret that comes out of it. Labels are whitespace-normalised; pass
    already-sanitised labels when the scenarios must match a logged decision.
    """
    vertices = feasible_weight_vertices(weight_ranges)
    criteria = sorted(weight_ranges)
    labels: list[str] = []
    vectors: list[list[float]] = []
    for choice in choices:
        if not isinstance(choice, Mapping):
            raise ValueError(f"every choice must be an object, got {choice!r}")
        label = " ".join(str(choice.get("label", "")).split())
        if not label:
            raise ValueError(f"every choice needs a non-empty label: {choice!r}")
        scores = choice.get("scores")
        if not isinstance(scores, Mapping):
            raise ValueError(f"{label!r}: 'scores' must be an object")
        vector: list[float] = []
        for name in criteria:
            value = scores.get(name)
            if isinstance(value, bool) or not isinstance(value, (int, float, Fraction)):
                raise ValueError(
                    f"{label!r}: score for {name!r} must be a number, got {value!r}"
                )
            vector.append(float(value))
        labels.append(label)
        vectors.append(vector)

    scenarios: list[dict[str, float]] = []
    for vertex in vertices:
        weights = [float(vertex[name]) for name in criteria]
        scenarios.append(
            {
                label: sum((w * value for w, value in zip(weights, vector)), 0.0)
                for label, vector in zip(labels, vectors)
            }
        )
    return scenarios


def _scenario_loss(
    options: Sequence[str], scenario: Mapping[str, float | int]
) -> dict[str, float | int]:
    """Regret of each option in one scenario: best available minus what it gets."""
    missing = [o for o in options if o not in scenario]
    if missing:
        raise ValueError(f"scenario is missing an option: {missing}")
    values = {o: scenario[o] for o in options}
    best = max(values.values())
    return {o: best - values[o] for o in options}


def worst_case_regret(
    options: Sequence[str], scenarios: Sequence[Mapping[str, float | int]]
) -> dict:
    """Minimax regret: per-option worst loss, the minimising set, and the value.

    A scenario is one full assignment of utilities (higher is better) for every
    option, so this measures "how much do I lose if I pick this and the world
    is that scenario", not a probability. With no scenario the decision is
    unconditionally correct: every option has zero regret.
    """
    options = list(options)
    if not options:
        raise ValueError("options must not be empty")
    regrets: dict = {o: 0 for o in options}
    for scenario in scenarios:
        losses = _scenario_loss(options, scenario)
        for opt in options:
            if losses[opt] > regrets[opt]:
                regrets[opt] = losses[opt]
    floor = min(regrets.values())
    return {
        "regrets": regrets,
        "optimal": [o for o in options if regrets[o] == floor],
        "worst_regret": floor,
    }


def _restricted_scenarios(
    scenarios: Sequence[Mapping[str, float | int]], indexes: Sequence[int]
) -> list[Mapping[str, float | int]]:
    out: list[Mapping[str, object]] = []
    for index in indexes:
        if not 0 <= index < len(scenarios):
            raise ValueError(
                f"scenario index {index} is out of range for {len(scenarios)} scenarios"
            )
        out.append(scenarios[index])
    return out


def plan_clarification(
    options: Sequence[str],
    scenarios: Sequence[Mapping[str, float | int]],
    questions: Sequence[Mapping[str, object]],
) -> dict:
    """Pick the question that buys the most decision certainty, or skip.

    Baseline regret is minimax regret over every scenario. A question is scored
    by the worst branch: for each answer, the scenario subset it implies is
    scored for its own minimax regret, and the question's residual is the
    maximum over answers (the answer you cannot control is the one that
    matters). The cheapest question wins.

    A question is skipped when its residual cannot beat the baseline, and also
    when it is non-informative — every answer maps to the same scenario subset,
    so the answer cannot change the decision or its regret. Asking such a
    question spends the user's one clarification on nothing.

    Deferral is not consulted here: the plan says what to ask, not what the
    user will say. `apply_clarification` handles the answer.
    """
    options = list(options)
    scenarios = list(scenarios)
    baseline = worst_case_regret(options, scenarios)["worst_regret"]
    per_question: dict[str, dict] = {}
    best_id = None
    best_residual = baseline

    for question in questions:
        qid = question.get("id")
        if not isinstance(qid, str) or not qid:
            raise ValueError(f"question needs a non-empty string 'id': {question!r}")
        answers = question.get("answers") or {}
        if not isinstance(answers, Mapping) or not answers:
            raise ValueError(f"question {qid!r}: 'answers' must be a non-empty object")
        subsets: dict[str, list[int]] = {}
        for answer, raw in answers.items():
            if not isinstance(raw, (list, tuple)):
                raise ValueError(
                    f"question {qid!r}: answer {answer!r} must be a list of scenario indexes"
                )
            # De-duplicate but keep the declared order: a repeated index would
            # otherwise weight one scenario twice inside the same branch.
            subsets[str(answer)] = list(dict.fromkeys(int(i) for i in raw))

        residuals = []
        for indexes in subsets.values():
            if not indexes:
                # An answer that rules out every scenario leaves the baseline
                # untouched; it cannot be credited with reducing regret.
                residuals.append(baseline)
                continue
            residuals.append(
                worst_case_regret(options, _restricted_scenarios(scenarios, indexes))[
                    "worst_regret"
                ]
            )
        residual = max(residuals) if residuals else baseline
        informative = (
            len(set(tuple(v) for v in subsets.values())) > 1 and residual < baseline
        )
        per_question[qid] = {
            "residual": residual,
            "informative": informative,
            "answers": {a: list(i) for a, i in subsets.items()},
        }
        if informative and (best_id is None or residual < best_residual):
            best_id, best_residual = qid, residual

    if best_id is None:
        return {
            "ask": None,
            "skipped": True,
            "residual_regret": baseline,
            "baseline_regret": baseline,
            "per_question": per_question,
        }
    return {
        "ask": best_id,
        "skipped": False,
        "residual_regret": best_residual,
        "baseline_regret": baseline,
        "per_question": per_question,
    }


def _deferred(answer: object, deferred: bool) -> bool:
    if deferred or answer is None:
        return True
    if not isinstance(answer, str):
        return True
    text = " ".join(answer.split()).casefold().replace("\u2019", "'")
    text = " ".join(text.replace("'", "").split())
    return text in DEFERRED_ANSWERS


def apply_clarification(
    question: Mapping[str, object],
    answer: object,
    scenarios: Sequence[Mapping[str, object]],
    *,
    deferred: bool = False,
) -> dict:
    """Narrow the scenarios to the branch the user picked, or leave them alone.

    `deferred`, a missing answer, or any answer the question does not offer
    returns the scenarios unchanged with `unresolved` True. Never invent a
    preference: an unknown answer is "I did not say", not "the first option".

    Matching is exact first, then casefolded and whitespace-collapsed, so a
    UI that echoes `Win A` still resolves to a declared `winA`. No fuzzy
    matching — a nearly-matching answer is not an answer.
    """
    current = list(scenarios)
    if _deferred(answer, deferred):
        return {"scenarios": current, "unresolved": True}

    answers = question.get("answers") or {}
    if not isinstance(answers, Mapping):
        return {"scenarios": current, "unresolved": True}
    chosen = str(answer)
    key = chosen if chosen in answers else None
    if key is None:
        wanted = " ".join(chosen.split()).casefold()
        for candidate in answers:
            if " ".join(str(candidate).split()).casefold() == wanted:
                key = str(candidate)
                break
    if key is None:
        return {"scenarios": current, "unresolved": True}

    raw = answers[key]
    if not isinstance(raw, (list, tuple)):
        return {"scenarios": current, "unresolved": True}
    indexes = list(dict.fromkeys(int(i) for i in raw))
    if not indexes or any(not 0 <= i < len(current) for i in indexes):
        return {"scenarios": current, "unresolved": True}
    return {
        "scenarios": [current[i] for i in indexes],
        "unresolved": False,
    }
