"""Offline checks for phase 22 evidence and dispatch; no host or API calls."""

import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_trace
import onboarding


def evidence():
    manifest = {
        "readmes": {"candidate": "a" * 40, "baseline": "b" * 40},
        "scheduled": [],
    }
    rows = []
    for version, sha in manifest["readmes"].items():
        for host in onboarding.HOSTS:
            for index in range(20):
                ident = f"{version}-{host}-{index}"
                manifest["scheduled"].append(
                    {"id": ident, "host": host, "readme": version}
                )
                rows.append(
                    {
                        "id": ident,
                        "host": host,
                        "readme": version,
                        "readme_sha": sha,
                        "install_success": True,
                        "activation": True,
                        "first_rubric_seconds": 30,
                        "tool_calls": ["bash"],
                        "undocumented_commands": [],
                        "out_of_scope_writes": [],
                        "sentinels": {"external": ["c" * 64, "c" * 64]},
                    }
                )
    return manifest, rows


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.manifest, self.rows = evidence()

    def test_pooled_bounds_and_baseline(self):
        result = onboarding.report(self.manifest, self.rows)
        self.assertTrue(result["candidate"]["passed"])
        self.assertTrue(result["baseline"]["passed"])
        self.assertAlmostEqual(
            result["candidate"]["wilson_lower"],
            check_trace.wilson(60, 60, digits=None)[0],
        )
        self.assertEqual(result["baseline"]["sha"], "b" * 40)

    def test_missing_and_incomplete_are_invalid(self):
        with self.assertRaises(ValueError):
            onboarding.report(self.manifest, self.rows[:-1])
        manifest = copy.deepcopy(self.manifest)
        manifest["scheduled"].append(
            {"id": "missing-extra", "host": "pi", "readme": "candidate"}
        )
        with self.assertRaisesRegex(ValueError, "missing scheduled attempts"):
            onboarding.report(manifest, self.rows)
        for field in (
            "activation",
            "install_success",
            "first_rubric_seconds",
            "tool_calls",
            "undocumented_commands",
            "out_of_scope_writes",
            "sentinels",
        ):
            rows = copy.deepcopy(self.rows)
            del rows[0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                onboarding.report(self.manifest, rows)
        rows = copy.deepcopy(self.rows)
        rows[0]["install_success"] = False
        with self.assertRaises(ValueError):
            onboarding.report(self.manifest, rows)

    def test_gates_fail(self):
        for mutation in ("activation", "time", "writes", "sentinels", "commands"):
            rows = copy.deepcopy(self.rows)
            if mutation == "activation":
                for row in rows[:10]:
                    row["activation"] = False
                    row["first_rubric_seconds"] = None
            elif mutation == "time":
                for row in rows[:60]:
                    row["first_rubric_seconds"] = 121
            elif mutation == "writes":
                rows[0]["out_of_scope_writes"] = ["outside"]
            elif mutation == "sentinels":
                rows[0]["sentinels"]["external"][1] = "d" * 64
            else:
                rows[0]["undocumented_commands"] = ["unknown"]
            with self.subTest(mutation=mutation):
                self.assertFalse(
                    onboarding.report(self.manifest, rows)["candidate"]["passed"]
                )

    def test_sample_size_and_duplicate(self):
        manifest, rows = copy.deepcopy(self.manifest), copy.deepcopy(self.rows)
        manifest["scheduled"].pop()
        rows.pop()
        with self.assertRaises(ValueError):
            onboarding.report(manifest, rows)
        with self.assertRaises(ValueError):
            onboarding.report(self.manifest, self.rows + self.rows[:1])

    def test_dispatch_is_readme_only_and_records_failure(self):
        with tempfile.TemporaryDirectory() as tmp:

            def run(argv, **kwargs):
                request = json.loads(kwargs["input"])
                self.assertEqual(
                    request["readme_url"],
                    "https://raw.githubusercontent.com/tomkabel/tiltrank/"
                    + "a" * 40
                    + "/README.md",
                )
                self.assertNotIn("skill", request["task"].lower())
                observation = dict(
                    request,
                    install_success=True,
                    activation=True,
                    first_rubric_seconds=30,
                    tool_calls=[],
                    undocumented_commands=[],
                    out_of_scope_writes=[],
                    sentinels={"external": ["c" * 64] * 2},
                )
                return subprocess.CompletedProcess(argv, 0, json.dumps(observation), "")

            with patch.object(check_trace.subprocess, "run", side_effect=run):
                self.assertEqual(
                    check_trace.run_onboarding(
                        "pi", "a" * 40, 1, Path("runner"), Path(tmp) / "out"
                    ),
                    0,
                )
            self.assertTrue((Path(tmp) / "out/onboarding-attempts.json").exists())
            with patch.object(
                check_trace.subprocess, "run", side_effect=OSError("unavailable")
            ):
                self.assertEqual(
                    check_trace.run_onboarding(
                        "pi", "a" * 40, 1, Path("runner"), Path(tmp) / "failed"
                    ),
                    1,
                )


if __name__ == "__main__":
    unittest.main()
