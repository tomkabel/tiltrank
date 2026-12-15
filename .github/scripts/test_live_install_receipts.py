import copy
import unittest

import live_install_receipts as gate


class ReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.context = {
            "sha": "a" * 40,
            "event": "push",
            "ref": "refs/heads/main",
            "resolved_before": "a" * 40,
            "resolved_after": "a" * 40,
            "run_url": "https://github.com/example/repo/actions/runs/123",
            "started_utc": "2026-01-01T00:00:00Z",
            "finished_utc": "2026-01-01T01:00:00Z",
        }
        hashes = {"SKILL.md": "b" * 64, "scripts/rubric.py": "c" * 64}
        self.matrix = [
            {
                "route": route,
                "os": os,
                "version": "1",
                "digest": "d" * 64,
                "argv": [route, "install"],
                "scope": "user",
                "source_hashes": hashes,
            }
            for route in ("pi", "claude", "hermes")
            for os in ("linux", "macos", "windows")
        ]
        self.receipts = []
        for cell in self.matrix:
            receipt = copy.deepcopy(cell)
            receipt.update(
                {k: self.context[k] for k in ("sha", "event", "ref", "run_url")}
            )
            receipt.update(
                {
                    "utc": "2026-01-01T00:30:00Z",
                    "status": "success",
                    "exit_status": 0,
                    "loaded_hashes": hashes,
                    "registrations": {
                        "initial": 0,
                        "install": 1,
                        "repeat": 1,
                        "remove": 0,
                        "reinstall": 1,
                    },
                    "scorer": {
                        "exit_status": 0,
                        "ranked": 3,
                        "excluded": 1,
                        "first": "Signed cookies",
                        "excluded_label": "Managed auth SaaS",
                        "invalid_score_exit": 1,
                    },
                    "sentinels": {
                        k: ["e" * 64, "e" * 64]
                        for k in ("skill", "package", "external")
                    },
                    "semantic_diff": [],
                }
            )
            if cell["route"] == "pi":
                receipt["pi_discovery"] = {
                    "skill": 1,
                    "panel": 1,
                    "tool": 1,
                    "factories": 0,
                }
            self.receipts.append(receipt)

    def validate(self):
        return gate.validate(self.matrix, self.receipts, self.context)

    def test_complete_is_still_pending(self):
        self.assertEqual(self.validate()["status"], "pending")

    def test_missing_and_duplicate(self):
        self.receipts.pop()
        with self.assertRaises(gate.ReceiptError):
            self.validate()
        self.receipts.append(copy.deepcopy(self.receipts[0]))
        with self.assertRaises(gate.ReceiptError):
            self.validate()

    def test_failed_jobs(self):
        for status in ("skipped", "cancelled", "timed_out", "failure"):
            with self.subTest(status=status):
                self.receipts[0]["status"] = status
                with self.assertRaises(gate.ReceiptError):
                    self.validate()

    def test_bad_observations(self):
        for field, value in (
            ("scorer", None),
            ("pi_discovery", {"skill": 1, "panel": 1, "tool": 1, "factories": 1}),
            ("sha", "f" * 40),
            ("utc", "2025-12-31T23:00:00Z"),
            (
                "sentinels",
                {
                    "skill": ["e" * 64, "f" * 64],
                    "package": ["e" * 64] * 2,
                    "external": ["e" * 64] * 2,
                },
            ),
            ("argv", ["other"]),
            ("source_hashes", {"SKILL.md": "f" * 64, "scripts/rubric.py": "c" * 64}),
            ("loaded_hashes", {}),
            ("registrations", {"install": True}),
            ("scorer", True),
        ):
            with self.subTest(field=field):
                original = self.receipts[0][field]
                self.receipts[0][field] = value
                with self.assertRaises(gate.ReceiptError):
                    self.validate()
                self.receipts[0][field] = original

    def test_placebo_exit_zero_without_observations(self):
        self.receipts[0] = {
            k: self.receipts[0][k]
            for k in (
                "route",
                "os",
                "version",
                "digest",
                "argv",
                "scope",
                "sha",
                "event",
                "ref",
                "run_url",
                "utc",
                "status",
                "exit_status",
            )
        }
        with self.assertRaises(gate.ReceiptError):
            self.validate()

    def test_event_source_and_matrix(self):
        for key, value in (
            ("event", "pull_request"),
            ("ref", "refs/heads/feature"),
            ("resolved_after", "f" * 40),
        ):
            with self.subTest(key=key):
                original = self.context[key]
                self.context[key] = value
                with self.assertRaises(gate.ReceiptError):
                    self.validate()
                self.context[key] = original
        self.matrix.pop()
        with self.assertRaises(gate.ReceiptError):
            self.validate()


if __name__ == "__main__":
    unittest.main()
