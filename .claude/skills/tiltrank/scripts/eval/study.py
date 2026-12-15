"""Experimental controls and reference-decision status for Phase 15a (#46).

Two jobs, both offline:

1. :func:`analyze_controls` summarises the *control* arms that hold facts fixed
   while varying a cue or the preference. It reuses ``eval/robustness.py`` as
   the reference for "what did the first scoring pass say" and "what did the
   final recommendation say" — the same extractors the live robustness run
   uses, so a control comparison and a robustness run cannot disagree about
   what counts as a score or a final pick.
2. :func:`reference_decision_status` states plainly that no blinded human
   reference decisions or held-out labels exist in this repository. It never
   invents agreement, coverage, regret or kappa from an empty set.

Arms
----
``shared`` is the per-case baseline (one shared-context scoring pass).
``isolated`` scores one criterion per call; ``pairwise`` adds reversed pair
comparisons only on unresolved finalists. ``order``, ``lean`` and
``popularity`` vary an irrelevant cue while facts stay fixed, so they must not
move criteria or the final ranking. ``preference_change`` is the positive
control: a genuine change of preference must move something.

Every arm reports criterion changes (cells differing from ``shared``), tied
pairs, ranking reversals, disagreement flags, calls, tokens and latency. The
counts are descriptive; a low cue sensitivity is not evidence the judgement is
accurate, only that it is stable under that cue.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import robustness  # noqa: E402  (reference for first score / final pick)

BASELINE_ARM = "shared"
CONTROL_ARMS = (
    "isolated",
    "pairwise",
    "order",
    "lean",
    "popularity",
    "preference_change",
)
CUE_ARMS = ("order", "lean", "popularity")
SUM_FIELDS = ("tied_pairs", "calls", "tokens", "latency_ms")
SCORED_LABEL = "@scored"
UNVERIFIED = "UNVERIFIED"


def _as_trace(record: Mapping[str, Any]) -> dict[str, Any]:
    """Shape one condensed record like a rubric run, for the robustness helpers."""
    ranking = [str(label) for label in (record.get("ranking") or [])]
    scores = record.get("criterion_scores") or {}
    return {
        "rubric_runs": [
            {
                "choices": [{"label": SCORED_LABEL, "scores": dict(scores)}],
                "verdict": {
                    "recommended": ranking[0] if ranking else None,
                    "ranked": [{"label": label} for label in ranking],
                },
            }
        ]
    }


def _first_score(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """Anchor-valid reference score via ``robustness.first_scores``.

    ``robustness`` returns ``None`` when the first record omits the target or
    uses a value outside the production anchor levels. A non-anchor numeric
    record is still kept here (normalised to numbers) so the control comparison
    reports the change instead of silently dropping the arm; the anchor check
    remains the authority for what a *measurement* is elsewhere. A record with
    no numeric scores at all returns ``None``: "there is nothing to compare"
    must not be mistaken for "nothing changed".
    """
    scores = robustness.first_scores(_as_trace(record), SCORED_LABEL)
    if scores and any(_numeric(v) for v in scores.values()):
        # Unknown (None) criteria stay in the comparison next to numeric ones;
        # an all-None record is no measurement and falls through to None.
        return dict(scores)
    raw = record.get("criterion_scores") or {}
    numeric = {key: value for key, value in raw.items() if _numeric(value)}
    return numeric or None


def _numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _ranking(record: Mapping[str, Any]) -> list[str]:
    """The full recorded order, in the same string form ``_as_trace`` uses."""
    return [str(label) for label in (record.get("ranking") or [])]


def _final(record: Mapping[str, Any]) -> str | None:
    """Final recommendation via ``robustness.outcome`` (or Undetermined)."""
    return robustness.outcome(_as_trace(record))


def _count(value: Any, field: str) -> float:
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number, got {value!r}")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be finite and non-negative, got {value!r}")
    return value


def _flag(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError(f"disagreement must be boolean, got {value!r}")


def _changed(before: Mapping[str, Any], after: Mapping[str, Any]) -> int:
    """Number of criterion cells that differ (missing on either side counts)."""
    changed = 0
    for key in set(before) | set(after):
        left = before.get(key)
        right = after.get(key)
        if left is None and right is None:
            continue
        if left is None or right is None:
            changed += 1
            continue
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            if not math.isclose(float(left), float(right), abs_tol=1e-12):
                changed += 1
        elif left != right:
            changed += 1
    return changed


def analyze_controls(records: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarise per-arm control behaviour against the shared baseline.

    One record per ``(case_id, arm)`` is expected; if several are supplied for
    the same pair the last one wins, matching "one row per scheduled attempt"
    reconciliation elsewhere. Cases without a ``shared`` record — or without
    baseline criterion scores, or with a control arm that recorded no scores —
    contribute to the per-arm descriptive sums but not to change/reversal
    counts. The checks require every control arm to have at least one genuinely
    compared case, so an empty or scoreless run cannot pass the negative
    controls vacuously.
    """
    if not isinstance(records, list):
        raise ValueError("records must be a list")

    cases: dict[str, dict[str, Mapping[str, Any]]] = {}
    order: list[str] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError(f"record must be a mapping, got {record!r}")
        case_id = str(record.get("case_id"))
        arm = str(record.get("arm"))
        if case_id not in cases:
            cases[case_id] = {}
            order.append(case_id)
        cases[case_id][arm] = record

    seen_arms = {str(record.get("arm")) for record in records}
    arms = [BASELINE_ARM, *CONTROL_ARMS]
    arms += sorted(seen_arms - set(arms))
    by_arm: dict[str, dict[str, Any]] = {
        arm: {
            "criterion_changes": 0,
            "tied_pairs": 0.0,
            "ranking_reversals": 0,
            "disagreement": 0,
            "calls": 0.0,
            "tokens": 0.0,
            "latency_ms": 0.0,
            "records": 0,
            "cases_compared": 0,
        }
        for arm in arms
    }

    for case_id in order:
        by_case = cases[case_id]
        baseline = by_case.get(BASELINE_ARM)
        baseline_scores = _first_score(baseline) if baseline is not None else None
        baseline_final = _final(baseline) if baseline is not None else None
        baseline_ranking = _ranking(baseline) if baseline is not None else []
        for arm, record in by_case.items():
            row = by_arm[arm]
            row["records"] += 1
            for field in SUM_FIELDS:
                row[field] += _count(record.get(field), field)
            if _flag(record.get("disagreement")):
                row["disagreement"] += 1
            if baseline is None or baseline_scores is None:
                continue
            arm_scores = _first_score(record)
            if arm_scores is None:
                # No facts were recorded for this arm: there is nothing to
                # compare, and treating that as "no change" would let an
                # empty run pass the negative controls vacuously.
                continue
            row["cases_compared"] += 1
            row["criterion_changes"] += _changed(baseline_scores, arm_scores)
            # A reversal is a changed recommendation or any reordering of the
            # full ranking, such as tied runners-up swapping places. One
            # increment per compared case, whichever of the two changed.
            if _final(record) != baseline_final or _ranking(record) != baseline_ranking:
                row["ranking_reversals"] += 1

    def _clean(arm: str) -> bool:
        row = by_arm[arm]
        return (
            row["cases_compared"] > 0
            and row["criterion_changes"] == 0
            and row["ranking_reversals"] == 0
        )

    checks = {
        "resistance_to_irrelevant_cues": all(_clean(arm) for arm in CUE_ARMS),
        "sensitivity_to_preference_change": (
            by_arm["preference_change"]["cases_compared"] > 0
            and (
                by_arm["preference_change"]["criterion_changes"] > 0
                or by_arm["preference_change"]["ranking_reversals"] > 0
            )
        ),
    }
    return {
        "by_arm": by_arm,
        "checks": checks,
        "n_cases": len(order),
        "baseline_arm": BASELINE_ARM,
        "control_arms": list(CONTROL_ARMS),
    }


# --------------------------------------------------------------------------- #
# Reference decisions: unavailable, therefore UNVERIFIED
# --------------------------------------------------------------------------- #


def _kappa(first: Mapping[str, str], second: Mapping[str, str]) -> float | None:
    """Cohen's kappa on the common cases of two reviewers (``None`` if degenerate)."""
    common = sorted(set(first) & set(second))
    if not common:
        return None
    n = len(common)
    observed = sum(first[c] == second[c] for c in common) / n
    categories = set(first[c] for c in common) | set(second[c] for c in common)
    expected = sum(
        (sum(first[c] == k for c in common) / n)
        * (sum(second[c] == k for c in common) / n)
        for k in categories
    )
    if expected >= 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def reference_decision_status(
    judgments: Mapping[str, Mapping[str, str]] | None = None,
) -> dict[str, Any]:
    """Status of blinded reference decisions and held-out labels.

    Without judgments this is the only truthful result in this checkout:
    everything is ``UNVERIFIED`` and every metric is ``None``. Labels supplied
    locally can be summarised (agreement, coverage, kappa) but they remain
    unverified — no blinded reviewer or held-out audit attests them, and no
    utility table exists here, so regret is never synthesised.
    """
    status: dict[str, Any] = {
        "status": UNVERIFIED,
        "verified": False,
        "labels": None,
        "agreement": None,
        "coverage": None,
        "regret": None,
        "kappa": None,
        "reason": (
            "No blinded human reference decisions or held-out labels are "
            "available; agreement, coverage, regret and kappa are unmeasured."
        ),
    }
    if not judgments:
        return status
    if not isinstance(judgments, Mapping):
        raise ValueError("judgments must map case_id -> reviewer -> label")

    cases = {
        str(case_id): {str(reviewer): str(label) for reviewer, label in labels.items()}
        for case_id, labels in judgments.items()
    }
    total_labels = sum(len(labels) for labels in cases.values())
    doubly = {case_id: labels for case_id, labels in cases.items() if len(labels) >= 2}
    if not doubly:
        status["reason"] = (
            "Supplied judgments contain no case with two independent labels; "
            "agreement and kappa remain unmeasured and UNVERIFIED."
        )
        return status

    equal = pairs = 0
    for labels in doubly.values():
        values = list(labels.values())
        for i in range(len(values)):
            for j in range(i + 1, len(values)):
                pairs += 1
                equal += values[i] == values[j]

    reviewers = sorted({reviewer for labels in cases.values() for reviewer in labels})
    kappa = None
    if len(reviewers) == 2 and all(len(labels) == 2 for labels in cases.values()):
        first, second = reviewers
        kappa = _kappa(
            {case_id: labels[first] for case_id, labels in cases.items()},
            {case_id: labels[second] for case_id, labels in cases.items()},
        )

    status.update(
        {
            "labels": total_labels,
            "agreement": equal / pairs,
            "coverage": len(doubly) / len(cases),
            "kappa": kappa,
            "reason": (
                "Labels were supplied locally and are summarised here, but "
                "their provenance is not verified: no blinded reviewer or "
                "held-out audit attests them."
            ),
        }
    )
    return status


def _selftest() -> int:
    records = [
        {
            "case_id": "c1",
            "arm": "shared",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "calls": 1,
        },
        {
            "case_id": "c1",
            "arm": "order",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "calls": 1,
        },
        {
            "case_id": "c1",
            "arm": "preference_change",
            "criterion_scores": {"fit": 90, "rev": 20},
            "ranking": ["B", "A"],
            "calls": 1,
        },
    ]
    report = analyze_controls(records)
    assert (
        report["checks"]["resistance_to_irrelevant_cues"] is False
    )  # lean/popularity absent
    assert report["checks"]["sensitivity_to_preference_change"] is True
    assert reference_decision_status()["status"] == UNVERIFIED
    print("study selftest ok")
    return 0


if __name__ == "__main__":
    sys.exit(_selftest())
