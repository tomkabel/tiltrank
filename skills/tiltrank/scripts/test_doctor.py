#!/usr/bin/env python3
"""Scratch profile checks; no actual host profiles are read or changed."""

import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import doctor


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.manifest = {
            "sha256": {
                name: hashlib.sha256(name.encode()).hexdigest()
                for name in doctor.DIGEST_FILES
            }
        }

    def skill(self, path):
        for name in doctor.DIGEST_FILES:
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(name, encoding="utf-8")
        return path

    def report(self, host, env=None, manifest=True):
        return doctor.inspect_host(
            host, self.home, env or {}, self.manifest if manifest else {}
        )

    def codes(self, report):
        for issue in report["issues"]:
            self.assertTrue(issue["recovery"] and "\n" not in issue["recovery"])
        return {issue["code"] for issue in report["issues"]}

    def test_overrides_hashes_and_unknown_loaded_path(self):
        for host, key, suffix in (
            ("claude", "CLAUDE_CONFIG_DIR", "skills/tiltrank"),
            ("hermes", "HERMES_HOME", "skills/productivity/tiltrank"),
            ("pi", "PI_CODING_AGENT_DIR", "skills/tiltrank"),
        ):
            with self.subTest(host=host):
                root = self.home / host
                self.skill(root / suffix)
                if host == "pi":
                    package = self.home / "pkg"
                    package.mkdir(exist_ok=True)
                    (package / "package.json").write_text(
                        '{"name":"tiltrank"}', encoding="utf-8"
                    )
                    (root / "settings.json").write_text(
                        json.dumps({"packages": [str(package)]}), encoding="utf-8"
                    )
                result = self.report(host, {key: str(root)})
                self.assertEqual(self.codes(result), set())
                self.assertEqual(result["profile"], os.path.realpath(root))
                self.assertIsNone(result["loaded_path"])
                self.assertEqual(result["loaded_path_status"], "unknown")
                self.assertTrue(
                    all(
                        item["matches"]
                        for item in result["candidates"][0]["files"].values()
                    )
                )
                (root / suffix / "scripts/rubric.py").write_text(
                    "stale", encoding="utf-8"
                )
                self.assertIn(
                    "stale_shadow", self.codes(self.report(host, {key: str(root)}))
                )

    def test_manifest_missing_and_missing_file(self):
        path = self.skill(self.home / ".claude/skills/tiltrank")
        self.assertNotIn("manifest_unavailable", self.codes(self.report("claude")))
        self.assertIn(
            "manifest_unavailable", self.codes(self.report("claude", manifest=False))
        )
        (path / "scripts/rubric.py").unlink()
        self.assertIn("missing_file", self.codes(self.report("claude")))

    def test_missing_config_and_duplicate(self):
        self.assertIn("missing_skill", self.codes(self.report("hermes")))
        root = self.home / ".hermes"
        local = self.skill(root / "skills/productivity/tiltrank")
        external = self.skill(self.home / "external/tiltrank")
        config = root / "config.yaml"
        config.write_text(
            f"skills:\n  external_dirs: [{external.parent}]\n", encoding="utf-8"
        )
        self.assertIn("duplicate_discovery", self.codes(self.report("hermes")))
        config.write_text(
            f"skills:\n  external_dirs: [{self.home / 'missing'}]\n", encoding="utf-8"
        )
        self.assertIn("missing_directory", self.codes(self.report("hermes")))
        config.write_bytes(bytes([255]))
        self.assertIn("config_error", self.codes(self.report("hermes")))
        config.unlink()
        self.assertEqual(self.codes(self.report("hermes")), set())
        self.assertTrue(local.exists())

    def test_pi_sources(self):
        root = self.home / ".pi/agent"
        self.skill(root / "skills/tiltrank")
        self.assertIn("missing_extension", self.codes(self.report("pi")))
        package = self.home / "package"
        self.skill(package / "skills/tiltrank")
        (package / "package.json").write_text('{"name":"tiltrank"}', encoding="utf-8")
        legacy = package / "extensions"
        legacy.mkdir()
        (legacy / "tiltrank.ts").touch()
        settings = root / "settings.json"
        settings.write_text(
            json.dumps({"packages": [str(package), str(legacy)]}), encoding="utf-8"
        )
        codes = self.codes(self.report("pi"))
        self.assertIn("legacy_extension_source", codes)
        self.assertIn("duplicate_discovery", codes)
        settings.write_text(json.dumps({"packages": [str(legacy)]}), encoding="utf-8")
        self.assertNotIn("legacy_extension_source", self.codes(self.report("pi")))
        self.assertNotIn("missing_extension", self.codes(self.report("pi")))

    def test_remote_pi_source_is_not_assumed_missing(self):
        root = self.home / ".pi/agent"
        root.mkdir(parents=True)
        (root / "settings.json").write_text(
            json.dumps({"packages": ["git:github.com/example/tiltrank"]}),
            encoding="utf-8",
        )
        codes = self.codes(self.report("pi"))
        self.assertIn("source_unresolved", codes)
        self.assertNotIn("missing_skill", codes)
        self.assertNotIn("missing_extension", codes)

    def test_links_when_supported(self):
        target = self.skill(self.home / ".claude/skills/tiltrank")
        link = self.home / ".pi/agent/skills/tiltrank"
        link.parent.mkdir(parents=True)
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.assertIn("old_link", self.codes(self.report("pi")))
        self.assertEqual(
            self.report("pi")["candidates"][0]["realpath"], os.path.realpath(target)
        )
        link.unlink()
        link.symlink_to(self.home / "missing", target_is_directory=True)
        self.assertIn("broken_link", self.codes(self.report("pi")))

    def test_every_finding_has_healthy_and_broken_profiles(self):
        # Keep this inventory in step with every _issue call, including conditional codes.
        cases = {
            "broken_link",
            "config_error",
            "duplicate_discovery",
            "legacy_extension_source",
            "manifest_unavailable",
            "missing_directory",
            "missing_extension",
            "missing_file",
            "missing_skill",
            "old_link",
            "source_unresolved",
            "stale_external",
            "stale_shadow",
        }
        tree = ast.parse(Path(doctor.__file__).read_text(encoding="utf-8"))
        emitted = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "_issue"
            ):
                for value in ast.walk(node.args[0]):
                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                        emitted.add(value.value)
        self.assertEqual(cases, emitted)

        for code in sorted(cases):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                if code in {
                    "missing_extension",
                    "legacy_extension_source",
                    "source_unresolved",
                    "old_link",
                    "broken_link",
                }:
                    host = "pi"
                    root = home / ".pi/agent"
                    skill = self.skill(root / "skills/tiltrank")
                    extension = home / "extensions"
                    extension.mkdir()
                    (extension / "tiltrank.ts").touch()
                    settings = root / "settings.json"
                    settings.write_text(
                        json.dumps({"packages": [str(extension)]}), encoding="utf-8"
                    )
                elif code in {
                    "stale_external",
                    "missing_directory",
                    "config_error",
                    "duplicate_discovery",
                }:
                    host = "hermes"
                    root = home / ".hermes"
                    skill = self.skill(root / "skills/productivity/tiltrank")
                else:
                    host = "claude"
                    root = home / ".claude"
                    skill = self.skill(root / "skills/tiltrank")

                healthy = doctor.inspect_host(host, home, {}, self.manifest)
                self.assertEqual(self.codes(healthy), set())
                self.assertIsNone(healthy["loaded_path"])
                manifest = self.manifest
                if code == "missing_skill":
                    (skill / "SKILL.md").unlink()
                elif code == "missing_file":
                    (skill / "scripts/rubric.py").unlink()
                elif code == "stale_shadow":
                    (skill / "SKILL.md").write_text("edited", encoding="utf-8")
                elif code == "manifest_unavailable":
                    manifest = {}
                elif code in {
                    "stale_external",
                    "missing_directory",
                    "duplicate_discovery",
                }:
                    external = home / "external"
                    if code != "missing_directory":
                        self.skill(external / "tiltrank")
                    (root / "config.yaml").write_text(
                        f"skills:\n  external_dirs: [{external}]\n", encoding="utf-8"
                    )
                    if code == "stale_external":
                        (external / "tiltrank/SKILL.md").write_text(
                            "edited", encoding="utf-8"
                        )
                elif code == "config_error":
                    (root / "config.yaml").write_bytes(bytes([255]))
                elif code == "missing_extension":
                    settings.write_text("{}", encoding="utf-8")
                elif code == "legacy_extension_source":
                    package = home / "package"
                    package.mkdir()
                    (package / "package.json").write_text(
                        '{"name":"tiltrank"}', encoding="utf-8"
                    )
                    settings.write_text(
                        json.dumps({"packages": [str(package), str(extension)]}),
                        encoding="utf-8",
                    )
                elif code == "source_unresolved":
                    (skill / "SKILL.md").unlink()
                    settings.write_text(
                        json.dumps({"packages": ["git:github.com/example/tiltrank"]}),
                        encoding="utf-8",
                    )
                else:
                    target = home / (
                        ".claude/skills/tiltrank" if code == "old_link" else "missing"
                    )
                    if code == "old_link":
                        self.skill(target)
                    import shutil

                    shutil.rmtree(skill)
                    try:
                        skill.symlink_to(target, target_is_directory=True)
                    except OSError:
                        # Windows may not grant symlink creation to the test process.
                        self.skipTest("directory symlinks unavailable")
                broken = doctor.inspect_host(host, home, {}, manifest)
                self.assertIn(code, self.codes(broken))
                self.assertEqual(broken["status"], "broken")
                if code == "manifest_unavailable":
                    self.assertIsNone(
                        broken["candidates"][0]["files"]["SKILL.md"]["matches"]
                    )

    def test_bundled_manifest_is_required(self):
        self.skill(self.home / ".claude/skills/tiltrank")
        with patch.object(doctor, "SKILL_DIR", self.home / "release"):
            result = doctor.inspect_host("claude", self.home, {})
            self.assertIn("manifest_unavailable", self.codes(result))
            self.assertEqual(result["status"], "broken")
            self.assertIsNone(result["loaded_path"])
            self.assertIsNone(result["candidates"][0]["files"]["SKILL.md"]["matches"])

    def test_cli_exit_and_json(self):
        root = self.home / ".claude"
        self.skill(root / "skills/tiltrank")
        with (
            patch.object(sys, "argv", ["doctor", "--host", "claude", "--json"]),
            patch.object(doctor.pathlib.Path, "home", return_value=self.home),
            patch.object(doctor.shutil, "which", return_value="host"),
            patch.object(doctor, "_read_json", return_value=self.manifest),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(doctor.main(), 0)
            self.assertEqual(
                json.loads(out.getvalue())["hosts"]["claude"]["status"], "healthy"
            )
        with (
            patch.object(sys, "argv", ["doctor", "--host", "pi", "--json"]),
            patch.object(doctor.shutil, "which", return_value=None),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(doctor.main(), 2)
        with (
            patch.object(sys, "argv", ["doctor", "--host", "pi", "--json"]),
            patch.object(doctor.pathlib.Path, "home", return_value=self.home),
            patch.object(doctor.shutil, "which", return_value="host"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(doctor.main(), 1)


if __name__ == "__main__":
    unittest.main()
