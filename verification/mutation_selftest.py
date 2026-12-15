#!/usr/bin/env python3
"""Parent-owned mutation selftest for the frozen phase verifiers.

Copies the working tree to a scratch directory, applies one deliberate break at
a time, and asserts the corresponding verifier goes red.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns(
    ".git",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "*.pdf",
    "goldstein-wooff-bayes-linear-statistics.md",
    "kochenderfer-algorithms-for-decision-making.md",
    "think-bayes-bayesian-statistics-in-python.md",
    "graphify-out",
    ".decisions.log",
)


def mutate(copy: Path, rel: str, old: str, new: str) -> None:
    path = copy / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"mutation target not found in {rel}: {old!r}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def run_verifier_proc(
    copy: Path, cmd: list[str], timeout: int = 240
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=copy, capture_output=True, text=True, timeout=timeout
    )


def run_verifier(copy: Path, cmd: list[str], timeout: int = 240) -> int:
    return run_verifier_proc(copy, cmd, timeout).returncode


def baseline_failure(copy: Path, cmds: list[list[str]]) -> str | None:
    """Run each distinct verifier on the unmodified copy first.

    A verifier that already fails (an ImportError, a stale assertion) would
    otherwise count every mutation aimed at it as caught. Returns a report of
    the first baseline failure, or None when every verifier is green.
    """
    seen: set[tuple[str, ...]] = set()
    for cmd in cmds:
        key = tuple(cmd)
        if key in seen:
            continue
        seen.add(key)
        proc = run_verifier_proc(copy, cmd)
        print(f"{'ok  ' if proc.returncode == 0 else 'FAIL'} baseline {' '.join(cmd[1:])} rc={proc.returncode}")
        if proc.returncode != 0:
            return (
                f"baseline failed before any mutation: {' '.join(cmd)} rc={proc.returncode}\n"
                f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
            )
    return None


def restore(copy: Path, rels: list[str]) -> None:
    for rel in rels:
        shutil.copy2(ROOT / rel, copy / rel)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tiltrank-mutations-") as td:
        copy = Path(td) / "repo"
        shutil.copytree(ROOT, copy, ignore=IGNORE)
        (copy / "extensions/node_modules").symlink_to(
            ROOT / "extensions/node_modules", target_is_directory=True
        )
        cases = [
            (
                "phase11-inclusive-equality",
                "verification/phase11.py",
                [sys.executable, "verification/phase11.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/check_trace.py",
                        "cond_verdict = \"PASS\" if hi <= break_gate else \"FAIL\"",
                        "cond_verdict = \"PASS\" if hi < break_gate else \"FAIL\"",
                    )
                ],
            ),
            (
                # A clean but small sample must still clear the Wilson bound.
                "phase11-zero-break-bypass",
                "verification/phase11.py",
                [sys.executable, "verification/phase11.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/check_trace.py",
                        "cond_verdict = \"PASS\" if hi <= break_gate else \"FAIL\"",
                        "cond_verdict = \"PASS\" if broken == 0 or hi <= break_gate else \"FAIL\"",
                    )
                ],
            ),
            (
                "phase11-adapter-case-label",
                "verification/phase11.py",
                [sys.executable, "verification/phase11.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/adapter_events.py",
                        "    infrastructure = False\n    if not provider_match:",
                        "    infrastructure = False\n    if case == \"permission_denial\":\n        outcome_class = \"denied_call\"\n    elif not provider_match:",
                    )
                ],
            ),
            (
                "phase11-historical-aggregate",
                "verification/phase11.py",
                [sys.executable, "verification/phase11.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/diagnostics.py",
                        '\"explicit_command\": {\"breaks\": 8, \"n\": 12}',
                        '\"explicit_command\": {\"breaks\": 9, \"n\": 12}',
                    )
                ],
            ),
            (
                "phase12-bounded-value",
                "verification/phase12.py",
                [sys.executable, "verification/phase12.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/evidence.py",
                        "MAX_VALUE_CHARS = 4096",
                        "MAX_VALUE_CHARS = 1000000",
                    ),
                    (
                        ".claude/skills/tiltrank/scripts/evidence.py",
                        "MAX_VALUE_BYTES = 4096",
                        "MAX_VALUE_BYTES = 1000000",
                    ),
                ],
            ),
            (
                "phase12-offered-confirmation",
                "verification/phase12.py",
                [sys.executable, "verification/phase12.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/host_broker.py",
                        'if not decision.get("offered"):',
                        'if False and not decision.get("offered"):',
                    )
                ],
            ),
            (
                "phase12-canonical-matcher",
                "verification/phase12.py",
                [sys.executable, "verification/phase12.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/rubric.py",
                        'text = unicodedata.normalize("NFKC", "" if raw is None else str(raw))',
                        'text = "" if raw is None else str(raw)',
                    )
                ],
            ),
            (
                "phase13-override-record-kind",
                "verification/phase13.py",
                [sys.executable, "verification/phase13.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/rubric.py",
                        '"kind": "override_attempt",',
                        '"kind": "decision",',
                    )
                ],
            ),
            (
                "phase13-adapter-doc-term",
                "verification/phase13.py",
                [sys.executable, "verification/phase13.py"],
                [("docs/adapter-parity.md", "narrowing", "subsetting")],
            ),
            (
                "phase13-pi-clarification-marker",
                "verification/phase13_pi.mjs",
                [
                    "node",
                    "--experimental-strip-types",
                    "verification/phase13_pi.mjs",
                ],
                [
                    (
                        "extensions/tiltrank.ts",
                        'const marker = question.clarification ? "" :',
                        'const marker = false ? "" :',
                    )
                ],
            ),
            (
                "phase14-uniform-exact",
                "verification/phase14.py",
                [sys.executable, "verification/phase14.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/sensitivity.py",
                        "return (1.0 - float(_frac(x))) ** (n - 1)",
                        "return round((1.0 - float(_frac(x))) ** (n - 1), 4)",
                    )
                ],
            ),
            (
                "phase15-empty-control-nonvacuity",
                "verification/phase15.py",
                [sys.executable, "verification/phase15.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/study.py",
                        '            row["cases_compared"] > 0\n            and row["criterion_changes"] == 0',
                        '            True\n            and row["criterion_changes"] == 0',
                    )
                ],
            ),
            (
                "phase15-conformal-drift",
                "verification/phase15.py",
                [sys.executable, "verification/phase15.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/calibration.py",
                        '        "guaranteed": False,\n        "reason": (\n            "Guarantee withheld',
                        '        "guaranteed": True,\n        "reason": (\n            "Guarantee withheld',
                    )
                ],
            ),
            (
                "phase16-required-hosts",
                "verification/phase16.py",
                [sys.executable, "verification/phase16.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/qualification.py",
                        "required_hosts: tuple[str, ...] = REQUIRED_HOSTS,",
                        "required_hosts: tuple[str, ...] = (),",
                    )
                ],
            ),
            (
                "phase16-rounded-vs-unrounded-power",
                "verification/phase16.py",
                [sys.executable, "verification/phase16.py"],
                [
                    (
                        ".claude/skills/tiltrank/scripts/eval/qualification.py",
                        "oc216[\"critical_unrounded\"]",
                        "oc216[\"critical_unrounded\"]",
                    )
                ],
            ),
        ]
        # Last item is replaced with a real mutation below (kept explicit).
        cases[-1] = (
            "phase16-unrounded-power-field",
            "verification/phase16.py",
            [sys.executable, "verification/phase16.py"],
            [
                (
                    ".claude/skills/tiltrank/scripts/eval/qualification.py",
                    '"critical_unrounded": critical_unrounded,',
                    '"critical_unrounded": critical_rounded,',
                )
            ],
        )
        # A nonzero exit counts as a caught mutation only if the same verifier
        # passes on the unmodified copy.
        broken = baseline_failure(copy, [cmd for _, _, cmd, _ in cases])
        if broken:
            print(broken, file=sys.stderr)
            print("\nself-test aborted: fix the baseline verifier first")
            return 2
        failures = 0
        for name, verifier, cmd, edits in cases:
            rels = sorted({rel for rel, _, _ in edits})
            try:
                for rel, old, new in edits:
                    mutate(copy, rel, old, new)
                rc = run_verifier(copy, cmd)
                caught = rc != 0
                print(f"{'ok  ' if caught else 'FAIL'} mutation {name}: {verifier} rc={rc}")
                if not caught:
                    failures += 1
            finally:
                restore(copy, rels)
    print(f"\nmutations caught: {len(cases) - failures}/{len(cases)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
