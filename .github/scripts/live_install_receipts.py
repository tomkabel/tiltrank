#!/usr/bin/env python3
"""Check install receipts against the reviewed matrix, one route and OS at a time.

A route passes only on a receipt from this run that matches the reviewed tools
and commands and whose loaded files equal the source commit. Route and OS pairs
with no reviewed cell stay pending: allowed on main, an error on a release tag.

JSON alone cannot prove provenance. Receipts must come from this workflow run.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import live_install

SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
COUNTS = {"initial": 0, "install": 1, "repeat": 1, "remove": 0, "reinstall": 1}
PI, SCORER = live_install.PI, live_install.SCORER


class ReceiptError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ReceiptError(message)


def same(value, expected):
    """Equality that does not accept True for 1."""
    return value == expected and all(
        type(value[k]) is type(v) for k, v in expected.items()
    )


def check_context(context):
    require(type(context) is dict, "invalid context")
    sha, event, ref = (context.get(k) for k in ("sha", "event", "ref"))
    require(type(sha) is str and SHA.fullmatch(sha), "invalid source SHA")
    require(event in {"push", "workflow_dispatch", "schedule"}, "untrusted event")
    require(type(ref) is str, "untrusted ref")
    if ref == "refs/heads/main":
        kind = "main"
    elif re.fullmatch(r"refs/tags/.+", ref):
        kind = "release"
    else:
        # A manual run of a branch tries out a changed runner. Never evidence.
        require(
            event == "workflow_dispatch" and re.fullmatch(r"refs/heads/.+", ref),
            "untrusted ref",
        )
        kind = "rehearsal"
    require(
        type(context.get("run_url")) is str
        and re.fullmatch(
            r"https://github\.com/[^/\s]+/[^/\s]+/actions/runs/[0-9]+",
            context["run_url"],
        ),
        "invalid run URL",
    )
    return kind


def check_matrix(scope, cells):
    require(type(cells) is list and cells, "empty matrix")
    reviewed = {}
    for cell in cells:
        key = (cell.get("route"), cell.get("os"))
        require(all(type(x) is str and x for x in key), "invalid matrix identity")
        require(key not in reviewed, "duplicate matrix cell")
        require(
            type(cell.get("tools")) is dict
            and cell["tools"]
            and all(
                type(t.get("version")) is str
                and (SHA if "git" in t else DIGEST).fullmatch(t.get("digest", ""))
                for t in cell["tools"].values()
            ),
            "invalid tool pin",
        )
        for action in ("install", "remove"):
            require(
                type(cell.get(action)) is list
                # A trial just ends, and gh has no removal command.
                and (cell[action] or action == "remove")
                and all(
                    type(argv) is list and argv and all(type(x) is str for x in argv)
                    for argv in cell[action]
                ),
                "invalid reviewed commands",
            )
        require(type(cell.get("scope")) is str and cell["scope"], "missing scope")
        reviewed[key] = cell
    core, *extra = [
        {(r, o) for r in part["routes"] for o in part["os"]}
        for part in (scope["core"], *scope["extra"])
    ]
    wanted = core.union(*extra)
    require(set(reviewed) <= wanted, "matrix cell outside the listed routes")
    return reviewed, sorted(wanted - set(reviewed)), core


def check_receipt(cell, receipt, source, context):
    """Raise unless this receipt proves this cell."""
    require(
        receipt.get("status") == "success",
        f"job did not succeed: {receipt.get('error')}",
    )
    require(
        type(receipt.get("exit_status")) is int and receipt["exit_status"] == 0,
        "command failed",
    )
    for name in ("scope", "tools", "install", "remove"):
        require(receipt.get(name) == cell[name], "mismatched " + name)
    for name in ("sha", "event", "ref", "run_url"):
        require(receipt.get(name) == context[name], "mismatched " + name)
    require(
        receipt.get("resolved_before") == context["sha"]
        and receipt.get("resolved_after") == context["sha"],
        "source moved or unresolved",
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
        fresh = (
            all(t.utcoffset() == dt.timedelta(0) for t in (stamp, start, end))
            and start <= stamp <= end
        )
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise ReceiptError("invalid timestamp") from None
    require(fresh, "stale receipt")
    require(
        type(source) is dict
        and f"{live_install.SKILL}/scripts/rubric.py" in source
        and any(name.startswith(f"{live_install.SKILL}/SKILL.md") for name in source)
        and all(type(v) is str and DIGEST.fullmatch(v) for v in source.values()),
        "invalid source hashes",
    )
    require(receipt.get("loaded_hashes") == source, "loaded files differ from source")
    counts = receipt.get("registrations")
    require(type(counts) is dict and same(counts, COUNTS), "invalid registrations")
    scorer = receipt.get("scorer")
    require(type(scorer) is dict and same(scorer, SCORER), "invalid scorer evidence")
    sentinels = receipt.get("sentinels")
    require(
        type(sentinels) is dict and set(sentinels) == {"skill", "package", "external"},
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
    if cell["host"] == "pi":
        found = receipt.get("pi_discovery")
        require(type(found) is dict and same(found, PI), "invalid pi discovery")


def evaluate(scope, cells, receipts, sources, context):
    """Judge every cell on its own. `sources` maps a route to its git hashes."""
    kind = check_context(context)
    reviewed, pending, core = check_matrix(scope, cells)
    require(type(receipts) is list, "invalid receipts")
    by_key = {}
    errors = []
    for receipt in receipts:
        require(type(receipt) is dict, "invalid receipt")
        key = (receipt.get("route"), receipt.get("os"))
        if key not in reviewed or key in by_key:
            errors.append(f"unexpected or duplicate receipt: {key}")
        by_key[key] = receipt
    passed, failed = [], {}
    for key, cell in reviewed.items():
        name = "/".join(key)
        try:
            require(key in by_key, "missing receipt")
            check_receipt(cell, by_key[key], sources.get(key[0]), context)
            passed.append(name)
        except ReceiptError as exc:
            failed[name] = str(exc)
    blocking = ["/".join(key) for key in pending if key in core]
    pending = ["/".join(key) for key in pending]
    if kind == "release" and blocking:
        errors.append("a release needs every core route: " + ", ".join(blocking))
    return {
        "ok": not failed and not errors,
        "kind": kind,
        "passed": passed,
        "failed": failed,
        "pending": pending,
        "errors": errors,
        "sha": context["sha"],
        "evidence_url": context["run_url"],
    }


def summary(result, cells, finished):
    label = {
        "main": "Published install",
        "release": "Release install",
        "rehearsal": "Rehearsal, not evidence",
    }[result["kind"]]
    tools = {
        f"{c['route']}/{c['os']}": ", ".join(
            f"{name} {pin['version']}" for name, pin in c["tools"].items()
        )
        for c in cells
    }
    rows = [(name, "passed", tools[name]) for name in result["passed"]]
    rows += [(n, f"FAILED: {why}", tools[n]) for n, why in result["failed"].items()]
    rows += [(name, "pending", "no runner yet") for name in result["pending"]]
    lines = [f"## {label}", "", f"Commit `{result['sha']}`, checked {finished}.", ""]
    lines += ["| Route | Result | Tools |", "|---|---|---|"]
    for row in rows:
        cleaned = [re.sub(r"\s+", " ", x).replace("|", "\\|")[:300] for x in row]
        lines.append("| " + " | ".join(cleaned) + " |")
    lines += [""] + [f"**{error}**" for error in result["errors"]]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("receipts", type=Path, help="directory of receipt JSON files")
    parser.add_argument("--sha", required=True)
    parser.add_argument("--started", required=True)
    args = parser.parse_args()
    context = {
        "sha": args.sha,
        "event": os.environ.get("GITHUB_EVENT_NAME"),
        "ref": os.environ.get("GITHUB_REF"),
        "run_url": live_install.run_url(),
        "started_utc": args.started,
        "finished_utc": live_install.utc_now(),
    }
    try:
        scope, cells = live_install.load_matrix()
        receipts = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(args.receipts.rglob("*.json"))
        ]
        sources = {
            cell["route"]: live_install.source_hashes(args.sha, cell) for cell in cells
        }
        result = evaluate(scope, cells, receipts, sources, context)
    except (OSError, ValueError, TypeError, live_install.InstallError) as exc:
        print(f"::error::receipt validation failed: {exc}")
        return 1
    print(json.dumps(result, indent=1))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(summary(result, cells, context["finished_utc"]))
    for name, why in result["failed"].items():
        print(f"::error::{name}: {' '.join(why.split())}")
    for error in result["errors"]:
        print(f"::error::{error}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
