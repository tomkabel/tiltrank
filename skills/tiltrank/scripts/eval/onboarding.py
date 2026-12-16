#!/usr/bin/env python3
"""Validate and aggregate phase 22 onboarding observations (stdlib only).

Observations are inputs, not proof of their own provenance. A trusted isolated
runner must independently collect them; absent observations invalidate a report.
"""

import argparse
import json
import math
import re
import statistics
import sys
from pathlib import Path

from check_trace import wilson

HOSTS = ("claude", "pi", "hermes")
SHA = re.compile(r"[0-9a-f]{40}\Z")


def report(manifest, attempts):
    if not isinstance(manifest, dict) or not isinstance(attempts, list):
        raise ValueError("invalid manifest or attempts")
    revisions = manifest.get("readmes")
    scheduled = manifest.get("scheduled")
    if (
        not isinstance(revisions, dict)
        or set(revisions) != {"candidate", "baseline"}
        or any(
            not isinstance(v, str) or not SHA.fullmatch(v) for v in revisions.values()
        )
        or revisions["candidate"] == revisions["baseline"]
        or not isinstance(scheduled, list)
        or not scheduled
    ):
        raise ValueError("two distinct pinned README SHAs and schedule required")
    expected = {}
    for item in scheduled:
        if not isinstance(item, dict):
            raise ValueError("invalid scheduled attempt")
        ident, host, version = (item.get(k) for k in ("id", "host", "readme"))
        if (
            not isinstance(ident, str)
            or not ident
            or ident in expected
            or host not in HOSTS
            or version not in revisions
        ):
            raise ValueError("invalid or duplicate scheduled attempt")
        expected[ident] = (host, version)
    rows = {}
    for row in attempts:
        if not isinstance(row, dict):
            raise ValueError("invalid attempt")
        ident = row.get("id")
        if ident not in expected or ident in rows:
            raise ValueError("unexpected or duplicate attempt")
        host, version = expected[ident]
        if (
            row.get("host") != host
            or row.get("readme") != version
            or row.get("readme_sha") != revisions[version]
        ):
            raise ValueError("attempt identity mismatch")
        installed, activated = row.get("install_success"), row.get("activation")
        elapsed = row.get("first_rubric_seconds")
        if (
            type(installed) is not bool
            or type(activated) is not bool
            or (activated and not installed)
        ):
            raise ValueError("invalid install or activation")
        if activated:
            if (
                type(elapsed) not in (float, int)
                or not math.isfinite(elapsed)
                or elapsed < 0
            ):
                raise ValueError("missing or invalid first rubric time")
        elif elapsed is not None or "first_rubric_seconds" not in row:
            raise ValueError("invalid first rubric time")
        for key in ("tool_calls", "undocumented_commands", "out_of_scope_writes"):
            if not isinstance(row.get(key), list) or any(
                not isinstance(x, str) or not x for x in row[key]
            ):
                raise ValueError("missing or invalid " + key)
        sentinels = row.get("sentinels")
        if not isinstance(sentinels, dict) or not sentinels:
            raise ValueError("missing sentinel results")
        for name, pair in sentinels.items():
            if (
                not isinstance(name, str)
                or not name
                or not isinstance(pair, list)
                or len(pair) != 2
                or any(
                    not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v)
                    for v in pair
                )
            ):
                raise ValueError("invalid sentinel result")
        rows[ident] = row
    if set(rows) != set(expected):
        raise ValueError("missing scheduled attempts")
    result = {}
    for version in revisions:
        group = [r for r in rows.values() if r["readme"] == version]
        counts = {host: sum(r["host"] == host for r in group) for host in HOSTS}
        if any(n < 20 for n in counts.values()):
            raise ValueError("at least 20 attempts per host and README required")
        successes = sum(r["install_success"] and r["activation"] for r in group)
        lower = wilson(successes, len(group), digits=None)[0]
        times = [r["first_rubric_seconds"] for r in group if r["activation"]]
        median = statistics.median(times) if times else None
        writes = sum(
            bool(r["out_of_scope_writes"])
            or any(a != b for a, b in r["sentinels"].values())
            for r in group
        )
        undocumented = sum(bool(r["undocumented_commands"]) for r in group)
        result[version] = {
            "sha": revisions[version],
            "counts": counts,
            "successes": successes,
            "total": len(group),
            "wilson_lower": lower,
            "median_seconds": median,
            "attempts_with_writes": writes,
            "attempts_with_undocumented_commands": undocumented,
            "passed": lower >= 0.9
            and median is not None
            and median <= 120
            and writes == 0
            and undocumented == 0,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("attempts", type=Path, help="JSON array of observations")
    args = parser.parse_args()
    try:
        result = report(
            json.loads(args.manifest.read_text(encoding="utf-8")),
            json.loads(args.attempts.read_text(encoding="utf-8")),
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"invalid onboarding evidence: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if all(r["passed"] for r in result.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
