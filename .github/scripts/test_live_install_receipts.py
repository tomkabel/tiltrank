import copy
import unittest

import live_install
import live_install_receipts as gate

SHA = "a" * 40
SCOPE, ALL_CELLS = live_install.load_matrix()
CORE = SCOPE["core"]
# A partial matrix, so that "pending" stays tested when every system is covered.
CELLS = [
    cell
    for cell in ALL_CELLS
    if cell["os"] == "linux" and cell["route"] in CORE["routes"]
]
SOURCE = {
    "skills/tiltrank/SKILL.md": "b" * 64,
    "skills/tiltrank/scripts/rubric.py": "c" * 64,
}


class ReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.context = {
            "sha": SHA,
            "event": "push",
            "ref": "refs/heads/main",
            "run_url": "https://github.com/example/repo/actions/runs/123",
            "started_utc": "2026-01-01T00:00:00Z",
            "finished_utc": "2026-01-01T01:00:00Z",
        }
        self.cells = copy.deepcopy(CELLS)
        self.receipts = [self.receipt(cell) for cell in self.cells]

    def receipt(self, cell):
        receipt = copy.deepcopy(cell)
        receipt.update({k: self.context[k] for k in ("sha", "event", "ref", "run_url")})
        receipt.update(
            utc="2026-01-01T00:30:00Z",
            status="success",
            exit_status=0,
            resolved_before=SHA,
            resolved_after=SHA,
            loaded_hashes=dict(SOURCE),
            registrations=dict(gate.COUNTS),
            scorer=dict(gate.SCORER),
            sentinels={k: ["e" * 64] * 2 for k in ("skill", "package", "external")},
            semantic_diff=[],
        )
        if cell["host"] == "pi":
            receipt["pi_discovery"] = dict(gate.PI)
        return receipt

    def evaluate(self):
        sources = {cell["route"]: SOURCE for cell in self.cells}
        return gate.evaluate(SCOPE, self.cells, self.receipts, sources, self.context)

    def retarget(self, **changes):
        self.context.update(changes)
        for receipt in self.receipts:
            receipt.update({k: v for k, v in changes.items() if k in receipt})

    def test_linux_counts_while_other_systems_stay_pending(self):
        result = self.evaluate()
        self.assertTrue(result["ok"], result)
        self.assertEqual(
            result["passed"],
            ["pi/linux", "claude/linux", "codex/linux", "hermes/linux"],
        )
        self.assertEqual(len(result["pending"]), len(ALL_CELLS) - 4)
        self.assertIn("pi/macos", result["pending"])
        self.assertIn("claude-gh/linux", result["pending"])

    def test_one_failure_leaves_the_other_routes_readable(self):
        self.receipts[1].update(status="failure", error="claude: boom")
        result = self.evaluate()
        self.assertFalse(result["ok"])
        self.assertEqual(list(result["failed"]), ["claude/linux"])
        self.assertIn("boom", result["failed"]["claude/linux"])
        self.assertEqual(len(result["passed"]), 3)

    def test_release_tag_needs_the_full_matrix(self):
        self.retarget(ref="refs/tags/v0.5.0")
        result = self.evaluate()
        self.assertFalse(result["ok"])
        self.assertFalse(result["failed"])
        self.assertIn("pi/windows", result["errors"][0])
        for cell in CELLS:
            for system in ("macos", "windows"):
                self.cells.append({**copy.deepcopy(cell), "os": system})
                self.receipts.append(self.receipt(self.cells[-1]))
        result = self.evaluate()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["kind"], "release")
        # The other routes are reported, but a release does not wait for them.
        self.assertIn("pi/wsl", result["pending"])

    def test_the_whole_reviewed_matrix_passes(self):
        self.cells = copy.deepcopy(ALL_CELLS)
        self.receipts = [self.receipt(cell) for cell in self.cells]
        self.retarget(ref="refs/tags/v0.5.0")
        result = self.evaluate()
        self.assertTrue(result["ok"], result)
        self.assertEqual(
            (len(result["passed"]), result["pending"]), (len(ALL_CELLS), [])
        )

    def test_branch_dispatch_is_only_a_rehearsal(self):
        self.retarget(event="workflow_dispatch", ref="refs/heads/feature")
        result = self.evaluate()
        self.assertEqual((result["ok"], result["kind"]), (True, "rehearsal"))
        text = gate.summary(result, self.cells, "now")
        self.assertIn("not evidence", text)

    def test_missing_duplicate_and_unexpected(self):
        last = self.receipts.pop()
        self.assertEqual(self.evaluate()["failed"], {"hermes/linux": "missing receipt"})
        self.receipts += [last, copy.deepcopy(last)]
        self.assertFalse(self.evaluate()["ok"])
        self.receipts[-1]["os"] = "plan9"
        self.assertFalse(self.evaluate()["ok"])

    def test_bad_observations(self):
        altered = {k: ["e" * 64] * 2 for k in ("skill", "package", "external")}
        altered["skill"] = ["e" * 64, "f" * 64]
        lost = {k: v for k, v in SOURCE.items() if k.endswith("SKILL.md")}
        for field, value in (
            ("status", "skipped"),
            ("status", "cancelled"),
            ("exit_status", False),
            ("exit_status", 1),
            ("scorer", None),
            ("scorer", {**gate.SCORER, "invalid_score_exit": 0}),
            ("scorer", {**gate.SCORER, "excluded": True}),
            ("pi_discovery", {**gate.PI, "factories": 1}),
            ("pi_discovery", None),
            ("sha", "f" * 40),
            ("run_url", "https://github.com/example/repo/actions/runs/9"),
            ("resolved_before", "f" * 40),
            ("resolved_after", None),
            ("utc", "2025-12-31T23:00:00Z"),
            ("utc", "yesterday"),
            ("sentinels", altered),
            ("sentinels", {}),
            ("install", [["other"]]),
            ("remove", []),
            ("tools", {"pi": {"version": "0"}}),
            ("loaded_hashes", {}),
            ("loaded_hashes", lost),
            ("loaded_hashes", {**SOURCE, "skills/tiltrank/extra.py": "d" * 64}),
            ("registrations", {**gate.COUNTS, "repeat": 2}),
            ("registrations", {**gate.COUNTS, "install": True}),
            ("semantic_diff", ["/theme"]),
        ):
            with self.subTest(field=field, value=value):
                original = self.receipts[0][field]
                self.receipts[0][field] = value
                self.assertEqual(list(self.evaluate()["failed"]), ["pi/linux"])
                self.receipts[0][field] = original
        self.assertTrue(self.evaluate()["ok"])

    def test_untrusted_context(self):
        for key, value in (
            ("event", "pull_request"),
            ("ref", "refs/heads/feature"),
            ("ref", "refs/pull/1/merge"),
            ("ref", None),
            ("sha", "main"),
            ("run_url", "https://example.com/1"),
        ):
            with self.subTest(key=key, value=value):
                original = self.context[key]
                self.context[key] = value
                with self.assertRaises(gate.ReceiptError):
                    self.evaluate()
                self.context[key] = original

    def test_bad_matrix(self):
        for change in (
            {"tools": {}},
            {"tools": {"pi": {"version": "1", "digest": "short"}}},
            {"install": []},
            {"scope": ""},
            {"os": "plan9"},
        ):
            with self.subTest(change=change):
                self.cells = copy.deepcopy(CELLS)
                self.cells[0].update(change)
                with self.assertRaises(gate.ReceiptError):
                    self.evaluate()


if __name__ == "__main__":
    unittest.main()
