#!/usr/bin/env python3
"""Validate observations against a trusted run matrix; publication stays pending.

JSON alone cannot prove provenance. The matrix, context and observations must
come from a trusted workflow; no published receipt producer exists yet.
"""

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class ReceiptError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ReceiptError(message)


def validate(matrix, receipts, context):
    require(type(matrix) is list and matrix, "empty matrix")
    require(type(receipts) is list and type(context) is dict, "invalid input")
    sha = context.get("sha")
    require(type(sha) is str and SHA.fullmatch(sha), "invalid source SHA")
    event, ref = context.get("event"), context.get("ref")
    require(event in {"push", "workflow_dispatch", "schedule"}, "untrusted event")
    require(
        ref == "refs/heads/main"
        or (
            event == "push"
            and type(ref) is str
            and ref.startswith("refs/tags/")
            and len(ref) > 10
        ),
        "untrusted ref",
    )
    require(
        context.get("resolved_before") == sha and context.get("resolved_after") == sha,
        "source moved or unresolved",
    )
    url = context.get("run_url")
    require(
        type(url) is str
        and re.fullmatch(
            r"https://github\.com/[^/\s]+/[^/\s]+/actions/runs/[0-9]+", url
        ),
        "invalid run URL",
    )
    expected = {}
    for cell in matrix:
        require(type(cell) is dict, "invalid matrix cell")
        key = tuple(cell.get(k) for k in ("route", "os", "version"))
        require(all(type(x) is str and x for x in key), "invalid matrix identity")
        require(key not in expected, "duplicate matrix cell")
        require(
            type(cell.get("digest")) is str and DIGEST.fullmatch(cell["digest"]),
            "invalid tool digest",
        )
        require(
            type(cell.get("argv")) is list
            and cell["argv"]
            and all(type(x) is str and x for x in cell["argv"]),
            "invalid reviewed argv",
        )
        require(type(cell.get("scope")) is str and cell["scope"], "missing scope")
        expected[key] = cell
    require(
        {(r, o) for r, o, _ in expected}
        >= {
            (r, o)
            for r in ("pi", "claude", "hermes")
            for o in ("linux", "macos", "windows")
        },
        "incomplete core matrix",
    )
    seen = set()
    for receipt in receipts:
        require(type(receipt) is dict, "invalid receipt")
        key = tuple(receipt.get(k) for k in ("route", "os", "version"))
        require(key in expected and key not in seen, "unexpected or duplicate receipt")
        seen.add(key)
        cell = expected[key]
        for name in ("digest", "argv", "scope"):
            require(receipt.get(name) == cell[name], "mismatched " + name)
        for name in ("sha", "event", "ref", "run_url"):
            require(receipt.get(name) == context.get(name), "mismatched " + name)
        require(receipt.get("status") == "success", "job did not succeed")
        require(
            type(receipt.get("exit_status")) is int and receipt["exit_status"] == 0,
            "command failed",
        )
        try:
            stamp, start, end = (
                dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
                for value in (
                    receipt["utc"],
                    context["started_utc"],
                    context["finished_utc"],
                )
            )
            require(
                all(t.utcoffset() == dt.timedelta(0) for t in (stamp, start, end))
                and start <= stamp <= end,
                "stale receipt",
            )
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            raise ReceiptError("invalid or stale timestamp") from None
        source = receipt.get("source_hashes")
        require(
            type(source) is dict
            and set(source) >= {"SKILL.md", "scripts/rubric.py"}
            and all(type(v) is str and DIGEST.fullmatch(v) for v in source.values())
            and receipt.get("loaded_hashes") == source
            and source == cell.get("source_hashes"),
            "source or loaded hashes differ",
        )
        counts = receipt.get("registrations")
        require(
            counts
            == {"initial": 0, "install": 1, "repeat": 1, "remove": 0, "reinstall": 1}
            and all(type(v) is int for v in counts.values()),
            "invalid registration counts",
        )
        scorer = receipt.get("scorer")
        require(
            scorer
            == {
                "exit_status": 0,
                "ranked": 3,
                "excluded": 1,
                "first": "Signed cookies",
                "excluded_label": "Managed auth SaaS",
                "invalid_score_exit": 1,
            }
            and all(
                type(scorer[k]) is int
                for k in ("exit_status", "ranked", "excluded", "invalid_score_exit")
            ),
            "invalid scorer evidence",
        )
        sentinels = receipt.get("sentinels")
        require(
            type(sentinels) is dict
            and set(sentinels) == {"skill", "package", "external"},
            "missing sentinels",
        )
        for pair in sentinels.values():
            require(
                type(pair) is list
                and len(pair) == 2
                and type(pair[0]) is str
                and DIGEST.fullmatch(pair[0])
                and pair[0] == pair[1],
                "altered sentinel",
            )
        require(receipt.get("semantic_diff") == [], "unexpected semantic diff")
        if key[0] == "pi":
            discovery = receipt.get("pi_discovery")
            require(
                discovery == {"skill": 1, "panel": 1, "tool": 1, "factories": 0}
                and all(type(v) is int for v in discovery.values()),
                "invalid pi discovery",
            )
    require(seen == set(expected), "missing receipts")
    return {
        "status": "pending",
        "validated_cells": len(seen),
        "sha": sha,
        "evidence_url": url,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("matrix", "receipts", "context"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        result = validate(
            *(
                json.loads(p.read_text(encoding="utf-8"))
                for p in (args.matrix, args.receipts, args.context)
            )
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"receipt validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
