#!/usr/bin/env python3
"""Snapshot installer help and check documented installer commands without running them."""

import datetime
import hashlib
import json
import re
import shlex
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("claude", "pi", "hermes", "gh", "npx", "skills")
DOCS = (ROOT / "README.md", ROOT / "docs/install.md", ROOT / "docs/install-review/README.md.in", ROOT / "docs/install-review/install.md")
GATE_DOCS = {"docs/install-review/README.md.in", "docs/install-review/install.md"}
COMMAND = re.compile(r"^(?:npx\s+skills(?:@[^\s]+)?|claude|pi|hermes|gh|skills)(?:\s|$)")
FLAG = re.compile(r"(?<![\w-])--?[A-Za-z][A-Za-z0-9-]*")
# The shipped install instructions before phases 17-22: the merge-base with
# main (PR #49). Baseline rows are checked from this revision's blobs, so they
# stay a fixed reference however the working tree changes.
BASELINE_REVISION = "73b6ec67bb7e5a1f60109c4d9bb2cfa1a888f29a"
BASELINE_DOCS = ("README.md", "docs/install.md")
GROUPS = {"claude plugin", "claude plugin marketplace", "hermes skills", "hermes config", "gh skill"}


def run(argv):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=60, errors="replace")  # hermes help takes ~20s cold
        return {"exit": result.returncode, "text": result.stdout + result.stderr}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"exit": None, "text": str(exc)}


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    except OSError:
        return None


def text_at(revision, rel):
    """A document's text at a git revision, or None when it did not exist."""
    result = git("show", f"{revision}:{rel}")
    return result.stdout if result is not None and result.returncode == 0 else None


def doc_key(path):
    """The key a document has in `documents`, `GATE_DOCS` and the revision
    record: its repo-relative path with POSIX separators on every platform."""
    return path.relative_to(ROOT).as_posix()


def reviewed_revision():
    """Identify the bytes the `documents` rows were checked against."""
    head = git("rev-parse", "HEAD")
    names = [doc_key(path) for path in DOCS]
    status = git("status", "--porcelain", "--", *names)
    return {
        "head": head.stdout.strip() if head is not None and head.returncode == 0 else None,
        "modified_vs_head": sorted(line[3:] for line in status.stdout.splitlines()) if status is not None else None,
        "sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() if (ROOT / name).exists() else None
                   for name in names},
    }


def session_command(line):
    """Map a line typed at an agent's prompt to the CLI command it runs, or None.

    `!cmd` is the shell escape of Claude Code, Codex and Pi. Hermes has none, so
    its route asks the agent to "Run `cmd`". `/plugin` and `/skills` take the
    same subcommands as `claude plugin` and `hermes skills`.
    """
    if line.startswith("!"):
        return line[1:].lstrip()
    asked = re.fullmatch(r"Run `([^`]+)`", line)
    if asked:
        return asked.group(1)
    for slash, cli in (("/plugin ", "claude plugin "), ("/skills ", "hermes skills ")):
        if line.startswith(slash):
            return cli + line[len(slash):]
    return None


def snippets(text):
    """Extract shell, in-session and inline code that runs an installer CLI."""
    fenced = False
    shell = False
    session = False
    for line in text.splitlines():
        if line.startswith("```"):
            if not fenced:
                shell = line[3:].strip() in ("sh", "bash", "shell", "powershell", "pwsh")
                session = line[3:].strip() == "text"
            else:
                shell = session = False
            fenced = not fenced
            continue
        if session:
            command = session_command(line.strip())
            if command and COMMAND.match(command):
                yield command
            continue
        candidates = [line.strip()] if fenced and shell else re.findall(r"`([^`\n]+)`", line) if not fenced else []
        for candidate in (session_command(c) or c for c in candidates):
            for part in re.split(r"\s*(?:&&|\|\||;)\s*", candidate):
                if COMMAND.match(part):
                    yield part


def check_command(command, snapshots, invoke):
    try:
        words = shlex.split(command, comments=True)
    except ValueError:
        return {"command": command, "status": "unverified", "reason": "cannot parse command"}
    if not words:
        return {"command": command, "status": "unverified", "reason": "empty command"}
    if words[0] == "npx":
        tool = "skills"
        if snapshots[tool]["status"] != "available":
            status = "skip" if snapshots[tool]["status"] == "skip" else "unverified"
            return {"command": command, "status": status, "reason": "skills CLI help unavailable"}
        if "@" in words[1]:
            return {"command": command, "status": "unverified", "reason": "pinned npx package version not inspected"}
        words = [tool, *words[2:]]
    tool = words[0]
    if tool not in snapshots or snapshots[tool]["status"] != "available":
        status = "skip" if snapshots.get(tool, {}).get("status") == "skip" else "unverified"
        return {"command": command, "status": status, "reason": f"{tool} help unavailable"}
    help_text = snapshots[tool]["help"]["text"]
    prefix = [tool]
    index = 1
    while index < len(words) and not words[index].startswith("-"):
        word = words[index]
        aliases = r"(?:\|[A-Za-z0-9_-]+)*"
        command_pattern = r"(?m)^\s*(?:" + re.escape(tool) + r"\s+)?" + re.escape(word) + aliases + r"(?:\s|:|,|$)"
        if not re.search(command_pattern, help_text):
            if index == 1 or " ".join(prefix) in GROUPS:
                return {"command": command, "status": "unverified", "reason": f"unknown subcommand: {word}"}
            break
        prefix.append(word)
        help_result = invoke(prefix + ["--help"])
        snapshots[tool]["subcommands"][" ".join(prefix[1:])] = help_result
        if help_result["exit"] != 0:
            return {"command": command, "status": "unverified", "reason": f"help failed: {' '.join(prefix)}"}
        help_text = help_result["text"]
        index += 1
    if " ".join(prefix) in GROUPS and index == len(words):
        return {"command": command, "status": "unverified", "reason": "incomplete subcommand"}
    # Only the resolved command's own help counts: a flag that only a parent
    # lists (`claude --model`) is not accepted by `claude plugin install`.
    # CLIs that do pass flags down print them in the leaf help (gh's
    # "INHERITED FLAGS"), so nothing real is lost.
    known = set(FLAG.findall(help_text))
    trailing = words[index:]
    if "--" in trailing:
        trailing = trailing[:trailing.index("--")]
    flags = [word.split("=", 1)[0] for word in trailing if FLAG.fullmatch(word.split("=", 1)[0])]
    missing = [flag for flag in flags if flag not in known]
    return {"command": command, "status": "unverified" if missing else "confirmed", "missing_flags": missing}



def claim_ledger():
    """Attach each plan claim to the candidate audit or a repository source."""
    audit = "docs/install-review/tiltrank-install-audit.md"
    plan = "docs/install-ux-plan.md#phase-17--claim-ledger-verify-before-changing-anything"
    rows = [
        ("U-C1", "confirmed", "The old README labels global install and lifecycle unverified", "README.md:90-93", False, "README audit"),
        ("U-C2", "confirmed", "The old README's no-dependency claim conflicts with its Node-based default installer", "README.md:7,72-74", False, "README audit"),
        ("U-C3", "confirmed", "The old primary command targets three agents and skips confirmation", "README.md:72-74", False, "README audit"),
        ("U-C4", "stale", "The old npm latest version 1.10.1 was superseded by 1.11.0 on 2026-12-14", "docs/install-review/sources.json#npm", False, "registry metadata"),
        ("U-C5", "confirmed", "Old Claude guidance mixes shell and chat command contexts", audit + ":20", False, "source review"),
        ("U-C6", "confirmed", "Old Pi install splits skill and extension installation", audit + ":17", False, "source review"),
        ("U-C7-plugin", "refuted", "A skill-only repository can be installed as a Hermes plugin", audit + ":21", False, "Hermes plugin documentation"),
        ("U-C8", "confirmed", "The current canonical skill tree is hidden from default public skill discovery", "README.md:369-370", False, "repository layout and gh documentation"),
        ("U-C9", "confirmed", "The old maintainer snippet fails in an empty home because target parents are absent", audit + ":22", False, "scratch-home transcript"),
        ("U-C10", "unverified", "Native Windows install behavior is not qualified", audit + ":170", False, "no Windows run log"),
        ("U-C11", "confirmed", "A list entry does not prove the host loaded the files or that the ask step works", audit + ":19", False, "CI source review"),
        ("U-C12-pi-path", "refuted", "pi -e with a filesystem path is the intended remote try-once command", "docs/install-ux-plan.md:44-47", False, "corrected command and Pi audit"),
        ("U-telemetry", "confirmed", "DISABLE_TELEMETRY=1 also suppresses Vercel skills security audit requests", audit + ":23", True, "Vercel documentation"),
        ("U-lock-scope", "confirmed", "The v2 lock is project-scoped and a CLI version pin does not pin skill revision", audit + ":23", True, "Vercel documentation and local lock"),
        ("U-hermes-windows-1340", "unverified", "Issue 1340 establishes a Windows HERMES_HOME bug", plan, False, "issue not independently verified"),
        ("U-audit-script", "refuted", "The original hard-coded-False checklist can grade new README text", "docs/install-review/tiltrank-install-audit.md:58", False, "source inspection"),
        ("U-word-counts", "stale", "Counts from the truncated fetch represent the complete README", audit + ":10", False, "complete README digest and recount"),
        ("U-peer-comparisons", "unverified", "Peer counts imply relative conversion or quality", audit + ":54", False, "not established by evidence"),
        ("A-1", "confirmed", "A bare Pi skill copy lacks the menu provided by the extension", audit + ":17,165", True, "local package transcript and skill contract"),
        ("A-2", "confirmed", "The old default route targets multiple agents, uses -y and requires Node", audit + ":18", True, "README and CLI documentation"),
        ("A-3", "confirmed", "The existing Pi CI probe pre-links the skill and cannot establish package discovery", audit + ":19,156", True, "test source inspection"),
        ("A-4", "confirmed", "A Claude plugin skill is invoked as /tiltrank:tiltrank", audit + ":20", True, "host invocation documentation"),
        ("A-5", "confirmed", "gh default skill discovery omits hidden directories", audit + ":21", True, "gh CLI help and source review"),
        ("A-6", "confirmed", "The maintainer symlink sequence fails on a fresh home", audit + ":22", True, "scratch-home transcript"),
        ("A-7", "confirmed", "Vercel's v2 project lock does not pin the skill to a commit", audit + ":23", True, "local lock and CLI docs"),
        ("A-8", "confirmed", "The existing install flow postpones the value prompt behind recovery and removal detail", audit + ":54", True, "candidate word-count comparison"),
        ("claude-marketplace-single-command", "confirmed", "Claude's shell installer accepts --marketplace in one command", audit + ":20,166", True, "local CLI help and scratch-profile transcript"),
        ("claude-plugin-invocation", "confirmed", "Claude plugin skill invocation is namespaced", audit + ":20", True, "host invocation documentation"),
        ("claude-default-discovery", "confirmed", "Staged Claude plugin discovers its skill without an explicit marketplace skills key", audit + ":147,166", True, "local staged-package transcript"),
        ("claude-strict-validation", "confirmed", "Clean staged distribution validates; repository root has a project-context warning", audit + ":166", True, "local validator transcript"),
        ("pi-git-package", "confirmed", "Pi package declares both skill and extension and local install loads them once", audit + ":145,165", True, "local package transcript and manifest"),
        ("pi-git-package-install", "unverified", "pi install git: fetches, installs, repeats and removes the remote package", audit + ":165", True, "audit used local package sources; no remote fetch"),
        ("pi-remote-trial", "unverified", "The remote pi -e route loads all resources and leaves settings unchanged", audit + ":165", True, "audit explicitly used local sources; no remote fetch"),
        ("pi-ci-discovery", "refuted", "The existing Pi CI test proves package discovery", audit + ":19,156", True, "test source inspection"),
        ("hermes-cli-syntax", "confirmed", "Installed Hermes help exposes inspect, install, list, update and uninstall", audit + ":169", True, "Hermes 1.0.2 help snapshot"),
        ("hermes-hub-install", "unverified", "Hermes Hub install, scanner verdict and bundled runtime file behavior", audit + ":169", True, "not exercised; manually staged only"),
        ("gh-local-install", "confirmed", "gh local --from-local installation discovers and runs the candidate skill", audit + ":167", True, "local scratch-project transcript"),
        ("gh-project-default", "confirmed", "gh skill install defaults to project scope", audit + ":21,167", True, "CLI help and local install"),
        ("gh-no-remove", "confirmed", "The gh preview has no dedicated remove command", audit + ":167", True, "gh skill help snapshot"),
        ("gh-remote-resolution", "unverified", "Remote gh install authentication, release selection and --pin behavior", audit + ":167", True, "local source bypassed remote resolution"),
        ("skills-local-install", "confirmed", "Vercel skills 1.11.0 local copy/list writes a v2 project lock", audit + ":168", True, "local scratch-project transcript"),
        ("skills-remote-install", "unverified", "Remote Vercel skills command resolves and installs current repository content", audit + ":168", True, "local source only; remote route not exercised"),
        ("candidate-value-example", "confirmed", "The candidate first-decision example excludes an option and leaves a real choice", audit + ":270-287", True, "candidate README review"),
        ("candidate-three-host-quick-start", "confirmed", "The candidate Quick Start has one explicit invocation for each native host", audit + ":241-283", True, "candidate README review"),
    ]
    return [{"id": ident, "verdict": verdict, "claim": claim,
             "evidence": {"source": evidence, "basis": basis},
             "required_for_18_20": required}
            for ident, verdict, claim, evidence, required, basis in rows]


def normalise_sources(ledger):
    """Add the known retrieval date while retaining each ledger's source metadata."""
    result = {}
    for key, value in ledger.items():
        if isinstance(value, list) and len(value) == 3:
            url, size, digest = value
            result[key] = {"url": url, "bytes": size, "sha256": digest,
                           "retrieved_at": "2026-12-15 (audit date; time not recorded)"}
        elif isinstance(value, dict) and "url" in value:
            result[key] = {**value, "retrieved_at": value.get("checked", "2026-12-15 (audit date; time not recorded)")}
        else:
            result[key] = value
    return result


def phase_gate(claims, checks):
    blocked_claims = [row["id"] for row in claims
                      if row["required_for_18_20"] and row["verdict"] == "unverified"]
    # A document-level skip (the guide is missing) has a reason, not a command.
    blocked_commands = [f"{doc}: {item.get('command') or item['reason']} ({item['status']})"
                        for doc, items in checks.items() if doc in GATE_DOCS
                        for item in items if item["status"] != "confirmed"]
    return {"status": "unverified" if blocked_claims or blocked_commands else "confirmed",
            "blocking_claims": blocked_claims, "blocking_commands": blocked_commands}

def main():
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    snapshots = {}
    for tool in TOOLS:
        executable = shutil.which(tool)
        if not executable:
            snapshots[tool] = {"status": "skip", "reason": "binary not on PATH"}
            continue
        version = run([executable, "--version"])
        help_result = run([executable, "--help"])
        snapshots[tool] = {"status": "available" if help_result["exit"] == 0 else "unverified", "version": version, "help": help_result, "subcommands": {}}
    checks = {}
    help_cache = {}

    def cached_help(argv):
        key = tuple(argv)
        if key not in help_cache:
            help_cache[key] = run(argv)
        return help_cache[key]

    for path in DOCS:
        name = doc_key(path)
        checks[name] = ([check_command(command, snapshots, cached_help) for command in snippets(path.read_text())]
                        if path.exists() else [{"status": "skip", "reason": "document missing"}])
    baseline = {}
    for rel in BASELINE_DOCS:
        text = text_at(BASELINE_REVISION, rel)
        baseline[rel] = ([check_command(command, snapshots, cached_help) for command in snippets(text)]
                         if text is not None else [{"status": "skip", "reason": "document missing at baseline revision"}])
    source_path = ROOT / "docs/install-review/sources.json"
    sources = json.loads(source_path.read_text())
    claims = claim_ledger()
    gate = phase_gate(claims, checks)
    result = {"date": now, "tools": snapshots,
              "revision": reviewed_revision(), "documents": checks,
              "baseline": {"revision": BASELINE_REVISION, "documents": baseline},
              "sources": normalise_sources(sources),
              "claims": claims, "phase_gate": gate}
    target = ROOT / "verification/install-claims.json"
    # Preserve the pre-existing user snapshot and any fields this version does not own.
    if target.exists():
        old = json.loads(target.read_text())
        result["previous_snapshot"] = old.get("previous_snapshot", old)
        for key, value in old.items():
            if key not in result:
                result[key] = value
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    for name, items in checks.items():
        for item in items:
            print(f"{name}: {item['status']}: {item.get('command', item.get('reason'))}")
    print(f"phase 17 gate: {gate['status']}; blocking claims: {', '.join(gate['blocking_claims']) or 'none'}; blocking candidate commands: {len(gate['blocking_commands'])}")
    return gate["status"] != "confirmed"



if __name__ == "__main__":
    raise SystemExit(main())
