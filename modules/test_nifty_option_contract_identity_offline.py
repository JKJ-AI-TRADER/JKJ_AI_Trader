import unittest

from modules.nifty_option_contract_identity import (
    normalise_contract_identity,
    normalise_contract_key,
    validate_observation_history,
)


IDENTITY = {
    "Trading Symbol": "NIFTY26NOV25000CE",
    "Underlying": "NIFTY",
    "Exchange": "NFO",
    "Instrument Token": 456789,
    "Expiry": "2026-11-26",
    "Strike": 25000,
    "Option Type": "CE",
}


def observation(**overrides):
    item = dict(IDENTITY)
    item.update({
        "Status": "RECORDED",
        "Current Price": 100.0,
    })
    item.update(overrides)
    return item


class TestContractIdentityOffline(unittest.TestCase):

    def test_valid_seven_field_identity(self):
        identity, error = normalise_contract_identity(IDENTITY)
        self.assertIsNone(error)
        self.assertEqual(identity[0], IDENTITY["Trading Symbol"])
        self.assertEqual(identity[2], "NFO")
        self.assertEqual(identity[3], 456789)

    def test_existing_five_field_key_is_preserved(self):
        key, error = normalise_contract_key(IDENTITY)
        self.assertIsNone(error)
        self.assertEqual(
            key,
            ("NIFTY26NOV25000CE", "NIFTY", "2026-11-26", 25000.0, "CE"),
        )

    def test_each_missing_identity_field_is_rejected(self):
        for field in (
            "Trading Symbol", "Underlying", "Exchange",
            "Instrument Token", "Expiry", "Strike", "Option Type",
        ):
            with self.subTest(field=field):
                item = dict(IDENTITY)
                item.pop(field)
                identity, error = normalise_contract_identity(item)
                self.assertIsNone(identity)
                self.assertIsNotNone(error)

    def test_invalid_tokens_are_rejected(self):
        for token in (None, 0, -1, True, "456789"):
            with self.subTest(token=token):
                item = dict(IDENTITY, **{"Instrument Token": token})
                identity, error = normalise_contract_identity(item)
                self.assertIsNone(identity)
                self.assertIsNotNone(error)

    def test_invalid_strikes_are_rejected(self):
        for strike in (None, 0, -1, True, float("nan"), float("inf")):
            with self.subTest(strike=strike):
                item = dict(IDENTITY, Strike=strike)
                identity, error = normalise_contract_identity(item)
                self.assertIsNone(identity)
                self.assertIsNotNone(error)

    def test_oversized_integer_strike_is_rejected_safely(self):
        item = dict(IDENTITY, Strike=10**10000)
        identity, error = normalise_contract_identity(item)
        self.assertIsNone(identity)
        self.assertIsNotNone(error)

    def test_four_consistent_observations_are_accepted(self):
        history = [
            observation(),
            observation(**{"Current Price": 101.0}),
            observation(**{"Current Price": 102.0}),
            observation(**{"Current Price": 103.0}),
        ]
        identity, error = validate_observation_history(IDENTITY, history)
        self.assertIsNone(error)
        self.assertEqual(identity[2], "NFO")
        self.assertEqual(identity[3], 456789)

    def test_exchange_mismatch_is_rejected(self):
        history = [observation(), observation(Exchange="BFO")]
        identity, error = validate_observation_history(IDENTITY, history)
        self.assertIsNone(identity)
        self.assertIn("conflicting", error.lower())

    def test_token_mismatch_is_rejected(self):
        history = [
            observation(),
            observation(**{"Instrument Token": 987654}),
        ]
        identity, error = validate_observation_history(IDENTITY, history)
        self.assertIsNone(identity)
        self.assertIn("conflicting", error.lower())

    def test_missing_token_in_observation_is_rejected(self):
        second = observation()
        second.pop("Instrument Token")
        identity, error = validate_observation_history(
            IDENTITY,
            [observation(), second],
        )
        self.assertIsNone(identity)
        self.assertIn("instrument token", error.lower())

    def test_observation_must_match_decision_five_field_key(self):
        history = [
            observation(),
            observation(Strike=25100),
        ]
        identity, error = validate_observation_history(IDENTITY, history)
        self.assertIsNone(identity)
        self.assertIn("five-field", error.lower())


if __name__ == "__main__":
    unittest.main()
