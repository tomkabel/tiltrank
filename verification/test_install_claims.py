"""Checks for the installer help snapshot's no-credit and drift behavior."""

import unittest
from pathlib import PureWindowsPath
from unittest import mock

import install_claims as claims


class InstallClaimsTest(unittest.TestCase):
    def setUp(self):
        self.snapshots = {
            "claude": {
                "status": "available",
                "help": {"text": "  plugin  Manage plugins\n  --version\n  --root-only  Root flag"},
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

    def test_leaf_does_not_inherit_parent_flags(self):
        # --root-only is advertised by root help only; --scope by the leaf.
        self.assertIn("--root-only", self.snapshots["claude"]["help"]["text"])
        self.assertEqual(self.check("claude --root-only")["status"], "confirmed")
        result = self.check("claude plugin install x --root-only")
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["missing_flags"], ["--root-only"])
        self.assertEqual(self.check("claude plugin install x --scope user")["status"], "confirmed")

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

    def test_gate_reports_a_missing_candidate_guide(self):
        missing = {"docs/install-review/install.md": [{"status": "skip", "reason": "document missing"}]}
        gate = claims.phase_gate([], missing)
        self.assertEqual(gate["status"], "unverified")
        self.assertEqual(gate["blocking_commands"], ["docs/install-review/install.md: document missing (skip)"])

    def test_document_keys_use_posix_separators_on_windows_paths(self):
        # `documents`, GATE_DOCS and the revision record share one key form; a
        # backslash key would silently drop the guide from the blocking list.
        root = PureWindowsPath("C:/repo")
        with mock.patch.object(claims, "ROOT", root):
            keys = {claims.doc_key(root / "docs/install-review/install.md")}
        self.assertEqual(keys, {"docs/install-review/install.md"})
        self.assertLessEqual(keys, claims.GATE_DOCS)

    def test_shell_segments(self):
        text = "```sh\n  hermes skills list &&\n    pi list; claude plugin list\n```"
        self.assertEqual(list(claims.snippets(text)), ["hermes skills list", "pi list", "claude plugin list"])

    def test_shell_and_inline_commands(self):
        markdown = "`pi list`\n```sh\nclaude plugin list\n```\n```text\npi remove x\n!pi list\n/plugin list\nRun `npx skills list`\n/reload\n```"
        self.assertEqual(list(claims.snippets(markdown)), ["pi list", "claude plugin list", "pi list", "claude plugin list", "npx skills list"])

    def test_chained_session_commands_are_each_checked(self):
        markdown = "```text\n!pi list && pi invented\nRun `pi list; pi install x`\n```"
        commands = list(claims.snippets(markdown))
        self.assertEqual(commands, ["pi list", "pi invented", "pi list", "pi install x"])
        self.assertEqual([self.check(c)["status"] for c in commands], ["confirmed", "unverified", "confirmed", "confirmed"])


if __name__ == "__main__":
    unittest.main()
