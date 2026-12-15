#!/usr/bin/env python3
"""Frozen verifier for Phase 13 (#43): decision record, adapter parity, installs.

Run: python3 verification/phase13.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / ".claude/skills/tiltrank/scripts"
sys.path[:0] = [str(S), str(S / "eval")]
FAILURES: list[str] = []


def check(name: str, fn) -> None:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        FAILURES.append(f"{name}: {type(exc).__name__}: {str(exc)[:400]}")
        print(f"FAIL {name}: {type(exc).__name__}: {str(exc)[:400]}")
    else:
        print(f"ok   {name}")


def _demo():
    import rubric

    payload = json.loads((ROOT / "docs/demo/payload.json").read_text(encoding="utf-8"))
    verdict = rubric.rank_choices(**payload)
    return rubric, payload, verdict


# --------------------------------------------------------------------------- #
# 13a decision records, opaque IDs, legacy history
# --------------------------------------------------------------------------- #


def t_13a_decision_states_and_rejections() -> None:
    rubric, payload, verdict = _demo()
    # Excluded demo option is never a confirmed pick.
    excluded = verdict.excluded[0].label
    state = rubric.decision_state(dict(payload, pick=excluded), verdict)
    assert state["confirmed_pick"] is None
    assert state["attempted_override"] == excluded
    try:
        rubric.decision_fields(dict(payload, pick=excluded), verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("excluded pick was accepted as confirmed")

    # Excluded by opaque ID is still never a confirmed pick.
    with_ids = rubric.assign_choice_ids(payload["choices"])
    ex_id = next(c["id"] for c in with_ids if c["label"] == excluded)
    by_id = dict(payload, choices=with_ids, pick_id=ex_id)
    id_state = rubric.decision_state(by_id, verdict)
    assert id_state["confirmed_pick"] is None
    assert id_state["attempted_override"] == excluded
    for bad in (by_id, dict(by_id, pick=excluded)):
        try:
            rubric.decision_fields(bad, verdict)
        except ValueError:
            pass
        else:
            raise AssertionError("excluded opaque id was accepted as confirmed")

    # Eligible pick.
    ok = rubric.decision_state(dict(payload, pick="Signed cookies"), verdict)
    assert ok["confirmed_pick"] == "Signed cookies"
    assert ok["attempted_override"] is None
    assert ok["abstention"] is False and ok["expired"] is False
    assert ok["revised_decision_required"] is False
    assert rubric.decision_fields(dict(payload, pick="Signed cookies"), verdict) == (
        "Signed cookies",
        False,
    )

    # Never offered label under --offered list.
    narrow = dict(payload, pick="Redis", choices_offered=["Signed cookies", "Postgres table"])
    state2 = rubric.decision_state(narrow, verdict)
    assert state2["confirmed_pick"] is None
    assert state2["attempted_override"] == "Redis"
    try:
        rubric.decision_fields(narrow, verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("never-offered pick was accepted as confirmed")

    # Abstention and expiry are closed states distinct from a pick.
    abst = rubric.decision_state(dict(payload, abstained=True), verdict)
    assert abst["abstention"] is True and abst["confirmed_pick"] is None
    expired = rubric.decision_state(dict(payload, timed_out=True), verdict)
    assert expired["expired"] is True and expired["confirmed_pick"] is None

    # Free-text Other is a revised decision, never an immediate pick.
    other = rubric.decision_state(
        dict(payload, pick="My own store", pick_source="other"), verdict
    )
    assert other["confirmed_pick"] is None
    assert other["attempted_override"] == "My own store"
    assert other["revised_decision_required"] is True
    try:
        rubric.decision_fields(dict(payload, pick="My own store"), verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("new free-text candidate was accepted as a confirmed pick")


def t_13a_opaque_ids_and_revisions() -> None:
    rubric, payload, verdict = _demo()
    a = rubric.assign_choice_ids([{"label": "Alpha"}, {"label": "Beta"}])
    b = rubric.assign_choice_ids([{"label": "Beta"}, {"label": "Alpha"}])
    by_a = {c["label"]: c["id"] for c in a}
    by_b = {c["label"]: c["id"] for c in b}
    assert by_a == by_b
    assert all(c["id"] and c["id"] not in ("Alpha", "Beta") for c in a)
    dup = rubric.assign_choice_ids([{"label": "Ａｌｐｈａ"}, {"label": "Alpha"}])
    assert len({c["id"] for c in dup}) == 2

    with_ids = rubric.assign_choice_ids(payload["choices"])
    id_for = {c["label"]: c["id"] for c in with_ids}
    offered = [id_for["Signed cookies"], id_for["Postgres table"], id_for["Redis"]]
    p = dict(
        payload,
        choices=with_ids,
        choices_offered=offered,
        menu_revision="rev-7",
        pick_id=id_for["Postgres table"],
    )
    state = rubric.decision_state(p, verdict)
    assert state["confirmed_pick"] == "Postgres table"
    assert state["confirmed_id"] == id_for["Postgres table"]
    assert state["menu_revision"] == "rev-7"
    assert state["choices_offered"] == offered
    assert rubric.decision_fields(p, verdict) == ("Postgres table", False)

    # Identity never inferred from the recommendation text.
    bad = dict(p, pick_id="unknown-opaque-id")
    try:
        rubric.decision_fields(bad, verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("unknown opaque id fell back to a label")

    # Label and id must agree when both are present.
    mismatch = dict(p, pick="Signed cookies")
    try:
        rubric.decision_fields(mismatch, verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("disagreeing pick label and pick_id accepted")

    # Non-offered eligible id rejected when choices_offered is explicit.
    not_offered = dict(p, choices_offered=[id_for["Signed cookies"]], pick_id=id_for["Redis"])
    try:
        rubric.decision_fields(not_offered, verdict)
    except ValueError:
        pass
    else:
        raise AssertionError("eligible but unoffered opaque id accepted")

    # Multi-select is for narrowing, not confirmation.
    narrowing = dict(
        payload,
        choices=with_ids,
        choices_offered=offered,
        selected_ids=[id_for["Signed cookies"], id_for["Redis"]],
        multi_select=True,
    )
    nstate = rubric.decision_state(narrowing, verdict)
    assert nstate["narrowing_only"] is True and nstate["confirmed_pick"] is None


def t_13a_log_preserves_states_and_legacy() -> None:
    import rubric

    payload = json.loads((ROOT / "docs/demo/payload.json").read_text(encoding="utf-8"))
    verdict = rubric.rank_choices(**payload)
    with tempfile.TemporaryDirectory() as td:
        log = Path(td) / "d.log"
        old_base = os.environ.get("TILTRANK_LOG_BASE")
        os.environ["TILTRANK_LOG_BASE"] = td
        try:
            rubric.append_log(Path(log), dict(payload, pick="Signed cookies"), verdict)
            rubric.append_log(Path(log), dict(payload, abstained=True), verdict)
            rubric.append_log(Path(log), dict(payload, timed_out=True), verdict)
        finally:
            if old_base is None:
                os.environ.pop("TILTRANK_LOG_BASE", None)
            else:
                os.environ["TILTRANK_LOG_BASE"] = old_base
        rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        assert rows[0]["kind"] == "decision" and rows[0]["pick"] == "Signed cookies"
        assert rows[0]["decision_state"]["confirmed_pick"] == "Signed cookies"
        assert rows[1]["decision_state"]["abstention"] is True and rows[1]["pick"] is None
        assert rows[1]["kind"] == "decision"
        assert rows[2]["decision_state"]["expired"] is True and rows[2]["pick"] is None
        excluded_label = verdict.excluded[0].label
        rubric.append_override_attempt(
            Path(log), dict(payload, pick=excluded_label), verdict
        )
        with_ids = rubric.assign_choice_ids(payload["choices"])
        ex_id = next(c["id"] for c in with_ids if c["label"] == excluded_label)
        rubric.append_override_attempt(
            Path(log),
            dict(payload, choices=with_ids, pick_id=ex_id),
            verdict,
        )
        rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        assert len(rows) == 5
        for row in rows[3:]:
            assert row["kind"] == "override_attempt"
            assert row["pick"] is None
            assert row["decision_state"]["confirmed_pick"] is None
            assert row["decision_state"]["attempted_override"] == excluded_label
        legacy = rubric.normalize_decision_record(
            {"kind": "decision", "pick": "Alpha", "timed_out": False}
        )
        assert legacy["legacy"] is True and legacy["verified"] is False
        assert legacy["pick"] == "Alpha"
        current = rubric.normalize_decision_record(rows[0])
        assert current["legacy"] is False


# --------------------------------------------------------------------------- #
# 13b/13c adapter boundaries and optional MCP capability table
# --------------------------------------------------------------------------- #


def t_13bc_adapter_docs_and_capabilities() -> None:
    parity = (ROOT / "docs/adapter-parity.md").read_text(encoding="utf-8").lower()
    for term in (
        "description",
        "other",
        "keyboard",
        "parent abort",
        "ui error",
        "decline",
        "expiry",
        "clarification",
        "recommended",
        "choices_offered",
        "multi_select",
        "narrowing",
        "pre-tool",
        "post-tool",
        "stop",
        "headless ask remains unobserved",
    ):
        assert term in parity, term
    porting = (ROOT / "docs/porting-hermes-pi.md").read_text(encoding="utf-8").lower()
    for term in (
        "capability table",
        "sep-2640",
        "sep-2322",
        "2026-07-28",
        "elicitation",
        "accept",
        "decline",
        "cancel",
        "fallback",
        "not require mcp",
        "tested",
        "unverified",
        # 2026-07-28 elicitation is a multi round-trip result, not a
        # server-to-client request, and capabilities travel per request.
        "input_required",
        "inputresponses",
        "clientcapabilities",
        "sep-2640 is the skills extension",
    ):
        assert term in porting, term
    assert "two\nelicitation seps" not in porting and "two elicitation seps" not in porting
    assert "elicitation request, server to client" not in porting


# --------------------------------------------------------------------------- #
# 13d install contract negative cases, pins, recovery, qualification credit
# --------------------------------------------------------------------------- #


def _install():
    import test_install_contract as tic  # type: ignore[import-not-found]

    return tic


def t_13d_installer_pins_and_runtime_separation() -> None:
    tic = _install()
    pins = tic.installer_pins()
    assert pins["python_runtime"].startswith(">=3.10")
    assert pins["skills_cli"]["version"] == "1.7.4"
    assert pins["skills_cli"]["tested_date"].count("-") == 2
    assert pins["skills_cli"]["telemetry_opt_out"] == "DISABLE_TELEMETRY=1"
    assert pins["skills_cli"]["lockfile"] is True
    assert pins["skills_cli"]["removal_scope"]
    assert pins["pi"]["version"] == "1.7.0"
    assert pins["pi"]["tested_date"].count("-") == 2
    assert pins["optional_installer"] is True and pins["optional_pi"] is True
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    assert "python 3.10" in readme or "python >= 3.10" in readme
    assert "requirements" in readme


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def t_13d_disposable_profile_diagnostics() -> None:
    tic = _install()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # Empty profile loads nothing and must not report healthy.
        empty_hermes = tmp / "hermes-empty"
        empty_hermes.mkdir()
        empty_issues = tic.diagnose_profile(empty_hermes, "hermes", checkout_root=ROOT)
        assert empty_issues, "empty profile reported healthy"
        assert all(i.get("path") and i.get("recovery") for i in empty_issues)

        # A stale copy inside external_dirs is diagnosed too.
        ext_root = tmp / "stale-external"
        stale_external = ext_root / "tiltrank"
        _write(stale_external / "SKILL.md", "stale external copy")
        home = tmp / "hermes-external-stale"
        _write(
            home / ".hermes/config.yaml",
            f"skills:\n  external_dirs:\n    - {ext_root}\n",
        )
        ext_issues = tic.diagnose_profile(home, "hermes", checkout_root=ROOT)
        assert ext_issues, "stale external_dirs copy reported healthy"
        assert any(str(ext_root) in i["path"] for i in ext_issues), ext_issues

        # Claude profile diagnostics: healthy, stale, empty.
        home = tmp / "claude-ok"
        local = home / ".claude/skills/tiltrank"
        local.mkdir(parents=True)
        for rel in ("SKILL.md", "scripts/rubric.py"):
            dest = local / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / ".claude/skills/tiltrank" / rel).read_bytes())
        assert tic.diagnose_profile(home, "claude", checkout_root=ROOT) == []
        home = tmp / "claude-stale"
        _write(home / ".claude/skills/tiltrank/SKILL.md", "old claude copy")
        c_issues = tic.diagnose_profile(home, "claude", checkout_root=ROOT)
        assert any(str(home / ".claude/skills") in i["path"] for i in c_issues), c_issues
        home = tmp / "claude-empty"
        home.mkdir()
        assert tic.diagnose_profile(home, "claude", checkout_root=ROOT), "empty claude healthy"

        # Healthy Hermes: external_dirs points at the checkout, no shadowing copy.
        home = tmp / "hermes-ok"
        _write(
            home / ".hermes/config.yaml",
            f"skills:\n  external_dirs:\n    - {ROOT / '.claude/skills'}\n",
        )
        assert tic.diagnose_profile(home, "hermes", checkout_root=ROOT) == []

        # Stale Hermes copy shadows external_dirs.
        home = tmp / "hermes-stale"
        _write(
            home / ".hermes/config.yaml",
            f"skills:\n  external_dirs:\n    - {ROOT / '.claude/skills'}\n",
        )
        _write(home / ".hermes/skills/productivity/tiltrank/SKILL.md", "stale copy")
        issues = tic.diagnose_profile(home, "hermes", checkout_root=ROOT)
        stale = [i for i in issues if i["code"] == "stale_shadow"]
        assert stale, issues
        assert str(home / ".hermes/skills") in stale[0]["path"]
        assert "remove" in stale[0]["recovery"].lower() or "update" in stale[0]["recovery"].lower()

        # Missing configured directory.
        home = tmp / "missing-dir"
        _write(
            home / ".hermes/config.yaml",
            "skills:\n  external_dirs:\n    - /nonexistent/tiltrank-skills\n",
        )
        issues = tic.diagnose_profile(home, "hermes", checkout_root=ROOT)
        assert any(i["code"] == "missing_directory" for i in issues), issues

        # Broken Pi relative link.
        home = tmp / "pi-broken"
        _write(home / ".pi/agent/settings.json", json.dumps({"packages": [str(ROOT / "extensions")]}))
        link = home / ".pi/agent/skills/tiltrank"
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(tmp / "does-not-exist")
        issues = tic.diagnose_profile(home, "pi", checkout_root=ROOT)
        assert any(i["code"] == "broken_link" for i in issues), issues

        # Missing extension package.
        home = tmp / "pi-missing-ext"
        _write(
            home / ".pi/agent/settings.json",
            json.dumps({"packages": [str(tmp / "no-such-extension")]}),
        )
        target = home / ".pi/agent/skills/tiltrank"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(ROOT / ".claude/skills/tiltrank", target_is_directory=True)
        issues = tic.diagnose_profile(home, "pi", checkout_root=ROOT)
        assert any(i["code"] == "missing_extension" for i in issues), issues
        ext_issue = next(i for i in issues if i["code"] == "missing_extension")
        assert "pi install ./extensions" in ext_issue["recovery"]

        # Duplicate discovery: valid local copy plus external_dirs entry.
        home = tmp / "hermes-dupe"
        _write(
            home / ".hermes/config.yaml",
            f"skills:\n  external_dirs:\n    - {ROOT / '.claude/skills'}\n",
        )
        local = home / ".hermes/skills/productivity/tiltrank"
        local.mkdir(parents=True)
        for rel in ("SKILL.md", "scripts/rubric.py"):
            dest = local / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / ".claude/skills/tiltrank" / rel).read_bytes())
        issues = tic.diagnose_profile(home, "hermes", checkout_root=ROOT)
        assert any(i["code"] == "duplicate_discovery" for i in issues), issues

        # Healthy Pi profile.
        home = tmp / "pi-ok"
        _write(home / ".pi/agent/settings.json", json.dumps({"packages": [str(ROOT / "extensions")]}))
        target = home / ".pi/agent/skills/tiltrank"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(ROOT / ".claude/skills/tiltrank", target_is_directory=True)
        assert tic.diagnose_profile(home, "pi", checkout_root=ROOT) == []

        # Loaded location + content digest checked separately from tool availability.
        loaded = tic.check_loaded_skill(home, "pi", checkout_root=ROOT)
        assert loaded["matches_checkout"] is True and loaded["location"]
        stale_loaded = tic.check_loaded_skill(
            tmp / "hermes-stale", "hermes", checkout_root=ROOT
        )
        assert stale_loaded["matches_checkout"] is False
        assert stale_loaded["location"]


def t_13d_installer_actions_and_skip_credit() -> None:
    tic = _install()
    state = {"tiltrank:claude": "old", "user:keep": "x", "unrelated": {"a": 1}}
    installed = tic.apply_installer_action(state, "install")
    assert installed["user:keep"] == "x" and installed["unrelated"] == {"a": 1}
    assert all(str(v) != "old" for k, v in installed.items() if k.startswith("tiltrank:"))
    repeat = tic.apply_installer_action(installed, "repeat_install")
    assert repeat == installed
    removed = tic.apply_installer_action(repeat, "remove")
    assert "user:keep" in removed and "unrelated" in removed
    assert not any(k.startswith("tiltrank:") for k in removed)
    skipped = tic.install_qualification(None, require=False)
    assert skipped["status"] == "skipped" and skipped["qualified"] is False
    assert skipped["credit"] is False
    required = tic.install_qualification(None, require=True)
    assert required["qualified"] is False and required["credit"] is False
    ok = tic.install_qualification(sys.executable, require=True)
    assert ok["qualified"] is True
    fake = tic.install_qualification("/no/such/pi-binary", require=True)
    assert fake["qualified"] is False and fake["credit"] is False
    fake_opt = tic.install_qualification("/no/such/pi-binary", require=False)
    assert fake_opt["qualified"] is False and fake_opt["credit"] is False


def t_13e_evidence_digests_bind_the_verifiers() -> None:
    """docs/phase13-evidence.md claims a run of specific verifier files.

    The recorded SHA-256 of each verifier must be the file as it stands, so a
    reader running the page's command checks the claim against the verifier
    that produced it. Editing a verifier without re-running it and updating the
    table fails here.
    """
    import hashlib
    import re

    doc = (ROOT / "docs/phase13-evidence.md").read_text(encoding="utf-8")
    rows = dict(re.findall(r"^\| `(verification/[^`]+)` \| `([0-9a-f]{64})` \|$", doc, re.M))
    assert set(rows) == {"verification/phase13.py", "verification/phase13_pi.mjs"}, rows
    for rel, recorded in rows.items():
        # Windows checkouts may convert to CRLF; the digest is of the LF file.
        data = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha256(data).hexdigest()
        assert actual == recorded, f"{rel}: evidence records {recorded}, file is {actual}"


def run() -> int:
    checks = [
        ("13a decision states/rejections", t_13a_decision_states_and_rejections),
        ("13a opaque ids/revisions", t_13a_opaque_ids_and_revisions),
        ("13a log states/legacy", t_13a_log_preserves_states_and_legacy),
        ("13b/c adapter docs/capability table", t_13bc_adapter_docs_and_capabilities),
        ("13d installer pins/runtime split", t_13d_installer_pins_and_runtime_separation),
        ("13d disposable profile diagnostics", t_13d_disposable_profile_diagnostics),
        ("13d installer actions/skip credit", t_13d_installer_actions_and_skip_credit),
        ("13e evidence digests bind the verifiers", t_13e_evidence_digests_bind_the_verifiers),
    ]
    for name, fn in checks:
        check(name, fn)
    if FAILURES:
        print(f"\nphase13 verifier: {len(FAILURES)}/{len(checks)} failed")
        return 1
    print(f"\nphase13 verifier: {len(checks)}/{len(checks)} passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
