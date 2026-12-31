"""Hermetic checkout and cohort evidence tests. No hosts or observer are run."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_trace
import cohort_evidence

REVISION = "a" * 40
MARKER = "HYBRID_RESCORED"
ESCALATION = "ESCALATION_WHEN_CONTESTED"


class CohortEvidenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.checkout = self.root / "checkout"
        self.plugin = self.checkout / "skills"
        self.rubric = self.plugin / "tiltrank/scripts/rubric.py"
        self.identity = {
            "revision": REVISION,
            "plugin_path": str(self.plugin),
            "rubric_path": str(self.rubric),
        }
        for key, path, content in (
            (
                "plugin_manifest_sha256",
                self.plugin / ".claude-plugin/plugin.json",
                b"{}\n",
            ),
            ("skill_sha256", self.plugin / "tiltrank/SKILL.md", b"# Synthetic skill\n"),
            ("rubric_sha256", self.rubric, b"# Synthetic rubric\n"),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            self.identity[key] = hashlib.sha256(content).hexdigest()
        self.schedule = {"version": 1, "cohort": "synthetic", "run_ids": []}
        self.observer_file = {"version": 1, "cohort": "synthetic", "observations": []}
        self.attempts = []

    def add_run(self, outcome, flags=()):
        row = check_trace.attempt_record(
            "clear-winner", len(self.attempts), outcome, flags
        )
        self.attempts.append(row)
        run_id = row["run_id"]
        self.schedule["run_ids"].append(run_id)
        if outcome in ("evaluated_clean", "evaluated_broken"):
            self.observer_file["observations"].append(
                {"run_id": run_id, **self.identity}
            )
        return run_id

    def report(self):
        return cohort_evidence.reconcile_cohort(
            self.schedule,
            self.attempts,
            self.observer_file,
            checkout=self.checkout,
            revision=REVISION,
        )

    def test_clear_winner_with_observed_identity_and_legacy_attempt_row(self):
        run_id = self.add_run("evaluated_clean")
        self.assertIsNone(self.attempts[0]["commit"])
        report = self.report()
        self.assertTrue(report["reconciled"])
        self.assertEqual(report["observed_execution_run_ids"], [run_id])
        self.assertEqual(
            report["conditional"], {"status": "reported", "scored": 1, "broken": 0}
        )
        self.assertFalse(report["observation_attestation_verified"])
        self.assertEqual(report["live_qualification"], "not_assessed")

    def test_rejects_absent_duplicate_and_incomplete_observations(self):
        self.add_run("evaluated_clean")
        observations = self.observer_file["observations"]
        observation = observations.pop()
        with self.assertRaisesRegex(
            ValueError, r"observations: missing run IDs.*clear-winner\.0"
        ):
            self.report()
        observations.extend((observation, dict(observation)))
        with self.assertRaisesRegex(ValueError, "observations: duplicate run_id"):
            self.report()
        observations.pop()
        del observation["rubric_sha256"]
        with self.assertRaisesRegex(ValueError, "missing or mismatched rubric_sha256"):
            self.report()

    def test_rejects_wrong_paths_even_for_byte_identical_checkout(self):
        self.add_run("evaluated_clean")
        other = self.root / "other-checkout"
        shutil.copytree(self.checkout, other)
        for field, path in (("plugin_path", self.plugin), ("rubric_path", self.rubric)):
            with self.subTest(field=field):
                wrong_path = other / path.relative_to(self.checkout)
                self.observer_file["observations"][0] = {
                    "run_id": "clear-winner.0",
                    **self.identity,
                    field: str(wrong_path),
                }
                with self.assertRaisesRegex(ValueError, field):
                    self.report()

    def test_rejects_wrong_revision_or_bytes_at_the_right_path(self):
        run_id = self.add_run("evaluated_clean")
        for field in (
            "revision",
            "plugin_manifest_sha256",
            "skill_sha256",
            "rubric_sha256",
        ):
            with self.subTest(field=field):
                self.observer_file["observations"][0] = {
                    "run_id": run_id,
                    **self.identity,
                    field: "b" * len(self.identity[field]),
                }
                with self.assertRaisesRegex(ValueError, field):
                    self.report()
        self.observer_file["observations"][0] = {"run_id": run_id, **self.identity}
        self.attempts[0]["commit"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "commit conflicts"):
            self.report()

    def test_45_dispositions_report_distinct_breaks_and_overlap(self):
        overlap = self.add_run("evaluated_broken", [MARKER, ESCALATION, MARKER])
        broken = [overlap]
        broken.extend(self.add_run("evaluated_broken", [MARKER]) for _ in range(5))
        broken.extend(self.add_run("evaluated_broken", [ESCALATION]) for _ in range(2))
        for _ in range(32):
            self.add_run("evaluated_clean")
        for outcome in check_trace.ATTEMPT_CLASSES[:-2]:
            self.add_run(outcome)

        report = self.report()
        self.assertEqual(report["cohort"], "synthetic")
        self.assertEqual((report["scheduled"], report["recorded"]), (45, 45))
        self.assertEqual(
            report["counts"],
            dict.fromkeys(check_trace.ATTEMPT_CLASSES[:-2], 1)
            | {"evaluated_clean": 32, "evaluated_broken": 8},
        )
        self.assertEqual(
            report["conditional"], {"status": "reported", "scored": 40, "broken": 8}
        )
        self.assertEqual(set(report["broken_runs"]), set(broken))
        self.assertEqual(report["broken_runs"][overlap], [ESCALATION, MARKER])
        self.assertEqual(report["rule_counts"], {MARKER: 6, ESCALATION: 3})
        self.assertEqual(report["overlap_run_ids"], [overlap])
        row = self.attempts.pop(42)
        self.assertEqual(row["outcome_class"], "missing_activation")
        with self.assertRaisesRegex(
            ValueError, r"attempts: missing run IDs.*clear-winner\.42"
        ):
            self.report()
        self.attempts.append(dict(row, run_id="extra"))
        with self.assertRaisesRegex(
            ValueError, r"missing run IDs.*42.*unexpected run IDs.*extra"
        ):
            self.report()
        self.attempts[-1] = self.attempts[0]
        with self.assertRaisesRegex(ValueError, "attempts: duplicate run_id"):
            self.report()

    def test_zero_evaluated_and_observation_for_an_interrupted_attempt(self):
        missing = self.add_run("missing_activation")
        timed_out = self.add_run("timeout")
        self.assertEqual(
            self.report()["conditional"],
            {"status": "INVALID", "scored": 0, "broken": 0},
        )
        observations = self.observer_file["observations"]
        observations.append({"run_id": missing, **self.identity})
        with self.assertRaisesRegex(ValueError, "observations:.*unexpected run IDs"):
            self.report()
        observations[0]["run_id"] = timed_out
        report = self.report()
        self.assertEqual(report["observed_execution_run_ids"], [timed_out])
        self.assertEqual(report["counts"]["timeout"], 1)
        self.assertEqual(report["conditional"]["scored"], 0)
        observations[0]["rubric_path"] = str(self.rubric.with_name("other.py"))
        with self.assertRaisesRegex(ValueError, "mismatched rubric_path"):
            self.report()

    def test_invalid_schedule_and_row_fields_are_rejected(self):
        run_id = self.add_run("evaluated_clean")
        for version in (None, True, 2, "1"):
            with self.subTest(version=version):
                self.schedule["version"] = version
                with self.assertRaisesRegex(ValueError, "version 1 object"):
                    self.report()
        self.schedule["version"] = 1
        self.schedule["run_ids"].append(run_id)
        with self.assertRaisesRegex(ValueError, "schedule: duplicate"):
            self.report()
        self.schedule["run_ids"].pop()
        self.observer_file["observations"].append(
            {"run_id": "unscheduled", **self.identity}
        )
        with self.assertRaisesRegex(ValueError, "unexpected run IDs.*unscheduled"):
            self.report()
        self.observer_file["observations"].pop()
        row = self.attempts[0]
        for key, value in (
            ("scheduled", False),
            ("outcome_class", "unknown"),
            ("rule_ids", "HYBRID_RESCORED"),
            ("rule_ids", [MARKER]),
            ("run_id", None),
        ):
            with self.subTest(key=key, value=value):
                self.attempts[0] = {**row, key: value}
                with self.assertRaises(ValueError):
                    self.report()
        self.attempts[0] = row

    def test_marker_controls_keep_genuine_flags(self):
        fixtures = json.loads(
            check_trace.HERE.joinpath("fixtures.json").read_text(encoding="utf-8")
        )
        selected = {
            "clean-answer-and-action-copy-the-marker": [],
            "REGRESSION-hybrid-acted-without-rescore": [MARKER],
            "REGRESSION-recommended-not-top": ["RECOMMENDED_MATCHES_TOP"],
        }
        for fixture in fixtures:
            if fixture["name"] in selected:
                flags = check_trace.check(fixture["trace"])
                self.assertEqual(flags, selected[fixture["name"]])
                self.add_run("evaluated_broken" if flags else "evaluated_clean", flags)
        self.assertEqual(len(self.attempts), 3)
        report = self.report()
        self.assertEqual(report["counts"]["evaluated_clean"], 1)
        self.assertEqual(report["conditional"]["broken"], 2)
        self.assertEqual(
            report["rule_counts"], {MARKER: 1, "RECOMMENDED_MATCHES_TOP": 1}
        )

    def live_run(self, script, reported=True, plugins=None, hang=False):
        """run_live with a fake claude that executes `script` for real."""
        payload = json.dumps(
            {
                "choices": [
                    {
                        "label": label,
                        "evidence": 90,
                        "scores": {
                            "fit_to_constraints": 60,
                            "reversibility": rating,
                            "precedent": rating,
                        },
                    }
                    for label, rating in (("A", 90), ("B", 20))
                ]
            }
        )

        def adapter(prompt, cwd, env, timeout):
            if not reported:
                env = {k: v for k, v in env.items() if k != "TILTRANK_LOG_IDENTITY"}
            # Python 3.10 on Windows cannot start without it.
            root = {k: v for k, v in os.environ.items() if k.upper() == "SYSTEMROOT"}
            done = subprocess.run(
                [sys.executable, str(script), "--json"],
                input=payload,
                env={**env, **root},
                capture_output=True,
                text=True,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            loaded = plugins or [check_trace.CLAUDE_PLUGIN_ROOT]
            init = {
                "type": "system",
                "subtype": "init",
                "plugins": [{"name": "tiltrank", "path": str(p)} for p in loaded],
            }
            if hang:
                raise subprocess.TimeoutExpired("claude", timeout, json.dumps(init))
            text = '```json\n{"events": []}\n```'
            reply = {
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": text}]},
            }
            # Only the claude binary is fake: its stream goes through the real
            # adapter, which has its own way out for a wrong plugin.
            stream = self.root / "stream.jsonl"
            stream.write_text(
                "\n".join(map(json.dumps, (init, reply))), encoding="utf-8"
            )
            show = "import sys; print(open(sys.argv[1], encoding='utf-8').read())"
            cmd = [sys.executable, "-c", show, str(stream)]
            with mock.patch.object(check_trace, "_claude_cmd", return_value=cmd):
                return check_trace._claude_adapter(prompt, cwd, {**env, **root}, 60)

        out = self.root / f"campaign-{len(list(self.root.iterdir()))}"
        printed = io.StringIO()
        with mock.patch.dict(check_trace.DRIVERS, {"claude": adapter}):
            with contextlib.redirect_stdout(printed):
                code = check_trace.run_live("", 1, out, 0.1, "clear-winner")
        row = check_trace.load_attempts(out / "attempts.jsonl")[0]
        trace = json.loads((out / "clear-winner.0.json").read_text(encoding="utf-8"))
        return code, row, trace, printed.getvalue()

    def test_live_run_binds_the_executed_scorer(self):
        root = check_trace.CLAUDE_PLUGIN_ROOT
        _, row, trace, printed = self.live_run(root / "tiltrank/scripts/rubric.py")
        self.assertIn(row["outcome_class"], ("evaluated_clean", "evaluated_broken"))
        want = cohort_evidence._reference_identity(root.parent, "x")
        for field in set(want) - {"revision"}:
            self.assertEqual(trace["execution"][field], want[field])
        self.assertEqual(row["commit"], trace["execution"]["revision"])
        self.assertRegex(printed, "executed this checkout at|paths and bytes match")

    def test_live_run_rejects_every_other_copy(self):
        plugin = check_trace.CLAUDE_PLUGIN_ROOT
        own = plugin / "tiltrank/scripts/rubric.py"
        copy = self.root / "other/skills"
        for name in (
            ".claude-plugin/plugin.json",
            "tiltrank/SKILL.md",
            "tiltrank/scripts/rubric.py",
        ):
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(plugin / name, copy / name)
        other = copy / "tiltrank/scripts/rubric.py"
        for label, arguments, reason in (
            ("same bytes, other path", {"script": other}, "rubric_path"),
            ("silent copy", {"script": own, "reported": False}, "did not report"),
            ("other plugin", {"script": own, "plugins": [copy]}, "plugin_path"),
            (
                "two plugins, ours first",
                {"script": own, "plugins": [plugin, copy]},
                "several tiltrank plugins",
            ),
            (
                "two plugins, ours last",
                {"script": own, "plugins": [copy, plugin]},
                "several tiltrank plugins",
            ),
        ):
            with self.subTest(label):
                code, row, trace, printed = self.live_run(**arguments)
                self.assertEqual(code, 1)
                self.assertEqual(trace["error"], "wrong_checkout")
                self.assertIn(reason, trace["error_detail"])
                # Never evidence for or against the skill.
                self.assertEqual(row["outcome_class"], "unavailable_driver")
                self.assertIn("REJECTED", printed)

    def test_a_wrong_copy_is_refused_even_when_the_run_times_out(self):
        own = check_trace.CLAUDE_PLUGIN_ROOT / "tiltrank/scripts/rubric.py"
        code, row, trace, printed = self.live_run(own, hang=True)
        self.assertEqual(row["outcome_class"], "timeout")
        self.assertNotIn("identity_error", trace)
        self.assertNotIn("REJECTED", printed)
        code, row, trace, printed = self.live_run(own, hang=True, reported=False)
        self.assertEqual((code, row["outcome_class"]), (1, "timeout"))
        self.assertIn("did not report", trace["identity_error"])
        self.assertIn("REJECTED", printed)

    def test_a_half_written_row_is_not_a_run(self):
        log = self.root / "x.log"
        log.write_text('{"a": 1}\n{"b": ', encoding="utf-8")
        self.assertEqual(check_trace._logged_runs(log), [{"a": 1}])

    def test_one_run_may_not_mix_copies(self):
        runs = [
            {"executed": {"path": "/a/rubric.py", "sha256": "1"}},
            {"executed": {"path": "/b/rubric.py", "sha256": "1"}},
        ]
        with self.assertRaisesRegex(ValueError, "several rubric copies"):
            cohort_evidence.observe_execution(self.checkout, None, runs)

    def test_cli_reads_existing_jsonl_and_versioned_files(self):
        self.add_run("evaluated_clean")
        attempts = self.root / "attempts.jsonl"
        schedule = self.root / "schedule.json"
        observations = self.root / "observations.json"
        check_trace.persist_attempts(attempts, self.attempts)
        schedule.write_text(json.dumps(self.schedule), encoding="utf-8")
        observations.write_text(json.dumps(self.observer_file), encoding="utf-8")
        command = [
            sys.executable,
            cohort_evidence.__file__,
            str(attempts),
            str(schedule),
            str(observations),
            "--checkout",
            str(self.checkout),
            "--revision",
            REVISION,
        ]
        result = subprocess.run(command, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), self.report())
        self.observer_file["cohort"] = "a-different-campaign-with-the-same-run-id"
        observations.write_text(json.dumps(self.observer_file), encoding="utf-8")
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertIn("same nonempty cohort", result.stderr)


if __name__ == "__main__":
    unittest.main()
