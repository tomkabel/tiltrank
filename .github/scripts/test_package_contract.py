#!/usr/bin/env python3
"""Local package metadata and canonical skill checks."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def versions_match(versions):
    return len(set(versions)) == 1


def pi_entries_valid(pi):
    return pi == {"skills": ["./skills"], "extensions": ["./extensions/tiltrank.ts"]}


def test_package():
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    plugin = json.loads(
        (ROOT / "skills/.claude-plugin/plugin.json").read_text(encoding="utf-8")
    )
    marketplace = json.loads(
        (ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8")
    )
    extension = json.loads(
        (ROOT / "extensions/package.json").read_text(encoding="utf-8")
    )
    lock = json.loads(
        (ROOT / "extensions/package-lock.json").read_text(encoding="utf-8")
    )
    skill = (ROOT / "skills/tiltrank/SKILL.md").read_text(encoding="utf-8")
    version = re.search(r"^version: (.+)$", skill, re.M).group(1)
    versions = [
        version,
        package["version"],
        plugin["version"],
        extension["version"],
        lock["version"],
        lock["packages"][""]["version"],
    ]
    assert versions_match(versions), versions
    assert not versions_match(versions + ["0.0.0"])
    assert package["private"] is True and "pi-package" in package["keywords"]
    assert pi_entries_valid(package["pi"])
    assert not pi_entries_valid(
        {"skills": ["./skills"], "extensions": ["./extensions"]}
    )
    assert not pi_entries_valid({"extensions": ["./extensions/tiltrank.ts"]})
    assert "scripts" not in package and "dependencies" not in package
    assert extension["pi"]["extensions"] == ["./tiltrank.ts"]
    assert len(marketplace["plugins"]) == 1
    assert marketplace["plugins"][0]["source"] == "./skills"
    assert plugin["skills"] == ["./tiltrank"]
    assert not (ROOT / ".claude-plugin/plugin.json").exists()
    assert "version" not in marketplace["plugins"][0]
    assert (ROOT / "skills/tiltrank/scripts/rubric.py").is_file()
    assert not (ROOT / ".claude/skills/tiltrank").exists()
    assert not (ROOT / ".claude/skills/tiltrank").is_symlink()


if __name__ == "__main__":
    test_package()
    print("package contract passed")
