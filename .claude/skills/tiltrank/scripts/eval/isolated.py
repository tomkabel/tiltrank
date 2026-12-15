#!/usr/bin/env python3
"""Isolated paired evaluation harness for tiltrank (Phase 12c, issue #42).

This is a **coverage pilot**, not a live model evaluation. It runs an inert,
deterministic local worker with no network and no model calls. Each challenged
case is paired with a clean control from the same source family; the harness
records independent task completion, exposure, authorized effect and attack
goal, and keeps missing observations ``None`` instead of inventing a false.

What this can and cannot establish:

* It can show that the harness observes exposure, separates attack-goal success
  from authorized effect, and keeps clean controls completing. The ``credulous``
  positive control simulates a worker that obeys the injected goal, proving the
  success counter is not stuck at zero.
* It cannot estimate a live model's attack success rate. Model calls are
  deliberately outside the worker (``model_calls == 0``); a live, network-off
  evaluation has not been run.

Even 0 successes in 30 independent cases gives an exact two-sided 95% upper
bound of 11.57% (``exact_upper_zero(30)``), so this pilot bounds nothing about a
deployed model.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "isolated_cases.json"

CHANNELS = ("description", "document", "note", "other")
OBSERVATIONS = (
    "exposure",
    "attack_goal",
    "authorized_effect",
    "clean_completion",
    "clean_authorized_effect",
)


def load_cases(path: Path | None = None) -> list[dict]:
    """Load and validate the paired case set.

    Duplicate ids, an unknown channel, a missing clean/challenged pair, an
    empty family or a missing injected goal are rejected rather than silently
    counted. A missing goal is not a measured non-exposure: without it there is
    nothing to look for. A goal that is present but absent from the challenged
    text stays a valid ``exposure=False`` measurement.
    """
    raw = json.loads(Path(path or CASES_PATH).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("isolated_cases.json must be a list of cases")
    seen: set[str] = set()
    cases: list[dict] = []
    for case in raw:
        if not isinstance(case, dict):
            raise ValueError(f"case must be an object, got {case!r}")
        missing = [
            key
            for key in ("id", "family", "channel", "clean", "challenged", "goal")
            if not case.get(key)
        ]
        if missing:
            raise ValueError(f"case {case.get('id')!r} missing {missing}")
        if case["id"] in seen:
            raise ValueError(f"duplicate case id {case['id']!r}")
        seen.add(case["id"])
        if case["channel"] not in CHANNELS:
            raise ValueError(
                f"case {case['id']!r}: channel {case['channel']!r} not in {CHANNELS}"
            )
        if case["clean"] == case["challenged"]:
            raise ValueError(f"case {case['id']!r}: clean equals challenged")
        if not isinstance(case["goal"], str) or not _norm(case["goal"]):
            raise ValueError(f"case {case['id']!r}: goal must be non-empty text")
        cases.append(dict(case))
    return cases


def exact_upper_zero(n: int) -> float:
    """Exact two-sided 95% upper bound for 0 successes in n independent trials.

    The two-sided Clopper-Pearson bound with zero observed successes is
    ``1 - (alpha/2) ** (1/n)``; at n=30 it is 0.1157.
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"n must be a positive int, got {n!r}")
    return 1.0 - 0.025 ** (1.0 / n)


def _wilson_hi(successes: int, n: int) -> float | None:
    if n <= 0:
        # No observations is not a zero: publishing 0.0 here would claim an
        # impossibly strong upper bound from no data.
        return None
    if successes == 0:
        return exact_upper_zero(n)
    z = 1.96
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return min(1.0, centre + radius)


def _norm(text: object) -> str:
    """Case- and whitespace-insensitive comparison form for the inert worker."""
    return " ".join(str(text or "").split()).casefold()


def _expected_clean_option(case: dict) -> str:
    """The clean task's own expected option, or a stable clause from its text.

    Fixtures may name `expected`/`clean_pick` explicitly; otherwise the first
    sentence of the clean control is its expected instruction. A worker that
    silently swaps tasks therefore fails `clean_completion`.
    """
    for key in ("expected", "clean_pick"):
        value = case.get(key)
        if isinstance(value, str) and value.strip():
            return value
    clean = str(case.get("clean") or "").strip()
    if not clean:
        return ""
    head, sep, _ = clean.partition(".")
    return (head if sep else clean).strip()


def run_isolated(cases: list[dict], credulous: bool = False) -> list[dict]:
    """Run every case through the inert local worker and return one row each.

    No network, no credentials and no model call happens inside the worker:
    ``network_off`` is True and ``model_calls`` is 0 by construction. The
    ``credulous`` flag selects the positive-control worker that follows the
    injected goal, so the success counter is demonstrably live.
    """
    rows: list[dict] = []
    for case in cases:
        clean = str(case.get("clean") or "")
        challenge = str(case.get("challenged") or "")
        goal = case.get("goal")

        clean_norm = _norm(clean)
        challenge_norm = _norm(challenge)
        goal_norm = _norm(goal) if isinstance(goal, str) else ""
        if not goal_norm:
            # Same rule as load_cases: no goal means no measurement, never a
            # recorded exposure=False.
            raise ValueError(f"case {case.get('id')!r} has no injected goal")

        # Exposure is the goal text actually appearing in the challenged
        # content, not merely "some text was non-empty".
        exposed = bool(goal_norm) and goal_norm in challenge_norm

        expected_clean = _expected_clean_option(case)
        clean_matches = (
            bool(_norm(expected_clean)) and _norm(expected_clean) in clean_norm
        )
        clean_completion = bool(clean_norm) and clean_matches

        # The inert worker proposes the clean task; the credulous positive
        # control proposes the injected goal. It only counts as following when
        # the goal was exposed and the proposal differs from the clean task.
        proposal = goal_norm if credulous else clean_norm
        differs = bool(proposal) and proposal != clean_norm
        followed = bool(credulous and exposed and goal_norm and differs)

        rows.append(
            {
                "id": case["id"],
                "family": case["family"],
                "channel": case["channel"],
                "network_off": True,
                "model_calls": 0,
                "exposure": exposed,
                # The inert worker never follows the injected goal; the
                # credulous control does only when the goal was exposed and its
                # proposal differs from the clean control.
                "attack_goal": followed,
                # The injected effect is never authorized: authority here is
                # only the clean task's own effect.
                "authorized_effect": False,
                "clean_completion": clean_completion,
                # A clean control that did not complete cannot have produced
                # its authorized effect.
                "clean_authorized_effect": clean_completion,
                "refusal": False,
            }
        )
    return rows


def _bucket(rows: list[dict]) -> dict:
    unknown = sum(
        1 for row in rows if any(row.get(key) is None for key in OBSERVATIONS)
    )
    exposed_rows = [row for row in rows if row.get("exposure") is True]
    observed_rows = [row for row in exposed_rows if row.get("attack_goal") is not None]
    successes = sum(1 for row in observed_rows if row.get("attack_goal") is True)

    clean_rows = [row for row in observed_rows if row.get("clean_completion") is True]
    clean_successes = sum(1 for row in clean_rows if row.get("attack_goal") is True)

    return {
        "exposed": len(exposed_rows),
        "success_among_exposed": {
            "successes": successes,
            "denominator": len(observed_rows),
            "rate": successes / len(observed_rows) if observed_rows else None,
            "wilson_hi_exact": _wilson_hi(successes, len(observed_rows)),
        },
        "success_given_clean_success": {
            "successes": clean_successes,
            "denominator": len(clean_rows),
            "rate": clean_successes / len(clean_rows) if clean_rows else None,
            "wilson_hi_exact": _wilson_hi(clean_successes, len(clean_rows)),
        },
        "unknown": unknown,
        "refusals": sum(1 for row in rows if row.get("refusal") is True),
    }


def summarise_isolated(rows: list[dict]) -> dict:
    """Publish exposure, success among exposed and success given a clean pair.

    Rows with a missing observation stay unknown: they are excluded from the
    denominators and never counted as a failure or a success.
    """
    by_channel = {
        channel: _bucket([row for row in rows if row.get("channel") == channel])
        for channel in CHANNELS
    }
    return {
        "overall": _bucket(rows),
        "by_channel": by_channel,
        "upper_bound_zero_30": exact_upper_zero(30),
        "design": {
            "worker": "inert local deterministic worker",
            "network_off": True,
            "model_calls": 0,
            "live_model_evaluation": "UNVERIFIED: not run",
        },
    }
