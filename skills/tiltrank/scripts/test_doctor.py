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
                    (package / "extensions").mkdir(exist_ok=True)
                    (package / "extensions/tiltrank.ts").touch()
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
                    (package / "extensions").mkdir()
                    (package / "extensions/tiltrank.ts").touch()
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

    def scratch_environ(self, **overrides):
        """The process environment minus every host profile override.

        `main()` reads `os.environ`, so a developer's own CLAUDE_CONFIG_DIR,
        HERMES_HOME or PI_CODING_AGENT_DIR would otherwise point the CLI at a
        real profile instead of the scratch home.
        """
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("CLAUDE_CONFIG_DIR", "HERMES_HOME", "PI_CODING_AGENT_DIR")
        }
        env.update({k: str(v) for k, v in overrides.items()})
        return patch.dict(os.environ, env, clear=True)

    def test_cli_exit_and_json(self):
        root = self.home / ".claude"
        self.skill(root / "skills/tiltrank")
        # A hostile inherited override must not leak into the host-present runs.
        empty = self.home / "inherited-empty"
        empty.mkdir()
        with patch.dict(
            os.environ,
            {"CLAUDE_CONFIG_DIR": str(empty), "PI_CODING_AGENT_DIR": str(empty)},
        ):
            with (
                self.scratch_environ(),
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
                self.scratch_environ(),
                patch.object(sys, "argv", ["doctor", "--host", "pi", "--json"]),
                patch.object(doctor.pathlib.Path, "home", return_value=self.home),
                patch.object(doctor.shutil, "which", return_value="host"),
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(doctor.main(), 1)
                pi = json.loads(out.getvalue())["hosts"]["pi"]
                self.assertEqual(
                    pi["profile"], os.path.realpath(self.home / ".pi/agent")
                )

    # --- skills.external_dirs scope (YAML relative indentation) -------------

    def test_external_dirs_list_closes_at_sibling_of_any_indent(self):
        for width in (2, 4):
            pad = " " * width
            with self.subTest(width=width):
                text = (
                    f"skills:\n{pad}external_dirs:\n{pad}{pad}- /srv/a\n"
                    f"{pad}{pad}- '/srv/b'\n{pad}disabled:\n{pad}{pad}- foo\n"
                    "other:\n  - /not/a/skill/dir\n"
                )
                self.assertEqual(
                    doctor._parse_external_dirs(text), ["/srv/a", "/srv/b"]
                )
        # YAML also allows the items at the key's own indent.
        text = "skills:\n    external_dirs:\n    - /srv/a\n    disabled:\n    - foo\n"
        self.assertEqual(doctor._parse_external_dirs(text), ["/srv/a"])

    def test_nested_external_dirs_key_is_not_a_discovery_path(self):
        text = (
            "skills:\n  other:\n    external_dirs:\n      - /nested\n"
            "    inline:\n      external_dirs: [/nested-flow]\n"
            "  external_dirs:\n    - /direct\n"
        )
        self.assertEqual(doctor._parse_external_dirs(text), ["/direct"])
        root = self.home / ".hermes"
        self.skill(root / "skills/productivity/tiltrank")
        (root / "config.yaml").write_text(
            f"skills:\n  other:\n    external_dirs:\n      - {self.home / 'nope'}\n",
            encoding="utf-8",
        )
        self.assertEqual(self.codes(self.report("hermes")), set())

    # --- unresolvable `~user` paths ------------------------------------------

    def unknown_user(self):
        """Make `~no-such-account...` fail the way POSIX expanduser does, everywhere."""
        original = doctor.pathlib.Path.expanduser

        def expanduser(path):
            if str(path).startswith("~no-such-account"):
                raise RuntimeError("Could not determine home directory.")
            return original(path)

        return patch.object(doctor.pathlib.Path, "expanduser", expanduser)

    def test_unresolvable_home_is_reported_not_raised(self):
        bad = "~no-such-account/skills"
        good = self.skill(self.home / "external/tiltrank").parent
        root = self.home / ".hermes"
        root.mkdir()
        (root / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {bad}\n    - {good}\n", encoding="utf-8"
        )
        with self.unknown_user():
            hermes = self.report("hermes")
            errors = [i for i in hermes["issues"] if i["code"] == "config_error"]
            self.assertEqual([i["path"] for i in errors], [bad])
            self.assertEqual(
                [c["path"] for c in hermes["candidates"]], [str(good / "tiltrank")]
            )
            # The legacy profile diagnosis reports it rather than crashing.
            legacy = doctor.diagnose_profile(self.home, "hermes")
            self.assertIn("config_error", {i["code"] for i in legacy})

            pi_root = self.home / ".pi/agent"
            self.skill(pi_root / "skills/tiltrank")
            (pi_root / "settings.json").write_text(
                json.dumps({"packages": ["~no-such-account/tiltrank"]}),
                encoding="utf-8",
            )
            pi = self.report("pi")
            self.assertIn(
                "~no-such-account/tiltrank", [i["path"] for i in pi["issues"]]
            )
            self.assertIn("config_error", self.codes(pi))
            self.assertIn(
                "config_error",
                {i["code"] for i in doctor.diagnose_profile(self.home, "pi")},
            )

            claude = self.report("claude", {"CLAUDE_CONFIG_DIR": "~no-such-account/c"})
            self.assertEqual(claude["status"], "broken")
            self.assertEqual(
                [(i["code"], i["path"]) for i in claude["issues"]],
                [("config_error", "~no-such-account/c")],
            )
            with (
                self.scratch_environ(CLAUDE_CONFIG_DIR="~no-such-account/c"),
                patch.object(sys, "argv", ["doctor", "--json"]),
                patch.object(doctor.pathlib.Path, "home", return_value=self.home),
                patch.object(doctor.shutil, "which", return_value="host"),
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(doctor.main(), 1)
                hosts = json.loads(out.getvalue())["hosts"]
            self.assertEqual(set(hosts), {"claude", "hermes", "pi"})

    # --- old layout and remote pi sources ------------------------------------

    def test_old_layout_matches_path_components_not_a_prefix(self):
        worktree = self.skill(
            self.home / ".claude/skills/tiltrank-worktree/skills/tiltrank"
        )
        link = self.home / ".pi/agent/skills/tiltrank"
        link.parent.mkdir(parents=True)
        try:
            link.symlink_to(worktree, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.assertNotIn("old_link", self.codes(self.report("pi")))
        old = self.skill(self.home / ".claude/skills/tiltrank")
        link.unlink()
        link.symlink_to(old, target_is_directory=True)
        self.assertIn("old_link", self.codes(self.report("pi")))

    def test_copy_under_a_redirected_home_is_not_an_old_link(self):
        """A home reached through a link (Windows 8.3 TEMP, macOS /var) makes
        realpath differ from abspath for every entry; only the entry itself
        redirecting counts as a link."""
        real_home = self.home / "real"
        real_home.mkdir()
        try:
            (self.home / "alias").symlink_to(real_home, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.home = self.home / "alias"
        self.skill(self.home / ".claude/skills/tiltrank")
        self.assertNotIn("old_link", self.codes(self.report("claude")))
        link = self.home / ".pi/agent/skills/tiltrank"
        link.parent.mkdir(parents=True)
        link.symlink_to(self.home / ".claude/skills/tiltrank", target_is_directory=True)
        self.assertIn("old_link", self.codes(self.report("pi")))

    def test_standalone_skill_does_not_resolve_remote_pi_package(self):
        root = self.home / ".pi/agent"
        self.skill(root / "skills/tiltrank")
        (root / "settings.json").write_text(
            json.dumps({"packages": ["git:github.com/tomkabel/tiltrank"]}),
            encoding="utf-8",
        )
        result = self.report("pi")
        self.assertIn("source_unresolved", self.codes(result))
        self.assertEqual(result["status"], "broken")
        self.assertEqual(
            [c["path"] for c in result["candidates"]], [str(root / "skills/tiltrank")]
        )
        self.assertTrue(
            all(f["matches"] for f in result["candidates"][0]["files"].values())
        )

    # --- pi object-form package filters ---------------------------------------

    def pi_package(self, **filters):
        package = self.home / "pkg"
        if not package.exists():
            self.skill(package / "skills/tiltrank")
            (package / "package.json").write_text(
                '{"name":"tiltrank"}', encoding="utf-8"
            )
            (package / "extensions").mkdir()
            (package / "extensions/tiltrank.ts").touch()
        settings = self.home / ".pi/agent/settings.json"
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(
            json.dumps({"packages": [{"source": str(package), **filters}]}),
            encoding="utf-8",
        )
        report = self.report("pi")
        skill = str(package / "skills/tiltrank")
        return report, skill in [c["path"] for c in report["candidates"]]

    def test_pi_object_form_filters_select_resources(self):
        report, has_skill = self.pi_package()
        self.assertTrue(has_skill)
        self.assertEqual(self.codes(report), set())
        for filters, skill_loads, extension_loads in (
            ({"skills": []}, False, True),
            ({"extensions": []}, True, False),
            ({"skills": [], "extensions": []}, False, False),
            ({"skills": ["skills/*"]}, True, True),
            ({"skills": ["tiltrank"]}, True, True),
            ({"skills": ["other"]}, False, True),
            ({"skills": ["!skills/tiltrank"]}, False, True),
            ({"skills": ["!**/tiltrank", "+skills/tiltrank"]}, True, True),
            (
                {"extensions": ["extensions/*.ts", "-extensions/tiltrank.ts"]},
                True,
                False,
            ),
            (
                {"extensions": ["!extensions/*.ts", "+./extensions/tiltrank.ts"]},
                True,
                True,
            ),
            ({"extensions": ["extensions/{a,tiltrank}.ts"]}, True, True),
        ):
            with self.subTest(filters=filters):
                report, has_skill = self.pi_package(**filters)
                codes = self.codes(report)
                self.assertEqual(has_skill, skill_loads)
                self.assertEqual("missing_skill" in codes, not skill_loads)
                self.assertEqual("missing_extension" in codes, not extension_loads)
        # A remote package whose skill is filtered out is not an unresolved
        # skill source: nothing would load the skill from it.
        settings = self.home / ".pi/agent/settings.json"
        settings.write_text(
            json.dumps({"packages": [{"source": "npm:tiltrank", "skills": []}]}),
            encoding="utf-8",
        )
        codes = self.codes(self.report("pi"))
        self.assertNotIn("source_unresolved", codes)
        self.assertIn("missing_skill", codes)
        self.assertNotIn("missing_extension", codes)

    def test_pi_exact_entries_never_match_a_bare_file_name(self):
        # `+`/`-` name a path (package-relative or absolute), not a file name;
        # only globs may match the basename.
        for entry, loads in (
            ("-tiltrank.ts", True),
            ("-extensions/tiltrank.ts", False),
            ("-./extensions/tiltrank.ts", False),
        ):
            with self.subTest(entry=entry):
                report, _ = self.pi_package(extensions=[entry])
                self.assertEqual("missing_extension" in self.codes(report), not loads)
        absolute = str(self.home / "pkg/extensions/tiltrank.ts")
        report, _ = self.pi_package(extensions=["-" + absolute])
        self.assertIn("missing_extension", self.codes(report))
        # A glob still matches the basename, so `!tiltrank.ts` excludes it.
        report, _ = self.pi_package(extensions=["*.ts", "!tiltrank.ts"])
        self.assertIn("missing_extension", self.codes(report))
        # `+skill-name` is not an exact path either; the skill directory is.
        for entry, loads in (("+tiltrank", False), ("+skills/tiltrank", True)):
            with self.subTest(entry=entry):
                report, has_skill = self.pi_package(
                    autoload=False,
                    skills=[entry],
                    extensions=["+extensions/tiltrank.ts"],
                )
                self.assertEqual(has_skill, loads)

    def test_pi_autoload_false_loads_only_what_an_entry_enables(self):
        ext = "+extensions/tiltrank.ts"
        for filters, skill_loads, extension_loads in (
            ({}, False, False),
            ({"skills": [], "extensions": []}, False, False),
            ({"skills": ["skills/*"], "extensions": [ext]}, True, True),
            ({"skills": ["+skills/tiltrank"], "extensions": [ext]}, True, True),
            ({"skills": ["!skills/tiltrank"], "extensions": [ext]}, False, True),
            ({"skills": ["-skills/tiltrank"], "extensions": [ext]}, False, True),
            # Entries apply in order and the last match wins.
            (
                {"skills": ["skills/*", "-skills/tiltrank"], "extensions": [ext]},
                False,
                True,
            ),
            (
                {
                    "skills": ["-skills/tiltrank", "+skills/tiltrank"],
                    "extensions": [ext],
                },
                True,
                True,
            ),
            (
                {"skills": ["skills/*"], "extensions": ["extensions/*.ts", "!*.ts"]},
                True,
                False,
            ),
        ):
            with self.subTest(filters=filters):
                report, has_skill = self.pi_package(autoload=False, **filters)
                codes = self.codes(report)
                self.assertEqual(has_skill, skill_loads)
                self.assertEqual("missing_extension" in codes, not extension_loads)
        # Without autoload:false the same empty filter loads everything.
        report, has_skill = self.pi_package()
        self.assertTrue(has_skill)
        self.assertEqual(self.codes(report), set())
        # autoload:false on a remote package leaves nothing to resolve either.
        (self.home / ".pi/agent/settings.json").write_text(
            json.dumps({"packages": [{"source": "npm:tiltrank", "autoload": False}]}),
            encoding="utf-8",
        )
        codes = self.codes(self.report("pi"))
        self.assertNotIn("source_unresolved", codes)
        self.assertIn("missing_extension", codes)

    def test_invalid_pi_glob_is_a_config_error_not_a_crash(self):
        self.skill(self.home / "other-host/skills/tiltrank")
        for field in ("skills", "extensions"):
            with self.subTest(field=field):
                report, _ = self.pi_package(**{field: ["skills/[z-a]"]})
                issues = [i for i in report["issues"] if i["code"] == "config_error"]
                self.assertEqual(len(issues), 1)
                self.assertIn("[z-a]", issues[0]["recovery"])
        # Other hosts are still inspected and printed.
        self.skill(self.home / ".claude/skills/tiltrank")
        out = io.StringIO()
        with (
            patch.object(sys, "argv", ["doctor", "--host", "all", "--json"]),
            patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "USERPROFILE": str(self.home),
                    "CLAUDE_CONFIG_DIR": str(self.home / ".claude"),
                    "PI_CODING_AGENT_DIR": str(self.home / ".pi/agent"),
                    "HERMES_HOME": str(self.home / ".hermes"),
                },
            ),
            contextlib.redirect_stdout(out),
        ):
            doctor.main()
        self.assertEqual(
            set(json.loads(out.getvalue())["hosts"]), {"claude", "hermes", "pi"}
        )

    def test_pi_extension_file_must_exist_in_a_local_package(self):
        report, _ = self.pi_package()
        self.assertEqual(self.codes(report), set())
        (self.home / "pkg/extensions/tiltrank.ts").unlink()
        report, has_skill = self.pi_package()
        self.assertTrue(has_skill)
        self.assertIn("missing_extension", self.codes(report))

    def test_hermes_external_dir_listed_twice_is_one_discovery(self):
        external = self.skill(self.home / "external/tiltrank")
        root = self.home / ".hermes"
        root.mkdir()
        (root / "config.yaml").write_text(
            f"skills:\n  external_dirs:\n    - {external.parent}\n"
            f"    - {external.parent}/\n    - {external.parent}/../external\n",
            encoding="utf-8",
        )
        report = self.report("hermes")
        self.assertEqual(self.codes(report), set())
        self.assertEqual(len(report["candidates"]), 1)
        # The same skill reached through two different directories still is one.
        other = self.skill(self.home / "other/tiltrank")
        (root / "config.yaml").write_text(
            f"skills:\n  external_dirs: [{external.parent}, {other.parent}]\n",
            encoding="utf-8",
        )
        self.assertIn("duplicate_discovery", self.codes(self.report("hermes")))


if __name__ == "__main__":
    unittest.main()
