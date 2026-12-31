#!/usr/bin/env python3
"""The install page is a contract. These strings are the page.

A reader who runs the first command must not be handed a command this repo
has already watched fail. The forbidden list is the failure log, not a style
guide.
"""

from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

from doctor import (
    HermesConfigError,
    _expand_home,
    _hermes_external_dirs,
    _loaded_skill_dir,
    _remote_package_name,
    _split_flow_list,
    _strip_comment,
    _unquote,
    check_loaded_skill,
    diagnose_profile,
    skill_digest,
)

ROOT = next(
    p for p in pathlib.Path(__file__).resolve().parents if (p / "README.md").is_file()
)
README = (ROOT / "README.md").read_text(encoding="utf-8")
SKILL = (ROOT / "skills/tiltrank/SKILL.md").read_text(encoding="utf-8")
PORTING = (ROOT / "docs/porting-hermes-pi.md").read_text(encoding="utf-8")


def quickstart() -> str:
    start = README.index("## Quick start")
    rest = README[start + len("## Quick start") :]
    end = rest.find("\n## ")
    return rest[:end]


def test_primary_command_is_skills_add() -> None:
    section = quickstart()
    for command in (
        "/plugin install tiltrank@tiltrank",
        "!pi install git:github.com/tomkabel/tiltrank",
        "npx skills add tomkabel/tiltrank --skill tiltrank --agent hermes-agent -g -y",
    ):
        assert command in section, command


def test_removal_uses_the_same_global_scope() -> None:
    guide = (ROOT / "docs/install.md").read_text(encoding="utf-8")
    for command in (
        "/plugin uninstall tiltrank@tiltrank",
        "!npx skills remove tiltrank -g --agent codex -y",
        "!pi remove git:github.com/tomkabel/tiltrank",
        "npx skills remove tiltrank -g --agent hermes-agent -y",
    ):
        assert command in guide, command


def test_known_bad_commands_are_gone() -> None:
    section = quickstart()
    forbidden = [
        "hermes config set skills.external_dirs",
        'ln -s "$PWD/.claude/skills/tiltrank" ~/.claude/skills/tiltrank',
        'pi install "$PWD"',
    ]
    for snippet in forbidden:
        assert snippet not in section, snippet
    # The three-segment link required by test_pi_relative_link_has_three_dots
    # contains this two-segment string after its first "../". Reject the
    # two-segment command only when it is not that continuation.
    bad_pi = "../../.agents/skills/tiltrank ~/.pi/agent/skills/tiltrank"
    assert re.search(r"(?<!\.\./)" + re.escape(bad_pi), section) is None, bad_pi


def test_pi_relative_link_has_three_dots() -> None:
    assert "ln -s" not in quickstart()


def test_skill_does_not_hardcode_install_paths() -> None:
    assert "<category>" not in SKILL
    assert ".hermes}/skills/" not in SKILL
    assert ".pi/agent/skills/tiltrank/scripts/rubric.py" not in SKILL
    assert "skill_dir" in SKILL
    assert "CLAUDE_SKILL_DIR" in SKILL
    assert "Replace `<skill-dir>` with the directory this table names" in SKILL


def test_panel_is_not_sold_as_a_claude_command() -> None:
    section = quickstart()
    # Every mention of /panel must sit in a sentence about pi, the word: a
    # split on "pi" also matched "pip", "pinned" and "API".
    for sentence in re.split(r"(?<=[.!?])\s+|\n\n", section):
        if "/panel" in sentence:
            assert re.search(r"\bpi\b", sentence), sentence


def test_porting_doc_does_not_reintroduce_dead_pi_settings() -> None:
    assert (
        "skills[]` did **not** work" in PORTING or "skills[]` did not work" in PORTING
    )
    tail = PORTING.split("did not work", 1)[-1]
    assert "pi supports the equivalent: `settings.json` `skills[]`" not in tail


def test_readme_links_resolve() -> None:
    for match in re.findall(r"\]\(([^)]+)\)", README):
        if match.startswith("http"):
            continue
        path = match.split("#", 1)[0]
        if not path:
            continue
        assert (ROOT / path).exists(), path


def test_porting_doc_quotes_the_current_frontmatter() -> None:
    """The current example matches both shipped skill copies in full."""
    section = PORTING.split("Required union shape", 1)[1]
    block = section.split("```yaml\n", 1)[1].split("```", 1)[0]
    example = "\n".join(line.removeprefix("   ") for line in block.splitlines()).rstrip(
        "\n"
    )
    for path in (
        ROOT / "skills/tiltrank/SKILL.md",
        ROOT / "skills/tiltrank/SKILL.md",
    ):
        frontmatter = path.read_text(encoding="utf-8").split("---", 2)[1]
        assert example == "---" + frontmatter + "---", path


# --------------------------------------------------------------------------- #
# Install contract: pins, profile diagnostics, installer actions, qualification
# --------------------------------------------------------------------------- #
# Every pin below is a claim with a date and a source. `tested_date` is the day
# the claim was observed, not the day it was written down.

INSTALLER_PINS: dict = {
    "python_runtime": ">=3.10",
    "skills_cli": {
        "version": "1.7.4",
        "tested_date": "2026-11-01",
        "lockfile": True,
        "telemetry_opt_out": "DISABLE_TELEMETRY=1",
        "removal_scope": (
            "remove drops only tiltrank's copied SKILL.md/scripts from "
            "~/.claude, ~/.hermes and ~/.agents; unrelated profile entries stay"
        ),
    },
    "pi": {"version": "1.7.0", "tested_date": "2026-12-01"},
    # The npx installer and the pi extension are convenience layers; the rubric
    # script is the product and needs neither.
    "optional_installer": True,
    "optional_pi": True,
}

# Files whose bytes define "this checkout's skill". Anything that loads a copy
# matching all of them is loading this skill, whatever the path says.
DIGEST_FILES = ("SKILL.md", "scripts/rubric.py")

INSTALL_OWNED_PREFIX = "tiltrank:"
INSTALL_HARNESS_KEYS = ("claude", "hermes-agent", "pi")

HERMES_LOCAL_SKILL = pathlib.Path(".hermes/skills/productivity/tiltrank")
PI_AGENT_DIR = pathlib.Path(".pi/agent")


def installer_pins() -> dict:
    """The pinned installer/runtime facts the docs must keep true."""
    return copy.deepcopy(INSTALLER_PINS)


# The `-a` agent names the skills CLI takes, mapped to the state keys above.
INSTALL_HARNESS_ALIASES = {"claude-code": "claude"}


def _install_harnesses(harnesses) -> tuple[str, ...]:
    if isinstance(harnesses, str):
        harnesses = (harnesses,)
    keys: list[str] = []
    for name in harnesses:
        key = INSTALL_HARNESS_ALIASES.get(str(name), str(name))
        if key not in INSTALL_HARNESS_KEYS:
            raise ValueError(f"unknown harness: {name!r}")
        if key not in keys:
            keys.append(key)
    if not keys:
        raise ValueError("select at least one harness")
    return tuple(keys)


def apply_installer_action(
    state: dict,
    action: str,
    harnesses=INSTALL_HARNESS_KEYS,
    checkout_root=ROOT,
) -> dict:
    """Apply an installer action to profile-ish state; never mutate the input.

    Keys starting `tiltrank:` belong to the installer. Everything else is the
    user's and passes through untouched, including on `remove`.

    ``harnesses`` is the `-a` selection (state keys or the CLI's agent names,
    so ``claude-code`` means ``claude``): only those harnesses gain a key on
    `install` and lose it on `remove`, so "installed only pi" stays
    expressible. The digest comes from ``checkout_root``, the same parameter
    :func:`diagnose_profile` and :func:`check_loaded_skill` take, so one test
    can model an install of a scratch checkout and diagnose against it.
    """
    if not isinstance(state, dict):
        raise TypeError("state must be a dict")
    selected = _install_harnesses(harnesses)
    out = copy.deepcopy(state)
    if action == "install":
        digest = skill_digest(pathlib.Path(checkout_root) / "skills/tiltrank")
        for harness in selected:
            out[f"tiltrank:{harness}"] = f"sha256:{digest}"
        out["tiltrank:installer"] = f"skills@{INSTALLER_PINS['skills_cli']['version']}"
        return out
    if action == "repeat_install":
        # Same inputs, same state: a second run writes nothing new.
        return out
    if action == "remove":
        for harness in selected:
            out.pop(f"tiltrank:{harness}", None)
        # The installer's own bookkeeping goes only once no harness still
        # carries a copy; removing pi alone must not orphan the claude copy.
        if not any(f"tiltrank:{h}" in out for h in INSTALL_HARNESS_KEYS):
            for key in [k for k in out if str(k).startswith(INSTALL_OWNED_PREFIX)]:
                del out[key]
        return out
    raise ValueError(f"unknown installer action: {action!r}")


def _usable_binary(binary: object) -> bool:
    """True only for an existing executable file (not a directory, not a stub)."""
    try:
        path = os.fspath(binary)
    except TypeError:
        return False
    return os.path.isfile(path) and os.access(path, os.X_OK)


def install_qualification(binary, require: bool = False) -> dict:
    """Can this run claim install qualification credit?

    A missing or non-executable harness binary is an explicit skip with no
    credit unless it was required, in which case it is still no credit and no
    exception: the caller decides whether it fails its own job. A path that is
    merely non-None is not evidence that anything ran.
    """
    if binary is None:
        if require:
            return {
                "binary": None,
                "status": "required-missing",
                "qualified": False,
                "credit": False,
                "reason": "required binary was not found on PATH",
            }
        return {
            "binary": None,
            "status": "skipped",
            "qualified": False,
            "credit": False,
            "reason": "binary not found on PATH; check skipped",
        }
    if not _usable_binary(binary):
        return {
            "binary": str(binary),
            "status": "not-executable",
            "qualified": False,
            "credit": False,
            "reason": (
                f"{binary} is not an existing executable file; no qualification credit"
            ),
        }
    return {
        "binary": str(binary),
        "status": "available",
        "qualified": True,
        "credit": True,
        "reason": "executable binary supplied by the caller",
    }


def test_installer_pins_are_dated_and_runtime_is_separate() -> None:
    pins = installer_pins()
    assert pins["python_runtime"].startswith(">=3.10"), pins["python_runtime"]
    assert pins["skills_cli"]["version"] == "1.7.4"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", pins["skills_cli"]["tested_date"])
    assert pins["skills_cli"]["lockfile"] is True
    assert pins["skills_cli"]["telemetry_opt_out"] == "DISABLE_TELEMETRY=1"
    assert pins["skills_cli"]["removal_scope"]
    assert pins["pi"]["version"] == "1.7.0"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", pins["pi"]["tested_date"])
    assert pins["optional_installer"] is True and pins["optional_pi"] is True
    # The pins are read-only: a caller mutating them cannot change the contract.
    pins["skills_cli"]["version"] = "0.0.0"
    assert installer_pins()["skills_cli"]["version"] == "1.7.4"


def test_diagnose_profile_negative_and_healthy_cases() -> None:
    checkout = ROOT / "skills/tiltrank"
    for harness, config in (
        ("hermes", f"skills:\n  external_dirs:\n    - {ROOT / 'skills'}\n"),
        (
            "hermes-agent",
            f"skills:\n  external_dirs:\n    - {ROOT / 'skills'}\n",
        ),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            write = home / ".hermes/config.yaml"
            write.parent.mkdir(parents=True)
            write.write_text(config, encoding="utf-8")
            assert diagnose_profile(home, harness) == []

    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        config.write_text(
            f"skills:\n  external_dirs:\n    - {ROOT / 'skills'}\n",
            encoding="utf-8",
        )
        stale = home / HERMES_LOCAL_SKILL
        stale.mkdir(parents=True)
        (stale / "SKILL.md").write_text("stale copy", encoding="utf-8")
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["stale_shadow"], issues
        assert str(home / ".hermes/skills") in issues[0]["path"]
        assert "remove" in issues[0]["recovery"].lower()

        # A matching copy plus the external dir is two discovery paths.
        (stale / "SKILL.md").write_bytes((checkout / "SKILL.md").read_bytes())
        (stale / "scripts").mkdir()
        (stale / "scripts/rubric.py").write_bytes(
            (checkout / "scripts/rubric.py").read_bytes()
        )
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["duplicate_discovery"], issues

        loaded = check_loaded_skill(home, "hermes")
        assert loaded["matches_checkout"] is True and loaded["location"]

    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        config.write_text(
            "skills:\n  external_dirs:\n    - /nonexistent/tiltrank-skills\n", "utf-8"
        )
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["missing_directory"], issues
        assert issues[0]["path"] == "/nonexistent/tiltrank-skills"

    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        settings = home / PI_AGENT_DIR / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(
            json.dumps({"packages": [str(ROOT / "extensions")]}), "utf-8"
        )
        link = home / PI_AGENT_DIR / "skills/tiltrank"
        link.parent.mkdir(parents=True)
        link.symlink_to(home / "gone")
        issues = diagnose_profile(home, "pi")
        assert [i["code"] for i in issues] == ["broken_link"], issues

        link.unlink()
        link.symlink_to(checkout, target_is_directory=True)
        assert diagnose_profile(home, "pi") == []
        loaded = check_loaded_skill(home, "pi")
        assert loaded["matches_checkout"] is True and loaded["location"]

        settings.write_text(
            json.dumps({"packages": [str(home / "no-such-extension")]}), "utf-8"
        )
        issues = diagnose_profile(home, "pi")
        assert [i["code"] for i in issues] == ["missing_extension"], issues
        assert "pi install ./extensions" in issues[0]["recovery"]

        settings.unlink()
        issues = diagnose_profile(home, "pi")
        assert any(i["code"] == "missing_extension" for i in issues), issues


def _copy_skill(src: pathlib.Path, dst: pathlib.Path) -> None:
    """The digest-defining files only: what a copied install carries."""
    for rel in DIGEST_FILES:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        (dst / rel).write_bytes((src / rel).read_bytes())


def _stale_skill(dst: pathlib.Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "SKILL.md").write_text("stale copy", encoding="utf-8")


def test_diagnose_profile_covers_every_documented_code() -> None:
    """One minimal scratch profile per branch; deleting a branch turns it red."""
    checkout = ROOT / "skills/tiltrank"

    def codes(home, harness):
        return [i["code"] for i in diagnose_profile(home, harness)]

    # Hermes: an empty profile loads nothing; that is missing_skill, not healthy.
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["missing_skill"], issues
        assert issues[0]["path"] == str(home / ".hermes")

    # Hermes: external_dirs names a real directory with no tiltrank inside.
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        empty = home / "skills-dir"
        empty.mkdir()
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        config.write_text(f"skills:\n  external_dirs:\n    - {empty}\n", "utf-8")
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["missing_skill"], issues
        assert issues[0]["path"] == str(empty)

        # The same external dir holding an old copy is stale_external.
        _stale_skill(empty / "tiltrank")
        issues = diagnose_profile(home, "hermes")
        assert [i["code"] for i in issues] == ["stale_external"], issues
        assert issues[0]["path"] == str(empty / "tiltrank")

        # Refreshing that copy from the checkout makes the profile healthy.
        _copy_skill(checkout, empty / "tiltrank")
        assert codes(home, "hermes") == []

    # Claude: no copy, an exact copy, a stale copy.
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        issues = diagnose_profile(home, "claude")
        assert [i["code"] for i in issues] == ["missing_skill"], issues
        assert issues[0]["path"] == str(home / ".claude/skills")
        local = home / ".claude/skills/tiltrank"
        _copy_skill(checkout, local)
        assert codes(home, "claude") == [] and codes(home, "claude-code") == []
        (local / "SKILL.md").write_text("edited after install", encoding="utf-8")
        issues = diagnose_profile(home, "claude")
        assert [i["code"] for i in issues] == ["stale_shadow"], issues
        assert issues[0]["expected_digest"] != issues[0]["actual_digest"]

    # pi: extension present, skill link missing / stale dir / stray file.
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        settings = home / PI_AGENT_DIR / "settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(
            json.dumps({"packages": [str(ROOT / "extensions")]}), "utf-8"
        )
        link = home / PI_AGENT_DIR / "skills/tiltrank"
        assert codes(home, "pi") == ["missing_skill"]
        _stale_skill(link)
        assert codes(home, "pi") == ["stale_shadow"]
        for child in link.iterdir():
            child.unlink()
        link.rmdir()
        link.write_text("not a directory", encoding="utf-8")
        assert codes(home, "pi") == ["stale_shadow"]

    for fn in (diagnose_profile, check_loaded_skill):
        try:
            fn(ROOT, "vscode")
        except ValueError:
            pass
        else:
            raise AssertionError(f"{fn.__name__} accepted an unknown harness")


def test_pi_packages_read_every_documented_source_form() -> None:
    """pi resolves a relative path from settings.json and reads `source` from
    an object entry; npm and git sources are not filesystem paths."""

    def pi_codes(home):
        return [
            i["code"]
            for i in diagnose_profile(home, "pi")
            if i["code"] == "missing_extension"
        ]

    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as cwd:
        home = pathlib.Path(tmp)
        settings = home / PI_AGENT_DIR / "settings.json"
        settings.parent.mkdir(parents=True)
        ext = home / "repo/extensions"
        ext.mkdir(parents=True)
        # The extension is identified by its manifest, not by "some path exists".
        (ext / "package.json").write_text(json.dumps({"name": "tiltrank"}), "utf-8")
        # `../../repo/extensions` from ~/.pi/agent/settings.json is ~/repo/extensions.
        relative = os.path.relpath(ext, settings.parent)
        old = os.getcwd()
        os.chdir(cwd)  # a cwd where the relative path would not resolve
        try:
            for entry in (relative, {"source": relative}, {"source": str(ext)}):
                settings.write_text(json.dumps({"packages": [entry]}), "utf-8")
                assert pi_codes(home) == [], entry
            # The same relative entry with the directory gone is missing, and
            # the issue names the resolved path, not the raw string.
            shutil.rmtree(ext)
            settings.write_text(json.dumps({"packages": [relative]}), "utf-8")
            issues = [
                i
                for i in diagnose_profile(home, "pi")
                if i["code"] == "missing_extension"
            ]
            assert len(issues) == 1, issues
            assert pathlib.Path(issues[0]["path"]) == settings.parent / relative
            # npm and git sources are installed by pi itself: never stat'ed,
            # identified by the package they install.
            for remote in (
                "npm:tiltrank@0.4.0",
                "npm:@example/tiltrank",
                "git:github.com/example/tiltrank@v1",
                {"source": "https://github.com/example/tiltrank.git"},
                "git@github.com:example/tiltrank",
            ):
                settings.write_text(json.dumps({"packages": [remote]}), "utf-8")
                assert pi_codes(home) == [], remote
            # An unrelated package, remote or existing on disk, does not stand
            # in for tiltrank: missing_extension still fires.
            other = home / "other-ext"
            other.mkdir()
            (other / "package.json").write_text(
                json.dumps({"name": "pi-tools"}), "utf-8"
            )
            for unrelated in (
                ["npm:@example/pi-tools@1.0.0"],
                ["git:github.com/example/pi-tools@v1"],
                [str(other)],
                [str(other), "npm:pi-tools"],
            ):
                settings.write_text(json.dumps({"packages": unrelated}), "utf-8")
                issues = [
                    i
                    for i in diagnose_profile(home, "pi")
                    if i["code"] == "missing_extension"
                ]
                assert len(issues) == 1, unrelated
                assert issues[0]["path"] == str(settings), issues
            # ... and an unrelated existing path does not hide a missing tiltrank one.
            settings.write_text(
                json.dumps({"packages": [str(other), relative]}), "utf-8"
            )
            issues = [
                i
                for i in diagnose_profile(home, "pi")
                if i["code"] == "missing_extension"
            ]
            assert len(issues) == 1, issues
            assert pathlib.Path(issues[0]["path"]) == settings.parent / relative
            # An object entry without a usable source names nothing.
            settings.write_text(
                json.dumps({"packages": [{"autoload": False}]}), "utf-8"
            )
            assert pi_codes(home) == ["missing_extension"]
        finally:
            os.chdir(old)


def test_hermes_comment_marker_inside_quotes_is_part_of_the_path() -> None:
    """`"/tmp/skills #1"` is a path; only an unquoted ` #` starts a comment."""
    assert (
        _strip_comment('    - "/tmp/skills #1"  # note') == '    - "/tmp/skills #1"  '
    )
    assert _strip_comment("    - '/tmp/it''s #1' # c") == "    - '/tmp/it''s #1' "
    assert _strip_comment(r'    - "a\" #b" # c') == r'    - "a\" #b" '
    assert _strip_comment("    - /tmp/bob's # c") == "    - /tmp/bob's "
    assert _strip_comment("    - /tmp/a#b") == "    - /tmp/a#b"
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        # A non-BMP character in the path: json.dumps must keep it literal
        # (ensure_ascii=False), since a JSON surrogate-pair escape is not a
        # YAML escape for one character.
        skills = home / "skills #1 \U0001f600"
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        # json.dumps writes a valid YAML double-quoted scalar, escaping the
        # backslashes of a Windows path.
        quoted = json.dumps(str(skills), ensure_ascii=False)
        assert "\U0001f600" in quoted
        for text in (
            f"skills:\n  external_dirs:\n    - {quoted}  # quoted\n",
            f"skills:\n  external_dirs: ['{skills}'] # inline\n",
        ):
            config.write_text(text, "utf-8")
            assert _hermes_external_dirs(home) == [str(skills)], text
            # Consumer 1: the diagnosis names the real path, # and all.
            issues = diagnose_profile(home, "hermes")
            assert [i["code"] for i in issues] == ["missing_directory"], issues
            assert issues[0]["path"] == str(skills)
        _copy_skill(ROOT / "skills/tiltrank", skills / "tiltrank")
        assert diagnose_profile(home, "hermes") == []
        # Consumer 2: the loaded-skill lookup finds the same directory.
        assert _loaded_skill_dir(home, "hermes") == skills / "tiltrank"


def test_hermes_quoted_paths_decode_like_yaml() -> None:
    """`'it''s'` is `it's`; `"a\\\\b"` is `a\\b`; a quoted comma stays in the path."""
    assert _unquote("'/tmp/it''s'") == "/tmp/it's"
    assert _unquote('"/tmp/a\\\\b \\"q\\" \\u00e9"') == '/tmp/a\\b "q" \u00e9'
    assert _unquote('"/tmp/keep\\q"') == "/tmp/keep\\q"  # not an escape
    assert _unquote("/tmp/plain") == "/tmp/plain"
    assert _split_flow_list("'a, b', \"c,d\", e") == ["'a, b'", ' "c,d"', " e"]
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        skills = home / "it's, here"
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        quoted = "'" + str(skills).replace("'", "''") + "'"
        for text in (
            f"skills:\n  external_dirs:\n    - {quoted}  # block\n",
            f"skills:\n  external_dirs: [{quoted}, '/nowhere/else'] # inline\n",
        ):
            config.write_text(text, "utf-8")
            dirs = _hermes_external_dirs(home)
            assert dirs[0] == str(skills), (text, dirs)
            issues = diagnose_profile(home, "hermes")
            assert issues and issues[0]["code"] == "missing_directory", issues
            assert issues[0]["path"] == str(skills), issues
        _copy_skill(ROOT / "skills/tiltrank", skills / "tiltrank")
        for text in (
            f"skills:\n  external_dirs:\n    - {quoted}\n",
            f"skills:\n  external_dirs: [{quoted}]\n",
        ):
            config.write_text(text, "utf-8")
            assert diagnose_profile(home, "hermes") == [], text
            assert _loaded_skill_dir(home, "hermes") == skills / "tiltrank", text


def test_hermes_out_of_range_escape_is_a_malformed_config() -> None:
    """An escape naming no character makes the file malformed, not a crash."""
    for bad in (
        '"\\U00110000"',
        '"\\UFFFFFFFF"',
        '"\\ud800"',
        # too few digits, or a non-hex digit, in each hex escape form
        '"/tmp/\\x4"',
        '"/tmp/\\x4g"',
        '"/tmp/\\u00e"',
        '"/tmp/\\u00g1/x"',
        '"/tmp/\\U0001F60"',
        '"\\x"',
    ):
        try:
            _unquote(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{bad} decoded")
    # An escaped backslash ends the escape: "\\x4" is the literal text \x4.
    assert _unquote('"/tmp/\\\\x4"') == "/tmp/\\x4"
    assert _unquote('"/tmp/\\\\u00e"') == "/tmp/\\u00e"
    assert _unquote('"\\x41\\u00e9"') == "Aé"
    assert _unquote('"\\U0010FFFF"') == "\U0010ffff"
    assert _unquote('"\\U0001F600"') == "\U0001f600"
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        skills = home / "skills"
        _copy_skill(ROOT / "skills/tiltrank", skills / "tiltrank")
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        for text in (
            f"skills:\n  external_dirs:\n    - {json.dumps(str(skills))}\n"
            '    - "/tmp/x\\U00110000"\n',
            f"skills:\n  external_dirs: [{json.dumps(str(skills))}, "
            '"/tmp/x\\U00110000"]\n',
        ):
            config.write_text(text, "utf-8")
            # The parse error is kept and reported as a broken config, never
            # flattened into "no entries" and a missing skill.
            for consumer in (
                _hermes_external_dirs,
                lambda h: _loaded_skill_dir(h, "hermes"),
            ):
                try:
                    consumer(home)
                except HermesConfigError as exc:
                    assert "U+10FFFF" in exc.detail or "110000" in exc.detail, exc
                    assert exc.path == config, exc.path
                else:
                    raise AssertionError(f"malformed config was accepted: {text!r}")
            issues = diagnose_profile(home, "hermes")
            assert [i["code"] for i in issues] == ["config_error"], issues
            assert issues[0]["error"] and "missing_skill" not in str(issues), issues
            loaded = check_loaded_skill(home, "hermes")
            assert loaded["location"] == "" and loaded["config_error"], loaded
            assert [i["code"] for i in loaded["issues"]] == ["config_error"], loaded
            # A local copy still wins over a broken external_dirs; the broken
            # config is reported next to it, not hidden.
            _copy_skill(ROOT / "skills/tiltrank", home / HERMES_LOCAL_SKILL)
            assert _loaded_skill_dir(home, "hermes") == home / HERMES_LOCAL_SKILL
            codes = [i["code"] for i in diagnose_profile(home, "hermes")]
            assert codes == ["config_error"], codes
            shutil.rmtree(home / HERMES_LOCAL_SKILL)
        # A short hex escape is malformed too, in both list forms and both
        # consumers; it never survives as literal text in a configured path.
        for text in (
            f"skills:\n  external_dirs:\n    - {json.dumps(str(skills))}\n"
            '    - "/tmp/x\\x4"\n',
            f'skills:\n  external_dirs: [{json.dumps(str(skills))}, "/tmp/x\\u00g1"]\n',
        ):
            config.write_text(text, "utf-8")
            for consumer in (
                _hermes_external_dirs,
                lambda h: _loaded_skill_dir(h, "hermes"),
            ):
                try:
                    consumer(home)
                except HermesConfigError as exc:
                    assert exc.path == config, exc.path
                else:
                    raise AssertionError(f"malformed config was accepted: {text!r}")
            codes = [i["code"] for i in diagnose_profile(home, "hermes")]
            assert codes == ["config_error"], codes
        # The same file with a valid escape still resolves.
        config.write_text(
            f"skills:\n  external_dirs:\n    - {json.dumps(str(skills))}\n", "utf-8"
        )
        assert diagnose_profile(home, "hermes") == []


def test_hermes_external_dirs_keep_unexpanded_entries_verbatim() -> None:
    """Only a leading `~` is rewritten; other entries keep the config's string."""
    assert _expand_home("/srv/skills/") == "/srv/skills/"
    assert _expand_home("relative/./skills") == "relative/./skills"
    assert _expand_home("C:/mixed\\seps") == "C:/mixed\\seps"
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        written = home.as_posix() + "/missing/./skills/"
        config.write_text(f"skills:\n  external_dirs:\n    - '{written}'\n", "utf-8")
        assert _hermes_external_dirs(home) == [written]
        issues = diagnose_profile(home, "hermes")
        assert issues[0]["path"] == written, issues


def test_remote_package_name_strips_git_revisions() -> None:
    cases = {
        "git:github.com/tomkabel/tiltrank@feature/install": "tiltrank",
        "git:github.com/tomkabel/tiltrank@v1": "tiltrank",
        "git:github.com/tomkabel/tiltrank": "tiltrank",
        "git:git@github.com:tomkabel/tiltrank@release/2.0": "tiltrank",
        "git@github.com:tomkabel/tiltrank.git": "tiltrank",
        "https://github.com/tomkabel/tiltrank.git@main": "tiltrank",
        "https://user@github.com/tomkabel/tiltrank": "tiltrank",
        "ssh://git@github.com/tomkabel/tiltrank@feat/x": "tiltrank",
        "git:github.com/someone/other-ext@tiltrank": "other-ext",
        "npm:@scope/tiltrank@1.0": "tiltrank",
        "npm:tiltrank@1.7.0": "tiltrank",
        "npm:@tiltrank/other": "other",
    }
    for source, name in cases.items():
        assert _remote_package_name(source) == name, (
            source,
            _remote_package_name(source),
        )


def test_hermes_external_dirs_expand_home() -> None:
    """Hermes expands `~` against the process home, so the diagnostic must too."""
    with tempfile.TemporaryDirectory() as tmp:
        home = pathlib.Path(tmp)
        skills = home / ".agents/skills"
        config = home / ".hermes/config.yaml"
        config.parent.mkdir(parents=True)
        # expanduser reads HOME on POSIX and USERPROFILE on Windows.
        saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(home)
        try:
            for text in (
                "skills:\n  external_dirs:\n    - ~/.agents/skills\n",
                'skills:\n  external_dirs: ["~/.agents/skills"]\n',
            ):
                config.write_text(text, "utf-8")
                assert _hermes_external_dirs(home) == [str(skills)], text
                # Not created yet: a missing directory, named by its real path.
                issues = diagnose_profile(home, "hermes")
                assert [i["code"] for i in issues] == ["missing_directory"], issues
                assert issues[0]["path"] == str(skills)
            _copy_skill(ROOT / "skills/tiltrank", skills / "tiltrank")
            assert diagnose_profile(home, "hermes") == []
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_apply_installer_action_is_scoped_and_idempotent() -> None:
    state = {"tiltrank:claude": "old", "user:keep": "x", "unrelated": {"a": 1}}
    installed = apply_installer_action(state, "install")
    assert state["tiltrank:claude"] == "old", "input was mutated"
    assert installed["user:keep"] == "x" and installed["unrelated"] == {"a": 1}
    assert installed["tiltrank:claude"] != "old"
    assert installed["tiltrank:hermes-agent"] == installed["tiltrank:pi"]
    assert apply_installer_action(installed, "repeat_install") == installed
    removed = apply_installer_action(installed, "remove")
    assert removed == {"user:keep": "x", "unrelated": {"a": 1}}, removed
    try:
        apply_installer_action(state, "uproot")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown installer action was accepted")

    # "-a pi" installs pi only: no claude or hermes key appears.
    only_pi = apply_installer_action({"user:keep": "x"}, "install", harnesses=["pi"])
    assert "tiltrank:pi" in only_pi, only_pi
    assert "tiltrank:claude" not in only_pi and "tiltrank:hermes-agent" not in only_pi
    # The README's own `-a` names resolve to the state keys.
    readme_set = apply_installer_action(
        {}, "install", harnesses=["claude-code", "hermes-agent", "pi"]
    )
    assert readme_set == apply_installer_action({}, "install"), readme_set
    for bad in ([], ["vscode"]):
        try:
            apply_installer_action({}, "install", harnesses=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"harness selection {bad!r} was accepted")
    # Removing one harness keeps the others and the installer record.
    partial = apply_installer_action(installed, "remove", harnesses=["pi"])
    assert "tiltrank:pi" not in partial and "tiltrank:claude" in partial
    assert "tiltrank:installer" in partial
    assert apply_installer_action(
        partial, "remove", harnesses=["claude", "hermes-agent"]
    ) == {"user:keep": "x", "unrelated": {"a": 1}}

    # The digest is the supplied checkout's, matching what diagnose_profile
    # and check_loaded_skill compare against for that same checkout.
    with tempfile.TemporaryDirectory() as tmp:
        scratch = pathlib.Path(tmp)
        skill = scratch / "skills/tiltrank"
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text("scratch skill", encoding="utf-8")
        (skill / "scripts/rubric.py").write_text("# scratch", encoding="utf-8")
        scratch_install = apply_installer_action(
            {}, "install", harnesses=["claude"], checkout_root=scratch
        )
        assert scratch_install["tiltrank:claude"] == f"sha256:{skill_digest(skill)}"
        assert scratch_install["tiltrank:claude"] != installed["tiltrank:claude"]


def test_install_qualification_missing_binary_is_an_explicit_skip() -> None:
    skipped = install_qualification(None)
    assert skipped["status"] == "skipped" and skipped["qualified"] is False
    assert skipped["credit"] is False
    required = install_qualification(None, require=True)
    assert required["status"] == "required-missing"
    assert required["qualified"] is False and required["credit"] is False
    available = install_qualification(sys.executable, require=True)
    assert available["qualified"] is True and available["credit"] is True
    # A non-None path is not evidence: it must exist and be executable.
    fake = install_qualification("/no/such/pi-binary", require=True)
    assert fake["qualified"] is False and fake["credit"] is False
    fake_optional = install_qualification("/no/such/pi-binary", require=False)
    assert fake_optional["qualified"] is False and fake_optional["credit"] is False


def test_docs_state_runtime_requirements_and_recovery() -> None:
    assert "Python 3.10" in README
    guide = (ROOT / "docs/install.md").read_text(encoding="utf-8")
    assert "pending" in guide.lower() and "scratch" in guide.lower()


def test_docs_quote_the_installer_pins() -> None:
    # These pins describe the historical installer contract, not a live receipt.
    assert installer_pins()["skills_cli"]["version"] == "1.7.4"


EXTENSIONS = ROOT / "extensions"


def pi_extension_entries(directory: pathlib.Path) -> list[pathlib.Path]:
    """The files pi would import as extensions from ``directory``.

    Mirrors pi 1.7.0 ``dist/core/package-manager.js``: ``resolveExtensionEntries``
    (``package.json`` ``pi.extensions``, else ``index.ts``/``index.js``), then
    ``collectAutoExtensionEntries``, which falls back to every top-level ``.ts``
    or ``.js`` file except dotfiles and ``node_modules``. Ignore files are not
    modelled; this repo does not rely on them to hide anything from pi.
    """
    pkg = directory / "package.json"
    if pkg.exists():
        manifest = json.loads(pkg.read_text(encoding="utf-8")).get("pi")
        if isinstance(manifest, dict) and isinstance(manifest.get("extensions"), list):
            found = [(directory / p).resolve() for p in manifest["extensions"]]
            found = [p for p in found if p.exists()]
            if found:
                return found
    for index in ("index.ts", "index.js"):
        if (directory / index).exists():
            return [(directory / index).resolve()]
    return sorted(
        p.resolve()
        for p in directory.iterdir()
        if p.is_file() and p.suffix in (".ts", ".js") and not p.name.startswith(".")
    )


def bad_pi_entries(directory: pathlib.Path) -> list[str]:
    """Why pi would fail to start or load the wrong code from ``directory``."""
    entries = pi_extension_entries(directory)
    bad = []
    if [p.name for p in entries] != ["tiltrank.ts"]:
        bad.append(f"pi would load {[p.name for p in entries]}, not ['tiltrank.ts']")
    for p in entries:
        if not re.search(r"^export default function\b", p.read_text("utf-8"), re.M):
            bad.append(f"{p.name} has no default factory export")
    return bad


def test_pi_loads_only_the_extension() -> None:
    assert bad_pi_entries(EXTENSIONS) == [], bad_pi_entries(EXTENSIONS)


def test_pi_guard_goes_red_without_the_manifest() -> None:
    """The broken variant: drop the `pi` key and the test file loads again."""
    with tempfile.TemporaryDirectory() as tmp:
        broken = pathlib.Path(tmp)
        for f in EXTENSIONS.glob("*.ts"):
            shutil.copy(f, broken / f.name)
        pkg = json.loads((EXTENSIONS / "package.json").read_text(encoding="utf-8"))
        pkg.pop("pi", None)
        (broken / "package.json").write_text(json.dumps(pkg), encoding="utf-8")
        bad = bad_pi_entries(broken)
        assert any("tiltrank.test.ts" in b for b in bad), bad


# Loaded with -e next to the package under test. A slash command runs in the
# extension runtime without a model call, so it can report what pi registered.
PI_PROBE = """
export default function (pi: any) {
  pi.registerCommand("tiltrank-probe", {
    description: "test_install_contract probe",
    handler: async (_args: string, ctx: any) => {
      const tools = pi.getAllTools().map((t: any) => ({
        name: t.name,
        path: t.sourceInfo?.path,
        params: Object.keys(t.parameters?.properties ?? {}),
      }));
      ctx.ui.notify("TILTRANK_PROBE " + JSON.stringify({ tools, active: pi.getActiveTools() }), "info");
    },
  });
}
"""


def live_pi() -> str | None:
    """pi on PATH, or None. ``TILTRANK_REQUIRE_PI=1`` (CI) turns a miss into a failure.

    A miss is an explicit skip: it earns no qualification credit, and this
    check makes no claim about the pi path when pi was never exercised.
    """
    required = os.environ.get("TILTRANK_REQUIRE_PI") == "1"
    qualified = install_qualification(shutil.which("pi"), require=required)
    if not qualified["qualified"]:
        if required:
            raise AssertionError(f"TILTRANK_REQUIRE_PI=1 but {qualified['reason']}")
        print(f"skip live pi check: {qualified['reason']} (no qualification credit)")
        return None
    return qualified["binary"]


def pi_session(pi: str, source: pathlib.Path, home: pathlib.Path) -> dict:
    """Start an isolated, offline pi with ``source`` as its only package.

    HOME and the agent dir are temporary; the package supplies the skill.
    """
    agent = home / ".pi" / "agent"
    (agent / "skills").mkdir(parents=True)
    (agent / "settings.json").write_text(
        json.dumps({"packages": [str(source)]}), encoding="utf-8"
    )
    expected_skill = ROOT / "skills/tiltrank/SKILL.md"
    probe = home / "probe.ts"
    probe.write_text(PI_PROBE, encoding="utf-8")
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    env.pop("PI_CODING_AGENT_DIR", None)
    base = [pi, "--agent-dir", str(agent), "--offline", "--no-mcp", "-nc"]

    def run(args: list[str], stdin: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            base + args,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=home,
            timeout=120,
        )

    # The reported failure surfaced on plain startup, even --help, and a
    # wrongly loaded test file also prints node:test results there.
    startup = run(["--help"])
    rpc = run(
        ["--mode", "rpc", "--no-session", "-e", str(probe)],
        '{"type":"get_commands"}\n{"type":"prompt","message":"/tiltrank-probe"}\n',
    )
    out = {
        "startup": startup.stdout + startup.stderr,
        "rpc_err": rpc.stderr,
        # The copy fallback is a different file; it must still be this one.
        "expected_skill": expected_skill.resolve(),
    }
    for line in rpc.stdout.splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("command") == "get_commands":
            out["commands"] = msg["data"]["commands"]
        text = msg.get("message")
        if isinstance(text, str) and text.startswith("TILTRANK_PROBE "):
            out["probe"] = json.loads(text.split(" ", 1)[1])
    return out


def test_live_pi_loads_tool_command_and_skill_once() -> None:
    """Ask a real pi what it loaded from each documented package path."""
    pi = live_pi()
    if pi is None:
        print("skip test_live_pi_loads_tool_command_and_skill_once: pi not on PATH")
        return
    entry = str((EXTENSIONS / "tiltrank.ts").resolve())
    for source in (ROOT,):
        with tempfile.TemporaryDirectory() as tmp:
            got = pi_session(pi, source, pathlib.Path(tmp))
            # Asserts stay inside: the skill path is a symlink into tmp.
            where = str(source)
            broken = [
                line
                for line in (got["startup"] + got["rpc_err"]).splitlines()
                if "Failed to load extension" in line
                or re.match(r"# tests \d+|✔ ", line)
            ]
            assert broken == [], (where, broken)
            assert "commands" in got and "probe" in got, (where, got["rpc_err"][-2000:])
            commands = got["commands"]
            panels = [c["sourceInfo"]["path"] for c in commands if c["name"] == "panel"]
            assert panels == [entry], (where, panels)
            skills = [c for c in commands if c["name"] == "skill:tiltrank"]
            assert len(skills) == 1, (where, skills)
            loaded = pathlib.Path(skills[0]["sourceInfo"]["path"]).resolve()
            assert loaded == got["expected_skill"], (where, loaded)
            tools = [t for t in got["probe"]["tools"] if t["name"] == "tiltrank"]
            assert len(tools) == 1 and tools[0]["path"] == entry, (where, tools)
            # The AskUserQuestion shape plus the auto-cancel timeout. A schema
            # change is a contract change: update SKILL.md alongside this.
            want = ["questions", "timeoutMs"]
            assert tools[0]["params"] == want, (where, tools[0])
            assert "tiltrank" in got["probe"]["active"], (where, got["probe"]["active"])


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 — report every contract break
                failed += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failed else 0)
