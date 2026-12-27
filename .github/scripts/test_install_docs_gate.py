"""Broken examples must fail every install-document gate."""

import json
import shutil
import unittest

import install_docs_gate as gate


class InstallDocsGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads(
            (gate.ROOT / "verification/install-claims.json").read_text(encoding="utf-8")
        )
        cls.version = json.loads(
            (gate.ROOT / ".github/install-matrix.json").read_text(encoding="utf-8")
        )["skills"]["version"]
        cls.help = (
            gate.ROOT / ("verification/skills-" + cls.version + "-help.txt")
        ).read_text(encoding="utf-8")

    def test_chat_in_shell(self):
        self.assertTrue(gate.check_context("```sh\n/tiltrank decide\n```"))

    def test_missing_path(self):
        self.assertTrue(
            gate.check_paths("```sh\npython3 skills/tiltrank/scripts/missing.py\n```")
        )

    def test_project_install_target_is_not_a_checkout_source(self):
        self.assertEqual(
            gate.check_paths("Install into `.claude/skills/tiltrank`."), []
        )
        self.assertTrue(
            gate.check_paths("python3 .claude/skills/tiltrank/scripts/rubric.py")
        )

    def test_bad_installer_subcommand(self):
        self.assertTrue(
            gate.check_commands("```sh\npi nonexistent\n```", self.snapshot, self.help)
        )

    def test_bad_installer_flag(self):
        self.assertTrue(
            gate.check_commands(
                "```sh\npi install x --nonexistent\n```",
                self.snapshot,
                self.help,
            )
        )

    def test_bad_skills_flag(self):
        self.assertTrue(
            gate.check_commands(
                "```sh\nnpx skills list --nonexistent\n```",
                self.snapshot,
                self.help,
            )
        )

    def test_pinned_version(self):
        self.assertTrue(
            gate.check_commands(
                "```sh\nnpx skills@0.0.0 list\n```",
                self.snapshot,
                self.help,
            )
        )

    def test_session_commands_are_checked(self):
        for line in (
            "!pi nonexistent",
            "!npx skills list --nonexistent",
            "!npx skills@1.11.0 list",
            "/plugin nonexistent x",
            "/skills nonexistent x",
        ):
            with self.subTest(line=line):
                self.assertTrue(
                    gate.check_commands(
                        "```text\n" + line + "\n```", self.snapshot, self.help
                    )
                )

    def test_unbalanced_quote_is_reported_and_checking_continues(self):
        errors = gate.check_commands(
            '```sh\nnpx skills add "foo\npi nonexistent\n```',
            self.snapshot,
            self.help,
        )
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(errors[0].startswith("npx skills "), errors)
        self.assertIn("cannot parse command", errors[0])
        self.assertTrue(errors[1].startswith("pi nonexistent: "), errors)

    @unittest.skipUnless(shutil.which("shellcheck"), "ShellCheck unavailable")
    def test_shell_syntax(self):
        self.assertTrue(gate.check_parsers("```sh\nif true; then\n```", "shell"))

    @unittest.skipUnless(shutil.which("shellcheck"), "ShellCheck unavailable")
    def test_shellcheck(self):
        errors = gate.check_parsers("```sh\necho $unquoted\n```", "shell")
        self.assertTrue(any("shellcheck" in e for e in errors))

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
    def test_powershell_syntax(self):
        self.assertTrue(gate.check_parsers("```powershell\nif (\n```", "powershell"))


if __name__ == "__main__":
    unittest.main()
