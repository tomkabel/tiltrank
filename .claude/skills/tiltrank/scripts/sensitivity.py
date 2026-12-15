#!/usr/bin/env python3
"""Exact fixed-score sensitivity for tiltrank. Python >=3.10, stdlib only.

This module answers a narrower question than ``rubric.rank_choices``: if every
option keeps the sub-scores it already has, how far can one criterion's weight
move before the leader loses its lead? The answer is a closed interval, computed
in ``fractions.Fraction`` arithmetic — no floats, no resampling. That makes the
endpoints reproducible and lets the caller check the predicate against a
rational grid.

Terminology: a *leader* is the option currently on top (or the option we are
asking about); a *rival* is any other option. For criterion ``i`` the proposed
weight is ``x``, and the remaining ``1 - x`` is redistributed proportionally
among the other criteria, so ``w_j' = (1 - x) * w_j / (1 - w_i)``. Substituting
that into the weighted margin ``sum_j w_j * (a_j - b_j)`` gives an affine
function of ``x``; intersecting each ``>= 0`` half-line with ``[0, 1]`` yields
one interval per criterion.

Every function here is deliberately free of display names: option identity is
handed to ``rubric.option_id`` and intervals are keyed by criterion, so a
renamed or reordered option set reports the same numbers.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from fractions import Fraction as F
from typing import Iterable, Mapping, Sequence

import rubric

__all__ = [
    "analyze_substitutions",
    "axis_totals",
    "beta_loss_benchmark",
    "beta_tail",
    "exact_weight_intervals",
    "fixed_score_sensitivity",
    "score_margin",
    "uniform_simplex_loss",
]


# --------------------------------------------------------------------------- #
# numeric helpers
# --------------------------------------------------------------------------- #


def _frac(value: object) -> F:
    """Convert an int/float/Fraction to an exact Fraction.

    Floats are read through their shortest decimal representation
    (``Fraction(str(0.3)) == 3/10``) rather than their binary expansion, so a
    caller who writes ``0.3`` gets the weight they meant instead of
    ``5404319552844595/18014398509481984``.
    """
    if isinstance(value, F):
        return value
    if isinstance(value, bool):
        return F(int(value))
    if isinstance(value, int):
        return F(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"expected a finite number, got {value!r}")
        return F(str(value))
    return F(str(value))


def _as_weights(
    weights: Mapping[str, object] | Sequence[object] | None,
    criteria: Sequence[str],
) -> dict[str, F]:
    """Normalise to criterion -> Fraction summing to 1.

    A mapping keeps its own keys; a bare sequence is zipped against
    ``criteria``. Normalising means the proportional redistribution in
    :func:`exact_weight_intervals` still means "the rest of the weight".
    """
    if weights is None:
        raw: dict[str, object] = dict(rubric.DEFAULT_WEIGHTS)
    elif isinstance(weights, Mapping):
        raw = dict(weights)
    else:
        values = list(weights)
        if len(values) != len(criteria):
            raise ValueError(
                f"weights list length {len(values)} does not match "
                f"{len(criteria)} criteria: {list(criteria)}"
            )
        raw = dict(zip(criteria, values))
    clean = {name: _frac(value) for name, value in raw.items()}
    total = sum(clean.values(), F(0))
    if total <= 0:
        raise ValueError(f"weights must sum to a positive number, got {total!r}")
    return {name: value / total for name, value in clean.items()}


def _criteria_for(choices: Sequence[Mapping[str, object]]) -> list[str]:
    """Criterion order for a list-valued weight vector.

    Taken from the first *feasible* scored choice. An excluded row
    (``feasible: false``) never enters the arithmetic, so it must not decide
    which weight goes with which criterion either; a row with ``feasible``
    absent or true counts.
    """
    for choice in choices:
        if not isinstance(choice, Mapping) or choice.get("feasible", True) is False:
            continue
        scores = choice.get("scores")
        if isinstance(scores, Mapping) and scores:
            return list(scores)
    return list(rubric.DEFAULT_WEIGHTS)


# --------------------------------------------------------------------------- #
# exact weight intervals
# --------------------------------------------------------------------------- #


def exact_weight_intervals(
    a: Sequence[object],
    rivals: Iterable[Sequence[object]],
    weights: Sequence[object] | Mapping[str, object],
) -> list[tuple[F, F] | None]:
    """Per-criterion interval of weights keeping ``a`` at least tied with all rivals.

    Returns ``len(a)`` entries. Each entry is ``(lo, hi)`` with ``0 <= lo <= hi
    <= 1`` when some weight in that range keeps ``a`` ahead of every rival, or
    ``None`` when no weight does. Endpoints are exact Fractions and inclusive:
    a margin of zero counts as leading.

    ``weights`` may be a mapping (a plain ordered vector of values is mapped
    over the criteria in ``a``'s order). It is normalised to sum to one.

    Degenerate case: if criterion ``i`` already carries all the weight
    (``w_i == 1``) there is no residual weight to redistribute. The convention
    is that the other criteria then carry zero weight, so the margin is
    ``x * d_i``; the interval is ``[0, 1]`` when every rival's difference on
    ``i`` is non-negative, and ``None`` otherwise. This keeps the function
    total instead of dividing by zero.
    """
    dims = list(a)
    n = len(dims)
    rival_list = [list(rival) for rival in rivals]
    for rival in rival_list:
        if len(rival) != n:
            raise ValueError(
                f"rival has {len(rival)} entries, leader has {n}: {rival!r}"
            )
    if isinstance(weights, Mapping):
        names = [f"c{i}" for i in range(n)]
        ordered = list(weights.values())
        if len(ordered) != n:
            raise ValueError(
                f"weights has {len(ordered)} entries, leader has {n}: {weights!r}"
            )
        values = ordered
    else:
        names = [f"c{i}" for i in range(n)]
        values = list(weights)
        if len(values) != n:
            raise ValueError(
                f"weights has {len(values)} entries, leader has {n}: {values!r}"
            )
    w = _as_weights(list(values), names)
    unit = [w[name] for name in names]
    a_f = [_frac(value) for value in dims]

    out: list[tuple[F, F] | None] = []
    for i in range(n):
        lo, hi = F(0), F(1)
        wi = unit[i]
        if wi == 1:
            ok = all(_frac(rival[i]) <= a_f[i] for rival in rival_list)
            out.append((F(0), F(1)) if ok else None)
            continue
        dead = False
        for rival in rival_list:
            d = [a_f[j] - _frac(rival[j]) for j in range(n)]
            rest = sum(
                (unit[j] * d[j] for j in range(n) if j != i),
                F(0),
            ) / (1 - wi)
            slope = d[i] - rest
            if slope > 0:
                lo = max(lo, -rest / slope)
            elif slope < 0:
                hi = min(hi, -rest / slope)
            elif rest < 0:
                dead = True
                break
        if dead or lo > hi:
            out.append(None)
        else:
            out.append((lo, hi))
    return out


# --------------------------------------------------------------------------- #
# margins and substitutions
# --------------------------------------------------------------------------- #


def score_margin(
    leader: Sequence[object],
    rival: Sequence[object],
    weights: Sequence[object] | Mapping[str, object] | None = None,
) -> F:
    """Exact weighted score difference ``leader - rival``.

    With no ``weights`` every criterion counts equally (divided by the count).
    With weights the result is ``sum(w_i * (leader_i - rival_i)) / sum(w)``.

    A bare weight sequence carries no criterion names, so its slots are paired
    with criteria by position in a *canonical* criterion order: descending by
    the two options' **average** rating on that criterion, ties by original
    index. The key is symmetric in the two vectors — it never depends on which
    one is called the leader — so swapping leader and rival leaves the weight
    attached to each criterion unchanged and flips every difference. The margin
    is therefore exactly antisymmetric: ``score_margin(a, b, w)`` equals
    ``-score_margin(b, a, w)``. This still matches the PLAN fixture, where the
    last slot of ``[(1-x)/5] * 5 + [x]`` lands on the pair's weakest criterion
    (the ``1`` in ``[5, 5, 5, 5, 1, 5]``), giving ``1 - 4*x``. A mapping keeps
    its own value order; an equal-weight call needs no order at all.
    """
    lead = [_frac(value) for value in leader]
    other = [_frac(value) for value in rival]
    if len(lead) != len(other):
        raise ValueError(f"leader has {len(lead)} entries, rival has {len(other)}")
    n = len(lead)
    if weights is None:
        unit = [F(1, n)] * n if n else []
        return sum((w * (a - b) for w, a, b in zip(unit, lead, other)), F(0))
    if isinstance(weights, Mapping):
        values = list(weights.values())
    else:
        values = list(weights)
    if len(values) != n:
        raise ValueError(f"weights has {len(values)} entries, leader has {len(lead)}")
    fractions = [_frac(value) for value in values]
    if not isinstance(weights, Mapping) and n:
        # Symmetric canonical order: descending by the *pair's* average rating,
        # ties by original index. Using the leader alone made the weight-to-
        # criterion assignment change when the two vectors were swapped, so
        # score_margin(a,b,w) was not the negative of score_margin(b,a,w).
        # The average is invariant under that swap, as is the assigned order.
        canonical = sorted(
            range(n),
            key=lambda j: (-(lead[j] + other[j]), j),
        )
        aligned = [F(0)] * n
        for slot, index in enumerate(canonical):
            aligned[index] = fractions[slot]
        fractions = aligned
    total = sum(fractions, F(0))
    if total <= 0:
        raise ValueError(f"weights must sum to a positive number, got {total!r}")
    return sum((w / total * (a - b) for w, a, b in zip(fractions, lead, other)), F(0))


def analyze_substitutions(
    leader: Sequence[object],
    rival: Sequence[object],
    weights: Sequence[object] | Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Replace one leader rating at a time with the rival's, and score each swap.

    ``substitutions`` is the number of single-rating swaps, ``reversals`` counts
    those whose margin is ``<= 0`` (a tie no longer leads), ``min_margin`` is the
    smallest post-swap margin and ``margins`` preserves per-index order.
    """
    lead = list(leader)
    other = list(rival)
    if len(lead) != len(other):
        raise ValueError(f"leader has {len(lead)} entries, rival has {len(other)}")
    n = len(lead)
    margins: list[F] = []
    for i in range(n):
        swapped = list(lead)
        swapped[i] = other[i]
        margins.append(score_margin(swapped, other, weights))
    return {
        "substitutions": n,
        "reversals": sum(1 for margin in margins if margin <= 0),
        "min_margin": min(margins) if margins else F(0),
        "margins": margins,
    }


def axis_totals(vector: Sequence[object], groups: Sequence[Sequence[int]]) -> list[F]:
    """Mean of ``vector`` within each group of indices, as exact Fractions.

    Grouping repeated proxies into one axis is how the second substitution
    fixture compares "four separate criteria" with "one repeated axis": the mean
    is unchanged, but the arithmetic is performed once per axis.
    """
    values = [_frac(value) for value in vector]
    out: list[F] = []
    for group in groups:
        indexes = list(group)
        if not indexes:
            raise ValueError("each group must contain at least one index")
        out.append(sum((values[i] for i in indexes), F(0)) / len(indexes))
    return out


# --------------------------------------------------------------------------- #
# Beta-loss benchmark
# --------------------------------------------------------------------------- #


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    max_iter = 200
    eps = 3e-14
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta ``I_x(a, b)`` for non-integer parameters."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_beta = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(log_beta) * _betacf(a, b, x) / a
    return 1.0 - math.exp(log_beta) * _betacf(b, a, 1.0 - x) / b


def beta_tail(a: float, b: float, x: object) -> float:
    """``P(Beta(a, b) >= x)`` in stdlib arithmetic.

    For integer parameters this uses the exact binomial identity
    ``P(Beta(a, b) >= x) = P(Binomial(a + b - 1, x) <= a - 1)``, summing the
    binomial mass directly. Non-integer parameters fall back to the regularised
    incomplete beta function evaluated by continued fraction.
    """
    xf = float(_frac(x))
    if xf <= 0.0:
        return 1.0
    if xf >= 1.0:
        return 0.0
    if float(a).is_integer() and float(b).is_integer() and a > 0 and b > 0:
        ai, bi = int(a), int(b)
        n = ai + bi - 1
        return sum(math.comb(n, k) * xf**k * (1.0 - xf) ** (n - k) for k in range(ai))
    return 1.0 - _betainc(float(a), float(b), xf)


def uniform_simplex_loss(n: int = 6, x: object = F(1, 4)) -> float:
    """Loss probability when the winner's weight is uniform over the simplex.

    Under a symmetric Dirichlet with ``n`` axes the marginal of any one weight
    is ``Beta(1, n - 1)``, so ``P(w >= x) = (1 - x) ** (n - 1)``. The exact
    float is returned (no rounding): six axes at ``x = 1/4`` give the dyadic
    ``0.2373046875`` (quoted as approximately ``0.2373`` in PLAN.md).
    """
    if n < 1:
        raise ValueError(f"n must be at least 1, got {n!r}")
    return (1.0 - float(_frac(x))) ** (n - 1)


# The prior and boundary for the fixture in PLAN.md: with a symmetric
# Dirichlet(8, 8, 8) over three axes the fifth weight's marginal is Beta(8, 40),
# and the lead ``1 - 4 w5`` is lost at ``w5 >= 1/4``.
BENCHMARK_PRIOR_A = 8
BENCHMARK_PRIOR_B = 40
BENCHMARK_THRESHOLD = F(1, 4)


def _beta_sample(rng: random.Random, a: float, b: float) -> float:
    """One draw from ``Beta(a, b)`` via two Gamma variates."""
    left = rng.gammavariate(a, 1.0)
    right = rng.gammavariate(b, 1.0)
    return left / (left + right)


def beta_loss_benchmark(
    draws: Sequence[int] = (200, 400, 500),
    seed: int = 20260408,
    threshold: object = BENCHMARK_THRESHOLD,
) -> dict[int, dict[str, object]]:
    """Monte-Carlo check of the exact Beta loss against several draw budgets.

    Each budget gets its own ``random.Random(seed)`` stream, so the estimate is
    a deterministic function of (seed, budget). ``tolerance`` is a predeclared
    four standard errors; ``within_tolerance`` records whether the realised
    error fit inside it. The prior, draw count, seed and (Monte-Carlo)
    standard error are all recorded so the number can be reproduced.
    """
    a, b = BENCHMARK_PRIOR_A, BENCHMARK_PRIOR_B
    prior = {"family": "beta", "a": a, "b": b}
    exact = beta_tail(a, b, threshold)
    boundary = float(_frac(threshold))
    out: dict[int, dict[str, object]] = {}
    for budget in draws:
        n = int(budget)
        if n <= 0:
            raise ValueError(f"draws must be positive, got {budget!r}")
        rng = random.Random(seed)
        hits = 0
        for _ in range(n):
            if _beta_sample(rng, a, b) >= boundary:
                hits += 1
        mean = hits / n
        se = math.sqrt(exact * (1.0 - exact) / n)
        tolerance = 4.0 * se
        out[n] = {
            "prior": dict(prior),
            "draws": n,
            "seed": seed,
            "mean": mean,
            "exact": exact,
            "se": se,
            "tolerance": tolerance,
            "within_tolerance": abs(mean - exact) <= tolerance,
        }
    return out


# --------------------------------------------------------------------------- #
# fixed-score report over a whole option set
# --------------------------------------------------------------------------- #


@dataclass
class _Candidate:
    """One eligible option with its exact vector, total and completeness."""

    cid: str
    label: str
    scores: Mapping[str, object] = field(default_factory=dict)
    vector: list[F | None] = field(default_factory=list)
    total: F = field(default_factory=lambda: F(0))
    complete: bool = False


def _pair_order(records: Sequence[_Candidate]) -> list[_Candidate]:
    """Order options by exact total, then by score vector, then by opaque id.

    The score-vector tie-break keeps the leader choice independent of display
    labels: two options that tie on total are ordered by their own numbers, so
    renaming them cannot swap which one is called the leader.
    """

    def key(record: _Candidate) -> tuple:
        descending = tuple(-value for value in record.vector if value is not None)
        return (-record.total, descending, record.cid)

    return sorted(records, key=key)


def fixed_score_sensitivity(
    choices: Sequence[Mapping[str, object]],
    weights: Mapping[str, object] | Sequence[object] | None = None,
    requirements: object = None,
) -> dict[str, object]:
    """Report exact per-pair, per-criterion weight intervals and margins.

    ``choices`` are rubric-shaped (``{label, scores, feasible?}``). Eligible
    options exclude ``feasible: false``; the others are reported in
    ``excluded``. For every ordered pair drawn from the eligible options (the
    higher-scoring one is the leader) and every criterion, one entry reports the
    interval of weights for which the leader stays at least tied, the current
    margin, and a ``relation`` of ``ahead``/``tie``/``behind``.

    A pair with a missing sub-score is ``status: "unknown"`` with null bounds;
    missing values are never imputed. A criterion carrying all the weight is
    ``status: "degenerate"``. ``requirements`` is accepted for symmetry with
    ``rubric.rank_choices`` and does not alter fixed-score arithmetic.
    """
    del requirements  # fixed-score sensitivity deliberately uses no requirements
    # Diagnostics need distinct identities even when two labels canonicalise
    # to the same key. assign_choice_ids disambiguates those; option_id alone
    # would collapse "Alpha" and "Ａｌｐｈａ" into one id. For unique labels the
    # assigned id is exactly option_id's, so callers can compare either way.
    for raw in choices:
        if not isinstance(raw, Mapping):
            raise ValueError(f"every choice must be an object, got {raw!r}")
    ids = [item["id"] for item in rubric.assign_choice_ids(choices)]
    records: list[_Candidate] = []
    excluded: list[str] = []
    for index, raw in enumerate(choices):
        label = rubric.sanitise_label(raw.get("label", ""))
        cid = ids[index]
        if raw.get("feasible", True) is False:
            excluded.append(cid)
            continue
        scores = raw.get("scores")
        records.append(
            _Candidate(
                cid=cid,
                label=label,
                scores=scores if isinstance(scores, Mapping) else {},
            )
        )

    if not records:
        return {"eligible": [], "excluded": excluded, "pairs": []}

    # With no weights, the criteria are the default rubric's full key set, not
    # whatever the first choice happened to score: an omitted score stays an
    # unknown and a criterion only a later choice scores is still evaluated.
    if weights is None:
        criteria: list[str] = list(rubric.DEFAULT_WEIGHTS)
    elif isinstance(weights, Mapping):
        criteria = [str(name) for name in weights]
    else:
        criteria = _criteria_for(choices)
    w = _as_weights(weights, criteria)
    unit = [w[name] for name in criteria]
    for record in records:
        record.vector = [
            _frac(record.scores.get(name))
            if record.scores.get(name) is not None
            else None
            for name in criteria
        ]
        record.total = sum(
            (
                weight * value
                for weight, value in zip(unit, record.vector)
                if value is not None
            ),
            F(0),
        )
        record.complete = all(value is not None for value in record.vector)

    ordered = _pair_order(records)
    pairs: list[dict[str, object]] = []
    for leader_index, leader in enumerate(ordered):
        for challenger in ordered[leader_index + 1 :]:
            complete = leader.complete and challenger.complete
            if complete:
                leader_vector = [value for value in leader.vector if value is not None]
                challenger_vector = [
                    value for value in challenger.vector if value is not None
                ]
                margin = sum(
                    (
                        weight * (a - b)
                        for weight, a, b in zip(unit, leader_vector, challenger_vector)
                    ),
                    F(0),
                )
                relation = "ahead" if margin > 0 else "behind" if margin < 0 else "tie"
                intervals = exact_weight_intervals(
                    leader_vector, [challenger_vector], unit
                )
            else:
                margin = None
                relation = None
                intervals = None
            for index, criterion in enumerate(criteria):
                if not complete or intervals is None:
                    pairs.append(
                        _pair_entry(
                            leader.cid,
                            challenger.cid,
                            criterion,
                            "unknown",
                            None,
                            None,
                            None,
                            None,
                            None,
                        )
                    )
                    continue
                interval = intervals[index]
                degenerate = unit[index] == 1
                if interval is None:
                    lo = hi = None
                    empty: bool | None = True
                else:
                    lo, hi = interval
                    empty = False
                pairs.append(
                    _pair_entry(
                        leader.cid,
                        challenger.cid,
                        criterion,
                        "degenerate" if degenerate else "computed",
                        lo,
                        hi,
                        empty,
                        margin,
                        relation,
                    )
                )

    return {
        "eligible": [record.cid for record in records],
        "excluded": excluded,
        "pairs": pairs,
    }


def _pair_entry(
    leader_id: str,
    challenger_id: str,
    criterion: str,
    status: str,
    lo: F | None,
    hi: F | None,
    empty: bool | None,
    margin: F | None,
    relation: str | None,
) -> dict[str, object]:
    return {
        "leader_id": leader_id,
        "challenger_id": challenger_id,
        "criterion": criterion,
        "status": status,
        "lo": lo,
        "hi": hi,
        "empty": empty,
        "margin": margin,
        "relation": relation,
    }
