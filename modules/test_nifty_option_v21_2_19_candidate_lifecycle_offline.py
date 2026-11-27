import math
import unittest

from modules.nifty_option_v21_2_19_candidate_lifecycle import (
    get_active_lifecycle_candidates,
    get_lifecycle_summary,
    update_candidate_lifecycle,
)


class TestCandidateLifecycleOffline(unittest.TestCase):

    def make_movement(self, **overrides):
        movement = {
            "Recent Movement %": 1.20,
            "Latest Velocity %/sec": 0.10,
            "Latest Acceleration %/sec2": 0.01,
            "Latest Price": 100.0,
            "Observation Count": 3,
            "Movement State": "ACCELERATING",
            "History": [],
        }
        movement.update(overrides)
        return movement

    def test_contract_identity_is_preserved_on_lifecycle_record(self):
        symbol = "NIFTY26OCT25000CE"

        identity = {
            "Trading Symbol": symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 123456,
            "Expiry": "2026-10-29",
            "Strike": 25000.0,
            "Option Type": "CE",
        }

        movement = self.make_movement(**identity)
        store = {}

        update_candidate_lifecycle(
            store,
            {symbol: movement},
        )

        record = store[symbol]

        for field, expected in identity.items():
            with self.subTest(field=field):
                self.assertEqual(record.get(field), expected)

    def test_identity_conflicts_quarantine_and_preserve_original_identity(self):
        symbol = "NIFTY26OCT25000CE"
        identity = {
            "Trading Symbol": symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 123456,
            "Expiry": "2026-10-29",
            "Strike": 25000.0,
            "Option Type": "CE",
        }

        conflicts = {
            "Underlying": "SENSEX",
            "Exchange": "BFO",
            "Instrument Token": 999999,
            "Expiry": "2026-11-05",
            "Strike": 25100.0,
            "Option Type": "PE",
        }

        for field, conflicting_value in conflicts.items():
            with self.subTest(field=field):
                store = {}

                update_candidate_lifecycle(
                    store,
                    {symbol: self.make_movement(**identity)},
                )

                changed = dict(identity)
                changed[field] = conflicting_value

                update_candidate_lifecycle(
                    store,
                    {symbol: self.make_movement(**changed)},
                )

                record = store[symbol]

                self.assertEqual(
                    record["State"],
                    "IDENTITY_CONFLICT",
                )

                for identity_field, expected in identity.items():
                    self.assertEqual(
                        record.get(identity_field),
                        expected,
                        f"Original {identity_field} must not be overwritten.",
                    )

                self.assertEqual(
                    get_active_lifecycle_candidates(store),
                    [],
                )

    def test_identity_conflict_is_sticky(self):
        symbol = "NIFTY26OCT25000CE"
        identity = {
            "Trading Symbol": symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 123456,
            "Expiry": "2026-10-29",
            "Strike": 25000.0,
            "Option Type": "CE",
        }

        store = {}

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(**identity)},
        )

        changed = dict(identity)
        changed["Instrument Token"] = 999999

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(**changed)},
        )

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(**identity)},
        )

        record = store[symbol]

        self.assertEqual(record["State"], "IDENTITY_CONFLICT")
        self.assertEqual(record["Instrument Token"], 123456)
        self.assertEqual(len(record["Observations"]), 1)

    def test_identity_conflict_has_separate_summary_count(self):
        store = {
            "CONFLICT": {
                "State": "IDENTITY_CONFLICT",
            },
            "VALID": {
                "State": "PERSISTING",
            },
        }

        summary = get_lifecycle_summary(store)

        self.assertEqual(summary["IDENTITY_CONFLICT"], 1)
        self.assertEqual(summary["PERSISTING"], 1)
        self.assertEqual(summary["NEW"], 0)

    def test_valid_evidence_preserves_lifecycle_progression(self):
        store = {}
        update_candidate_lifecycle(
            store,
            {"NIFTY_TEST_CE": self.make_movement()},
        )

        self.assertEqual(store["NIFTY_TEST_CE"]["State"], "PERSISTING")
        self.assertEqual(len(store["NIFTY_TEST_CE"]["Observations"]), 1)
        self.assertEqual(store["NIFTY_TEST_CE"]["Peak Movement %"], 1.20)

    def test_insufficient_observation_count_remains_new(self):
        store = {}
        update_candidate_lifecycle(
            store,
            {"NIFTY_TEST_CE": self.make_movement(
                **{"Observation Count": 2}
            )},
        )

        self.assertEqual(store["NIFTY_TEST_CE"]["State"], "NEW")

    def test_missing_required_evidence_is_insufficient(self):
        required_fields = (
            "Recent Movement %",
            "Latest Velocity %/sec",
            "Latest Acceleration %/sec2",
            "Latest Price",
            "Observation Count",
        )

        for field in required_fields:
            with self.subTest(field=field):
                store = {}
                movement = self.make_movement()
                movement.pop(field)

                update_candidate_lifecycle(
                    store,
                    {"NIFTY_TEST_CE": movement},
                )

                record = store["NIFTY_TEST_CE"]
                self.assertEqual(record["State"], "INSUFFICIENT_DATA")
                self.assertEqual(record["Observations"], [])
                self.assertIsNone(record["Peak Movement %"])
                self.assertIsNone(record["Lowest Movement %"])

    def test_non_finite_evidence_is_insufficient(self):
        invalid_values = (float("nan"), float("inf"), float("-inf"))
        fields = (
            "Recent Movement %",
            "Latest Velocity %/sec",
            "Latest Acceleration %/sec2",
            "Latest Price",
        )

        for field in fields:
            for value in invalid_values:
                with self.subTest(field=field, value=value):
                    store = {}
                    update_candidate_lifecycle(
                        store,
                        {"NIFTY_TEST_CE": self.make_movement(
                            **{field: value}
                        )},
                    )

                    record = store["NIFTY_TEST_CE"]
                    self.assertEqual(
                        record["State"],
                        "INSUFFICIENT_DATA",
                    )
                    self.assertEqual(record["Observations"], [])
                    self.assertIsNone(record["Peak Movement %"])
                    self.assertIsNone(record["Lowest Movement %"])

    def test_zero_or_negative_price_is_insufficient(self):
        for price in (0, -1, -100.0):
            with self.subTest(price=price):
                store = {}
                update_candidate_lifecycle(
                    store,
                    {"NIFTY_TEST_CE": self.make_movement(
                        **{"Latest Price": price}
                    )},
                )

                record = store["NIFTY_TEST_CE"]
                self.assertEqual(record["State"], "INSUFFICIENT_DATA")
                self.assertEqual(record["Observations"], [])
                self.assertIsNone(record["Peak Movement %"])

    def test_invalid_observation_does_not_mutate_existing_tracking(self):
        store = {}
        symbol = "NIFTY_TEST_CE"

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement()},
        )

        record = store[symbol]
        original_observations = list(record["Observations"])
        original_peak = record["Peak Movement %"]
        original_peak_price = record["Peak Price"]
        original_low = record["Lowest Movement %"]
        original_low_price = record["Lowest Price"]
        original_recovery = record["Maximum Recovery %"]

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(
                **{"Latest Velocity %/sec": float("nan")}
            )},
        )

        self.assertEqual(record["State"], "INSUFFICIENT_DATA")
        self.assertEqual(record["Observations"], original_observations)
        self.assertEqual(record["Peak Movement %"], original_peak)
        self.assertEqual(record["Peak Price"], original_peak_price)
        self.assertEqual(record["Lowest Movement %"], original_low)
        self.assertEqual(record["Lowest Price"], original_low_price)
        self.assertEqual(record["Maximum Recovery %"], original_recovery)

    def test_insufficient_data_is_not_an_active_candidate(self):
        store = {}
        update_candidate_lifecycle(
            store,
            {"NIFTY_TEST_CE": self.make_movement(
                **{"Recent Movement %": None}
            )},
        )

        self.assertEqual(get_active_lifecycle_candidates(store), [])

    def test_valid_evidence_resumes_after_invalid_observation(self):
        store = {}
        symbol = "NIFTY_TEST_CE"

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement()},
        )

        original_count = len(store[symbol]["Observations"])

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(
                **{"Latest Velocity %/sec": float("nan")}
            )},
        )

        self.assertEqual(store[symbol]["State"], "INSUFFICIENT_DATA")
        self.assertEqual(len(store[symbol]["Observations"]), original_count)

        update_candidate_lifecycle(
            store,
            {symbol: self.make_movement(
                **{
                    "Recent Movement %": 1.40,
                    "Latest Velocity %/sec": 0.12,
                    "Latest Acceleration %/sec2": 0.02,
                    "Latest Price": 102.0,
                }
            )},
        )

        self.assertEqual(store[symbol]["State"], "STRENGTHENING")
        self.assertEqual(
            len(store[symbol]["Observations"]),
            original_count + 1,
        )
        self.assertEqual(store[symbol]["Peak Movement %"], 1.40)
        self.assertNotIn("Last Valid State", store[symbol])


    def test_lifecycle_summary_counts_insufficient_data_separately(self):
        store = {
            "VALID": {"State": "PERSISTING"},
            "INVALID": {"State": "INSUFFICIENT_DATA"},
        }

        summary = get_lifecycle_summary(store)

        self.assertEqual(summary["PERSISTING"], 1)
        self.assertEqual(summary["INSUFFICIENT_DATA"], 1)
        self.assertEqual(summary["NEW"], 0)


if __name__ == "__main__":
    unittest.main()
