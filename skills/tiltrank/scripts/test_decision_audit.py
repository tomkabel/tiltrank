#!/usr/bin/env python3
"""Offline decision regressions for issues 44, 54, 56 and 57."""

import sys
from fractions import Fraction
from itertools import combinations, permutations, product
from math import isclose
from pathlib import Path
from unittest.mock import patch

import rubric
import sensitivity

sys.path.insert(0, str(Path(__file__).resolve().parent / "eval"))
from check_trace import check  # noqa: E402

AXES = tuple(rubric.DEFAULT_WEIGHTS)
PROFILES = tuple(product((None, 20, 60, 90), repeat=3))
DEFAULT_NUMERATORS = (5000, 3000, 2000)
REQUIREMENTS = [
    {
        "id": "rollback",
        "text": "fast rollback",
        "quote": "fast rollback",
        "kind": "soft",
        "source": "user",
    }
]


def choice(label, profile, axes=AXES):
    return {"label": label, "scores": dict(zip(axes, profile)), "evidence": 90}


def total(profile, numerators=DEFAULT_NUMERATORS):
    return sum((value or 0) * weight for value, weight in zip(profile, numerators))


def test_pair_order_against_rational_oracle():
    # Isolate the fixed-score ranking from the separate Monte Carlo diagnostic.
    with patch.object(rubric, "_measured_stability", return_value=(0.5, False)):
        for numerators in (DEFAULT_NUMERATORS, (4999, 3001, 2000)):
            count = 0
            for a, b in combinations(PROFILES, 2):
                # Equal-fit pairs would go straight to context clarification.
                # Score those with the same weights and a custom criterion name.
                axes = AXES if a[0] != b[0] else ("fit", *AXES[1:])
                weights = {axis: w / 10000 for axis, w in zip(axes, numerators)}
                rows = [choice("Alpha", a, axes), choice("Zulu", b, axes)]
                margin = total(a, numerators) - total(b, numerators)
                for order in (rows, rows[::-1]):
                    v = rubric.rank_choices(order, weights, REQUIREMENTS)
                    if margin:
                        expected = "Alpha" if margin > 0 else "Zulu"
                        assert v.recommended and v.recommended.label == expected, (
                            numerators,
                            a,
                            b,
                            order,
                        )
                        assert v.gap == float(round(Fraction(abs(margin), 10000), 1))
                    else:
                        assert v.undetermined and v.recommended is None, (a, b)
                    count += 1
            assert count == 2016 * 2


def test_all_default_ties_survive_renaming_without_a_recommendation():
    ties = [(a, b) for a, b in combinations(PROFILES, 2) if total(a) == total(b)]
    assert len(ties) == 24
    for a, b in ties:
        for labels in (("Alpha", "Zulu"), ("Zulu", "Alpha")):
            rows = [choice(labels[0], a), choice(labels[1], b)]
            for order in (rows, rows[::-1]):
                v = rubric.rank_choices(order, requirements=REQUIREMENTS)
                wire = rubric._verdict_to_dict(v)
                assert wire["recommended"] is None and v.undetermined, (a, b, labels)
                assert v.band == "Undetermined" and v.reasons == ["missing-context"]
                assert {r.label for r in v.ranked} == set(labels)
                if a[0] != b[0]:
                    assert "equal conservative totals" in v.missing[0]
                    assert all(label in v.missing[0] for label in labels)
                assert rubric.format_table(v).startswith("- ")
                assert rubric.format_levels(v).startswith("tiltrank: 2 unranked")


def test_tied_dominator_is_displayed_first_and_tie_asks_for_clarification():
    rows = [choice("Zulu", (60, 60, 60)), choice("Alpha", (90, 60, 90))]
    weights = dict(zip(AXES, (0.0, 1.0, 0.0)))
    v = rubric.rank_choices(rows, weights, REQUIREMENTS)
    assert [row.label for row in v.ranked] == ["Alpha", "Zulu"]
    assert v.recommended is None and v.reasons == ["missing-context"]
    event = {
        "type": "rubric",
        **rubric._verdict_to_dict(v),
        "options_scored": ["Alpha", "Zulu"],
    }
    trace = {
        "candidates": ["Alpha", "Zulu"],
        "user_messages": ["We need fast rollback."],
    }
    clarify = {
        "type": "ask",
        "options": [{"label": "Easy undo"}, {"label": "Shared rollout"}],
    }
    assert check({**trace, "events": [event, clarify]}) == []
    menu = {"type": "ask", "options": [{"label": "Alpha (Recommended)"}]}
    assert "NO_MENU_WHEN_UNDETERMINED" in check({**trace, "events": [event, menu]})


def test_runner_up_scope_for_every_input_order():
    a, b, c = (90, 20, 60), (60, 20, 20), (20, 20, 60)
    rows = [choice("Alpha", a), choice("Bravo", b), choice("Charlie", c)]
    expected_line = "lead holds on every single rating tested against the runner-up"

    def verify(order):
        v = rubric.rank_choices(list(order), requirements=REQUIREMENTS)
        assert v.recommended and v.recommended.label == next(
            row["label"] for row in order if row["scores"] == dict(zip(AXES, a))
        )
        assert v.band == "Separated" and v.rests_on == []
        assert expected_line in rubric.format_levels(v).splitlines()
        return v.stability

    assert len({verify(order) for order in permutations(rows)}) == 1
    for labels in permutations(("Alpha", "Bravo", "Charlie")):
        verify([choice(label, profile) for label, profile in zip(labels, (a, b, c))])
    assert total((c[0], *a[1:])) < total(b)
    assert (
        sensitivity.exact_weight_intervals(a, [b, c], (0.5, 0.3, 0.2)) == [(0, 1)] * 3
    )


def test_signed_probe_order_through_the_offline_checker():
    rows = [choice("Alpha", (60, 60, 90)), choice("Bravo", (90, 20, 20))]
    v = rubric.rank_choices(rows, requirements=REQUIREMENTS)
    assert v.rests_on == ["reversibility", "precedent"]
    top, second = [(row["label"], row["scores"]) for row in rows]
    for criterion, expected in zip(v.rests_on, (-2 / 3, -17 / 3)):
        assert isclose(
            rubric._signed_probe_score_change(
                top, second, rubric.DEFAULT_WEIGHTS, criterion
            ),
            expected,
        )
    trace = {
        "candidates": ["Alpha", "Bravo"],
        "user_messages": ["We need fast rollback."],
    }
    events = [{"type": "rubric", **rubric._verdict_to_dict(v)}]
    for index, expected in enumerate(([], ["VOI_PROBE_FIRST"])):
        escalation = {"type": "escalation", "ran": True, "criterion": v.rests_on[index]}
        assert check({**trace, "events": [*events, escalation]}) == expected


def test_all_uncertainty_envelopes_and_completions():
    counts = [0, 0, 0]
    for profile in PROFILES:
        row = choice("Alpha", profile)
        v = rubric.rank_choices([row])
        score = rubric.score_choice(row["scores"])
        wire = rubric._verdict_to_dict(v)["ranked"][0]
        lo = total(profile) / 10000
        hi = total(tuple(100 if value is None else value for value in profile)) / 10000
        assert score.lo == wire["lo"] == wire["rank_key"] == lo
        assert score.hi == wire["hi"] == hi
        if None in profile:
            assert f"[{wire['lo']}-{wire['hi']}, unknown:" in rubric.format_table(v)
        completions = [
            total(completion) / 10000
            for completion in product(
                *(rubric.LEVELS if v is None else (v,) for v in profile)
            )
        ]
        assert lo <= min(completions) <= max(completions) <= hi
        counts[0] += len(completions)
        counts[1] += hi > max(completions)
        counts[2] += hi > 90
    assert counts == [216, 37, 8]


def test_clone_and_anchor_recoding_audit():
    split = {**rubric.DEFAULT_WEIGHTS, "precedent": 0.10, "precedent_copy": 0.10}
    for profile in PROFILES:
        scores = choice("Alpha", profile)["scores"]
        clone = {**scores, "precedent_copy": scores["precedent"]}
        original = rubric.score_choice(scores)
        copied = rubric.score_choice(clone, split)
        assert (original.lo, original.point, original.hi) == (
            copied.lo,
            copied.point,
            copied.hi,
        )

    a, b = (60, 20, 90), (60, 90, 20)
    assert total(a) < total(b)
    assert total((*a, a[-1]), (5, 3, 2, 2)) > total((*b, b[-1]), (5, 3, 2, 2))
    pairs = tuple(combinations(PROFILES, 2))
    assert sum(None not in a and None not in b for a, b in pairs) == 351
    for anchors, expected in (((1, 2, 3), (35, 0)), ((1, 8, 9), (95, 26))):
        recoding = dict(zip(rubric.LEVELS, anchors))

        def recoded(profile):
            return total(tuple(recoding.get(value) for value in profile))

        reversals = [
            (a, b)
            for a, b in pairs
            if (total(a) - total(b)) * (recoded(a) - recoded(b)) < 0
        ]
        assert (
            len(reversals),
            sum(None not in a and None not in b for a, b in reversals),
        ) == expected


def test_joint_sampler_concentration_and_jitter_grid():
    rows = [choice("A", (60, 60, 60)), choice("B", (20, 20, 90))]
    fixed = sensitivity.exact_weight_intervals(
        (60, 60, 60), [(20, 20, 90)], tuple(rubric.DEFAULT_WEIGHTS.values())
    )
    assert fixed[2] == (0, Fraction(4, 7))
    expected = {
        0.0: ("Contested", "Separated", "Separated", "Separated"),
        0.25: ("Contested", "Contested", "Separated", "Separated"),
        0.50: ("Contested", "Contested", "Contested", "Contested"),
    }
    for jitter, bands in expected.items():
        for concentration, band in zip((1, 4, 40, 400), bands):
            with patch.multiple(
                rubric, BAND_FLIP_PROB=jitter, WEIGHT_CONCENTRATION=concentration
            ):
                v = rubric.rank_choices(rows, requirements=REQUIREMENTS)
            assert v.recommended and v.recommended.label == "A"
            assert v.band == band, (concentration, jitter, v.stability)


if __name__ == "__main__":
    tests = [fn for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"decision audit: {len(tests)} tests passed")
