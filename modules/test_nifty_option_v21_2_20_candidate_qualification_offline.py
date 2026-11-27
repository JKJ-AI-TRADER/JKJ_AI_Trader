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

    def test_execution_flags_remain_disabled(self):
        result = qualify_candidate(make_lifecycle())

        self.assertFalse(LIVE_ORDER)
        self.assertFalse(PAPER_TRADE)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
