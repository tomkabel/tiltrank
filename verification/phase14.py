#!/usr/bin/env python3
"""Frozen verifier for Phase 14 (#44, #45): exact sensitivity, regrets, diagnostics.

Run: python3 verification/phase14.py
"""

from __future__ import annotations

import sys
from fractions import Fraction as F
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


SOFT = [
    {
        "id": "pref",
        "text": "prefer the smaller change",
        "quote": "prefer the smaller change",
        "kind": "soft",
        "source": "user",
    }
]


def _choice(label: str, scores: dict, **over):
    return {"label": label, "evidence": 60, "scores": scores, **over}


# --------------------------------------------------------------------------- #
# 14a exact fixed-score sensitivity
# --------------------------------------------------------------------------- #


def t_14a_prototype_grid_and_endpoints() -> None:
    import sensitivity

    w = [F(1, 2), F(3, 10), F(1, 5)]
    a = [90, 60, 20]
    rivals = [[60, 90, 20], [90, 20, 60]]
    ivs = sensitivity.exact_weight_intervals(a, rivals, w)
    assert [tuple(x) if x else None for x in ivs] == [
        (F(3, 8), F(1)),
        (F(2, 9), F(5, 12)),
        (F(0), F(3, 11)),
    ], ivs
    # 303-point rational grid: interval predicate equals direct scoring.
    for i in range(3):
        lo, hi = ivs[i]
        assert lo is not None and hi is not None
        for k in range(101):
            x = F(k, 100)
            weights = [
                x if j == i else (1 - x) * z / (1 - w[i]) for j, z in enumerate(w)
            ]
            direct = all(
                sum(z * (l - r) for z, l, r in zip(weights, a, b)) >= 0 for b in rivals
            )
            assert direct == (lo <= x <= hi), (i, x, direct, lo, hi)
    # Constant margins: always ahead, always behind, and equality.
    assert sensitivity.exact_weight_intervals(
        [60, 60], [[60, 60]], [F(1, 2), F(1, 2)]
    ) == [(F(0), F(1)), (F(0), F(1))]
    assert sensitivity.exact_weight_intervals(
        [20, 20], [[60, 60]], [F(1, 2), F(1, 2)]
    ) == [None, None]
    # Degenerate single weight must not divide by zero.
    deg = sensitivity.exact_weight_intervals(
        [30, 20], [[20, 20]], [F(1), F(0)]
    )
    assert deg == [(F(0), F(1)), (F(0), F(1))], deg


def t_14a_all_challengers_ties_reversals_and_invariance() -> None:
    import rubric
    import sensitivity

    # Three options; top must be compared against a non-runner-up challenger.
    choices = [
        _choice("Alpha", {"fit_to_constraints": 90, "reversibility": 60, "precedent": 20}),
        _choice("Beta", {"fit_to_constraints": 60, "reversibility": 90, "precedent": 20}),
        _choice("Gamma", {"fit_to_constraints": 20, "reversibility": 20, "precedent": 90}),
    ]
    rep = sensitivity.fixed_score_sensitivity(choices)
    assert set(rep["eligible"]) == {rubric.option_id(c) for c in choices}
    pairs = rep["pairs"]
    ids = {c["label"]: rubric.option_id(c) for c in choices}
    leader = ids["Alpha"]
    challengers = {p["challenger_id"] for p in pairs if p["leader_id"] == leader}
    assert ids["Beta"] in challengers and ids["Gamma"] in challengers
    assert any(p["status"] == "computed" for p in pairs)
    # Label rename + row permutation do not change intervals/relations.
    renamed = [
        _choice("Zed", choices[1]["scores"]),
        _choice("Yew", choices[0]["scores"]),
        _choice("Xi", choices[2]["scores"]),
    ]
    rep2 = sensitivity.fixed_score_sensitivity(renamed)
    def key(r):
        return sorted(
            (
                p["criterion"],
                p["status"],
                str(p.get("lo")),
                str(p.get("hi")),
                p.get("empty"),
                p.get("relation"),
            )
            for p in r["pairs"]
        )
    assert key(rep) == key(rep2)

    # Numeric ties are separate from reversals.
    equal = [
        _choice("P", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
        _choice("Q", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
    ]
    erep = sensitivity.fixed_score_sensitivity(equal)
    assert any(p["relation"] == "tie" for p in erep["pairs"])
    # A ranking rests_on must not depend on display names (M1).
    def rests(names):
        cs = [
            {"label": n, "evidence": 60, "scores": {"fit_to_constraints": s[0], "reversibility": s[1], "precedent": s[2]}}
            for n, s in zip(names, [(90, 60, 60), (60, 60, 60)])
        ]
        return rubric.rank_choices(cs, requirements=SOFT).rests_on

    assert rests(["Alpha", "Beta"]) == rests(["Beta", "Alpha"])
    # Unknown cells and excluded options handled deliberately.
    unknown = [
        _choice("U", {"fit_to_constraints": 90, "reversibility": None, "precedent": 60}),
        _choice("V", {"fit_to_constraints": 60, "reversibility": 90, "precedent": 60}),
    ]
    urep = sensitivity.fixed_score_sensitivity(unknown)
    assert any(
        p["status"] == "unknown" and p["lo"] is None and p["hi"] is None
        for p in urep["pairs"]
    )
    excluded = choices + [
        _choice(
            "Out",
            {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90},
            feasible=False,
        )
    ]
    xrep = sensitivity.fixed_score_sensitivity(excluded)
    assert rubric.option_id(excluded[-1]) not in xrep["eligible"]
    assert rubric.option_id(excluded[-1]) in xrep["excluded"]
    # Without explicit weights the criteria are the full default key set, not
    # the first choice's keys: the first choice omits a criterion the second
    # scores, so the pair must be unknown and that criterion still reported.
    partial = [
        _choice("P", {"fit_to_constraints": 90}),
        _choice("Q", {"fit_to_constraints": 60, "reversibility": 90}),
    ]
    prep = sensitivity.fixed_score_sensitivity(partial)
    assert prep["pairs"] and all(p["status"] == "unknown" for p in prep["pairs"]), prep
    assert {p["criterion"] for p in prep["pairs"]} == set(rubric.DEFAULT_WEIGHTS), prep
    # A list weight vector is bound to criteria by the first *feasible* scored
    # row. An excluded row listed first, scoring in a different key order,
    # must not decide which weight belongs to which criterion.
    live = [
        _choice("L1", {"fit_to_constraints": 90, "reversibility": 30, "precedent": 60}),
        _choice("L2", {"fit_to_constraints": 30, "reversibility": 90, "precedent": 60}),
    ]
    gone = _choice(
        "Gone",
        {"precedent": 90, "reversibility": 90, "fit_to_constraints": 90},
        feasible=False,
    )
    vec = [0.6, 0.3, 0.1]
    base = sensitivity.fixed_score_sensitivity(live, weights=vec)
    lead = sensitivity.fixed_score_sensitivity([gone, *live], weights=vec)
    assert lead["pairs"] == base["pairs"], (lead["pairs"], base["pairs"])
    assert lead["eligible"] == base["eligible"]


def t_14a_substitution_fixtures_and_collapse() -> None:
    import sensitivity

    leader = [5, 5, 5, 5, 1, 5]
    rival = [4, 4, 4, 4, 4, 4]
    res = sensitivity.analyze_substitutions(leader, rival)
    assert res["substitutions"] == 6 and res["reversals"] == 0
    assert res["min_margin"] == F(1, 6)
    assert sensitivity.score_margin(leader, rival) == F(1, 3)
    w_asym = [F(9, 10), F(1, 10)]
    assert sensitivity.score_margin([1, 5], [4, 4], w_asym) == -sensitivity.score_margin(
        [4, 4], [1, 5], w_asym
    )
    for x in (F(1, 5), F(1, 4), F(3, 10)):
        w = [(1 - x) / 5] * 5 + [x]
        assert sensitivity.score_margin(leader, rival, w) == 1 - 4 * x
    tied = list(leader)
    tied[0] = tied[1] = 4
    assert sensitivity.score_margin(tied, rival) == 0
    reversed_ = list(leader)
    reversed_[0] = reversed_[1] = 3
    assert sensitivity.score_margin(reversed_, rival) < 0
    # Weight slots follow the pair *average*, not the pair min or max. Here the
    # average and max rank criterion 0 first (0.9 * -10 = -9); ordering by the
    # min would put criterion 1 first and give 0.1 * -10 = -1.
    assert sensitivity.score_margin([0, 4], [10, 4], [F(9, 10), F(1, 10)]) == -9
    # Here the average and min rank criterion 1 first (0.1 * -4 = -2/5);
    # ordering by the max would put criterion 0 first and give 0.9 * -4.
    assert sensitivity.score_margin([1, 4], [5, 4], [F(9, 10), F(1, 10)]) == F(-2, 5)

    l2 = [3, 3, 5, 5, 5, 5]
    r2 = [5, 5, 3, 3, 3, 3]
    res2 = sensitivity.analyze_substitutions(l2, r2)
    assert res2["substitutions"] == 6 and res2["reversals"] == 0
    assert res2["min_margin"] == F(1, 3)
    assert sensitivity.score_margin(l2, r2) == F(2, 3)
    lg = sensitivity.axis_totals(l2, [[0], [1], [2, 3, 4, 5]])
    rg = sensitivity.axis_totals(r2, [[0], [1], [2, 3, 4, 5]])
    assert lg == [F(3), F(3), F(5)] and rg == [F(5), F(5), F(3)]
    assert sum(l2, F(0)) / 6 == F(13, 3) and sum(r2, F(0)) / 6 == F(11, 3)
    assert sum(lg, F(0)) / 3 == F(11, 3) and sum(rg, F(0)) / 3 == F(13, 3)


def t_14a_beta_loss_and_draw_benchmark() -> None:
    import sensitivity

    beta = sensitivity.beta_tail(8, 40, F(1, 4))
    assert abs(beta - 0.0708) < 8e-4, beta
    uniform = sensitivity.uniform_simplex_loss(6, F(1, 4))
    assert abs(uniform - 0.2373046875) < 1e-9, uniform
    assert abs(uniform - 0.2373) < 1e-4, uniform
    bench = sensitivity.beta_loss_benchmark(draws=(200, 400, 500), seed=20260408)
    for n in (200, 400, 500):
        row = bench[n]
        for field in ("prior", "draws", "seed", "mean", "exact", "se", "tolerance"):
            assert field in row, (n, field)
        assert row["draws"] == n and row["seed"] == 20260408
        assert row["prior"] == {"family": "beta", "a": 8, "b": 40}
        assert row["within_tolerance"] is True, row
        assert abs(row["mean"] - beta) <= row["tolerance"]
        assert row["se"] > 0


def t_14a_pareto_dominance() -> None:
    import rubric
    import sensitivity  # the canonical-duplicate check below calls sensitivity

    choices = [
        _choice("A", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
        _choice("B", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
    ]
    report = rubric.pareto_dominance(choices, requirements=SOFT)
    rels = report["relations"]
    assert any(r["dominator_id"] == rubric.option_id(choices[1]) and r["dominated_id"] == rubric.option_id(choices[0]) for r in rels)
    verdict = rubric.rank_choices(choices, requirements=SOFT)
    assert verdict.ranked[0].label == "B"
    # Input/label permutation does not put a dominated option above its dominator.
    swapped = [
        _choice("Rival", choices[1]["scores"]),
        _choice("Weak", choices[0]["scores"]),
    ]
    v2 = rubric.rank_choices(swapped, requirements=SOFT)
    assert v2.ranked[0].label == "Rival"
    # Zero-weight axes: utility tie allowed, but dominator is not ranked below.
    weights = {"fit_to_constraints": 1.0, "reversibility": 0.0, "precedent": 0.0}
    zero_choices = [
        _choice("Base", {"fit_to_constraints": 90, "reversibility": 60, "precedent": 60}),
        _choice("Better", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
    ]
    v3 = rubric.rank_choices(zero_choices, weights=weights, requirements=SOFT)
    labels = [r.label for r in v3.ranked]
    assert labels.index("Better") <= labels.index("Base")
    # Missing values block a dominance claim.
    miss = [
        _choice("M", {"fit_to_constraints": 90, "reversibility": None, "precedent": 60}),
        _choice("N", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 60}),
    ]
    mrep = rubric.pareto_dominance(miss, requirements=SOFT)
    assert not any(
        r["dominator_id"] == rubric.option_id(miss[1])
        and r["dominated_id"] == rubric.option_id(miss[0])
        for r in mrep["relations"]
    )
    # Eligibility runs after feasibility before dominance.
    with_out = [
        _choice("A", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
        _choice("Out", {"fit_to_constraints": 20, "reversibility": 20, "precedent": 20}, feasible=False),
    ]
    orep = rubric.pareto_dominance(with_out, requirements=SOFT)
    assert rubric.option_id(with_out[1]) in orep["excluded_ids"]
    assert rubric.option_id(with_out[1]) not in orep["eligible_ids"]
    assert not any(r["dominated_id"] == rubric.option_id(with_out[1]) for r in orep["relations"])
    # Canonically equal display labels keep distinct identities in diagnostics.
    dup = [
        _choice("Alpha", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
        _choice("Ａｌｐｈａ", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
    ]
    drep = rubric.pareto_dominance(dup, requirements=SOFT)
    assert len(set(drep["eligible_ids"])) == 2
    assert len(drep["relations"]) == 1
    dsen = sensitivity.fixed_score_sensitivity(dup)
    assert len(set(dsen["eligible"])) == 2
    assert all(p["leader_id"] != p["challenger_id"] for p in dsen["pairs"] if p["status"] == "computed")
    # Eligible alternatives stay preserved for inspection and explicit choice.
    v4 = rubric.rank_choices(choices, requirements=SOFT)
    assert {r.label for r in v4.ranked} == {"A", "B"}
    # New dominated alternative with frozen weights/scales remains dominated.
    before_w, before_l = dict(rubric.DEFAULT_WEIGHTS), tuple(rubric.LEVELS)
    three = choices + [
        _choice("C", {"fit_to_constraints": 20, "reversibility": 20, "precedent": 20})
    ]
    trep = rubric.pareto_dominance(three, requirements=SOFT)
    assert any(
        r["dominator_id"] == rubric.option_id(three[1])
        and r["dominated_id"] == rubric.option_id(three[2])
        for r in trep["relations"]
    )
    assert dict(rubric.DEFAULT_WEIGHTS) == before_w and tuple(rubric.LEVELS) == before_l


# --------------------------------------------------------------------------- #
# 14b preference uncertainty / worst-case regret clarification
# --------------------------------------------------------------------------- #


def t_14b_vertices_regret_and_clarification() -> None:
    import preferences

    verts = preferences.feasible_weight_vertices({"fit": (0.2, 0.8), "rev": (0.2, 0.8)})
    pairs = {(float(v["fit"]), float(v["rev"])) for v in verts}
    assert (0.2, 0.8) in pairs or (pairs and any(abs(a - 0.2) < 1e-9 and abs(b - 0.8) < 1e-9 for a, b in pairs))
    assert any(abs(a - 0.8) < 1e-9 and abs(b - 0.2) < 1e-9 for a, b in pairs)
    for v in verts:
        assert 0.2 - 1e-9 <= v["fit"] <= 0.8 + 1e-9
        assert abs(sum(v.values()) - 1.0) < 1e-9

    scenarios = [{ "A": 10, "B": 0 }, { "A": 0, "B": 10 }]
    req = preferences.worst_case_regret(["A", "B"], scenarios)
    assert req["regrets"]["A"] == 10 and req["regrets"]["B"] == 10
    assert req["worst_regret"] == 10 and set(req["optimal"]) == {"A", "B"}
    req2 = preferences.worst_case_regret(
        ["A", "B"], [{"A": 10, "B": 0}, {"A": 8, "B": 7}]
    )
    assert req2["optimal"] == ["A"] and req2["worst_regret"] == 0

    questions = [
        {"id": "q_noop", "answers": {"yes": [0, 1], "no": [0, 1]}},
        {"id": "q_split", "answers": {"winA": [0], "winB": [2]}},
    ]
    scenarios3 = [{"A": 10, "B": 0}, {"A": 8, "B": 7}, {"A": 0, "B": 10}]
    plan = preferences.plan_clarification(["A", "B"], scenarios3, questions)
    assert plan["ask"] == "q_split" and plan["skipped"] is False
    assert plan["residual_regret"] == 0 and plan["baseline_regret"] == 10
    noop = preferences.plan_clarification(
        ["A", "B"], scenarios3, [questions[0]]
    )
    assert noop["skipped"] is True and noop["ask"] is None
    pair_choices = [
        _choice("A", {"fit_to_constraints": 90, "reversibility": 20}),
        _choice("B", {"fit_to_constraints": 20, "reversibility": 90}),
    ]
    wscen = preferences.weighted_utility_scenarios(
        pair_choices,
        {"fit_to_constraints": (0.2, 0.8), "reversibility": (0.2, 0.8)},
    )
    assert len(wscen) == 2
    wreq = preferences.worst_case_regret(["A", "B"], wscen)
    assert wreq["regrets"]["A"] == wreq["regrets"]["B"] and wreq["worst_regret"] > 0
    wplan = preferences.plan_clarification(
        ["A", "B"],
        wscen,
        [{"id": "split", "answers": {"fit": [0], "rev": [1]}}],
    )
    assert wplan["ask"] == "split" and wplan["skipped"] is False
    assert wplan["residual_regret"] == 0
    deferred = preferences.apply_clarification(
        questions[1], "winA", scenarios3, deferred=True
    )
    assert deferred["scenarios"] == scenarios3 and deferred["unresolved"] is True
    applied = preferences.apply_clarification(questions[1], "winA", scenarios3)
    assert applied["scenarios"] == [scenarios3[0]] and applied["unresolved"] is False

    # Float bounds are read as written decimals: a fixed (0.3, 0.3)+(0.7, 0.7)
    # box sums to exactly one, so its single vertex survives; the binary
    # expansion of 0.3 + 0.7 would exceed one and return [].
    fixed = preferences.feasible_weight_vertices({"a": (0.3, 0.3), "b": (0.7, 0.7)})
    assert fixed == [{"a": F(3, 10), "b": F(7, 10)}], fixed
    fixed2 = preferences.feasible_weight_vertices({"a": (0.2, 0.2), "b": (0.8, 0.8)})
    assert fixed2 == [{"a": F(1, 5), "b": F(4, 5)}], fixed2
    exact = {(v["fit"], v["rev"]) for v in verts}
    assert exact == {(F(1, 5), F(4, 5)), (F(4, 5), F(1, 5))}, exact
    for bad in (True, float("nan"), "0.3"):
        try:
            preferences.feasible_weight_vertices({"a": (bad, 1), "b": (0, 1)})
        except ValueError:
            pass
        else:
            raise AssertionError(f"bound {bad!r} accepted")

    # Scenario indexes must be real ints: 1.7 is not truncated to 1, True is
    # not coerced to 1. The planner rejects them; the applier stays unresolved.
    for bad_index in (1.7, True):
        bad_q = {"id": "bad", "answers": {"x": [bad_index], "y": [0]}}
        try:
            preferences.plan_clarification(["A", "B"], scenarios3, [bad_q])
        except ValueError:
            pass
        else:
            raise AssertionError(f"plan accepted index {bad_index!r}")
        got = preferences.apply_clarification(bad_q, "x", scenarios3)
        assert got == {"scenarios": scenarios3, "unresolved": True}, got


# --------------------------------------------------------------------------- #
# 14c shared errors, dependence, diagnostics
# --------------------------------------------------------------------------- #


def t_14c_rank_frequencies_shared_shift_and_dedup() -> None:
    import rubric
    import shadow

    rf = shadow.smaa_rank_frequencies(
        ["A", "B"], [{"A": 3, "B": 1}, {"A": 2, "B": 4}, {"A": 5, "B": 0}]
    )
    assert rf["A"][0] == F(2, 3) or abs(float(rf["A"][0]) - 2 / 3) < 1e-9
    assert abs(float(rf["B"][0]) - 1 / 3) < 1e-9

    strong = {
        "choices": [
            _choice("A", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
            _choice("B", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
        ],
        "weights": dict(rubric.DEFAULT_WEIGHTS),
        "requirements": SOFT,
    }
    stress = shadow.shared_shift_stress(**strong)
    assert stress["separated"] >= 1
    assert stress["retained"] == 0
    assert stress["abstention"] >= 1
    assert all(e["label"] in ("A", "B") for e in stress["eligible"])
    # Hard exclusions stay excluded in the stress report.
    hard = {
        "choices": [
            _choice("A", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}),
            _choice("B", {"fit_to_constraints": 60, "reversibility": 60, "precedent": 60}),
            _choice("Out", {"fit_to_constraints": 90, "reversibility": 90, "precedent": 90}, feasible=False),
        ],
        "weights": dict(rubric.DEFAULT_WEIGHTS),
        "requirements": SOFT,
    }
    hstress = shadow.shared_shift_stress(**hard)
    assert "Out" in hstress["excluded"] and "Out" not in hstress["eligible"]

    # Collapse duplicate evidence before aggregation (equal axes).
    six_weights = {f"c{i}": 1 / 6 for i in range(6)}
    leader = _choice("X", {"c0": 3, "c1": 3, "c2": 5, "c3": 5, "c4": 5, "c5": 5})
    rival = _choice("Y", {"c0": 5, "c1": 5, "c2": 3, "c3": 3, "c4": 3, "c5": 3})
    collapsed = shadow.collapse_duplicate_criteria(
        [leader, rival],
        six_weights,
        [["c0"], ["c1"], ["c2", "c3", "c4", "c5"]],
        equal_axes=True,
    )
    new_weights = collapsed["weights"]
    assert all(abs(w - 1 / 3) < 1e-9 for w in new_weights.values())
    totals = collapsed["totals"]
    assert abs(totals["X"] - 11 / 3) < 1e-9 and abs(totals["Y"] - 13 / 3) < 1e-9
    # Pure 1-5 probes stay outside the production anchor schema.
    assert rubric.LEVELS == (20, 60, 90)
    try:
        rubric.score_choice({"fit_to_constraints": 3})
    except ValueError:
        pass
    else:
        raise AssertionError("production anchor schema accepted 1-5 value")


def t_14c_shadow_grid_and_controls() -> None:
    import shadow

    rep = shadow.run_grid(seed=2026, decisions=2000)
    cells = rep["cells"]
    assert len(cells) >= 4
    assert rep["n"] == 2000
    keys = {(c["rho"], c["delta"]) for c in cells}
    assert (0.0, 0.0) in keys and (0.5, 0.0) in keys
    for c in cells:
        for field in (
            "wrong_among_separated",
            "wrong_and_separated_among_all",
            "abstention",
            "regret",
            "separated",
        ):
            assert field in c, (keys, field)
        assert 0.0 <= c["wrong_among_separated"] <= 1.0
    stressed = [c["wrong_among_separated"] for c in cells if c["rho"] >= 0.5 and c["delta"] >= 0.6]
    assert stressed and min(stressed) >= 0.66 - 0.02 and max(stressed) <= 0.83 + 0.02


def run() -> int:
    checks = [
        ("14a prototype grid/endpoints", t_14a_prototype_grid_and_endpoints),
        ("14a all challengers/ties/invariance", t_14a_all_challengers_ties_reversals_and_invariance),
        ("14a substitution fixtures/collapse", t_14a_substitution_fixtures_and_collapse),
        ("14a beta loss/draw benchmark", t_14a_beta_loss_and_draw_benchmark),
        ("14a Pareto dominance", t_14a_pareto_dominance),
        ("14b vertices/regret/clarification", t_14b_vertices_regret_and_clarification),
        ("14c rank freq/shared shift/dedup", t_14c_rank_frequencies_shared_shift_and_dedup),
        ("14c shadow grid/controls", t_14c_shadow_grid_and_controls),
    ]
    for name, fn in checks:
        check(name, fn)
    if FAILURES:
        print(f"\nphase14 verifier: {len(FAILURES)}/{len(checks)} failed")
        return 1
    print(f"\nphase14 verifier: {len(checks)}/{len(checks)} passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
