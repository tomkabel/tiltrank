"""Independent documentation contract for the Codex installation route."""

import json
from pathlib import Path
import re
import shlex
import unittest


ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs/install.md").read_text(encoding="utf-8")
PIN = json.loads((ROOT / ".github/install-matrix.json").read_text(encoding="utf-8"))[
    "skills"
]["version"]


def section(text, heading):
    match = re.search(rf"(?im)^##\s+{heading}\s*#*\s*$", text)
    if not match:
        return ""
    end = re.search(r"(?m)^##\s+", text[match.end() :])
    return text[match.end() : match.end() + end.start()] if end else text[match.end() :]


def codex_route(text):
    # Host labels may be headings or bold labels, as in the current Quick start.
    label = r"(?im)^(?:#{2,6}\s+[^\n]*\bCodex\b[^\n]*|\*\*[^\n*]*\bCodex\b[^\n*]*\*\*[^\n]*)$"
    match = re.search(label, text)
    if not match:
        return ""
    end = re.search(r"(?m)^(?:#{2,6}\s+|\*\*[^\n*]+\*\*)", text[match.end() :])
    return text[match.end() : match.end() + end.start()] if end else text[match.end() :]


def shell_commands(text):
    commands = []
    blocks = re.findall(
        r"(?ms)^\s*```(?:sh|bash|shell|console)\s*\n(.*?)^\s*```\s*$", text
    )
    for block in blocks:
        for line in re.sub(r"\\\s*\n", " ", block).splitlines():
            try:
                tokens = shlex.split(line, comments=True)
            except ValueError:
                continue
            if tokens:
                commands.append(tokens)
    return commands


def skills_commands(commands, action):
    return [
        cmd
        for cmd in commands
        if len(cmd) >= 3
        and cmd[0] == "npx"
        and re.fullmatch(r"skills@[^\s]+", cmd[1])
        and cmd[2] == action
    ]


def option_values(args, names):
    values = []
    for index, token in enumerate(args):
        for name in names:
            if token == name:
                values.append(args[index + 1] if index + 1 < len(args) else "")
            elif token.startswith(name + "="):
                values.append(token[len(name) + 1 :])
    return values


def valid_add(cmd):
    args = cmd[3:]
    positional = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in {"--skill", "-s", "--agent", "-a"}:
            index += 2
            continue
        if any(arg.startswith(name + "=") for name in ("--skill", "--agent")):
            index += 1
            continue
        if arg in {"--copy", "--project"}:
            index += 1
            continue
        positional.append(arg)
        index += 1
    return (
        positional == ["tomkabel/tiltrank"]
        and option_values(args, ("--skill", "-s")) == ["tiltrank"]
        and option_values(args, ("--agent", "-a")) == ["codex"]
        and "--copy" in args
    )


def inline_commands(text):
    commands = []
    for code in re.findall(r"`([^`\n]+)`", text):
        try:
            commands.append(shlex.split(code))
        except ValueError:
            continue
    return commands


class CodexInstallDocs(unittest.TestCase):
    def setUp(self):
        self.quick = codex_route(section(README, "Quick start"))
        self.guide = codex_route(GUIDE)

    def test_readme_has_codex_shell_path(self):
        self.assertTrue(self.quick, "README Quick Start must have a Codex route")
        self.assertTrue(
            shell_commands(self.quick),
            "README Codex route must contain a fenced shell path",
        )

    def test_readme_codex_add_contract(self):
        adds = skills_commands(shell_commands(self.quick), "add")
        self.assertTrue(
            adds, "README Codex shell path must include an npx skills add command"
        )
        self.assertTrue(
            all(valid_add(cmd) for cmd in adds),
            "Codex add must use tomkabel/tiltrank, only --skill tiltrank and --agent codex, --copy, project scope, and no -y",
        )

    def test_readme_codex_list(self):
        commands = skills_commands(shell_commands(self.quick), "list")
        self.assertTrue(
            any(
                option_values(cmd[3:], ("--agent", "-a")) == ["codex"]
                for cmd in commands
            ),
            "README Codex shell path must list skills for the codex agent",
        )

    def test_readme_codex_chat_invocation(self):
        self.assertRegex(
            self.quick,
            r"(?i)\bchat\b",
            "README Codex route must identify the chat context",
        )
        self.assertRegex(
            self.quick,
            r"(?<![\w$])\$tiltrank\b",
            "README Codex chat must explicitly invoke $tiltrank",
        )

    def test_guide_codex_install_and_list(self):
        commands = shell_commands(self.guide)
        adds = skills_commands(commands, "add")
        self.assertTrue(
            adds, "Codex guide must include a fenced npx skills add command"
        )
        self.assertTrue(
            all(valid_add(cmd) for cmd in adds),
            "Codex guide add must target only tiltrank and codex in project copy mode without -y",
        )
        lists = skills_commands(commands, "list")
        self.assertTrue(
            any(
                option_values(cmd[3:], ("--agent", "-a")) == ["codex"] for cmd in lists
            ),
            "Codex guide must list skills for the codex agent",
        )

    def test_guide_codex_chat_invocation(self):
        self.assertRegex(
            self.guide, r"(?i)\bchat\b", "Codex guide must identify the chat context"
        )
        self.assertRegex(
            self.guide,
            r"(?<![\w$])\$tiltrank\b",
            "Codex guide must explicitly invoke $tiltrank in chat",
        )

    def test_guide_codex_discovery(self):
        self.assertTrue(self.guide, "install guide must have a Codex route")
        self.assertRegex(
            self.guide,
            r"(?is)(?:codex.{0,180}(?:discover|load|find|read)[\w]*.{0,180}\.agents/skills|\.agents/skills.{0,180}(?:discover|load|find|read)[\w]*.{0,180}codex)",
            "install guide must explain Codex discovers repository .agents/skills",
        )
        self.assertRegex(
            self.guide,
            r"(?i)\b(?:repo(?:sitory)?|project)\b",
            "Codex discovery must identify the repository scope",
        )

    def test_guide_node_requirement(self):
        self.assertRegex(
            self.guide,
            r"(?i)\bnode(?:\.js)?\s*(?:(?:>=|≥|at least)\s*22\.20(?:\.0)?|22\.20(?:\.0)?\s*(?:\+|or (?:later|newer)))",
            "Codex guide must disclose Node.js >=22.20 for npx",
        )
        self.assertIn(
            "npx", self.guide, "Codex guide must connect the Node.js requirement to npx"
        )

    def test_guide_update_and_remove(self):
        commands = shell_commands(self.guide) + inline_commands(self.guide)
        for action in ("update", "remove"):
            with self.subTest(action=action):
                self.assertTrue(
                    skills_commands(commands, action),
                    f"Codex guide must provide npx skills {action} guidance",
                )

    def test_codex_npx_pins_match_matrix(self):
        for name, route in (("README", self.quick), ("install guide", self.guide)):
            with self.subTest(document=name):
                commands = shell_commands(route) + inline_commands(route)
                npx = [
                    cmd
                    for cmd in commands
                    if len(cmd) > 1 and cmd[0] == "npx" and cmd[1].startswith("skills")
                ]
                self.assertTrue(
                    npx, f"{name} Codex route must include pinned npx skills commands"
                )
                self.assertTrue(
                    all(cmd[1] == f"skills@{PIN}" for cmd in npx),
                    f"{name} Codex npx skills pin must match .github/install-matrix.json ({PIN})",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
