#!/usr/bin/env python3
"""Reconcile one offline checkout cohort from existing attempts.jsonl and two JSON files.

Schedule: {"version": 1, "cohort": "campaign-id", "run_ids": ["clear-winner.0", ...]}.
Observer file: {"version": 1, "cohort": "campaign-id", "observations": [...]}.
Each observation has run_id, revision, plugin_path, rubric_path, and SHA-256
hex digests plugin_manifest_sha256, skill_sha256, and rubric_sha256. The
independent observer records the resolved absolute plugin root and rubric path
at execution time, plus digests of the loaded .claude-plugin/plugin.json,
loaded tiltrank/SKILL.md, and executed rubric.py. Supply one record for each
evaluated run and include any observed executions in interrupted runs. Use a
separate file set for each cohort, since existing attempt rows can reuse run IDs
across campaigns.

A live claude run (check_trace.py --live) writes both files itself: rubric.py
reports its own path and digest from inside each run, and the session's init
event reports the plugin path. That is self-observation, not an independent
observer, so the report still leaves attestation unverified.

The caller supplies a trusted reference checkout snapshot and its revision.
The reader compares those reference bytes and paths to the supplied evidence.
Observer authenticity, independence, and exhaustiveness require external
attestation. The report is structural reconciliation only. Live qualification
is outside its scope.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from check_trace import ATTEMPT_CLASSES, load_attempts, reconcile_attempts
from diagnostics import triage_overlapping_flags

EVALUATED = ("evaluated_clean", "evaluated_broken")


def _nonempty(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _versioned(data, label: str) -> None:
    if (
        not isinstance(data, dict)
        or type(data.get("version")) is not int
        or data["version"] != 1
    ):
        raise ValueError(f"{label}: expected a version 1 object")


def _index(rows, label: str) -> dict:
    if not isinstance(rows, list):
        raise ValueError(f"{label}: expected a list of rows")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict) or not _nonempty(row.get("run_id")):
            raise ValueError(f"{label}: each row needs a nonempty run_id")
        run_id = row["run_id"]
        if run_id in indexed:
            raise ValueError(f"{label}: duplicate run_id {run_id!r}")
        indexed[run_id] = row
    return indexed


def _require_run_ids(
    label: str, actual: set[str], required: set[str], *, allowed: set[str] | None = None
) -> None:
    missing = required - actual
    unexpected = actual - (required if allowed is None else allowed)
    if missing or unexpected:
        raise ValueError(
            f"{label}: missing run IDs {sorted(missing)}; unexpected run IDs {sorted(unexpected)}"
        )


def _reference_identity(checkout: Path, revision: str) -> dict:
    root = checkout.resolve(strict=True)
    plugin = (root / "skills").resolve(strict=True)
    if not plugin.is_relative_to(root) or plugin == root:
        raise ValueError("reference plugin path must be inside the checkout")
    files = {
        "plugin_manifest_sha256": plugin / ".claude-plugin" / "plugin.json",
        "skill_sha256": plugin / "tiltrank" / "SKILL.md",
        "rubric_sha256": plugin / "tiltrank" / "scripts" / "rubric.py",
    }
    identity = {"revision": revision, "plugin_path": str(plugin)}
    for field, path in files.items():
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(plugin):
            raise ValueError(f"reference file is outside the plugin: {path}")
        identity[field] = hashlib.sha256(resolved.read_bytes()).hexdigest()
        if field == "rubric_sha256":
            identity["rubric_path"] = str(resolved)
    return identity


def checkout_revision(checkout: Path) -> str | None:
    """HEAD, or None when the plugin files differ from it or git is missing."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(checkout), *args],
            capture_output=True,
            check=True,
            encoding="utf-8",
        ).stdout.strip()

    try:
        dirty = git("status", "--porcelain", "--", "skills")
        return None if dirty else git("rev-parse", "HEAD")
    except (OSError, subprocess.CalledProcessError):
        return None


def observe_execution(
    checkout: Path, init_event: dict | None, rubric_runs: list[dict]
) -> dict:
    """The one identity a live run executed; raise when the runs disagree.

    The rubric path and digest come from the script that ran. A copy that does
    not report itself is an unknown copy, so it is refused too.
    """
    executed = [run.get("executed") for run in rubric_runs]
    if not executed or not all(
        isinstance(e, dict) and _nonempty(e.get("path")) and _nonempty(e.get("sha256"))
        for e in executed
    ):
        raise ValueError("a rubric run did not report which file executed")
    if any(e != executed[0] for e in executed):
        raise ValueError(f"one run executed several rubric copies: {executed}")
    plugins = {
        Path(p["path"]).resolve()
        for p in (init_event or {}).get("plugins") or []
        if isinstance(p, dict) and p.get("name") == "tiltrank" and p.get("path")
    }
    if not plugins:
        raise ValueError("the session reported no tiltrank plugin path")
    if len(plugins) > 1:
        paths = sorted(map(str, plugins))
        raise ValueError(f"the session loaded several tiltrank plugins: {paths}")
    plugin = plugins.pop()

    def digest(name: str) -> str:
        return hashlib.sha256((plugin / name).read_bytes()).hexdigest()

    return {
        "revision": checkout_revision(checkout),
        "plugin_path": str(plugin),
        "plugin_manifest_sha256": digest(".claude-plugin/plugin.json"),
        "skill_sha256": digest("tiltrank/SKILL.md"),
        "rubric_path": executed[0]["path"],
        "rubric_sha256": executed[0]["sha256"],
    }


def identity_mismatch(checkout: Path, observed: dict) -> list[str]:
    """Fields in which a run differs from this checkout. Revision is separate."""
    want = _reference_identity(checkout, observed.get("revision") or "")
    return [
        field
        for field, value in want.items()
        if field != "revision" and observed.get(field) != value
    ]


def reconcile_cohort(
    schedule: dict,
    attempts: list[dict],
    observer_file: dict,
    *,
    checkout: Path,
    revision: str,
) -> dict:
    """Return a structural report, or raise on incomplete or conflicting evidence."""
    _versioned(schedule, "schedule")
    _versioned(observer_file, "observer file")
    cohort = schedule.get("cohort")
    if not _nonempty(cohort) or observer_file.get("cohort") != cohort:
        raise ValueError(
            "schedule and observer file must name the same nonempty cohort"
        )
    if not _nonempty(revision):
        raise ValueError("expected revision must be nonempty")
    run_ids = schedule.get("run_ids")
    if not isinstance(run_ids, list) or not run_ids or not all(map(_nonempty, run_ids)):
        raise ValueError("schedule: expected a nonempty list of run IDs")
    scheduled = set(run_ids)
    if len(scheduled) != len(run_ids):
        raise ValueError("schedule: duplicate run IDs")

    rows = _index(attempts, "attempts")
    _require_run_ids("attempts", set(rows), scheduled)
    observed = _index(observer_file.get("observations"), "observations")
    evaluated = set()
    broken_runs = {}
    possible_observations = set()
    for run_id, row in sorted(rows.items()):
        outcome = row.get("outcome_class")
        flags = row.get("rule_ids")
        if row.get("scheduled") is not True or outcome not in ATTEMPT_CLASSES:
            raise ValueError(f"attempt {run_id!r}: invalid scheduled disposition")
        if not isinstance(flags, list) or not all(map(_nonempty, flags)):
            raise ValueError(f"attempt {run_id!r}: invalid rule_ids")
        if bool(flags) != (outcome == "evaluated_broken"):
            raise ValueError(f"attempt {run_id!r}: rule_ids conflict with {outcome}")
        if row.get("commit") not in (None, revision):
            raise ValueError(
                f"attempt {run_id!r}: commit conflicts with expected revision"
            )
        if outcome in EVALUATED:
            evaluated.add(run_id)
        if flags:
            broken_runs[run_id] = sorted(set(flags))
        # An interrupted or malformed attempt can have executed the rubric.
        if outcome not in ("missing_activation", "denied_call"):
            possible_observations.add(run_id)

    _require_run_ids(
        "observations", set(observed), evaluated, allowed=possible_observations
    )
    identity = _reference_identity(checkout, revision)
    for run_id, observation in observed.items():
        for field, expected in identity.items():
            if observation.get(field) != expected:
                raise ValueError(
                    f"observation {run_id!r}: missing or mismatched {field}"
                )

    return {
        "version": 1,
        "cohort": cohort,
        "expected_revision": revision,
        **reconcile_attempts(attempts, scheduled=len(scheduled)),
        "observation_attestation_verified": False,
        "live_qualification": "not_assessed",
        "observed_execution_run_ids": sorted(observed),
        "conditional": {
            "status": "reported" if evaluated else "INVALID",
            "scored": len(evaluated),
            "broken": len(broken_runs),
        },
        "broken_runs": broken_runs,
        "rule_counts": triage_overlapping_flags(list(broken_runs.values()))["by_flag"],
        "overlap_run_ids": [
            run_id for run_id, flags in broken_runs.items() if len(flags) > 1
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("attempts", type=Path, help="existing attempts.jsonl")
    parser.add_argument("schedule", type=Path, help="version 1 schedule JSON")
    parser.add_argument("observations", type=Path, help="version 1 observer JSON")
    parser.add_argument(
        "--checkout", required=True, type=Path, help="reference checkout root"
    )
    parser.add_argument("--revision", required=True, help="expected source revision")
    args = parser.parse_args()
    try:
        report = reconcile_cohort(
            json.loads(args.schedule.read_text(encoding="utf-8")),
            load_attempts(args.attempts),
            json.loads(args.observations.read_text(encoding="utf-8")),
            checkout=args.checkout,
            revision=args.revision,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
