#!/usr/bin/env python3
"""SKILL.md is the product; check_trace.py and rubric.py enforce it.

A rule only in prose isn't enforced, a rule only in code isn't followed. These
tests hold the two to each other: the instructions must not contradict
themselves, and every rule the checker fails a trace for must be stated where
the agent reads it.

    python3 scripts/test_skill_contract.py
"""

from __future__ import annotations

import fnmatch
import json
import os
import subprocess
import tempfile
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = (HERE.parent / "SKILL.md").read_text(encoding="utf-8")
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "eval"))

from check_trace import check  # noqa: E402  # pyright: ignore[reportMissingImports]


def section(heading: str) -> str:
    """Body of the markdown section whose heading starts with `heading`."""
    m = re.search(rf"^(#+) {re.escape(heading)}.*?$", SKILL, re.M)
    assert m, f"SKILL.md has no section {heading!r}"
    level = len(m.group(1))
    rest = SKILL[m.end() :]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.M)
    return rest[: end.start()] if end else rest


def table_rows(text: str) -> dict[str, list[str]]:
    rows = {}
    for line in text.splitlines():
        if line.startswith("|") and not set(line) <= set("|- "):
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows[cells[0]] = cells[1:]
    return rows


# --------------------------------------------------------------------------- #
# finding 4: one way to run the script
# --------------------------------------------------------------------------- #


def test_claude_invocation_is_what_allowed_tools_preapproves() -> None:
    """Keep the permission narrow and exercise the exact command with a spaced path."""
    rule = re.search(r"^allowed-tools:\s*Bash\((.+) \*\)\s*$", SKILL, re.M)
    assert rule, "expected the scoped Bash rule"
    claude = table_rows(section("2. Score"))["Claude Code"][0]
    shown = re.search(r"`([^`]*rubric\.py[^`]*)`", claude)
    assert shown, claude
    command = shown.group(1)
    assert command == rule.group(1) == 'python3 "${CLAUDE_SKILL_DIR}/scripts/rubric.py"'
    assert fnmatch.fnmatchcase(command + " --log", rule.group(1) + " *")
    assert not fnmatch.fnmatchcase(
        command.replace("rubric.py", "other.py") + " --log", rule.group(1) + " *"
    )
    spaced = "/tmp/skill path"
    assert fnmatch.fnmatchcase(
        command.replace("${CLAUDE_SKILL_DIR}", spaced) + " --log",
        rule.group(1).replace("${CLAUDE_SKILL_DIR}", spaced) + " *",
    )
    if os.name != "nt":
        with tempfile.TemporaryDirectory(prefix="skill path ") as directory:
            script = Path(directory) / "scripts" / "rubric.py"
            script.parent.mkdir()
            script.write_text('print("path works")\n', encoding="utf-8")
            result = subprocess.run(
                command,
                shell=True,
                env={**os.environ, "CLAUDE_SKILL_DIR": directory},
                capture_output=True,
                text=True,
                check=True,
            )
            assert result.stdout.strip() == "path works"
    assert "request approval for the call" in claude


def test_invocation_instructions_do_not_contradict() -> None:
    """'use it as written' and 'do not run the example as written' cannot both stand."""
    says_use = re.search(r"use it as written", SKILL)
    says_dont = re.search(r"Do not run the example as written", SKILL)
    assert not (says_use and says_dont), (
        "SKILL.md says both 'use it as written' and 'do not run it as written'"
    )
    # The example block keeps the pre-approved shape: interpreter, path, heredoc.
    example = re.search(
        r'```bash\n(python3 "<skill-dir>/scripts/rubric\.py"[^\n]*)\n', SKILL
    )
    assert example and "<<'JSON'" in example.group(1), (
        "the example must keep the heredoc form"
    )


# --------------------------------------------------------------------------- #
# issue #2: the recommendation goes first, on every harness
# --------------------------------------------------------------------------- #


def test_every_harness_puts_the_recommendation_first() -> None:
    """check_trace fails a marked option at index > 0 on every harness, so every
    harness row has to say so. Only the Hermes row used to."""
    rows = table_rows(section("4. Present the ask"))
    for harness in ("Claude Code", "Hermes Agent", "pi"):
        marker = rows[harness][1]
        assert re.search(r"\bfirst\b", marker), (
            f"{harness}: marker cell never says 'first': {marker!r}"
        )


# --------------------------------------------------------------------------- #
# issue #3: labels come from the payload
# --------------------------------------------------------------------------- #


def test_step4_requires_labels_from_the_payload() -> None:
    body = section("4. Present the ask")
    assert re.search(
        r"verbatim[^.]{0,160}payload|payload[^.]{0,160}verbatim", body, re.S
    ), "step 4 must say option labels are copied verbatim from the scored payload"


def test_template_offers_only_scored_feasible_labels() -> None:
    """The shape template used to offer an 'Option D' no payload ever scored."""
    payload = re.search(r"<<'JSON'\n(.*?)\nJSON", SKILL, re.S)
    assert payload
    choices = json.loads(payload.group(1))["choices"]
    feasible = {c["label"] for c in choices if c.get("feasible", True)}
    template = re.search(r"```text\n(.*?)```", section("4. Present the ask"), re.S)
    assert template
    offered = {
        lab.replace("(Recommended)", "").strip()
        for lab in re.findall(r'label: "([^"]+)"', template.group(1))
    }
    assert offered and offered <= feasible, (
        f"template offers {offered - feasible} that the payload never scored"
    )


def test_adding_a_candidate_routes_through_the_payload() -> None:
    """Step 1 tells the agent to add missing candidates; that must not collide
    with NO_INVENTED_OPTIONS. Say how an added one becomes legitimate."""
    step1 = section("1. Frame")
    assert re.search(r"add .{0,80}(payload|score)", step1, re.I | re.S), (
        "step 1 must say an added candidate is scored like any other before it is offered"
    )


def test_scored_addition_is_not_an_invented_option() -> None:
    """A candidate the agent added AND scored before the ask is legitimate."""
    trace = {
        "candidates": ["A", "B"],
        "events": [
            {
                "type": "rubric",
                "recommended": "A",
                "separated": True,
                "reasons": [],
                "excluded": [],
                "options_scored": ["A", "B", "A behind a flag"],
            },
            {"type": "escalation", "ran": False},
            {
                "type": "ask",
                "options": [
                    {"label": "A (Recommended)", "description": "Strong lead"},
                    {"label": "A behind a flag", "description": "Contested"},
                ],
            },
        ],
    }
    assert "NO_INVENTED_OPTIONS" not in check(trace)
    unscored = json.loads(json.dumps(trace))
    unscored["events"][0]["options_scored"] = ["A", "B"]
    assert "NO_INVENTED_OPTIONS" in check(unscored)


def test_live_rubric_events_carry_every_scored_label() -> None:
    """Live traces build rubric events from the log; they must say what was scored."""
    from check_trace import _verified_rubric_events  # pyright: ignore[reportMissingImports]

    run = {
        "verdict": {
            "recommended": "A",
            "separated": True,
            "reasons": [],
            "ranked": [{"label": "A"}, {"label": "Hybrid"}],
            "excluded": [{"label": "C"}],
        }
    }
    [event] = _verified_rubric_events([run])
    assert event["options_scored"] == ["A", "Hybrid", "C"] and event["excluded"] == [
        "C"
    ]


def test_live_rubric_events_carry_choice_aliases() -> None:
    """LEAN_NOT_A_REQUIREMENT reads aliases from the rubric event; a live trace
    builds that event from the log, so the projection must keep them."""
    from check_trace import _verified_rubric_events  # pyright: ignore[reportMissingImports]

    run = {
        "verdict": {
            "recommended": None,
            "separated": False,
            "reasons": [],
            "ranked": [{"label": "Fast local build"}, {"label": "Slow remote build"}],
            "excluded": [],
        },
        "choices": [
            {"label": "Fast local build", "aliases": ["Fast"]},
            {"label": "Slow remote build"},
        ],
    }
    [event] = _verified_rubric_events([run])
    assert event["aliases"] == ["Fast"]


# --------------------------------------------------------------------------- #
# review 2026-11-11, phase 0: SKILL.md must not teach the demo
# --------------------------------------------------------------------------- #

LINE_BUDGET = 543  # SKILL.md on 2026-11-11; a phase that adds prose removes as much


def _example_payload() -> dict:
    payload = re.search(r"<<'JSON'\n(.*?)\nJSON", SKILL, re.S)
    assert payload
    return json.loads(payload.group(1))


def test_skill_md_stays_within_the_line_budget() -> None:
    lines = SKILL.count("\n")
    assert lines <= LINE_BUDGET, f"SKILL.md is {lines} lines, budget is {LINE_BUDGET}"


def test_portable_metadata_is_a_string_map_and_host_keys_are_scoped() -> None:
    """Agent Skills `metadata` is a string-to-string map (issue 58). Only the
    documented host extension (`hermes`) may hold a non-string value, and the
    README must not claim strict spec compliance while it does."""
    front = SKILL.split("---", 2)[1]
    block = re.search(r"^metadata:\n((?:[ ]{2}.*\n?)+)", front, re.M)
    assert block, "metadata block not found"
    top = re.findall(r"^[ ]{2}(\w+):[ ]*(.*)$", block.group(1), re.M)
    portable = {k: v for k, v in top if k != "hermes"}
    assert portable == {"origin": "custom"}, portable
    assert all(v and not v.startswith(("[", "{")) for v in portable.values())
    assert {k for k, _ in top} - set(portable) == {"hermes"}
    readme = (Path(__file__).resolve().parents[3] / "README.md").read_text(
        encoding="utf-8"
    )
    assert "spec--compliant" not in readme


def test_payload_example_does_not_show_a_confident_lead() -> None:
    """The example used to be the demo's exact vectors, so every run was primed
    with a `Separated` lead shaped like the demo's. It must escalate instead."""
    from rubric import rank_choices  # pyright: ignore[reportMissingImports]

    payload = _example_payload()
    verdict = rank_choices(
        payload["choices"], payload.get("weights"), payload.get("requirements")
    )
    assert verdict.band != "Separated", f"example comes back {verdict.band}"
    assert verdict.escalate, "the example should show what an ESCALATE line looks like"


def _dev_set_nouns() -> list[str]:
    scenarios = json.loads(
        (HERE / "eval" / "scenarios.json").read_text(encoding="utf-8")
    )
    nouns = {c for s in scenarios for c in s.get("candidates", [])}
    nouns |= {"cache", "infra", "restart", "single box"}
    return sorted(n for n in nouns if len(n) > 3)


def test_example_and_template_carry_no_domain_noun() -> None:
    """The engine has no domain logic; the skill's own examples must not push
    one scenario's reasoning (cache, infra, single box) into every decision."""
    text = _example_payload()
    blob = json.dumps(text) + "\n"
    template = re.search(r"```text\n(.*?)```", section("4. Present the ask"), re.S)
    assert template
    blob += template.group(1)
    hits = [
        n
        for n in _dev_set_nouns()
        if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", blob, re.I)
    ]
    assert not hits, f"domain nouns in the example or template: {hits}"


# --------------------------------------------------------------------------- #
# every checker rule: stated in SKILL.md, and guarded by a fixture
# --------------------------------------------------------------------------- #

CHECK_TRACE = HERE / "eval" / "check_trace.py"
EMITTED = re.compile(r'bad\.append\("([A-Z_]+)"\)')


def _normalise(text: str) -> str:
    return " ".join(text.replace("*", "").split())


def test_every_emitted_rule_is_registered() -> None:
    import check_trace  # pyright: ignore[reportMissingImports]

    emitted = set(EMITTED.findall(CHECK_TRACE.read_text(encoding="utf-8")))
    assert emitted == set(check_trace.RULES), (
        f"emitted but unregistered: {emitted - set(check_trace.RULES)}; "
        f"registered but never emitted: {set(check_trace.RULES) - emitted}"
    )


def test_every_rule_is_stated_in_skill_md() -> None:
    """A rule only in code isn't followed. Each rule id quotes its SKILL.md sentence."""
    import check_trace  # pyright: ignore[reportMissingImports]

    skill = _normalise(SKILL)
    missing = {
        code: quote
        for code, quote in check_trace.RULES.items()
        if _normalise(quote) not in skill
    }
    assert not missing, f"rule wording not found in SKILL.md: {missing}"


def test_every_rule_goes_red_when_disabled() -> None:
    """Mutation test. Delete each rule's `bad.append` from the source, reload the
    module, and run the fixtures: at least one must fail, or the rule is unguarded."""
    import check_trace  # pyright: ignore[reportMissingImports]

    source = CHECK_TRACE.read_text(encoding="utf-8")
    cases = json.loads((HERE / "eval" / "fixtures.json").read_text(encoding="utf-8"))
    unguarded = []
    for code in check_trace.RULES:
        mutant = source.replace(f'bad.append("{code}")', "pass")
        assert mutant != source, code
        ns: dict = {"__name__": "check_trace_mutant", "__file__": str(CHECK_TRACE)}
        exec(compile(mutant, str(CHECK_TRACE), "exec"), ns)  # noqa: S102 - our own source
        red = [
            c["name"]
            for c in cases
            if ns["check"](c["trace"]) != sorted(c["expect_violations"])
        ]
        if not red:
            unguarded.append(code)
    assert not unguarded, (
        f"no fixture goes red when these rules are disabled: {unguarded}"
    )


def run_all() -> None:
    tests = [
        v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)
    ]
    failed = []
    for t in tests:
        try:
            t()
        except Exception as exc:  # noqa: BLE001 - report every red test
            failed.append(t.__name__)
            print(f"FAIL {t.__name__}: {type(exc).__name__}: {str(exc)[:300]}")
    if failed:
        print(f"skill contract: {len(failed)}/{len(tests)} tests failed")
        sys.exit(1)
    print(f"skill contract: {len(tests)} tests passed")


if __name__ == "__main__":
    run_all()
