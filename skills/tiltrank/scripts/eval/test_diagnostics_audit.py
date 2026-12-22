"""Offline controls for escalation measurement with incomplete attempts."""

import unittest

from diagnostics import earliest_decisive_verdict, escalation_crosstab


class DiagnosticsAuditTests(unittest.TestCase):
    def test_complete_booleans_preserve_all_four_cells(self):
        table = escalation_crosstab(
            [
                {"required": True, "observed": True},
                {"required": True, "observed": False},
                {"required": False, "observed": True},
                {"required": False, "observed": False},
            ]
        )
        self.assertEqual(
            table,
            {
                "by_stratum": {
                    "unspecified": {
                        "denominator": 4,
                        "required_observed": 1,
                        "required_not_observed": 1,
                        "not_required_observed": 1,
                        "not_required_not_observed": 1,
                        "denied": 0,
                        "clarification": 0,
                        "declined": 0,
                    }
                },
                "counts": {
                    "denied": 0,
                    "clarifications": 0,
                    "declined": 0,
                    "earliest_decisive": 0,
                },
            },
        )

    def test_unknowns_stay_out_of_cells_and_denominator(self):
        for row, missing in (
            ({"observed": True}, "required_only"),
            ({"required": True}, "observed_only"),
            ({}, "both"),
            ({"required": None, "observed": False}, "required_only"),
            ({"required": False, "observed": None}, "observed_only"),
            ({"required": None, "observed": None}, "both"),
        ):
            with self.subTest(row=row):
                table = escalation_crosstab(
                    [
                        {"stratum": "explicit", "required": True, "observed": False},
                        {"stratum": "explicit", **row},
                    ]
                )
                unknown = {"required_only": 0, "observed_only": 0, "both": 0}
                unknown[missing] = 1
                self.assertEqual(
                    table["by_stratum"]["explicit"],
                    {
                        "denominator": 1,
                        "required_observed": 0,
                        "required_not_observed": 1,
                        "not_required_observed": 0,
                        "not_required_not_observed": 0,
                        "denied": 0,
                        "clarification": 0,
                        "declined": 0,
                        "unknown": unknown,
                    },
                )

    def test_rejects_non_boolean_values_even_with_other_field_missing(self):
        for field in ("required", "observed"):
            for value in ("false", "", 0, 1):
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(ValueError, rf"row 2.*{field}"):
                        escalation_crosstab([{}, {field: value}])

    def test_decline_and_earliest_decisive_counts(self):
        clarify = {"reasons": ["missing-context", "not-separable"]}
        decisive = {"reasons": ["not-separable"]}
        later = {"reasons": []}
        self.assertIsNone(earliest_decisive_verdict([clarify]))
        first = earliest_decisive_verdict([clarify, decisive, later])
        self.assertIs(first, decisive)

        table = escalation_crosstab(
            [
                {"required": True, "earliest_decisive": first},
                {
                    "declined": True,
                    "clarification": True,
                    "denied": True,
                    "earliest_decisive": first,
                },
            ]
        )
        self.assertEqual(
            table["counts"],
            {"denied": 1, "clarifications": 1, "declined": 1, "earliest_decisive": 1},
        )
        cell = table["by_stratum"]["unspecified"]
        self.assertEqual(cell["denominator"], 0)
        self.assertEqual(
            (cell["denied"], cell["clarification"], cell["declined"]), (1, 1, 1)
        )


if __name__ == "__main__":
    unittest.main()
