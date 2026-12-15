#!/usr/bin/env python3
"""Run the onboarding tests against deliberately broken scratch copies."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
MUTATIONS = {
    "missing attempts": ("if set(rows) != set(expected):", "if False:"),
    "inconsistent activation": ("or (activated and not installed)", "or False"),
    "minimum sample": (
        "if any(n < 20 for n in counts.values()):",
        "if any(n < 19 for n in counts.values()):",
    ),
    "activation bound": ("lower >= 0.9", "lower >= 0.0"),
    "median time": ("median <= 120", "median <= 121"),
    "out-of-scope writes": ('bool(r["out_of_scope_writes"])', "False"),
    "sentinel changes": (
        'or any(a != b for a, b in r["sentinels"].values())',
        "or False",
    ),
    "undocumented commands": (
        'sum(bool(r["undocumented_commands"]) for r in group)',
        "0",
    ),
}


def run():
    with tempfile.TemporaryDirectory(prefix="tiltrank-onboarding-mutation-") as tmp:
        scripts = Path(tmp) / "scripts"
        shutil.copytree(
            SCRIPTS, scripts, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
        )
        target = scripts / "eval/onboarding.py"
        source = target.read_text(encoding="utf-8")
        cmd = [sys.executable, "-B", str(scripts / "eval/test_onboarding.py")]
        baseline = subprocess.run(cmd, capture_output=True, text=True)
        if baseline.returncode:
            raise RuntimeError("unmodified tests failed:\n" + baseline.stderr)
        for name, (old, new) in MUTATIONS.items():
            if source.count(old) != 1:
                raise RuntimeError(f"mutation target {name!r} missing or ambiguous")
            target.write_text(source.replace(old, new), encoding="utf-8")
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 or "AssertionError" not in proc.stderr:
                raise RuntimeError(
                    f"mutation {name!r} was not caught by an assertion:\n{proc.stderr}"
                )
            print(f"caught: {name}")
        print(f"{len(MUTATIONS)}/{len(MUTATIONS)} mutations caught")


if __name__ == "__main__":
    run()
