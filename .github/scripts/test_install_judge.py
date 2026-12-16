"""Mutation tests for each install-document contract and its tripwires."""

import json
import shutil
import subprocess
import sys
import unittest

import install_judge as j


class JudgeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (j.ROOT / "README.md").read_text(encoding="utf-8")
        cls.guide = (j.ROOT / "docs/install.md").read_text(encoding="utf-8")
        cls.market = json.loads(
            (j.ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8")
        )
        cls.plugin = json.loads(
            (j.ROOT / "skills/.claude-plugin/plugin.json").read_text(encoding="utf-8")
        )
        cls.package = json.loads((j.ROOT / "package.json").read_text(encoding="utf-8"))
        cls.version = json.loads(
            (j.ROOT / ".github/install-matrix.json").read_text(encoding="utf-8")
        )["skills"]["version"]

    def check(self, raw, guide):
        return j.contract(
            raw,
            guide,
            self.market,
            self.plugin,
            self.package,
            self.version,
            receipt=True,
            windows=True,
        )

    def test_each_check_rejects_bad_document(self):
        baseline = self.check(self.raw, self.guide)
        self.assertTrue(all(baseline.values()), baseline)
        mutations = {
            "C1 remote cycle": (
                self.raw.replace("pi install " + j.PI, "pi install invalid"),
                self.guide.replace("pi install " + j.PI, "pi install invalid"),
            ),
            "C2 runtime": (
                self.raw.replace("Python 3.10", "Python old"),
                self.guide.replace("Python 3.10", "Python old"),
            ),
            "C3 scope": (
                self.raw.replace(
                    "claude plugin marketplace add " + j.REPO,
                    "claude plugin marketplace add " + j.REPO + " -y",
                    1,
                ),
                self.guide,
            ),
            "C4 pin and v2 lock": (
                self.raw,
                self.guide.replace("skills@1.11.0", "skills@0.0.1"),
            ),
            "C5 Claude": (
                self.raw.replace("claude plugin list", "claude plugin status"),
                self.guide.replace("claude plugin list", "claude plugin status"),
            ),
            "C6 Pi": (
                self.raw.replace("pi install " + j.PI, "pi install invalid"),
                self.guide.replace("pi install " + j.PI, "pi install invalid"),
            ),
            "C7 Hermes": (
                self.raw.replace("hermes skills inspect", "hermes skills search"),
                self.guide.replace("hermes skills inspect", "hermes skills search"),
            ),
            "C8 public layout": (
                self.raw,
                self.guide.replace("gh skill install", "gh skill search"),
            ),
            "C9 link parents": (
                self.raw + "\n```sh\nln -s source ~/.claude/skills/tiltrank\n```\n",
                self.guide,
            ),
            "C10 native Windows": (
                self.raw,
                self.guide.replace("PowerShell", "another shell").replace(
                    "powershell", "text"
                ),
            ),
            "C11 verify": (
                self.raw.replace("pi list", "pi status"),
                self.guide.replace("pi list", "pi status"),
            ),
            "C12 trials": (
                self.raw,
                self.guide.replace("hermes -s tiltrank", "hermes tiltrank"),
            ),
        }
        self.assertEqual(set(mutations), set(baseline))
        for name, (raw, guide) in mutations.items():
            with self.subTest(check=name):
                self.assertFalse(self.check(raw, guide)[name])

    def test_rewording_and_receipts(self):
        raw = self.raw.replace("Python 3.10+", "Python 3.10 or later")
        guide = self.guide.replace("(version 2)", "(v2)").replace(
            "Run these in your shell.", "Use the following commands in your terminal."
        )
        self.assertTrue(all(self.check(raw, guide).values()))
        checks = j.contract(
            raw, guide, self.market, self.plugin, self.package, self.version
        )
        self.assertFalse(checks["C1 remote cycle"])
        self.assertFalse(checks["C10 native Windows"])
        self.assertFalse(
            j.contract(raw, guide, self.market, self.plugin, self.package, None)[
                "C4 pin and v2 lock"
            ]
        )

    def test_claude_plugin_layout(self):
        market = json.loads(json.dumps(self.market))
        market["plugins"][0]["source"] = "./"
        self.assertFalse(
            j.contract(
                self.raw, self.guide, market, self.plugin, self.package, self.version
            )["C5 Claude"]
        )
        plugin = dict(self.plugin, skills=["./missing"])
        self.assertFalse(
            j.contract(
                self.raw, self.guide, self.market, plugin, self.package, self.version
            )["C5 Claude"]
        )

    def test_tripwires_and_missing_section(self):
        self.assertFalse(j.tripwires(j.metrics("No quick start"))["quick start"])
        self.assertTrue(j.tripwires(j.metrics(self.raw))["words before prompt"])
        too_long = self.raw.replace(
            "## Quick start", "## Quick start\n\n" + "word " * 61, 1
        )
        self.assertFalse(j.tripwires(j.metrics(too_long))["words before prompt"])
        self.assertFalse(
            j.tripwires(
                j.metrics(
                    self.raw.replace(
                        "claude plugin marketplace add " + j.REPO,
                        "claude plugin marketplace add " + j.REPO + " -y",
                        1,
                    )
                )
            )["primary command"]
        )

    def in_quick_start(self, text):
        """Append a paragraph at the end of Quick start, after the first prompt."""
        start = self.raw.index("## Quick start")
        end = self.raw.index("\n## ", start + 1)
        return self.raw[:end] + "\n\n" + text + "\n" + self.raw[end:]

    def after_quick_start(self, text):
        return self.raw.rstrip("\n") + "\n\n" + text + "\n"

    def test_each_tripwire_has_a_red_fixture(self):
        baseline = j.tripwires(j.metrics(self.raw))
        self.assertTrue(all(baseline.values()), baseline)
        m = j.metrics(self.raw)
        # Neutral words that hit no friction pattern and form no warning.
        filler = " ".join(["word"] * (m["value"] + 1)) + "."
        negations = " ".join(["not"] * (m["install"]["words"] + 1)) + "."
        whole_negations = " ".join(["not"] * (m["whole"]["words"] + 1)) + "."
        warning = "Do not skip the receipt check here."
        cases = {
            "install/value ratio": (self.in_quick_start(filler), ()),
            "install friction": (self.in_quick_start(negations), ()),
            # Outside Quick start: the whole-document check alone must catch it.
            "whole friction": (
                self.after_quick_start(whole_negations),
                ("install friction",),
            ),
            "repeated warnings": (
                self.in_quick_start(warning + "\n\n" + warning),
                (),
            ),
        }
        for name, (raw, still_green) in cases.items():
            with self.subTest(name):
                result = j.tripwires(j.metrics(raw))
                self.assertFalse(result[name], result)
                for other in still_green:
                    self.assertTrue(result[other], (other, result))
        # A warning repeated only outside Quick start must still go red, so the
        # whole-document half of the tripwire cannot be deleted unnoticed.
        outside = j.metrics(self.after_quick_start(warning + "\n\n" + warning))
        self.assertFalse(outside["install"]["duplicate_warnings"])
        self.assertFalse(j.tripwires(outside)["repeated warnings"])
        # The ratio also rejects a README with no value section at all, even
        # when the empty Quick start would make 0 <= 0 hold.
        bare = j.metrics("## Quick start\n\n## Next\n")
        self.assertEqual((bare["value"], bare["install"]["words"]), (0, 0))
        self.assertFalse(j.tripwires(bare)["install/value ratio"])


class AuditJudgeTest(unittest.TestCase):
    """The audit's original judge keeps its own offline self-test green."""

    @unittest.skipUnless(
        shutil.which("sh") and shutil.which("bash"), "POSIX shell unavailable"
    )
    def test_self_test(self):
        proc = subprocess.run(
            [sys.executable, "docs/install-review/judge.py", "--self-test"],
            cwd=j.ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
