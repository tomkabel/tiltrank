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
RUN = re.compile(r"^(\s*)(- )?run:\s*(.*)$")
RUNS_ON = re.compile(r"^(\s*)runs-on:\s*(.*)$")
# A YAML block-scalar header: `|` or `>`, an optional chomping (+/-) and
# indentation (1-9) indicator in either order, then an optional comment.
BLOCK_HEADER = re.compile(r"^[|>](?:[+-][1-9]?|[1-9][+-]?)?\s*(?:#.*)?$")


def runs_on_windows(body: list[tuple[int, str]], index: int) -> bool:
    """Whether the `runs-on:` at body[index] names Windows.

    Reads the one-line form (`runs-on: windows-latest`, a flow list or an
    expression) and the block forms, where the value sits on the lines indented
    deeper than the key (`- windows-latest`, `labels: ...`).
    """
    match = RUNS_ON.match(body[index][1])
    assert match
    key_indent = len(match.group(1))
    value = [match.group(2)]
    for _, line in body[index + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) <= key_indent:
            break
        value.append(line)
    return "windows" in " ".join(value).lower()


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
        if not any(
            RUNS_ON.match(ln) and runs_on_windows(body, i)
            for i, (_, ln) in enumerate(body)
        ):
            continue
        for index, (number, line) in enumerate(body):
            match = RUN.match(line)
            if not match or not BLOCK_HEADER.match(match.group(3).strip()):
                continue
            # The `run` key's own column: a `- run:` step starts two columns
            # to the left of it, and sibling keys (`env:`) sit in that column.
            indent = len(match.group(1)) + (2 if match.group(2) else 0)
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


# Each of these hides a second command from the pwsh exit-code rule.
BAD_SHAPES = {
    "block-list runs-on": """jobs:
  win:
    runs-on:
      - windows-latest
    steps:
      - run: |
          python a.py
          python b.py
""",
    "comment after the header": """jobs:
  win:
    runs-on: windows-latest
    steps:
      - run: | # two checks
          python a.py
          python b.py
""",
    "keep chomping": """jobs:
  win:
    runs-on: windows-latest
    steps:
      - run: |+
          python a.py
          python b.py
""",
    "dash step with env after two commands": """jobs:
  win:
    runs-on: windows-latest
    steps:
      - run: |
          python a.py
          python b.py
        env:
          X: "1"
""",
}

# One command per step, in the shapes the checker must not trip over.
GOOD_SHAPES = {
    "dash step, one command, then env": """jobs:
  win:
    runs-on: windows-latest
    steps:
      - run: |
          python a.py
        env:
          X: "1"
""",
    "block-list runs-on, one command": """jobs:
  win:
    runs-on:
      - windows-latest
    steps:
      - run: | # one check
          python a.py
""",
    "linux job in block-list form": """jobs:
  lin:
    runs-on:
      - ubuntu-latest
    steps:
      - run: |
          python a.py
          python b.py
""",
}


def main() -> int:
    assert offenders(BAD) == ["win:6"], offenders(BAD)
    assert offenders(GOOD) == [], offenders(GOOD)
    for name, text in BAD_SHAPES.items():
        assert len(offenders(text)) == 1, (name, offenders(text))
    for name, text in GOOD_SHAPES.items():
        assert offenders(text) == [], (name, offenders(text))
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
