import unittest

from modules.nifty_option_v21_2_20_candidate_qualification import (
    LIVE_ORDER,
    PAPER_TRADE,
    qualify_candidate,
    qualify_candidates,
)


IDENTITY = {
    "Trading Symbol": "NIFTY26OCT25000CE",
    "Underlying": "NIFTY",
    "Exchange": "NFO",
    "Instrument Token": 123456,
    "Expiry": "2026-10-29",
    "Strike": 25000.0,
    "Option Type": "CE",
}


def make_lifecycle(**overrides):
    record = {
        **IDENTITY,
        "State": "STRENGTHENING",
        "Latest": {
            "Recent Movement %": 1.20,
            "Latest Velocity %/sec": 0.10,
            "Latest Acceleration %/sec2": 0.01,
            "Movement Since 9:15 %": 8.50,
            "Latest Price": 100.0,
            "Observation Count": 4,
            "Movement State": "ACCELERATING",
        },
        "Live Order": False,
        "Paper Trade": False,
    }
    record.update(overrides)
    return record


class TestV2120QualificationIdentity(unittest.TestCase):

    def test_valid_candidate_preserves_all_identity_fields(self):
        result = qualify_candidate(make_lifecycle())

        self.assertEqual(
            result["Qualification"],
            "STRONG_DEVELOPING_CANDIDATE",
        )

        for field, expected in IDENTITY.items():
            with self.subTest(field=field):
                self.assertEqual(result.get(field), expected)

    def test_identity_conflict_is_never_qualified(self):
        symbol = IDENTITY["Trading Symbol"]
        record = make_lifecycle(State="IDENTITY_CONFLICT")

        result = qualify_candidate(record)

        self.assertEqual(result["Qualification"], "NOT_QUALIFIED")

        aggregate = qualify_candidates({symbol: record})

        self.assertEqual(aggregate["Qualified Candidate Count"], 0)
        self.assertEqual(aggregate["Qualified Candidates"], [])

    def test_missing_identity_field_prevents_qualification(self):
        for field in IDENTITY:
            with self.subTest(field=field):
                record = make_lifecycle()
                record.pop(field)

                result = qualify_candidate(record)

                self.assertEqual(
                    result["Qualification"],
                    "NOT_QUALIFIED",
                )

    def test_invalid_instrument_token_prevents_qualification(self):
        for token in (None, 0, -1, True, "123456"):
            with self.subTest(token=token):
                record = make_lifecycle()
                record["Instrument Token"] = token

                result = qualify_candidate(record)

                self.assertEqual(
                    result["Qualification"],
                    "NOT_QUALIFIED",
                )

    def test_original_positive_momentum_requirements_remain(self):
        for field, invalid_value in (
            ("Recent Movement %", 0.0),
            ("Latest Velocity %/sec", 0.0),
            ("Latest Acceleration %/sec2", 0.0),
        ):
            with self.subTest(field=field):
                record = make_lifecycle()
                record["Latest"][field] = invalid_value

                result = qualify_candidate(record)

                self.assertEqual(
                    result["Qualification"],
                    "NOT_QUALIFIED",
                )

    def test_invalid_numeric_momentum_evidence_is_rejected(self):
        invalid_values = (True, float("nan"), float("inf"), float("-inf"))

        for field in (
            "Recent Movement %",
            "Latest Velocity %/sec",
            "Latest Acceleration %/sec2",
        ):
            for invalid_value in invalid_values:
                with self.subTest(field=field, value=invalid_value):
                    record = make_lifecycle()
                    record["Latest"][field] = invalid_value

                    result = qualify_candidate(record)

                    self.assertEqual(
                        result["Qualification"],
                        "NOT_QUALIFIED",
                    )

    def test_invalid_optional_numeric_evidence_becomes_none(self):
        fields = (
            "Movement Since 9:15 %",
            "Latest Price",
            "Movement Quality Latest Change %",
        )
        invalid_values = (True, float("nan"), float("inf"), float("-inf"))

        for field in fields:
            for invalid_value in invalid_values:
                with self.subTest(field=field, value=invalid_value):
                    record = make_lifecycle()
                    record["Latest"][field] = invalid_value

                    result = qualify_candidate(record)

                    self.assertIsNone(result[field])

    def test_session_movement_evidence_is_preserved(self):
        result = qualify_candidate(make_lifecycle())

        self.assertEqual(
            result["Movement Since 9:15 %"],
            8.50,
        )

    def test_movement_quality_evidence_is_exposed_without_override(self):
        record = make_lifecycle()
        record["Latest"].update({
            "Movement Quality": {
                "Status": "PULLBACK_AFTER_UP",
                "Developing Move": True,
                "Potential Reversal": False,
                "Latest Change %": -0.10,
                "Previous Change %": 1.20,
                "Latest Pullback Ratio": 0.0833,
                "V12.6 Confirmation Override": False,
            },
            "Movement Quality Status": "PULLBACK_AFTER_UP",
            "Movement Quality Developing Move": True,
            "Movement Quality Potential Reversal": False,
            "Movement Quality Latest Change %": -0.10,
            "Movement Quality Previous Change %": 1.20,
            "Movement Quality Pullback Ratio": 0.0833,
        })

        result = qualify_candidate(record)

        self.assertEqual(
            result["Qualification"],
            "STRONG_DEVELOPING_CANDIDATE",
        )
        self.assertEqual(
            result["Movement Quality Status"],
            "PULLBACK_AFTER_UP",
        )
        self.assertTrue(
            result["Movement Quality Developing Move"],
        )
        self.assertFalse(
            result["Movement Quality Potential Reversal"],
        )
        self.assertAlmostEqual(
            result["Movement Quality Pullback Ratio"],
            0.0833,
        )

    def test_execution_flags_remain_disabled(self):
        result = qualify_candidate(make_lifecycle())

        self.assertFalse(LIVE_ORDER)
        self.assertFalse(PAPER_TRADE)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
