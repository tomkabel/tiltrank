#!/usr/bin/env python3
"""Check install guide and README examples against saved help, without executing them."""

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verification"))
import install_claims  # noqa: E402

DOCS = ("README.md", "docs/install.md")
FENCE = re.compile(r"^```([^\n]*)\n(.*?)^```\s*$", re.M | re.S)
SHELLS = {"sh", "shell", "bash"}
POWERSHELLS = {"powershell", "pwsh", "ps1"}


def fences(text):
    return [(m.group(1).strip().lower(), m.group(2)) for m in FENCE.finditer(text)]


def check_context(text):
    return [
        line
        for lang, body in fences(text)
        if lang in SHELLS | POWERSHELLS
        for line in body.splitlines()
        if re.match(r"^\s*/[\w:-]+(?=\s|$)", line)
    ]


def check_paths(text, root=ROOT):
    # Commands use repository-relative script paths; runtime output and remote paths are not inputs.
    paths = re.findall(
        r"(?<![\w./-])(?:\./)?(?:skills|\.claude|extensions|verification|docs)/[\w./-]+",
        text,
    )
    paths += re.findall(r"(?<![\w./-])(\./[\w./-]+)", text)
    paths += re.findall(r"(?m)^\s*python3?\s+([\w./-]+\.py)(?:\s|$)", text)
    paths += [
        "skills/tiltrank/scripts/" + p for p in re.findall(r"\$S/([\w./-]+)", text)
    ]
    files = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.splitlines()
    return [
        p
        for p in paths
        if p not in {"docs/decisions/", ".claude/skills/tiltrank"}
        and (
            not (root / p).exists()
            or not any(
                f == p.removeprefix("./").rstrip("/")
                or f.startswith(p.removeprefix("./").rstrip("/") + "/")
                for f in files
            )
        )
    ]


def check_commands(text, snapshot, skills_help, version):
    errors = []
    tools = snapshot["tools"]
    text = re.sub(r"(?m)^(\s*)DISABLE_TELEMETRY=1\s+", r"\1", text)
    for command in install_claims.snippets(text):
        try:
            words = shlex.split(command, comments=True)
        except ValueError as exc:
            # An unbalanced quote is a broken example, not a gate crash:
            # report it like any other command error and keep checking.
            errors.append(command + ": cannot parse command (" + str(exc) + ")")
            continue
        if words[0] == "npx":
            if words[1] != "skills@" + version:
                errors.append(command + ": package pin differs from matrix")
                continue
            if len(words) < 3 or not re.search(
                r"(?m)^\s*" + re.escape(words[2]) + r"(?:\s|,)", skills_help
            ):
                errors.append(command + ": unknown skills subcommand")
                continue
            section = re.search(
                r"(?ms)^"
                + re.escape(words[2].title())
                + r" Options:\s*\n(.*?)(?=^\S[^\n]*:\s*$|\Z)",
                skills_help,
            )
            known = set(
                install_claims.FLAG.findall(section.group(1) if section else "")
            )
            missing = [
                w
                for w in words[3:]
                if re.fullmatch(r"--?[\w-]+", w.split("=", 1)[0])
                and w.split("=", 1)[0] not in known
            ]
            if missing:
                errors.append(command + ": unknown flags " + ", ".join(missing))
            continue
        tool = words[0]

        def saved_help(argv):
            return (
                tools[tool]
                .get("subcommands", {})
                .get(" ".join(argv[1:-1]), {"exit": None, "text": ""})
            )

        result = install_claims.check_command(command, tools, saved_help)
        if result["status"] != "confirmed":
            errors.append(
                command + ": " + str(result.get("reason", result.get("missing_flags")))
            )
    return errors


def check_parsers(text, mode):
    errors = []
    for lang, body in fences(text):
        if mode == "shell" and lang in SHELLS:
            for argv in (["sh", "-n"], ["shellcheck", "-s", "sh", "-"]):
                result = subprocess.run(
                    argv, input=body, text=True, capture_output=True
                )
                if result.returncode:
                    errors.append(" ".join(argv) + ": " + result.stderr + result.stdout)
        if mode == "powershell" and lang in POWERSHELLS:
            script = "$tokens=$null; $errors=$null; [System.Management.Automation.Language.Parser]::ParseInput([Console]::In.ReadToEnd(), [ref]$tokens, [ref]$errors) > $null; if ($errors) { $errors | Out-String | Write-Error; exit 1 }"
            result = subprocess.run(
                ["pwsh", "-NoProfile", "-Command", script],
                input=body,
                text=True,
                capture_output=True,
            )
            if result.returncode:
                errors.append("PowerShell parser: " + result.stderr)
    return errors


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "shell"
    if mode not in ("shell", "powershell"):
        raise SystemExit("expected shell or powershell")
    snapshot = json.loads(
        (ROOT / "verification/install-claims.json").read_text(encoding="utf-8")
    )
    version = json.loads(
        (ROOT / ".github/install-matrix.json").read_text(encoding="utf-8")
    )["skills"]["version"]
    help_text = (ROOT / ("verification/skills-" + version + "-help.txt")).read_text(
        encoding="utf-8"
    )
    errors = []
    for doc in DOCS:
        text = (ROOT / doc).read_text(encoding="utf-8")
        for check in (
            check_context(text),
            check_paths(text),
            check_commands(text, snapshot, help_text, version),
            check_parsers(text, mode),
        ):
            errors.extend(doc + ": " + error for error in check)
    print(
        "\n".join(errors)
        if errors
        else "Install documentation checks passed (" + mode + ")"
    )
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
