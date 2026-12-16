"""Run with Python 3.10+ and a POSIX shell. Optional argument = raw snapshot cache.

`--self-test` runs only the offline predicate checks (no network, no cache).
"""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "sources.json").read_bytes())
CACHE = Path(sys.argv[1]) if sys.argv[1:2] not in ([], ["--self-test"]) else None
# Start/end headings, first actual use after start, primary input line, intended targets.
WINDOWS = {
    "target": ("## Quick start", "## How it decides", "> Pick a queue", 73, 3),
    "superpowers": (
        "## Installation",
        "## The Basic Workflow",
        "Let's make a react todo list",
        65,
        1,
    ),
    "anthropic": (
        "# Try in Claude Code",
        "# Creating a Basic Skill",
        "Use the PDF skill",
        36,
        1,
    ),
    "gstack": ("## Install", "## Start with four skills", "run `/review`", 53, 1),
    "vercel": ("## Quick Start", "## Commands", "npx skills use ", 23, None),
}


def words_of(text):
    return re.findall(r"\S+", text)


def count_syllables(word):
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    word = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", word)
    word = re.sub(r"^y", "", word)
    vowels = re.findall(r"[aeiouy]{1,2}", word)
    return max(1, len(vowels))


def readability(text):
    sentences = [
        s.strip()
        for s in re.split(r"[.!?;]+(?:\s+|$)", text.strip())
        if len(re.findall(r"[A-Za-z0-9]+", s)) >= 2
    ]
    words = re.findall(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*", text)
    n_sent = max(1, len(sentences))
    n_words = max(1, len(words))
    syllables = sum(count_syllables(w) for w in words)
    long_words = sum(1 for w in words if len(re.sub(r"[^A-Za-z]", "", w)) > 6)
    avg_sent_len = n_words / n_sent
    fk_grade = 0.39 * avg_sent_len + 11.8 * (syllables / n_words) - 15.59
    flesch_ease = 206.835 - 1.015 * avg_sent_len - 84.6 * (syllables / n_words)
    lix = avg_sent_len + (100.0 * long_words / n_words)
    return {
        "words": n_words,
        "sentences": n_sent,
        "avg_sent_len": round(avg_sent_len, 1),
        "fk_grade": round(fk_grade, 1),
        "flesch_ease": round(flesch_ease, 1),
        "lix": round(lix, 1),
    }


neg_patterns = [
    r"\bnot\b",
    r"\bno\b",
    r"\bwithout\b",
    r"\bunverified\b",
    r"\bfails?\b",
    r"\bfailed\b",
    r"\bwrong\b",
    r"\bbroken\b",
    r"\bstale\b",
    r"\bmissing\b",
    r"\bcannot\b",
    r"\bnever\b",
    r"\bshadows?\b",
    r"\bduplicate\b",
    r"\btypo\b",
    r"\bskipped\b",
    r"\bremove\b",
    r"\bremoval\b",
]
dup_phrases = [
    "1.7.4",
    "2026-11-01",
    "DISABLE_TELEMETRY=1",
    "no version flag of its own",
    "~/.agents/",
    "hermes config set",
    "three-segment",
]
RECEIPT = HERE / "live-receipt.json"
SHA = re.compile(r"[0-9a-f]{40}")
FENCES = re.compile(r"^[ \t]*```([\w-]*)[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)


def read(key):
    url, size, digest = SOURCES[key]
    data = (CACHE / key).read_bytes() if CACHE else urlopen(url, timeout=45).read()
    if (len(data), sha256(data).hexdigest()) != (size, digest):
        raise ValueError(f"Snapshot mismatch for {key}")
    return data.decode()


def plain(s):
    s = re.sub(r"<!--.*?-->|<[^>\n]+>", " ", s, flags=re.S)
    s = re.sub(r"\[?!\[[^\]]*\]\([^)\n]+\)\]?(?:\([^)]+\))?", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"(?m)^(?:#{1,6} |>[ ]?|[ \t]*[-+] |[0-9]+\. )", "", s)
    s = re.sub(r"(?m)^\|[-:| ]+\|$", "", s).replace("|", " ")
    return (
        re.sub(r"(?m)^[ \t]*```[^\n]*", "", s)
        .replace("’", "'")
        .replace("`", "")
        .replace("*", "")
    )


def stats(raw):
    visible = plain(raw)
    hits = {pat: len(re.findall(pat, visible, re.I)) for pat in neg_patterns}
    n = len(words_of(visible))
    sentences = Counter(
        " ".join(x.split())
        for x in re.split(r"(?<=[.!?])\s+|\n\s*\n", visible)
        if len(words_of(x)) >= 6
    )
    clauses = Counter(
        " ".join(x.split()).rstrip(".!?")
        for x in re.split(r"(?<=[.!?])\s+|\n\s*\n|[,;]\s+", visible)
        if len(words_of(x)) >= 6
    )
    warnings = {
        x: v
        for x, v in clauses.items()
        if v > 1
        and any(
            re.search(p, x, re.I) for p in neg_patterns + [r"\bskip\b", "telemetry"]
        )
    }
    return dict(
        words=n,
        friction={p: c for p, c in hits.items() if c},
        pct=round(100 * sum(hits.values()) / n, 3) if n else None,
        readability=readability(visible),
        repeated_phrases={
            x: len(re.findall(re.escape(x), visible, re.I)) for x in dup_phrases
        },
        duplicate_sentences={x: v for x, v in sentences.items() if v > 1},
        duplicate_warnings=warnings,
    )


def command(line, agents):
    parts = shlex.split(line)
    if "-a" in parts:
        agents = 0
        for agent in parts[parts.index("-a") + 1 :]:
            if agent.startswith("-"):
                break
            agents += 1
    return dict(
        input=line,
        characters=len(line),
        tokens=len(parts),
        flags=sum(x.startswith("-") for x in parts),
        agents=agents,
    )


def measure(key, raw):
    start, end, prompt, row, agents = WINDOWS["target" if key == "proposal" else key]
    value, rest = raw.split(start, 1)
    section = rest.split(end, 1)[0]
    before, found, _ = rest.partition(
        prompt if key != "proposal" else "> /skill:tiltrank"
    )
    if not found:
        raise ValueError(key)
    if key == "proposal":
        line = FENCES.search(section)[2].splitlines()[0]
        agents = 1 if line.startswith("pi install ") else None
    else:
        line = raw.splitlines()[row - 1].strip()
    assert line in section and line, (key, line)
    install = stats(section)
    v = len(words_of(plain(value)))
    return dict(
        whole=stats(raw),
        value=v,
        install=install,
        ratio=round(install["words"] / v, 4),
        to_use=len(words_of(plain(before))),
        through_use_marker_in_window=len(before) <= len(section),
        primary=command(line, agents),
    )


# Exact allowlist of reviewed instructions, including wrapped POSIX commands.
REPO = "tomkabel/tiltrank"
PI = "git:github.com/" + REPO
ID = "tiltrank@tiltrank"
H = REPO + "/skills/tiltrank"
V = "npx skills@" + SOURCES["npm"]["version"] + " "
APPROVED = {
    "pi install " + PI,
    "pi list",
    "pi -e " + PI,
    "pi update " + PI,
    "pi remove " + PI,
    "claude plugin marketplace add " + REPO,
    "claude plugin install " + ID,
    "claude plugin list",
    "claude --plugin-dir .",
    "claude plugin marketplace update tiltrank",
    "claude plugin update " + ID,
    "claude plugin uninstall " + ID,
    "claude plugin marketplace remove tiltrank",
    "hermes skills inspect " + H,
    "hermes skills install " + H,
    "hermes skills list --source hub",
    "hermes skills update tiltrank",
    "hermes skills uninstall tiltrank",
    "hermes -s tiltrank",
    "gh skill install " + REPO + " tiltrank --agent claude-code --scope project",
    "gh skill list --agent claude-code --scope project",
    V + "add " + REPO + " --skill tiltrank -a claude-code --copy",
    V + "list -a claude-code",
    V + "remove tiltrank -a claude-code",
    V + "remove tiltrank -g -a claude-code",
    "python3 --version",
    "git --version",
    "(",
    ")",
    "trial=$(mktemp -d) || exit 1",
    'export HERMES_HOME="$trial"',
    r"""printf '%s\n' "$trial" """.strip(),
}


# Fence label -> parser. `shell` is a generic POSIX label, so it gets `sh`;
# any other label (console output, PowerShell, JSON...) is not shell syntax.
SHELL_PARSERS = {"sh": "sh", "shell": "sh", "bash": "bash"}


def syntax(text):
    errors = []
    for lang, block in FENCES.findall(text):
        parser = SHELL_PARSERS.get(lang.lower())
        if not parser:
            continue
        proc = subprocess.run(
            [parser, "-n"], input=block, text=True, capture_output=True
        )
        if proc.returncode:
            errors.append(proc.stderr)
        for line in block.splitlines():
            line = line.strip().removesuffix(" &&")
            if line.startswith("/"):
                errors.append("REPL in shell: " + line)
            if line.startswith("ln ") and any(
                p in line for p in ("~/.claude/skills/", "~/.pi/agent/skills/")
            ):
                if "mkdir -p " + line.split()[-1].rsplit("/", 1)[0] not in block:
                    errors.append("unprepared link parent: " + line.split()[-1])
            if line not in APPROVED and not line.startswith(
                (
                    "ln ",
                    "mkdir ",
                    "git clone ",
                    "cd ",
                    "npx skills ",
                    "npx skills@1.7.4 ",
                )
            ):
                errors.append("unreviewed: " + line)
    for inline in re.findall(r"`([^`\n]+)`", FENCES.sub("", text)):
        if (
            inline.startswith(("claude ", "pi ", "hermes ", "gh ", "npx ", "python3 "))
            and inline not in APPROVED
        ):
            if inline.startswith(
                (
                    "pi 1.",
                    "npx skills",
                    "python3 .claude/",
                    "pi install ./extensions",
                    "hermes config set",
                )
            ):
                continue
            errors.append("unreviewed inline: " + inline)
        if inline.startswith("/") and inline not in (
            "/panel",
            "/tiltrank",
            "/tiltrank:tiltrank",
            "/skill:tiltrank",
            "/plugin install tiltrank --marketplace " + REPO,
        ):
            errors.append("unexpected session command: " + inline)
    if "and\n`/plugin install" in text:
        errors.append("unlabelled shell to session switch")
    if "also call it with `/tiltrank`" in text:
        errors.append("universal slash command on Pi")
    for line in re.findall(r"(?m)^> (/\S+)", text):
        if line != "/skill:tiltrank":
            errors.append("wrong Pi prompt: " + line)
    return errors


def contract(raw, metrics, guide, market, plugin, package, source, receipt=RECEIPT):
    """Grade one README revision. `source` is the commit SHA the README was
    published at (None for an unpublished candidate): a live-install receipt
    counts only when it attests that exact commit."""
    quick = raw.split("## Quick start", 1)[1].split("## How it decides", 1)[0]
    combined = quick + "\n" + guide
    errors = syntax(combined)
    first = metrics["primary"]["input"]
    before = quick.split(first)[0]
    pi = package.get("pi", {})
    latest = SOURCES["npm"]["version"]
    pins = set(re.findall(r"skills@(\d+\.\d+\.\d+)", combined))
    # One validated receipt feeds both C1 and C10, so they cannot disagree
    # about which revision was exercised.
    live = matching_receipt(source, receipt)
    checks = {
        "C1 remote cycle": live is not None,
        "C2 runtime": "Python 3.10" in before
        and "python3" in before
        and ("npx " not in first or "Node" in before)
        and "Pure Python, no dependencies" not in raw
        and "dependencies-0" not in raw
        and "extension" in before,
        "C3 scope": metrics["primary"]["agents"] == 1
        and not set(shlex.split(first)) & {"-y", "--yes"},
        "C4 current pin and v2 lock": pins == {latest}
        and "skills-lock.json` (version 2)" in combined
        and "computedHash" in combined
        and "Node.js 22.20.0+" in combined,
        "C5 Claude": any(
            e["name"] == plugin.get("name") == "tiltrank" and e["source"] == "./"
            for e in market["plugins"]
        )
        and "claude plugin marketplace add " + REPO + "\nclaude plugin install " + ID
        in combined
        and "/tiltrank:tiltrank" in combined,
        "C6 Pi": pi.get("skills") == ["./skills"]
        and pi.get("extensions") == ["./extensions/tiltrank.ts"]
        and package.get("peerDependencies")
        == {"@earendil-works/pi-coding-agent": "*", "typebox": "*"}
        and "pi install " + PI in combined,
        "C7 Hermes": all(
            "hermes skills " + op + " " + H in combined for op in ("inspect", "install")
        )
        and "hermes plugins install" not in combined,
        "C8 public layout": "\nskills/tiltrank/" in raw
        and ".claude/skills/tiltrank/" not in raw
        and "gh skill install " + REPO + " tiltrank --agent claude-code" in combined,
        "C9 link parents": not any(e.startswith("unprepared link") for e in errors),
        "C10 native Windows": "PowerShell" in combined
        and live is not None
        and live.get("windows") is True,
        "C11 verify": all(
            x in combined
            for x in ("pi list", "claude plugin list", "hermes skills list", "Look for")
        ),
        "C12 trials": all(
            x in combined
            for x in (
                "pi -e " + PI,
                "claude --plugin-dir .",
                "HERMES_HOME=",
                "hermes -s tiltrank",
            )
        ),
    }
    return dict(checks=checks, passed=sum(checks.values()), errors=errors)


def matching_receipt(source, path=RECEIPT):
    """Return the receipt summary when it attests `source`, else None.

    The summary is what the aggregate job emits after validating every
    artifact (live-install.md): a `sha` plus per-host step booleans. A genuine
    receipt for one commit is no evidence for another, so the SHA must match
    exactly. An index can attest coverage only; CI validates the evidence.
    """
    if not (isinstance(source, str) and SHA.fullmatch(source)) or not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("sha") != source:
        return None
    covered = all(
        isinstance(data.get(host), dict) and data[host].get(step) is True
        for host in ("pi", "claude", "hermes")
        for step in ("install", "repeat", "discover", "score", "remove", "preserve")
    )
    return data if covered else None


def published_sha(key):
    """Commit SHA a source-ledger entry is pinned to (raw.githubusercontent URL)."""
    match = re.match(
        r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/([0-9a-f]{40})/",
        SOURCES[key][0],
    )
    return match[1] if match else None


def passes(m, c):
    p = m["primary"]
    q = m["install"]
    return (
        c["passed"] >= 10
        and not c["errors"]
        and q["words"] <= m["value"]
        and m["to_use"] <= 60
        and 40 * sum(q["friction"].values()) <= q["words"]
        and not q["duplicate_warnings"]
        and 40 * sum(m["whole"]["friction"].values()) <= m["whole"]["words"]
        and not m["whole"]["duplicate_warnings"]
        and p["characters"] <= 55
        and p["tokens"] <= 5
        and p["flags"] <= 1
        and p["agents"] == 1
    )


def main():
    docs = {k: read(k) for k in WINDOWS}
    old = docs["target"]
    quick = (HERE / "quick-start.md").read_text(encoding="utf-8")
    docs["proposal"] = (HERE / "README.md.in").read_text(encoding="utf-8")
    assert (
        docs["proposal"]
        .split("## Quick start")[1]
        .split("## How it decides")[0]
        .strip()
        == quick.split("## Quick start")[1].strip()
    )
    result = {k: measure(k, v) for k, v in docs.items()}
    guide = (HERE / "install.md").read_text(encoding="utf-8")
    result["proposal"]["guide"] = stats(guide)
    for key in ("target", "proposal"):
        data = docs[key]
        result[key]["value_section"] = stats(
            data.split("## What tiltrank does instead")[1].split("## Quick start")[0]
        )["words"]
        result[key]["raw_pre_prompt"] = len(
            data.split("## Quick start")[1].split("> ", 1)[0].split()
        )
    result["gstack"]["collapsed_to_use"] = len(
        words_of(
            plain(
                re.sub(
                    r"<details>.*?</details>",
                    "",
                    docs["gstack"].split("## Install")[1].split("run `/review`")[0],
                    flags=re.S,
                )
            )
        )
    )

    result["target"]["contract"] = contract(
        old,
        result["target"],
        "",
        json.loads(read("manifest")),
        {},
        {},
        published_sha("target"),
    )
    market, plugin, package = [
        json.loads((HERE / (name + ".json.in")).read_bytes())
        for name in ("marketplace", "plugin", "package")
    ]
    m = result["proposal"]
    # The proposal is an unpublished candidate: no commit, so no receipt can
    # attest it and C1/C10 stay false until it ships and is exercised live.
    m["contract"] = contract(docs["proposal"], m, guide, market, plugin, package, None)
    for key in ("target", "proposal"):
        item = result[key]
        item["pass"] = passes(item, item["contract"])
    result["secondary"] = [
        command(docs["gstack"].splitlines()[76], 1),
        command(docs["vercel"].splitlines()[25], 1),
        command(old.splitlines()[110], 3),
        command(docs["superpowers"].splitlines()[241], 1),
        command(docs["superpowers"].splitlines()[273], 1),
        *[
            command(x, 1)
            for x in guide.splitlines()
            if x.startswith(
                (
                    "gh skill install ",
                    "claude plugin install ",
                    "hermes skills install ",
                    "npx skills@",
                )
            )
        ],
    ]
    print(json.dumps(result, indent=2))
    self_test()
    assert not result["target"]["pass"] and m["pass"]


def self_test():
    """Offline checks that the judge's own predicates go red on bad input."""
    import tempfile

    assert stats(
        "Set telemetry to skip the report. Set telemetry to skip the report, then read it."
    )["duplicate_warnings"]
    assert syntax("```sh\n/plugin install foo\n```")
    assert syntax("```sh\npi instal fake\n```")
    # `shell` fences are POSIX shell: checked, not skipped.
    assert syntax("```shell\npi lisst\n```")
    assert syntax("```shell\nif true; then\n```")
    assert not syntax("```shell\npi list\n```")
    # Non-shell fences stay out of the shell parser and the allowlist.
    assert not syntax("```text\npi lisst\nif true; then\n```")
    assert not syntax("```powershell\nif (\n```")

    sha = published_sha("target")
    assert sha and SHA.fullmatch(sha), sha
    steps = ("install", "repeat", "discover", "score", "remove", "preserve")
    full = {h: dict.fromkeys(steps, True) for h in ("pi", "claude", "hermes")}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "live-receipt.json"
        assert matching_receipt(sha, path) is None  # no receipt
        path.write_text(json.dumps(dict(full, sha=sha, windows=True)))
        assert matching_receipt(sha, path)["windows"] is True
        assert matching_receipt("0" * 40, path) is None  # other revision
        assert matching_receipt(None, path) is None  # unpublished candidate
        path.write_text(json.dumps(dict(full, windows=True)))
        assert matching_receipt(sha, path) is None  # no source identity
        hermes = dict(full["hermes"], remove=False)
        path.write_text(json.dumps(dict(full, sha=sha, hermes=hermes)))
        assert matching_receipt(sha, path) is None  # incomplete coverage
        path.write_text("{not json")
        assert matching_receipt(sha, path) is None


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        print("judge self-test passed")
    else:
        main()
