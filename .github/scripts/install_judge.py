"""Offline install-document tripwires. Use --snapshot for the audit draft."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shlex
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verification"))
from install_claims import session_command  # noqa: E402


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
FENCES = re.compile(r"^[ \t]*```([\w-]*)[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)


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


REPO = "tomkabel/tiltrank"
PI = "git:github.com/" + REPO
HERMES = REPO + "/skills/tiltrank"


def commands(text):
    """Extract shell command lines and inline commands without executing them."""
    blocks = [
        b
        for lang, b in FENCES.findall(text)
        if lang.lower() in ("sh", "bash", "shell", "powershell", "ps1")
    ]
    lines = [
        line.strip().removesuffix(" &&")
        for block in blocks
        for line in block.splitlines()
    ]
    lines += [
        line.strip()
        for lang, block in FENCES.findall(text)
        if lang.lower() == "text"
        for line in block.splitlines()
        if session_command(line.strip())
    ]
    lines += re.findall(r"`([^`\n]+)`", FENCES.sub("", text))
    parsed = []
    for line in lines:
        line = session_command(line) or line
        try:
            parsed.append(shlex.split(line))
        except ValueError:
            continue
    return parsed


def has(cmds, *prefix):
    return any(c[: len(prefix)] == list(prefix) for c in cmds)


def metrics(raw):
    start = re.search(r"^##\s+quick start\s*$", raw, re.I | re.M)
    if not start:
        return None
    rest = raw[start.end() :]
    end = re.search(r"^##\s+", rest, re.M)
    quick = rest[: end.start()] if end else rest
    prompt = re.search(r"^>\s+\S", quick, re.M)
    fences = FENCES.findall(quick)
    first = next(
        (
            line.strip()
            for lang, block in fences
            if lang.lower() in ("sh", "bash", "shell", "powershell", "ps1", "text")
            for line in block.splitlines()
            if line.strip()
        ),
        "",
    )
    try:
        parts = shlex.split(first)
    except ValueError:
        parts = []
    targets = (
        sum(1 for x in parts if x in ("claude-code", "hermes-agent", "pi"))
        if "-a" in parts
        else 1
    )
    return {
        "whole": stats(raw),
        "install": stats(quick),
        "value": len(words_of(plain(raw[: start.start()]))),
        "to_use": len(words_of(plain(quick[: prompt.start()]))) if prompt else None,
        "primary": {
            "input": first,
            "characters": len(first),
            "tokens": len(parts),
            "flags": sum(x.startswith("-") for x in parts),
            "agents": targets,
        },
    }


def contract(
    raw,
    guide,
    market,
    plugin,
    package,
    version,
    receipt=False,
    windows=False,
    source="./skills",
):
    combined = raw + "\n" + guide
    cmds = commands(combined)
    m = metrics(raw)
    primary = m["primary"] if m else {"input": "", "agents": 0}
    try:
        primary_parts = shlex.split(primary["input"])
    except ValueError:
        primary_parts = []
    pins = set(re.findall(r"\bskills@(\d+\.\d+\.\d+)\b", combined))
    pi = package.get("pi", {})
    shell_blocks = [
        b
        for lang, b in FENCES.findall(combined)
        if lang.lower() in ("sh", "bash", "shell", "powershell", "ps1", "text")
    ]
    # Hermes blocks the hub install of this skill, so the live docs use npx. The
    # frozen audit draft predates that and pins its installer version.
    hermes_install = has(cmds, "hermes", "skills", "install", HERMES) or any(
        c[:4] == ["npx", "skills", "add", REPO] and "hermes-agent" in c for c in cmds
    )
    if version:
        installer = (
            pins == {version}
            and bool(re.search(r"skills-lock\.json", combined, re.I))
            and bool(re.search(r"\bversion\s*2\b|\bv2\b", combined, re.I))
            and "computedHash" in combined
        )
    else:
        adds = [c for c in cmds if c[:1] == ["npx"] and "add" in c[2:3]]
        installer = (
            not re.search(r"\bskills@\S", combined)
            and bool(adds)
            and all({"-g", "--global"} & set(c) for c in adds)
        )
    claude_block = any(
        has(
            commands("```sh\n" + b + "\n```"),
            "claude",
            "plugin",
            "install",
            "tiltrank@tiltrank",
        )
        and has(commands("```sh\n" + b + "\n```"), "claude", "plugin", "list")
        for b in shell_blocks
    )
    bad_links = False
    for block in shell_blocks:
        block_commands = commands("```sh\n" + block + "\n```")
        for c in block_commands:
            if (
                c[:1] == ["ln"]
                and c
                and any(
                    p in c[-1] for p in ("~/.claude/skills/", "~/.pi/agent/skills/")
                )
            ):
                parent = c[-1].rsplit("/", 1)[0]
                if not any(
                    x[:2] == ["mkdir", "-p"] and parent in x[2:] for x in block_commands
                ):
                    bad_links = True
    return {
        "C1 remote cycle": bool(receipt)
        and has(cmds, "pi", "install", PI)
        and has(cmds, "claude", "plugin", "install", "tiltrank@tiltrank")
        and hermes_install,
        "C2 runtime": bool(re.search(r"Python\s+3\.10", combined, re.I))
        and "python3" in combined
        and bool(re.search(r"\bextension\b", combined, re.I))
        and not bool(re.search(r"pure python, no dependencies", raw, re.I)),
        "C3 scope": bool(primary_parts)
        and primary["agents"] == 1
        and not set(primary_parts) & {"-y", "--yes"},
        "C4 installer": installer and bool(re.search(r"22\.20\.0", combined)),
        "C5 Claude": any(
            e.get("name") == plugin.get("name") == "tiltrank"
            and e.get("source") == source
            for e in market.get("plugins", [])
        )
        and (source != "./skills" or plugin.get("skills") == ["./tiltrank"])
        and claude_block
        and "/tiltrank:tiltrank" in combined,
        "C6 Pi": pi.get("skills") == ["./skills"]
        and pi.get("extensions") == ["./extensions/tiltrank.ts"]
        and {"@earendil-works/pi-coding-agent", "typebox"}
        <= package.get("peerDependencies", {}).keys()
        and has(cmds, "pi", "install", PI),
        "C7 Hermes": has(cmds, "hermes", "skills", "inspect", HERMES)
        and hermes_install
        and not has(cmds, "hermes", "plugins", "install"),
        "C8 public layout": hermes_install
        and any(
            c[:3] == ["gh", "skill", "install"]
            and REPO in c
            and "tiltrank" in c
            and "--agent" in c
            for c in cmds
        ),
        "C9 link parents": not bad_links,
        "C10 native Windows": bool(windows)
        and bool(re.search(r"\bPowerShell\b", combined, re.I)),
        "C11 verify": all(
            has(cmds, *prefix)
            for prefix in (
                ("pi", "list"),
                ("claude", "plugin", "list"),
                ("hermes", "skills", "list"),
            )
        )
        and bool(re.search(r"\b(?:look|check|verify|expect)\b", combined, re.I)),
        "C12 trials": has(cmds, "pi", "-e", PI)
        and has(cmds, "claude", "--plugin-dir", "." if source == "./" else source)
        and bool(re.search(r"\bHERMES_HOME\s*=", combined))
        and has(cmds, "hermes", "-s", "tiltrank"),
    }


def tripwires(m):
    if not m:
        return {"quick start": False}
    p, q, whole = m["primary"], m["install"], m["whole"]
    return {
        # 90, not the audit's 60: the Codex route lists `--agent` values and every
        # command carries its global, non-interactive flags.
        "words before prompt": m["to_use"] is not None and m["to_use"] <= 90,
        "install/value ratio": q["words"] <= m["value"] and m["value"] > 0,
        "install friction": 40 * sum(q["friction"].values()) <= q["words"],
        "whole friction": 40 * sum(whole["friction"].values()) <= whole["words"],
        "repeated warnings": not q["duplicate_warnings"]
        and not whole["duplicate_warnings"],
        "primary command": bool(p["input"])
        and p["characters"] <= 55
        and 0 < p["tokens"] <= 5
        and p["flags"] <= 1
        and p["agents"] == 1
        and not re.search(r"(?:^|\s)(?:-y|--yes)(?:\s|$)", p["input"]),
    }


def evaluate(raw, guide, market, plugin, package, version, source="./skills"):
    m = metrics(raw)
    checks = contract(raw, guide, market, plugin, package, version, source=source)
    gates = tripwires(m)
    return {
        "score": f"{sum(checks.values())}/12",
        "checks": checks,
        "metrics": m,
        "tripwires": gates,
        "pass": sum(checks.values()) >= 10 and all(gates.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="replay the audit draft against the frozen ledger",
    )
    args = parser.parse_args()
    ledger = json.loads(
        (ROOT / "verification/install-claims.json").read_text(encoding="utf-8")
    )
    review = ROOT / "docs/install-review"
    if args.snapshot:
        raw = (review / "README.md.in").read_text(encoding="utf-8")
        guide = (review / "install.md").read_text(encoding="utf-8")
        market, plugin, package = [
            json.loads((review / (n + ".json.in")).read_text(encoding="utf-8"))
            for n in ("marketplace", "plugin", "package")
        ]
        version = ledger["sources"]["npm"]["version"]
    else:
        raw = (ROOT / "README.md").read_text(encoding="utf-8")
        guide = (ROOT / "docs/install.md").read_text(encoding="utf-8")
        market, plugin, package = [
            json.loads((ROOT / p).read_text(encoding="utf-8"))
            for p in (
                ".claude-plugin/marketplace.json",
                "skills/.claude-plugin/plugin.json",
                "package.json",
            )
        ]
        version = None  # the live docs leave `npx skills` unpinned
    result = evaluate(
        raw,
        guide,
        market,
        plugin,
        package,
        version,
        source="./" if args.snapshot else "./skills",
    )
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
