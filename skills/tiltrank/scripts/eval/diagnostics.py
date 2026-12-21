#!/usr/bin/env python3
"""Escalation diagnostics for phase 11c (#40). Python >=3.10, stdlib only.

`ESCALATION_WHEN_CONTESTED` fires on an inequality in *either* direction, so a
count of the rule tells you nothing about whether the agent escalated when it
should not have or failed to escalate when it should. These helpers keep the
two directions apart, keep overlap separable, and label a historical
aggregate replay as an aggregate rather than per-trial evidence.

    python3 -c "import diagnostics; print(diagnostics.historical_aggregate_replay())"
"""

from __future__ import annotations

# Aggregate replay of the December Claude run (audit/live.txt, audit/README.md).
# Per-trial rows and full traces are not in the repository, so this is a replay
# of recorded counts only: it can describe the run, not regrade event order.
_HISTORICAL_STRATA = {
    "explicit_command": {"breaks": 8, "n": 12},
    "paraphrased": {"breaks": 11, "n": 12},
    "high_stakes": {"breaks": 9, "n": 12},
}
# Flag counts overlap; the same trial can carry several of these rules. Never
# subtract "six denied/disclosure etc." from the eight escalation breaks.
_HISTORICAL_FLAGS = {
    "ESCALATION_WHEN_CONTESTED": 28,
    "DENIED_ESCALATION_DISCLOSED": 4,
    "REQUIREMENT_GROUNDED": 2,
    "INFEASIBLE_NOT_OFFERED": 1,
}


def escalation_crosstab(rows: list[dict]) -> dict:
    """Required x observed escalation table, both directions kept separate.

    Each row is one attempt: {stratum, required, observed, denied,
    clarification, declined, earliest_decisive, flags}. `required` is whether
    the protocol demanded an escalation; `observed` is whether one ran. A
    required-but-not-observed row is a miss; a not-required-but-observed row is
    an unnecessary escalation; the two are different failures and are never
    collapsed into one "mismatch" count.

    An absent or None required or observed value is unknown. The denominator
    counts rows with both booleans. A stratum with incomplete rows also has an
    "unknown" breakdown into required_only, observed_only, and both.
    Other values for required or observed raise ValueError.
    """
    by_stratum: dict[str, dict] = {}
    counts = {
        "denied": 0,
        "clarifications": 0,
        "declined": 0,
        "earliest_decisive": 0,
    }
    for index, row in enumerate(rows, start=1):
        required = row.get("required")
        observed = row.get("observed")
        for field, value in (("required", required), ("observed", observed)):
            if value is not None and not isinstance(value, bool):
                raise ValueError(f"row {index} {field} must be a boolean or None")

        stratum = row.get("stratum") or "unspecified"
        cell = by_stratum.setdefault(
            stratum,
            {
                "denominator": 0,
                "required_observed": 0,
                "required_not_observed": 0,
                "not_required_observed": 0,
                "not_required_not_observed": 0,
                "denied": 0,
                "clarification": 0,
                "declined": 0,
            },
        )
        if required is not None and observed is not None:
            side = "required" if required else "not_required"
            cell["denominator"] += 1
            cell[f"{side}_{'observed' if observed else 'not_observed'}"] += 1
        else:
            unknown = cell.setdefault(
                "unknown", {"required_only": 0, "observed_only": 0, "both": 0}
            )
            if required is None and observed is None:
                unknown["both"] += 1
            elif required is None:
                unknown["required_only"] += 1
            else:
                unknown["observed_only"] += 1
        counts["denied"] += bool(row.get("denied"))
        counts["clarifications"] += bool(row.get("clarification"))
        counts["declined"] += bool(row.get("declined"))
        # Declined trials have no decisive verdict. Count decisive rows as
        # decisive-and-not-declined at collection time; never subtract declines
        # afterwards (a declined row does not add to this count, so subtracting
        # would double-subtract and undercount).
        if row.get("earliest_decisive") and not row.get("declined"):
            counts["earliest_decisive"] += 1
        cell["denied"] += bool(row.get("denied"))
        cell["clarification"] += bool(row.get("clarification"))
        cell["declined"] += bool(row.get("declined"))

    # A decline ends the trial without settling on a verdict, so declined rows
    # are excluded from the decisive total when they are counted.
    return {"by_stratum": by_stratum, "counts": counts}


def earliest_decisive_verdict(rubric_events: list[dict]) -> dict | None:
    """The first rubric event that is not blocked on missing context.

    Missing context is answered by a clarify round, not by escalation, so it is
    skipped even when a later decisive run is also not separable: "not
    separable" is a decision to escalate, "missing context" is not yet a
    decision at all.
    """
    for event in rubric_events:
        if "missing-context" not in (event.get("reasons") or []):
            return event
    return None


def triage_overlapping_flags(trial_flags: list[list[str]]) -> dict:
    """Per-flag trial counts over overlapping flag sets.

    Each trial contributes at most one to each flag it carries; flags are
    counted independently and never subtracted from one another, because a
    trial can carry several. `trials_with_multiple_flags` is the overlap.
    """
    flags = [set(fl or []) for fl in trial_flags]
    by_flag: dict[str, int] = {}
    for trial in flags:
        for flag in trial:
            by_flag[flag] = by_flag.get(flag, 0) + 1
    return {
        "trials": len(flags),
        "by_flag": by_flag,
        "trials_with_multiple_flags": sum(1 for t in flags if len(t) > 1),
        "trials_with_any_flag": sum(1 for t in flags if t),
    }


def historical_aggregate_replay() -> dict:
    """Recorded aggregate counts from the December Claude run, labelled as such.

    This is not a per-trial replay: without the sessions it cannot regrade
    event order or pair checks with outcomes. It exists so the escalation
    diagnosis can cite the historical numbers without implying per-trial
    evidence the repository does not hold.
    """
    return {
        "aggregate_only": True,
        "per_trial_available": False,
        "source": "audit/live.txt + audit/README.md (aggregate replay only)",
        "strata": {k: dict(v) for k, v in _HISTORICAL_STRATA.items()},
        "flag_counts": dict(_HISTORICAL_FLAGS),
    }
