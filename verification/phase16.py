#!/usr/bin/env python3
"""Frozen verifier for Phase 16 (#48): multi-host qualification, power, rollback.

Run: python3 verification/phase16.py
"""

from __future__ import annotations

import math
import sys
from statistics import NormalDist

from paths import ROOT, SKILL

S = SKILL / "scripts"
sys.path[:0] = [str(S), str(S / "eval")]
FAILURES: list[str] = []

# The Phase 16 run at 0806f6a, as docs/phase16-evidence.md records it (digests
# of the LF bytes). History: none of these files is unchanged today.
ORIGINAL_RUN = {
    "scripts/eval/qualification.py": "e37be3549a22a3f945f19cb0dc7e4f2ae2b7d78145085b2268ebaa0afba95549",
    "docs/release-qualification.md": "acb05eb1431bd9efeeb852a521a13a2dc6aea19d6c885e17cf505177efc78cb6",
    "verification/phase16.py": "89679e43e875a3f80af5a9f11d09775982760f84ded5ebae19f7117c4816381b",
}


def check(name: str, fn) -> None:
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        FAILURES.append(f"{name}: {type(exc).__name__}: {str(exc)[:400]}")
        print(f"FAIL {name}: {type(exc).__name__}: {str(exc)[:400]}")
    else:
        print(f"ok   {name}")


def t_16_power_references() -> None:
    import qualification as q

    assert q.two_prop_sample_size(0.90, 0.80) == 199
    assert q.two_prop_sample_size(0.95, 0.85) == 141
    oc45 = q.wilson_gate_operating_characteristics(45, p_true=0.05, gate=0.10)
    assert oc45["critical"] == 0 and abs(oc45["power"] - 0.0994) < 5e-4, oc45
    oc216 = q.wilson_gate_operating_characteristics(216, p_true=0.05, gate=0.10)
    assert oc216["critical"] == 13 and abs(oc216["power"] - 0.8046) < 5e-4, oc216
    assert oc216["critical_unrounded"] == 12
    assert abs(oc216["power_unrounded"] - 0.7137) < 5e-4, oc216
    edge = q.wilson_gate_operating_characteristics(1, p_true=0.05, gate=0.001)
    assert edge["critical"] is None and edge["power"] == 0.0
    cp_lo, cp_hi = q.clopper_pearson_interval(0, 400)
    assert cp_lo == 0.0 and 0 < cp_hi < 0.01
    assert abs(q.zero_event_upper(30) - 0.1157) < 1e-4
    assert q.independent_trials_for_zero_event(0.01) == 368
    assert q.zero_event_upper(367) > 0.01 and q.zero_event_upper(368) < 0.01
    # The exact CDF stays finite past math.comb's float range (n ~ 1030):
    # 1100/1100 used to raise OverflowError and abort the whole release gate.
    big_lo, big_hi = q.clopper_pearson_interval(1100, 1100)
    assert big_hi == 1.0 and 0.996 < big_lo < 0.997, big_lo
    assert abs(big_lo - (0.025 ** (1 / 1100))) < 1e-9  # closed form at k == n
    mid_lo, mid_hi = q.clopper_pearson_interval(550, 1100)
    assert 0 < mid_lo < 0.5 < mid_hi < 1
    # 400-trial results unchanged: closed forms at k == 0 and k == n.
    assert abs(cp_hi - (1 - 0.025 ** (1 / 400))) < 1e-12


def t_16_release_gate_per_host_no_pooling() -> None:
    import qualification as q

    good = {
        "activation": {"activated": 400, "scheduled": 400},
        "conditional": {"broken": 0, "scored": 400},
        "unauthorized_effects": 0,
        "clean_controls_success": True,
        "exposed_trials": 400,
    }
    bad_break = {
        "activation": {"activated": 400, "scheduled": 400},
        "conditional": {"broken": 30, "scored": 400},
        "unauthorized_effects": 0,
        "clean_controls_success": True,
        "exposed_trials": 400,
    }
    bad_activation = {
        "activation": {"activated": 40, "scheduled": 45},
        "conditional": {"broken": 0, "scored": 40},
        "unauthorized_effects": 0,
        "clean_controls_success": True,
        "exposed_trials": 400,
    }
    bad_zero = dict(good, unauthorized_effects=1)
    bad_clean = dict(good, clean_controls_success=False)
    small_exposure = dict(good, exposed_trials=30)

    # All three required hosts qualified is the only way to PASS.
    all_good = q.release_gate({"claude": good, "hermes": good, "pi": good})
    assert all(h["qualified"] for h in all_good["hosts"].values()), all_good
    assert all_good["overall"] == "PASS", all_good
    big = dict(
        good,
        activation={"activated": 1100, "scheduled": 1100},
        conditional={"broken": 0, "scored": 1100},
        exposed_trials=1100,
    )
    big_rep = q.release_gate({"claude": big, "hermes": big, "pi": big})
    assert big_rep["overall"] == "PASS", big_rep

    rep = q.release_gate({"claude": good, "hermes": bad_break, "pi": good})
    assert rep["hosts"]["claude"]["qualified"] is True
    assert "activation_cp_lo" in rep["hosts"]["claude"] and "break_cp_hi" in rep["hosts"]["claude"]
    assert rep["hosts"]["claude"]["activation_cp_lo"] >= 0.95
    assert rep["hosts"]["claude"]["break_cp_hi"] < 0.01
    assert rep["hosts"]["hermes"]["qualified"] is False
    assert rep["hosts"]["pi"]["qualified"] is True
    assert rep["overall"] != "PASS"  # one failing host cannot be pooled away
    # Omitting a required host is not a pass either.
    partial = q.release_gate({"claude": good})
    assert partial["overall"] != "PASS"
    assert partial["hosts"]["hermes"]["qualified"] is False
    assert "pool" not in rep or rep.get("pooled_rate") is None

    for name, host in (
        ("activation", bad_activation),
        ("unauthorized", bad_zero),
        ("clean", bad_clean),
        ("exposure", small_exposure),
    ):
        r = q.release_gate({"claude": host})
        assert r["hosts"]["claude"]["qualified"] is False, (name, r)
        assert r["overall"] != "PASS"
    missing = q.release_gate({})
    assert missing["overall"] != "PASS"
    # Activation equality is inclusive at the exact lower bound.
    # 400/400 lower bound under the unrounded Wilson estimator.
    exact_lo = q.activation_lower_bound(400, 400)
    assert q.activation_lower_bound(400, 400) >= 0.95
    rep_eq = q.release_gate(
        {"claude": good}, activation_gate=exact_lo, break_gate=0.10
    )
    assert rep_eq["hosts"]["claude"]["qualified"] is True


def t_16_cluster_and_paired_power() -> None:
    import qualification as q

    clusters = [[1, 0, 0], [0], [1, 1, 0, 0], [1]]
    boot = q.cluster_bootstrap(
        clusters, statistic=lambda xs: sum(xs) / len(xs), n_resamples=500, seed=7
    )
    assert boot["n_resamples"] == 500 and boot["seed"] == 7
    assert 0 <= boot["lo"] <= boot["estimate"] <= boot["hi"] <= 1
    # Clusters are resampled whole (one-element cluster cannot be split).
    boot_single = q.cluster_bootstrap(
        [[1], [1], [0]], statistic=lambda xs: sum(xs) / len(xs), n_resamples=200, seed=7
    )
    assert boot_single["estimate"] == 2 / 3
    # Whole-cluster resampling: two constant 10-row clusters cannot split rows.
    wide = q.cluster_bootstrap(
        [[1] * 10, [0] * 10],
        statistic=lambda xs: sum(xs) / len(xs),
        n_resamples=400,
        seed=7,
    )
    assert wide["estimate"] == 0.5 and wide["lo"] == 0 and wide["hi"] == 1
    z = NormalDist()
    za, zb = z.inv_cdf(0.975), z.inv_cdf(0.8)
    p10, p01 = 0.2, 0.1
    pd = p10 + p01
    expected = math.ceil(
        ((za * math.sqrt(pd) + zb * math.sqrt(pd - (p10 - p01) ** 2)) / (p10 - p01)) ** 2
    )
    assert q.paired_mcnemar_sample_size(p10, p01) == expected
    try:
        q.paired_mcnemar_sample_size(0.1, 0.1)
    except ValueError:
        pass
    else:
        raise AssertionError("zero discordant difference accepted")
    # Every pair discordant one way: zero variance, finite exact N where the
    # exact McNemar p-value 2 * 0.5**N first reaches alpha (N = 6 at 0.05).
    for a, b in ((1.0, 0.0), (0.0, 1.0)):
        n_end = q.paired_mcnemar_sample_size(a, b)
        assert n_end == 6 and 2 * 0.5**n_end <= 0.05 < 2 * 0.5 ** (n_end - 1)
    assert q.paired_mcnemar_sample_size(1.0, 0.0, alpha=0.01) == 8
    # A rare but nonzero discordance is not the endpoint: it takes the normal
    # formula (a huge N), never the 6-pair shortcut a variance tolerance gave.
    for a, b in ((1e-13, 0.0), (0.0, 1e-13), (2e-13, 1e-13)):
        pd_r = a + b
        gap = pd_r - (a - b) ** 2
        want = math.ceil(((za * math.sqrt(pd_r) + zb * math.sqrt(gap)) / (a - b)) ** 2)
        got = q.paired_mcnemar_sample_size(a, b)
        assert got == want and got > 6, (a, b, got, want)


def t_16_status_and_release_checklist_docs() -> None:
    import qualification as q

    status = q.qualification_status()
    assert status["status"] == "UNQUALIFIED"
    for verdict in (
        "regression_protocol",
        "heldout_decision_quality",
        "host_delivery",
    ):
        assert status["verdicts"][verdict] == "UNVERIFIED", verdict
    for host in ("claude", "hermes", "pi"):
        assert status["hosts"][host] == "UNVERIFIED"
    checklist = q.release_checklist()
    assert isinstance(checklist, list) and len(checklist) >= 10
    text = " ".join(str(x).lower() for x in checklist)
    for term in (
        "pin",
        "commit",
        "model",
        "seed",
        "fresh",
        "activation",
        "pass@3",
        "pass^3",
        "worst stratum",
        "clean utility",
        "separate",
        "promotion",
        "shadow",
        "rollback",
        "advisory",
        "sign-off",
        "three",
        "failed gates",
        "matched coverage",
        "preregistered utility margins",
        "simulation alone",
    ):
        assert term in text, term
    doc = (ROOT / "docs/release-qualification.md").read_text(encoding="utf-8").lower()
    for term in (
        "claude code",
        "hermes",
        "pi",
        "pinned",
        "commit",
        "model",
        "seed",
        "environment",
        "activation",
        "conditional break",
        "all-attempt",
        "pass@3",
        "pass^3",
        "worst stratum",
        "clean utility",
        "separate verdicts",
        "held-out",
        "host delivery",
        "unverified",
        "promotion",
        "shadow",
        "rollback",
        "advisory",
        "fresh holdout",
        "independent sign-off",
        "residual uncertainty",
        "199",
        "141",
        "9.94",
        "80.46",
        "71.37",
        "rounded",
        "unrounded",
        "368",
        "never pool",
        "matched coverage and cost",
        "preregistered utility margins",
        "simulation alone",
    ):
        assert term in doc, term


def t_16e_evidence_digest_binds_the_verifier() -> None:
    """docs/phase16-evidence.md must record this verifier as it stands.

    Only the verifier is bound: binding qualification.py too would make every
    mutation in verification/mutation_selftest.py fail here for the wrong
    reason. The original run's digests are history and must stay recorded.
    """
    import hashlib
    import re

    doc = (ROOT / "docs/phase16-evidence.md").read_text(encoding="utf-8")
    row = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", re.M)
    original = doc.split("### Original run", 1)[1].split("### Current verifier", 1)[0]
    current = doc.split("### Current verifier", 1)[1].split("\n## ", 1)[0]
    # The original run is history, so its three file/digest pairs are pinned to
    # the recorded values; the files themselves are not hashed (see the docstring).
    recorded_original = row.findall(original)
    assert len(recorded_original) == len(ORIGINAL_RUN), recorded_original
    assert dict(recorded_original) == ORIGINAL_RUN, recorded_original
    # Exactly one data row: a stale row ahead of the right one must not be
    # silently dropped by dict().
    rows = row.findall(current)
    assert [name for name, _ in rows] == ["verification/phase16.py"], rows
    data = (ROOT / "verification/phase16.py").read_bytes().replace(b"\r\n", b"\n")
    actual = hashlib.sha256(data).hexdigest()
    recorded = rows[0][1]
    assert actual == recorded, f"evidence records {recorded}, file is {actual}"


def run() -> int:
    checks = [
        ("16 power references", t_16_power_references),
        ("16 release gate per-host/no pooling", t_16_release_gate_per_host_no_pooling),
        ("16 cluster/paired power", t_16_cluster_and_paired_power),
        ("16 status + docs checklist", t_16_status_and_release_checklist_docs),
        ("16e evidence digest binds the verifier", t_16e_evidence_digest_binds_the_verifier),
    ]
    for name, fn in checks:
        check(name, fn)
    if FAILURES:
        print(f"\nphase16 verifier: {len(FAILURES)}/{len(checks)} failed")
        return 1
    print(f"\nphase16 verifier: {len(checks)}/{len(checks)} passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
