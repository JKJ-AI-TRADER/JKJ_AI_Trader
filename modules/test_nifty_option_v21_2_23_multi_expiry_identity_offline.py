import unittest

from modules.nifty_option_v21_2_23_multi_expiry_discovery import (
    _build_multi_expiry_universe,
    _build_observation,
    _ltp_batch,
    _rank_developing_movers,
)


class V21223ContractIdentityTests(unittest.TestCase):

    def instrument(self, **overrides):
        item = {
            "tradingsymbol": "NIFTY26DEC25000CE",
            "instrument_token": 123456,
            "exchange": "NFO",
            "expiry": "2026-12-31",
            "strike": 25000,
            "instrument_type": "CE",
            "name": "NIFTY",
        }
        item.update(overrides)
        return item

    def test_valid_contract_identity_survives_universe_and_observation(self):
        universe = _build_multi_expiry_universe(
            [self.instrument()],
            nifty_spot=25000,
            expiries=["2026-12-31"],
        )

        self.assertEqual(len(universe), 1)
        contract = universe[0]

        self.assertEqual(contract["name"], "NIFTY")
        self.assertEqual(contract["exchange"], "NFO")
        self.assertEqual(contract["instrument_token"], 123456)

        observations = _build_observation(
            universe,
            {"NFO:NIFTY26DEC25000CE": 105.0},
            {},
            1,
        )

        self.assertEqual(len(observations), 1)
        observation = observations[0]

        self.assertEqual(observation["Underlying"], "NIFTY")
        self.assertEqual(observation["Exchange"], "NFO")
        self.assertEqual(observation["Instrument Token"], 123456)
        self.assertEqual(observation["Trading Symbol"], "NIFTY26DEC25000CE")

    def test_invalid_instrument_tokens_are_rejected(self):
        invalid_tokens = [None, 0, -1, True, False, 123456.0, "123456"]

        for token in invalid_tokens:
            with self.subTest(token=token):
                universe = _build_multi_expiry_universe(
                    [self.instrument(instrument_token=token)],
                    nifty_spot=25000,
                    expiries=["2026-12-31"],
                )
                self.assertEqual(universe, [])

    def test_non_nfo_contract_is_rejected(self):
        universe = _build_multi_expiry_universe(
            [self.instrument(exchange="BFO")],
            nifty_spot=25000,
            expiries=["2026-12-31"],
        )
        self.assertEqual(universe, [])

    def test_identity_survives_developing_mover_ranking(self):
        base = {
            "Trading Symbol": "NIFTY26DEC25000CE",
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 123456,
            "Expiry": "2026-12-31",
            "Strike": 25000,
            "Option Type": "CE",
        }

        history = [
            [{
                **base,
                "Movement %": 1.0,
            }],
            [{
                **base,
                "Movement %": 2.0,
            }],
        ]

        candidates = _rank_developing_movers(history)

        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]

        self.assertEqual(candidate["Underlying"], "NIFTY")
        self.assertEqual(candidate["Exchange"], "NFO")
        self.assertEqual(candidate["Instrument Token"], 123456)
        self.assertEqual(candidate["Discovery State"], "DEVELOPING")



    def test_ltp_batch_uses_each_contract_exchange(self):
        class FakeKite:
            def __init__(self):
                self.requested = []

            def ltp(self, symbols):
                self.requested.extend(symbols)
                return {s: {"last_price": 125.0} for s in symbols}

        kite = FakeKite()
        universe = [
            {"tradingsymbol": "NIFTY_TEST_CE", "exchange": "NFO"},
            {"tradingsymbol": "SENSEX_TEST_CE", "exchange": "BFO"},
        ]

        prices = _ltp_batch(kite, universe)

        self.assertEqual(
            kite.requested,
            ["NFO:NIFTY_TEST_CE", "BFO:SENSEX_TEST_CE"],
        )
        self.assertEqual(prices["BFO:SENSEX_TEST_CE"], 125.0)

    def test_bfo_quote_key_is_used_for_observation(self):
        instrument = {
            "tradingsymbol": "SENSEX26D1084500CE",
            "instrument_token": 987654,
            "exchange": "BFO",
            "expiry": "2026-12-10",
            "strike": 84500,
            "instrument_type": "CE",
            "name": "SENSEX",
        }

        observations = _build_observation(
            [instrument],
            {"BFO:SENSEX26D1084500CE": 150.0},
            {},
            1,
        )

        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0]["Latest Price"], 150.0)
        self.assertEqual(observations[0]["Underlying"], "SENSEX")
        self.assertEqual(observations[0]["Exchange"], "BFO")
        self.assertEqual(observations[0]["Instrument Token"], 987654)

    def test_missing_exchange_retains_nfo_compatibility(self):
        class FakeKite:
            def __init__(self):
                self.requested = []

            def ltp(self, symbols):
                self.requested.extend(symbols)
                return {s: {"last_price": 100.0} for s in symbols}

        kite = FakeKite()
        prices = _ltp_batch(
            kite,
            [{"tradingsymbol": "NIFTY_OLD_TEST_CE"}],
        )

        self.assertEqual(kite.requested, ["NFO:NIFTY_OLD_TEST_CE"])
        self.assertEqual(prices["NFO:NIFTY_OLD_TEST_CE"], 100.0)

if __name__ == "__main__":
    unittest.main()
