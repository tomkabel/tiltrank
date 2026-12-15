"""Calibration and selective-decision scaffolding (Phase 15b, #46).

Pure standard-library arithmetic for judging a *policy* that turns scores into
an accept/abstain decision. Nothing here produces ground truth: every external
human or blinded label is unavailable in this repository and stays
``UNVERIFIED`` (see :func:`evaluation_status`). A verbalized score is a utility,
not a probability; these helpers exist so that a future labelled set can be
scored with Brier loss, reliability curves, selective error and regret instead
of relabelling a weighted total as confidence.

Conventions
-----------
* ``probs`` are numbers in ``[0, 1]``, one per case.
* ``outcomes`` are binary ``0``/``1`` labels, one per case.
* Coverage, error and regret are reported in the caller's units. A regret is
  ``best_utility - selected_utility``, never a probability of being correct.
* The conformal helpers give a finite-sample threshold only under an
  exchangeability assumption the caller must defend; :func:`conformal_claim`
  withholds the guarantee when that assumption is not defensible.

CLI: ``python3 calibration.py --selftest`` runs the offline assertions.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from typing import Any

# A label set is never inferred from an empty/local source.
UNVERIFIED = "UNVERIFIED"


def _number(x: Any, what: str) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError(f"{what} must be a number, got {x!r}")
    x = float(x)
    if not math.isfinite(x):
        raise ValueError(f"{what} must be finite, got {x!r}")
    return x


def _probabilities(probs: Sequence[float], outcomes: Sequence[int]) -> list[float]:
    probs = list(probs)
    outcomes = list(outcomes)
    if len(probs) != len(outcomes):
        raise ValueError(
            f"probs and outcomes must have equal length ({len(probs)} != {len(outcomes)})"
        )
    if not probs:
        raise ValueError("at least one case is required")
    clean = []
    for p in probs:
        p = _number(p, "probability")
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"probability out of range [0, 1]: {p!r}")
        clean.append(p)
    for y in outcomes:
        if isinstance(y, bool) or y not in (0, 1):
            raise ValueError(f"outcome must be 0 or 1, got {y!r}")
    return clean


# --------------------------------------------------------------------------- #
# Proper scoring and reliability
# --------------------------------------------------------------------------- #


def brier_score(probs: Sequence[float], outcomes: Sequence[int]) -> float:
    """Mean squared error between probability and binary outcome.

    Lower is better; ``0.0`` is perfect. Brier is computed only over cases the
    caller supplied — an abstained case is not silently counted as a correct
    or incorrect prediction.
    """
    clean = _probabilities(probs, outcomes)
    total = sum((p - float(y)) ** 2 for p, y in zip(clean, outcomes))
    return total / len(clean)


def reliability_curve(
    probs: Sequence[float], outcomes: Sequence[int], bins: int = 2
) -> list[dict[str, Any]]:
    """Equal-width reliability bins over ``[0, 1]``.

    Returns one dict per bin with ``lo``/``hi`` edges (last bin closed at 1),
    ``count``, mean predicted probability and observed positive rate. An empty
    bin returns ``None`` means, so a caller cannot mistake no data for perfect
    calibration. The curve is descriptive: it says how predictions and outcomes
    co-vary in this labelled set, not that the same mapping transfers.
    """
    clean = _probabilities(probs, outcomes)
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError(f"bins must be a positive integer, got {bins!r}")
    groups: list[list[tuple[float, int]]] = [[] for _ in range(bins)]
    for p, y in zip(clean, outcomes):
        idx = min(int(p * bins), bins - 1)  # p == 1 belongs to the last bin
        groups[idx].append((p, int(y)))
    curve = []
    for i, group in enumerate(groups):
        n = len(group)
        curve.append(
            {
                "lo": i / bins,
                "hi": (i + 1) / bins,
                "count": n,
                "mean_predicted": (sum(p for p, _ in group) / n) if n else None,
                "observed_rate": (sum(y for _, y in group) / n) if n else None,
            }
        )
    return curve


# --------------------------------------------------------------------------- #
# Selective decision policy
# --------------------------------------------------------------------------- #


def selective_error(
    probs: Sequence[float], outcomes: Sequence[int], threshold: float
) -> dict[str, Any]:
    """Error and coverage when cases with ``p >= threshold`` are accepted.

    The threshold is inclusive. ``error`` is the observed error rate *among
    accepted cases* and is ``None`` when nothing was accepted; ``coverage`` is
    accepted / all. Reporting only the conditional error would hide a policy
    that buys accuracy by abstaining on almost everything, so both are
    returned alongside the raw counts.
    """
    clean = _probabilities(probs, outcomes)
    threshold = _number(threshold, "threshold")
    if not 0.0 <= threshold <= 1.0:
        raise ValueError(f"threshold out of range [0, 1]: {threshold!r}")
    accepted = [y for p, y in zip(clean, outcomes) if p >= threshold]
    n = len(clean)
    errors = sum(1 for y in accepted if y != 1)
    return {
        "threshold": threshold,
        "n": n,
        "accepted": len(accepted),
        "rejected": n - len(accepted),
        "coverage": len(accepted) / n,
        "errors": errors,
        "error": (errors / len(accepted)) if accepted else None,
    }


def decision_regret(utilities: Mapping[str, float], selected: str) -> float:
    """``best achievable utility - selected utility`` in the caller's units.

    ``selected`` must be one of the scored options. A positive value is the
    price of the pick; ``0`` means it was optimal on this utility table. This is
    a utility regret, not a probability that the pick was right.
    """
    if not isinstance(utilities, Mapping) or not utilities:
        raise ValueError("utilities must be a non-empty mapping")
    values = {
        name: _number(v, f"utility for {name!r}") for name, v in utilities.items()
    }
    if selected not in values:
        raise ValueError(f"selected {selected!r} is not in utilities")
    return max(values.values()) - values[selected]


# --------------------------------------------------------------------------- #
# Conformal threshold — a guarantee only under exchangeability
# --------------------------------------------------------------------------- #


def conformal_quantile(scores: Sequence[float], alpha: float) -> float:
    """Split-conformal finite-sample quantile of nonconformity ``scores``.

    Uses the ``ceil((n + 1) * (1 - alpha))``-th smallest score. When that rank
    exceeds ``n`` (too few calibration points for the requested risk), the
    threshold is ``inf``: the honest answer is "no finite threshold at this
    failure probability", not a narrower interval.
    """
    values = sorted(_number(s, "score") for s in scores)
    if not values:
        raise ValueError("at least one calibration score is required")
    alpha = _number(alpha, "alpha")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must be in (0, 1), got {alpha!r}")
    rank = math.ceil((len(values) + 1) * (1.0 - alpha))
    if rank > len(values):
        return math.inf
    return values[rank - 1]


def conformal_claim(exchangeable: bool) -> dict[str, Any]:
    """State whether a conformal coverage guarantee may be claimed.

    A guarantee requires defensible exchangeability between calibration and
    held-out cases. Under drift, dependence or a changed task family it must be
    withheld — the arithmetic still runs, but the coverage promise does not
    transfer to the new distribution.
    """
    if exchangeable is True:
        return {
            "guaranteed": True,
            "reason": (
                "Exchangeability between calibration and held-out cases is "
                "assumed, so the split-conformal coverage bound applies."
            ),
        }
    return {
        "guaranteed": False,
        "reason": (
            "Guarantee withheld: drift or dependence makes exchangeability "
            "indefensible, so finite-sample coverage is not claimed."
        ),
    }


# --------------------------------------------------------------------------- #
# Policy retention
# --------------------------------------------------------------------------- #

#: Frozen-criteria keys understood by :func:`select_policy`. A policy that
#: omits a metric a criterion requires fails that criterion rather than
#: defaulting to a pass.
_CRITERIA = {
    "min_coverage": ("coverage", lambda v, limit: v >= limit),
    "max_error": ("error", lambda v, limit: v <= limit),
    "max_cost": ("cost", lambda v, limit: v <= limit),
    "min_accepted": ("accepted", lambda v, limit: v >= limit),
    "max_latency_ms": ("latency_ms", lambda v, limit: v <= limit),
}


def select_policy(
    policies: Sequence[Mapping[str, Any]], criteria: Mapping[str, Any]
) -> str | None:
    """Name of the simplest policy meeting every frozen criterion, else ``None``.

    "Simplest" is lowest ``complexity``; ties break on lower ``cost`` and then
    name, so the choice is deterministic. Criteria must be declared before
    fitting — they are the risk level, coverage floor and acceptable added cost
    that Phase 15b freezes. No data point may buy its way past a criterion.
    """
    if not policies:
        return None
    unknown = set(criteria) - set(_CRITERIA)
    if unknown:
        raise ValueError(f"unknown criteria: {sorted(unknown)}")
    limits = {}
    for key, limit in criteria.items():
        limits[key] = _number(limit, f"criterion {key!r}")

    passing = []
    for policy in policies:
        name = policy.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError(f"policy needs a non-empty name: {policy!r}")
        complexity = policy.get("complexity")
        if isinstance(complexity, bool) or not isinstance(complexity, (int, float)):
            raise ValueError(f"policy {name!r} needs a numeric complexity")
        ok = True
        for key, limit in limits.items():
            metric, test = _CRITERIA[key]
            value = policy.get(metric)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                ok = False
                break
            if not test(float(value), limit):
                ok = False
                break
        if ok:
            cost = policy.get("cost")
            cost = (
                float(cost)
                if isinstance(cost, (int, float)) and not isinstance(cost, bool)
                else math.inf
            )
            passing.append((float(complexity), cost, name))
    if not passing:
        return None
    return min(passing)[2]


# --------------------------------------------------------------------------- #
# Honest status
# --------------------------------------------------------------------------- #


def evaluation_status() -> dict[str, Any]:
    """Declaration of what has *not* been measured in this checkout.

    No human participants, blinded reviewers or held-out labels exist here.
    Returning ``UNVERIFIED`` (rather than a zero) keeps a missing measurement
    from being read as a good one.
    """
    reason = (
        "No human, blinded or held-out reference labels are available offline; "
        "this checkout must not report agreement, coverage or regret as verified."
    )
    return {
        "human_review": UNVERIFIED,
        "blinded_reviewers": UNVERIFIED,
        "heldout_labels": UNVERIFIED,
        "calibration_labels": UNVERIFIED,
        "reasons": {
            "human_review": "Human review of reference decisions has not run.",
            "blinded_reviewers": "Blinded independent reviewers are unavailable.",
            "heldout_labels": "Held-out labels are inaccessible by construction.",
            "calibration_labels": "No outcome-labelled calibration set exists.",
        },
        "reason": reason,
    }


# --------------------------------------------------------------------------- #
# Offline assertions (no external data)
# --------------------------------------------------------------------------- #


def _selftest() -> int:
    assert abs(brier_score([0.8, 0.2], [1, 0]) - 0.04) < 1e-12
    assert len(reliability_curve([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0], bins=2)) == 2
    sel = selective_error([0.9, 0.4, 0.7], [1, 0, 1], 0.7)
    assert (sel["accepted"], sel["error"]) == (2, 0.0)
    assert decision_regret({"A": 10, "B": 7}, "B") == 3
    assert conformal_quantile([1, 2, 3, 4], 0.25) == 4
    assert conformal_claim(False)["guaranteed"] is False
    assert evaluation_status()["human_review"] == UNVERIFIED
    print("calibration selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(_selftest())
