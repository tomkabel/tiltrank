#!/usr/bin/env python3
"""Every step of a Windows job runs exactly one command.

GitHub's default Windows shell (pwsh) only propagates the exit code of the
last native command in a `run:` block, so a failing first line in a multi-line
block leaves the step green. The checker is a line scanner over the workflow
(no YAML dependency); it is tested against a bad and a good fixture first.
"""

import re
import sys
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "test.yml"
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
RUN = re.compile(r"^(\s*)(?:- )?run:\s*(.*)$")


def offenders(text: str) -> list[str]:
    """Return "job:line" for each multi-command run block in a Windows job."""
    lines = text.splitlines()
    jobs: dict[str, list[tuple[int, str]]] = {}
    current = None
    for number, line in enumerate(lines, 1):
        match = JOB.match(line)
        if match:
            current = match.group(1)
            jobs[current] = []
        elif current and (line.startswith("   ") or not line.strip()):
            jobs[current].append((number, line))
        elif line.strip() and not line.startswith(" "):
            current = None
    found = []
    for job, body in jobs.items():
        if not any("runs-on:" in ln and "windows" in ln for _, ln in body):
            continue
        for index, (number, line) in enumerate(body):
            match = RUN.match(line)
            if not match or match.group(2).strip() not in {"|", "|-", ">", ">-"}:
                continue
            indent = len(match.group(1))
            commands = 0
            for _, nxt in body[index + 1 :]:
                if nxt.strip() and len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                if nxt.strip() and not nxt.strip().startswith("#"):
                    commands += 1
            if commands > 1:
                found.append(f"{job}:{number}")
    return found


BAD = """jobs:
  win:
    runs-on: windows-latest
    steps:
      - name: two commands
        run: |
          python a.py
          python b.py
  linux:
    runs-on: ubuntu-latest
    steps:
      - run: |
          python a.py
          python b.py
"""

GOOD = """jobs:
  win:
    runs-on: ${{ matrix.os == 'x' && 'windows-latest' || 'windows-2022' }}
    steps:
      - name: one command
        run: |
          # comment lines do not count
          python a.py
      - run: python b.py
"""


def main() -> int:
    assert offenders(BAD) == ["win:6"], offenders(BAD)
    assert offenders(GOOD) == [], offenders(GOOD)
    found = offenders(WORKFLOW.read_text(encoding="utf-8"))
    if found:
        print("multi-command run blocks in Windows jobs (pwsh hides all but")
        print("the last exit code); split them into one step each:")
        for item in found:
            print(f"  {WORKFLOW.name}:{item.split(':')[1]} ({item.split(':')[0]})")
        return 1
    print("workflow contract: every Windows step runs one command")
    return 0


if __name__ == "__main__":
    sys.exit(main())
