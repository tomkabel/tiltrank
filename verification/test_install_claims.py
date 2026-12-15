"""Checks for the installer help snapshot's no-credit and drift behavior."""

import unittest

import install_claims as claims


class InstallClaimsTest(unittest.TestCase):
    def setUp(self):
        self.snapshots = {
            "claude": {
                "status": "available",
                "help": {"text": "  plugin  Manage plugins\n  --version"},
                "subcommands": {},
            },
            "pi": {
                "status": "available",
                "help": {"text": "  install  Install\n  list  List\n  --version"},
                "subcommands": {},
            },
            "skills": {"status": "skip"},
        }

    def help_for(self, argv):
        texts = {
            "claude plugin --help": "  install  Install\n  marketplace  Marketplace",
            "claude plugin install --help": "--scope",
            "claude plugin marketplace --help": "  add Add\n  remove Remove",
            "claude plugin marketplace add --help": "--source",
        }
        return {"exit": 0, "text": texts.get(" ".join(argv), "")}

    def check(self, command):
        return claims.check_command(command, self.snapshots, self.help_for)

    def test_flags_and_unknown_subcommands(self):
        self.assertEqual(self.check("claude plugin install x --scope user")["status"], "confirmed")
        self.assertEqual(self.check("claude plugin marketplace add x --source github")["status"], "confirmed")
        self.assertEqual(self.check("claude plugin install x --gone")["status"], "unverified")
        self.assertEqual(self.check("claude plugin missing x")["status"], "unverified")
        self.assertEqual(self.check("pi invented")["status"], "unverified")
        self.assertEqual(self.check("claude plugin install x --root-only")["status"], "unverified")

    def test_missing_binary_has_no_credit(self):
        self.assertEqual(self.check("npx skills add x")["status"], "skip")
        self.snapshots["skills"]["status"] = "unverified"
        self.assertEqual(self.check("npx skills add x")["status"], "unverified")

    def test_pinned_package_not_credited_to_other_version(self):
        self.snapshots["skills"] = {"status": "available", "help": {"text": "add"}, "subcommands": {}}
        self.assertEqual(self.check("npx skills@1.2.3 add x")["status"], "unverified")

    def test_gate_uses_only_required_unverified_claims(self):
        ledger = claims.claim_ledger()
        gate = claims.phase_gate(ledger, {})
        self.assertIn("hermes-hub-install", gate["blocking_claims"])
        self.assertIn("pi-remote-trial", gate["blocking_claims"])
        self.assertNotIn("U-C10", gate["blocking_claims"])
        self.assertTrue(all(row["evidence"]["source"] for row in ledger))
        self.assertEqual(claims.phase_gate([], {"docs/install-review/install.md": [{"command": "skills add", "status": "skip"}]})["status"], "unverified")
        self.assertEqual(claims.phase_gate([], {"README.md": [{"command": "skills add", "status": "skip"}]})["status"], "confirmed")

    def test_shell_segments(self):
        text = "```sh\n  hermes skills list &&\n    pi list; claude plugin list\n```"
        self.assertEqual(list(claims.snippets(text)), ["hermes skills list", "pi list", "claude plugin list"])

    def test_shell_and_inline_commands(self):
        markdown = "`pi list`\n```sh\nclaude plugin list\n```\n```text\npi remove x\n```"
        self.assertEqual(list(claims.snippets(markdown)), ["pi list", "claude plugin list"])


if __name__ == "__main__":
    unittest.main()
