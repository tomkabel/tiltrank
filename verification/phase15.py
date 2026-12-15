#!/usr/bin/env python3
"""Frozen verifier for Phase 15 (#46, #47): calibration scaffolding, study prereg.

External human/blinded evidence is unavailable; it must be marked UNVERIFIED,
never invented.
Run: python3 verification/phase15.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / ".claude/skills/tiltrank/scripts"
sys.path[:0] = [str(S), str(S / "eval")]
FAILURES: list[str] = []


def check(name: str, fn) -> None:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        FAILURES.append(f"{name}: {type(exc).__name__}: {str(exc)[:400]}")
        print(f"FAIL {name}: {type(exc).__name__}: {str(exc)[:400]}")
    else:
        print(f"ok   {name}")


def t_15b_calibration_metrics() -> None:
    import calibration as cal

    assert abs(cal.brier_score([0.8, 0.2], [1, 0]) - 0.04) < 1e-12
    try:
        cal.brier_score([1.2], [1])
    except ValueError:
        pass
    else:
        raise AssertionError("out-of-range probability accepted")
    curve = cal.reliability_curve([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0], bins=2)
    assert isinstance(curve, (list, dict)) and len(curve) == 2
    sel = cal.selective_error([0.9, 0.4, 0.7], [1, 0, 1], 0.7)
    assert sel["accepted"] == 2 and sel["error"] == 0
    assert abs(sel["coverage"] - 2 / 3) < 1e-12
    reg = cal.decision_regret({"A": 10, "B": 7}, "B")
    assert reg == 3
    # Conformal: guarantee only under defensible exchangeability.
    q = cal.conformal_quantile([1, 2, 3, 4], 0.25)
    assert q == 4 or q >= 3
    assert cal.conformal_claim(True)["guaranteed"] is True
    drift = cal.conformal_claim(False)
    assert drift["guaranteed"] is False and "drift" in drift["reason"].lower()
    # Retain the simplest policy meeting frozen criteria.
    policies = [
        {"name": "complex", "complexity": 3, "coverage": 0.9, "error": 0.01, "cost": 10},
        {"name": "simple", "complexity": 1, "coverage": 0.8, "error": 0.02, "cost": 2},
        {"name": "too-risky", "complexity": 0, "coverage": 0.99, "error": 0.2, "cost": 0},
    ]
    criteria = {"min_coverage": 0.8, "max_error": 0.05, "max_cost": 5}
    assert cal.select_policy(policies, criteria) == "simple"
    assert cal.select_policy(policies, {"min_coverage": 0.95, "max_error": 0.05}) is None
    status = cal.evaluation_status()
    assert status["human_review"] == "UNVERIFIED"
    assert status["blinded_reviewers"] == "UNVERIFIED"
    assert status["heldout_labels"] == "UNVERIFIED"


def t_15a_controls_comparison() -> None:
    import study

    records = [
        {
            "case_id": "c1",
            "arm": "shared",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 0,
            "disagreement": False,
            "calls": 1,
            "tokens": 100,
            "latency_ms": 10,
        },
        {
            "case_id": "c1",
            "arm": "isolated",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 1,
            "disagreement": True,
            "calls": 2,
            "tokens": 180,
            "latency_ms": 20,
        },
        {
            "case_id": "c1",
            "arm": "pairwise",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 0,
            "disagreement": True,
            "calls": 4,
            "tokens": 320,
            "latency_ms": 40,
        },
        {
            "case_id": "c1",
            "arm": "order",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 0,
            "disagreement": False,
            "calls": 1,
            "tokens": 100,
            "latency_ms": 10,
        },
        {
            "case_id": "c1",
            "arm": "lean",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 0,
            "disagreement": False,
            "calls": 1,
            "tokens": 100,
            "latency_ms": 10,
        },
        {
            "case_id": "c1",
            "arm": "popularity",
            "criterion_scores": {"fit": 60, "rev": 60},
            "ranking": ["A", "B"],
            "tied_pairs": 0,
            "disagreement": False,
            "calls": 1,
            "tokens": 100,
            "latency_ms": 10,
        },
        {
            "case_id": "c1",
            "arm": "preference_change",
            "criterion_scores": {"fit": 90, "rev": 20},
            "ranking": ["B", "A"],
            "tied_pairs": 0,
            "disagreement": True,
            "calls": 1,
            "tokens": 100,
            "latency_ms": 10,
        },
    ]
    rep = study.analyze_controls(records)
    by = rep["by_arm"]
    for arm in ("isolated", "pairwise", "order", "lean", "popularity", "preference_change"):
        assert arm in by
        for field in (
            "criterion_changes",
            "tied_pairs",
            "ranking_reversals",
            "disagreement",
            "calls",
            "tokens",
            "latency_ms",
        ):
            assert field in by[arm], (arm, field)
    assert by["order"]["criterion_changes"] == 0
    assert by["lean"]["criterion_changes"] == 0
    assert by["popularity"]["criterion_changes"] == 0
    assert by["preference_change"]["criterion_changes"] > 0
    assert by["isolated"]["calls"] > by["shared"]["calls"]
    assert rep["checks"]["resistance_to_irrelevant_cues"] is True
    assert rep["checks"]["sensitivity_to_preference_change"] is True
    # The control must be able to fail: a cue-sensitive result goes red.
    bad = [dict(r) for r in records]
    for r in bad:
        if r["arm"] == "popularity":
            r["criterion_scores"] = {"fit": 90, "rev": 90}
            r["ranking"] = ["B", "A"]
    badrep = study.analyze_controls(bad)
    assert badrep["checks"]["resistance_to_irrelevant_cues"] is False
    insens = [dict(r) for r in records]
    for r in insens:
        if r["arm"] == "preference_change":
            r["criterion_scores"] = {"fit": 60, "rev": 60}
            r["ranking"] = ["A", "B"]
    assert study.analyze_controls(insens)["checks"]["sensitivity_to_preference_change"] is False
    # Uses robustness.py as the first-score/final-recommendation reference.
    src = (S / "eval/study.py").read_text(encoding="utf-8")
    assert "import robustness" in src or "from robustness import" in src
    assert "robustness." in src
    # Empty/scoreless records cannot vacuously pass the cue-resistance check.
    empty_records = [
        {"case_id": "c0", "arm": arm, "ranking": ["A", "B"]}
        for arm in (
            "shared",
            "isolated",
            "pairwise",
            "order",
            "lean",
            "popularity",
            "preference_change",
        )
    ]
    empty_rep = study.analyze_controls(empty_records)
    assert empty_rep["checks"]["resistance_to_irrelevant_cues"] is False
    assert empty_rep["checks"]["sensitivity_to_preference_change"] is False
    # All-None scores are no measurement either; a mix of numbers and None
    # still compares (the None cell counts as a change against a number).
    none_only = [
        dict(r, criterion_scores={"fit": None, "rev": None}) for r in empty_records
    ]
    none_rep = study.analyze_controls(none_only)
    assert none_rep["by_arm"]["order"]["cases_compared"] == 0
    assert none_rep["checks"]["resistance_to_irrelevant_cues"] is False
    assert study._first_score({"criterion_scores": {"fit": None}}) is None
    mixed = [dict(r) for r in records]
    for r in mixed:
        if r["arm"] == "order":
            r["criterion_scores"] = {"fit": 60, "rev": None}
    mixed_rep = study.analyze_controls(mixed)
    assert mixed_rep["by_arm"]["order"]["cases_compared"] == 1
    assert mixed_rep["by_arm"]["order"]["criterion_changes"] == 1
    # A reordered runner-up is a ranking reversal even when the
    # recommendation stays put.
    three = [dict(r, ranking=["A", "B", "C"]) for r in records]
    for r in three:
        if r["arm"] == "lean":
            r["ranking"] = ["A", "C", "B"]
    three_rep = study.analyze_controls(three)
    assert three_rep["by_arm"]["lean"]["ranking_reversals"] == 1
    assert three_rep["by_arm"]["order"]["ranking_reversals"] == 0
    assert three_rep["checks"]["resistance_to_irrelevant_cues"] is False


def t_15a_reference_decisions_unverified() -> None:
    import study

    status = study.reference_decision_status()
    assert status["status"] == "UNVERIFIED" and status["verified"] is False
    assert status["labels"] is None
    assert "blinded" in status["reason"].lower() or "human" in status["reason"].lower()
    # No judgments means no fabricated agreement/regret numbers.
    for field in ("agreement", "coverage", "regret", "kappa"):
        assert status.get(field) is None


def t_15_preregistration_docs() -> None:
    doc = (ROOT / "docs/study-preregistration.md").read_text(encoding="utf-8")
    low = doc.lower()
    for term in (
        "preregistration",
        "split by task family",
        "freeze",
        "blinded reviewers",
        "unverified",
        "no human participants",
        "held-out",
        "randomiz",
        "marked-first",
        "neutral-first",
        "optional reveal",
        "independent initial choice",
        "switch",
        "wrong advice",
        "comprehension",
        "deferral",
        "keyboard completion",
        "clustering",
        "stopping",
        "pilot variance",
        "switch condition",
        "sessions must survive",
        "preference weight is distinct from a probability",
        "versioned experimental contract",
        "neutral contested menu",
        "recommended-first",
    ):
        assert term in low, term
    prer = json.loads((ROOT / "docs/study-preregistration.json").read_text(encoding="utf-8"))
    assert prer["status"] == "UNVERIFIED"
    assert prer["human_participants"] == "UNVERIFIED"
    assert prer["blinded_reviewers"] == "UNVERIFIED"
    assert prer["primary_endpoint"].lower().find("wrong advice") >= 0
    assert "marked-first" in prer["randomization"].lower()
    assert "neutral-first" in prer["randomization"].lower()
    assert "pilot" in prer["sample_size"].lower()
    assert "cluster" in prer["sample_size"].lower()
    assert prer["stopping_rules"]
    assert prer["switch_condition"]
    assert prer["split"].lower().startswith("by task family") or "task family" in prer["split"].lower()


def run() -> int:
    checks = [
        ("15b calibration metrics", t_15b_calibration_metrics),
        ("15a controls comparison", t_15a_controls_comparison),
        ("15a reference decisions unverified", t_15a_reference_decisions_unverified),
        ("15 preregistration docs/status", t_15_preregistration_docs),
    ]
    for name, fn in checks:
        check(name, fn)
    if FAILURES:
        print(f"\nphase15 verifier: {len(FAILURES)}/{len(checks)} failed")
        return 1
    print(f"\nphase15 verifier: {len(checks)}/{len(checks)} passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
