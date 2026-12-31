"""Offline tests of the install runner, with a fake pi in place of the real one."""

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

import live_install

ROOT = live_install.ROOT
SHA = "a" * 40
WORKFLOW = (ROOT / ".github/workflows/live-install.yml").read_text(encoding="utf-8")
DRIFT = (ROOT / ".github/workflows/live-install-drift.yml").read_text(encoding="utf-8")

# Behaves like pi. FAULT selects one way to be wrong.
FAKE_PI = r"""#!{python}
import json, os, pathlib, shutil, sys
FAULT = {fault!r}
args = sys.argv[1:]
agent = pathlib.Path(os.environ["HOME"]) / ".pi/agent"
package = agent / "git/github.com/tomkabel/tiltrank"
settings = agent / "settings.json"
if args == ["--version"]:
    print({version!r})
elif FAULT == "placebo":
    pass
elif args[0] == "install":
    if FAULT == "refuses-repeat" and package.exists():
        sys.exit(1)
    shutil.rmtree(package, ignore_errors=True)
    for part in ("skills", "extensions"):
        shutil.copytree(pathlib.Path({root!r}) / part, package / part,
            ignore=shutil.ignore_patterns("node_modules", "__pycache__", ".ruff_cache"))
    if FAULT == "stale":
        (package / "skills/tiltrank/SKILL.md").write_text("old")
    if FAULT == "no-scorer":
        (package / "skills/tiltrank/scripts/rubric.py").unlink()
    if FAULT == "clobbers-config":
        settings.write_text("{{}}")
    if FAULT == "clobbers-skill":
        (agent / "skills/unrelated/SKILL.md").write_text("gone")
elif args[0] == "remove":
    if FAULT != "keeps-package":
        shutil.rmtree(package)
    if FAULT == "still-writing":
        import subprocess
        code = "import os,sys,time\\nend=time.time()+3\\nwhile time.time()<end:\\n os.makedirs(sys.argv[1],exist_ok=True); open(sys.argv[1]+'/'+str(time.time_ns()),'w').close()"
        subprocess.Popen([sys.executable, "-c", code, str(agent / "busy")],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
else:
    menu = str(package / "extensions/tiltrank.ts")
    found = package.exists()
    skill = {{"name": "skill:tiltrank", "sourceInfo": {{"path": str(package / "skills/tiltrank/SKILL.md")}}}}
    commands = [skill, {{"name": "panel", "sourceInfo": {{"path": menu}}}}] if found else []
    if FAULT == "duplicate" and found:
        commands.append(skill)
    tools = [{{"name": "tiltrank", "path": menu}}] if found else []
    print(json.dumps({{"command": "get_commands", "data": {{"commands": commands}}}}))
    print(json.dumps({{"message": "TILTRANK_PROBE " + json.dumps({{"tools": tools}})}}))
"""


def shipped(route="pi"):
    """The working tree's own files, so the test needs no git history."""
    skill = ROOT / live_install.SKILL
    paths = [
        p
        for p in skill.rglob("*")
        if p.is_file() and not live_install.CACHES & set(p.parts)
    ]
    return {
        p.relative_to(ROOT).as_posix(): live_install.sha256(p.read_bytes())
        for p in [*paths, ROOT / live_install.EXTENSION]
    }


@unittest.skipIf(os.name == "nt", "the runner covers Linux only")
class RunnerTest(unittest.TestCase):
    def run_fake(self, fault=None, version=None, resolver=lambda ref: SHA):
        cell = live_install.find_cell("pi")
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "bin/pi"
            binary.parent.mkdir()
            binary.write_text(
                FAKE_PI.format(
                    python=sys.executable,
                    fault=fault,
                    root=str(ROOT),
                    version=version or cell["tools"]["pi"]["version"],
                ),
                encoding="utf-8",
            )
            binary.chmod(0o755)
            return live_install.run_route(
                cell, tmp, "refs/heads/main", SHA, shipped(), {}, resolver
            )

    def test_a_working_install_passes(self):
        receipt = self.run_fake()
        self.assertEqual(receipt["status"], "success", receipt.get("error"))
        self.assertEqual(receipt["registrations"]["reinstall"], 1)

    def test_every_fault_fails_for_its_own_reason(self):
        for fault, reason in {
            "placebo": "no inventory",
            "refuses-repeat": "exited 1",
            "stale": "SKILL.md",
            "no-scorer": "rubric.py",
            "duplicate": "2 registrations",
            "keeps-package": "remove: 1 registrations",
            "clobbers-config": "/theme",
            "clobbers-skill": "sentinel",
        }.items():
            with self.subTest(fault=fault):
                receipt = self.run_fake(fault)
                self.assertEqual(receipt["status"], "failure")
                self.assertIn(reason, receipt["error"])

    def test_wrong_version_and_moved_source_fail(self):
        self.assertIn("not version", self.run_fake(version="0.0.1")["error"])
        moves = iter([SHA, "b" * 40])
        receipt = self.run_fake(resolver=lambda ref: next(moves))
        self.assertIn("moved during", receipt["error"])

    def test_a_host_still_writing_does_not_lose_the_receipt(self):
        receipt = self.run_fake("still-writing")
        self.assertEqual(receipt["status"], "success", receipt.get("error"))

    def test_newest_release_ignores_date_tags(self):
        listing = "\n".join(
            f"{sha * 40}\trefs/tags/{tag}"
            for sha, tag in (
                ("a", "v1.9.0"),
                ("b", "v1.10.0"),
                ("c", "v1.10.0^{}"),
                ("d", "v2026.9.24"),
                ("e", "v1.11.0-rc1"),
            )
        )
        self.assertEqual(live_install.newest_release(listing), ("1.10.0", "c" * 40))

    def test_codex_skill_list(self):
        text = (
            "- `r0` = `/h/.agents/skills`\n- unrelated: x (file: r0/unrelated/SKILL.md)\n"
            "- tiltrank: Choose (well). (file: r0/tiltrank/SKILL.md)\n"
        )
        want = ["/h/.agents/skills/tiltrank/SKILL.md"]
        self.assertEqual(live_install.codex_skill_paths(text), want)
        self.assertEqual(live_install.codex_skill_paths("- tiltrank-x: a"), [])


class ContractTest(unittest.TestCase):
    def test_commands_are_the_documented_ones(self):
        guide = (ROOT / "docs/install.md").read_text(encoding="utf-8")
        for cell in live_install.load_matrix()[1]:
            for argv in cell["install"] + cell["remove"]:
                line = " ".join(argv)
                # The guide shows Claude's in-session form of the same command.
                line = re.sub(r"^claude plugin ", "/plugin ", line)
                with self.subTest(line=line):
                    self.assertRegex(guide, re.escape(line) + r"(?=[`\n])")

    def test_workflows_run_every_reviewed_route(self):
        routes = [
            c["route"] for c in live_install.load_matrix()[1] if c["os"] == "linux"
        ]
        for text in (WORKFLOW, DRIFT):
            self.assertIn(f"route: [{', '.join(routes)}]", text)

    def test_status_is_computed_never_hard_coded(self):
        for text in (WORKFLOW, DRIFT):
            self.assertNotIn("exit 1", text)
            self.assertNotIn("continue-on-error", text)
            self.assertNotIn("pull_request_target", text)
            self.assertNotIn("secrets.", text)
            for action in re.findall(r"uses: (\S+)", text):
                self.assertRegex(action, r"@[0-9a-f]{40}$")
        self.assertIn("live_install_receipts.py receipts", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
