#!/usr/bin/env python3
"""The install page is a contract. These strings are the page.

A reader who runs the first command must not be handed a command this repo
has already watched fail. The forbidden list is the failure log, not a style
guide.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[4]
README = (ROOT / "README.md").read_text(encoding="utf-8")
SKILL = (ROOT / ".claude/skills/tiltrank/SKILL.md").read_text(encoding="utf-8")
PORTING = (ROOT / "docs/porting-hermes-pi.md").read_text(encoding="utf-8")


def quickstart() -> str:
    start = README.index("## Quick start")
    rest = README[start + len("## Quick start") :]
    end = rest.find("\n## ")
    return rest[:end]


def test_primary_command_is_skills_add() -> None:
    section = quickstart()
    # The whole command, not its fragments: `"-g" in section` matched any
    # word containing -g anywhere in the section.
    install = "npx skills add tomkabel/tiltrank --skill tiltrank -g -a claude-code hermes-agent pi --copy -y"
    assert re.search(r"^" + re.escape(install) + r"$", section, re.M), install
    assert section.index("npx skills add") < section.index("git clone")


def test_removal_uses_the_same_global_scope() -> None:
    section = quickstart()
    remove = "npx skills remove tiltrank -g -a claude-code hermes-agent pi -y"
    pinned = (
        "npx skills@1.7.4 add tomkabel/tiltrank --skill tiltrank "
        "-g -a claude-code hermes-agent pi --copy -y"
    )
    assert remove in section
    assert pinned in section
    assert section.index("npx skills add") < section.index(remove)
    assert "DISABLE_TELEMETRY=1" in section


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
    section = quickstart()
    assert "../../../.agents/skills/tiltrank ~/.pi/agent/skills/tiltrank" in section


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
    """The porting doc's frontmatter snippet must match SKILL.md, not an old release."""

    def field(text: str, key: str) -> str:
        m = re.search(rf"^\s*{key}: (.+)$", text, re.M)
        assert m, key
        return m.group(1).strip()

    for key in ("version", "description", "allowed-tools"):
        assert field(PORTING, key) == field(SKILL, key), key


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
    """pi on PATH, or None. ``TILTRANK_REQUIRE_PI=1`` (CI) turns a miss into a failure."""
    pi = shutil.which("pi")
    if pi is None and os.environ.get("TILTRANK_REQUIRE_PI") == "1":
        raise AssertionError("TILTRANK_REQUIRE_PI=1 but pi is not on PATH")
    return pi


def pi_session(pi: str, source: pathlib.Path, home: pathlib.Path) -> dict:
    """Start an isolated, offline pi with ``source`` as its only package.

    HOME and the agent dir are both temporary, so nothing from the machine's
    own pi or ~/.agents/skills leaks in. The skill is linked the way the README
    says (agent dir ``skills/tiltrank`` -> the repo skill), copied where the OS
    refuses symlinks.
    """
    agent = home / ".pi" / "agent"
    (agent / "skills").mkdir(parents=True)
    (agent / "settings.json").write_text(
        json.dumps({"packages": [str(source)]}), encoding="utf-8"
    )
    skill = ROOT / ".claude/skills/tiltrank"
    try:
        (agent / "skills/tiltrank").symlink_to(skill, target_is_directory=True)
        expected_skill = skill / "SKILL.md"
    except OSError:
        shutil.copytree(skill, agent / "skills/tiltrank")
        expected_skill = agent / "skills/tiltrank/SKILL.md"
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
    for source in (ROOT, EXTENSIONS):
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
