import unittest
from unittest.mock import Mock
from datetime import date
from contextlib import redirect_stdout
from io import StringIO

from modules.nifty_option_v21_2_19_persistent_observer import (
    _build_observation_result,
    _summarize_universe_by_underlying,
    _get_session_movers,
    _print_session_movers,
    _build_index_universe,
    _build_multi_index_universe,
    _ltp_batch_multi,
    _quote_initial_data_multi,
)


def option_row(
    name,
    exchange,
    strike,
    expiry,
    instrument_type,
    symbol,
):
    return {
        "name": name,
        "exchange": exchange,
        "strike": strike,
        "expiry": expiry,
        "instrument_type": instrument_type,
        "tradingsymbol": symbol,
        "instrument_token": (
            expiry.toordinal() * 100000
            + int(strike) * 10
            + (1 if instrument_type == "CE" else 2)
        ),
    }


class TestV21219MultiIndexObserver(unittest.TestCase):

    def test_nifty_universe_uses_nfo(self):
        instruments = []

        for strike in (
            24800,
            24900,
            25000,
        ):
            instruments.extend([
                option_row(
                    "NIFTY",
                    "NFO",
                    strike,
                    date(2099, 12, 31),
                    "CE",
                    f"NIFTYTEST{strike}CE",
                ),
                option_row(
                    "NIFTY",
                    "NFO",
                    strike,
                    date(2099, 12, 31),
                    "PE",
                    f"NIFTYTEST{strike}PE",
                ),
            ])

        expiry, universe = _build_index_universe(
            instruments,
            24900,
            "NIFTY",
            1,
        )

        self.assertIsNotNone(expiry)
        self.assertTrue(universe)
        self.assertEqual(
            {x["Underlying"] for x in universe},
            {"NIFTY"},
        )
        self.assertEqual(
            {x["Exchange"] for x in universe},
            {"NFO"},
        )

    def test_sensex_universe_uses_bfo(self):
        instruments = []

        for strike in (
            82000,
            82100,
            82200,
        ):
            instruments.extend([
                option_row(
                    "SENSEX",
                    "BFO",
                    strike,
                    date(2099, 12, 31),
                    "CE",
                    f"SENSEXTEST{strike}CE",
                ),
                option_row(
                    "SENSEX",
                    "BFO",
                    strike,
                    date(2099, 12, 31),
                    "PE",
                    f"SENSEXTEST{strike}PE",
                ),
            ])

        expiry, universe = _build_index_universe(
            instruments,
            82100,
            "SENSEX",
            1,
        )

        self.assertIsNotNone(expiry)
        self.assertTrue(universe)
        self.assertEqual(
            {x["Underlying"] for x in universe},
            {"SENSEX"},
        )
        self.assertEqual(
            {x["Exchange"] for x in universe},
            {"BFO"},
        )

    def test_combined_universe_contains_both_indexes(self):
        kite = Mock()

        kite.instruments.side_effect = [
            [
                option_row(
                    "NIFTY", "NFO", 24900,
                    date(2099, 12, 31), "CE", "NIFTY24900CE",
                ),
                option_row(
                    "NIFTY", "NFO", 24900,
                    date(2099, 12, 31), "PE", "NIFTY24900PE",
                ),
            ],
            [
                option_row(
                    "BANKNIFTY", "NFO", 56000,
                    date(2099, 12, 31), "CE", "BANKNIFTY56000CE",
                ),
                option_row(
                    "BANKNIFTY", "NFO", 56000,
                    date(2099, 12, 31), "PE", "BANKNIFTY56000PE",
                ),
            ],
            [
                option_row(
                    "FINNIFTY", "NFO", 26000,
                    date(2099, 12, 31), "CE", "FINNIFTY26000CE",
                ),
                option_row(
                    "FINNIFTY", "NFO", 26000,
                    date(2099, 12, 31), "PE", "FINNIFTY26000PE",
                ),
            ],
            [
                option_row(
                    "SENSEX", "BFO", 82100,
                    date(2099, 12, 31), "CE", "SENSEX82100CE",
                ),
                option_row(
                    "SENSEX", "BFO", 82100,
                    date(2099, 12, 31), "PE", "SENSEX82100PE",
                ),
            ],
        ]

        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 24900}},
            {"NSE:NIFTY BANK": {"last_price": 56000}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 26000}},
            {"BSE:SENSEX": {"last_price": 82100}},
        ]

        universe, metadata = (
            _build_multi_index_universe(
                kite,
                1,
            )
        )

        self.assertEqual(
            len(universe),
            8,
        )

        self.assertEqual(
            {x["Underlying"] for x in universe},
            {"NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"},
        )

        self.assertEqual(
            {
                x["Exchange"]
                for x in universe
                if x["Underlying"] == "NIFTY"
            },
            {"NFO"},
        )

        self.assertEqual(
            {
                x["Exchange"]
                for x in universe
                if x["Underlying"] == "SENSEX"
            },
            {"BFO"},
        )

        for underlying in ("BANKNIFTY", "FINNIFTY"):
            self.assertEqual(
                {
                    x["Exchange"]
                    for x in universe
                    if x["Underlying"] == underlying
                },
                {"NFO"},
            )

        self.assertEqual(
            metadata["NIFTY"]["Exchange"],
            "NFO",
        )

        self.assertEqual(
            metadata["SENSEX"]["Exchange"],
            "BFO",
        )

    def test_nifty_multi_expiry_universe_uses_six_expiry_selector(self):
        kite = Mock()

        first_expiry = date(2099, 12, 31)
        second_expiry = date(2100, 1, 7)

        nifty_instruments = []
        for expiry, suffix in (
            (first_expiry, "A"),
            (second_expiry, "B"),
        ):
            nifty_instruments.extend([
                option_row(
                    "NIFTY", "NFO", 24900,
                    expiry, "CE", f"NIFTY24900CE{suffix}",
                ),
                option_row(
                    "NIFTY", "NFO", 24900,
                    expiry, "PE", f"NIFTY24900PE{suffix}",
                ),
            ])

        kite.instruments.side_effect = [
            nifty_instruments,
            [],
            [],
            [],
        ]

        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 24900}},
            {"NSE:NIFTY BANK": {"last_price": 56000}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 26000}},
            {"BSE:SENSEX": {"last_price": 82100}},
        ]

        universe, metadata = _build_multi_index_universe(kite, 0)

        nifty = [
            item for item in universe
            if item["Underlying"] == "NIFTY"
        ]

        self.assertEqual(len(nifty), 4)
        self.assertEqual(
            {item["expiry"] for item in nifty},
            {first_expiry, second_expiry},
        )
        self.assertEqual(
            {item["Exchange"] for item in nifty},
            {"NFO"},
        )
        self.assertTrue(
            all(
                isinstance(item["instrument_token"], int)
                and item["instrument_token"] > 0
                for item in nifty
            )
        )
        self.assertEqual(metadata["NIFTY"]["Expiry Count"], 2)
        self.assertEqual(
            metadata["NIFTY"]["Expiries"],
            [str(first_expiry), str(second_expiry)],
        )

    def test_sensex_instrument_failure_preserves_nifty_universe(self):
        kite = Mock()

        nifty_instruments = [
            option_row(
                "NIFTY", "NFO", 24900,
                date(2099, 12, 31), "CE", "NIFTY24900CE",
            ),
            option_row(
                "NIFTY", "NFO", 24900,
                date(2099, 12, 31), "PE", "NIFTY24900PE",
            ),
        ]

        kite.instruments.side_effect = [
            nifty_instruments,
            [],
            [],
            RuntimeError("Simulated BFO failure"),
        ]

        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 24900}},
            {"NSE:NIFTY BANK": {"last_price": 56000}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 26000}},
            {"BSE:SENSEX": {"last_price": 82100}},
        ]

        universe, metadata = _build_multi_index_universe(
            kite, 1
        )

        self.assertEqual(len(universe), 2)
        self.assertEqual(
            {item["Underlying"] for item in universe},
            {"NIFTY"},
        )
        self.assertEqual(metadata["NIFTY"]["Status"], "READY")
        self.assertEqual(
            metadata["SENSEX"]["Status"],
            "INSTRUMENTS_UNAVAILABLE",
        )
        self.assertEqual(
            metadata["SENSEX"]["Exchange"],
            "BFO",
        )
        self.assertEqual(
            metadata["SENSEX"]["Error Type"],
            "RuntimeError",
        )

    def test_nifty_instrument_failure_does_not_allow_sensex_only_universe(self):
        kite = Mock()

        sensex_instruments = [
            option_row(
                "SENSEX", "BFO", 82100,
                date(2099, 12, 31), "CE", "SENSEX82100CE",
            ),
            option_row(
                "SENSEX", "BFO", 82100,
                date(2099, 12, 31), "PE", "SENSEX82100PE",
            ),
        ]

        kite.instruments.side_effect = [
            RuntimeError("Simulated NFO failure"),
            [],
            [],
            sensex_instruments,
        ]

        def ltp_by_key(key):
            spot_values = {
                "NSE:NIFTY 50": 24900,
                "NSE:NIFTY BANK": 56000,
                "NSE:NIFTY FIN SERVICE": 26000,
                "BSE:SENSEX": 82100,
            }
            if key not in spot_values:
                return {}
            return {
                key: {"last_price": spot_values[key]}
            }

        kite.ltp.side_effect = ltp_by_key

        universe, metadata = _build_multi_index_universe(
            kite, 1
        )

        self.assertEqual(universe, [])
        self.assertEqual(
            metadata["NIFTY"]["Status"],
            "INSTRUMENTS_UNAVAILABLE",
        )
        self.assertEqual(
            metadata["SENSEX"]["Status"],
            "READY",
        )
        self.assertEqual(
            metadata["SENSEX"]["Universe Count"],
            2,
        )


    def test_quote_keys_use_correct_exchange(self):
        kite = Mock()

        universe = [
            {
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "tradingsymbol": "NIFTY24900CE",
            },
            {
                "Underlying": "SENSEX",
                "Exchange": "BFO",
                "tradingsymbol": "SENSEX82100PE",
            },
        ]

        kite.ltp.return_value = {
            "NFO:NIFTY24900CE": {
                "last_price": 100.0
            },
            "BFO:SENSEX82100PE": {
                "last_price": 200.0
            },
        }

        result = _quote_initial_data_multi(
            kite,
            universe,
        )

        called_keys = set(
            kite.ltp.call_args[0][0]
        )

        self.assertEqual(
            called_keys,
            {
                "NFO:NIFTY24900CE",
                "BFO:SENSEX82100PE",
            },
        )

        self.assertEqual(
            result["BFO:SENSEX82100PE"]["last_price"],
            200.0,
        )

    def test_ltp_batch_preserves_bfo_and_nfo_identity(self):
        kite = Mock()

        universe = [
            {
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "tradingsymbol": "NIFTY24900CE",
            },
            {
                "Underlying": "SENSEX",
                "Exchange": "BFO",
                "tradingsymbol": "SENSEX82100PE",
            },
        ]

        kite.ltp.return_value = {
            "NFO:NIFTY24900CE": {
                "last_price": 101.0
            },
            "BFO:SENSEX82100PE": {
                "last_price": 202.0
            },
        }

        result = _ltp_batch_multi(
            kite,
            universe,
        )

        self.assertEqual(
            result["NFO:NIFTY24900CE"],
            101.0,
        )

        self.assertEqual(
            result["BFO:SENSEX82100PE"],
            202.0,
        )

    def test_genuine_baseline_reads_primary_baseline_records(self):
        symbol = "NIFTYTEST24900PE"
        instrument = {
            "tradingsymbol": symbol,
            "instrument_token": 12345,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "instrument_type": "PE",
            "strike": 24900,
            "expiry": date(2026, 11, 26),
        }

        result = _build_observation_result(
            instrument,
            {"last_price": 15.0, "ohlc": {"close": 8.0}},
            {"Baseline": [
                {"Trading Symbol": symbol, "9:15 Price": 10.0}
            ]},
        )

        self.assertEqual(result["9:15 Price"], 10.0)
        self.assertEqual(result["Baseline Source"], "GENUINE_915")
        self.assertNotIn("Session Start Price", result)

    def test_two_expiries_receive_their_own_genuine_baseline_prices(self):
        baseline = {
            "Baseline": [
                {
                    "Trading Symbol": "NIFTYTEST24900CE",
                    "9:15 Price": 100.0,
                },
                {
                    "Trading Symbol": "NIFTYTEST24900CE_NEXT",
                    "9:15 Price": 125.0,
                },
            ]
        }

        first = _build_observation_result(
            {
                "tradingsymbol": "NIFTYTEST24900CE",
                "instrument_token": 12345,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "instrument_type": "CE",
                "strike": 24900,
                "expiry": date(2026, 12, 8),
            },
            {"last_price": 110.0},
            baseline,
        )

        second = _build_observation_result(
            {
                "tradingsymbol": "NIFTYTEST24900CE_NEXT",
                "instrument_token": 12346,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "instrument_type": "CE",
                "strike": 24900,
                "expiry": date(2026, 12, 15),
            },
            {"last_price": 135.0},
            baseline,
        )

        self.assertEqual(first["9:15 Price"], 100.0)
        self.assertEqual(second["9:15 Price"], 125.0)
        self.assertEqual(first["Baseline Source"], "GENUINE_915")
        self.assertEqual(second["Baseline Source"], "GENUINE_915")

    def test_sensex_baseline_record_can_be_matched(self):
        symbol = "SENSEXTEST82100PE"
        instrument = {
            "tradingsymbol": symbol,
            "instrument_token": 54321,
            "Underlying": "SENSEX",
            "Exchange": "BFO",
            "instrument_type": "PE",
            "strike": 82100,
            "expiry": date(2026, 11, 26),
        }

        result = _build_observation_result(
            instrument,
            {"last_price": 30.0, "ohlc": {"close": 12.0}},
            {"Baseline": [
                {"Trading Symbol": symbol, "9:15 Price": 12.0}
            ]},
        )

        self.assertEqual(result["9:15 Price"], 12.0)
        self.assertEqual(result["Baseline Source"], "GENUINE_915")
        self.assertEqual(result["Exchange"], "BFO")

    def test_legacy_baseline_container_names_remain_supported(self):
        symbol = "NIFTYTEST25000CE"
        instrument = {
            "tradingsymbol": symbol,
            "instrument_token": 23456,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "instrument_type": "CE",
            "strike": 25000,
            "expiry": date(2026, 11, 26),
        }

        for container_name in ("Contracts", "Results"):
            with self.subTest(container=container_name):
                result = _build_observation_result(
                    instrument,
                    {"last_price": 20.0, "ohlc": {"close": 15.0}},
                    {container_name: [
                        {"Trading Symbol": symbol, "9:15 Price": 15.0}
                    ]},
                )
                self.assertEqual(result["9:15 Price"], 15.0)
                self.assertEqual(result["Baseline Source"], "GENUINE_915")

    def test_missing_matching_baseline_uses_session_start(self):
        instrument = {
            "tradingsymbol": "NIFTYTEST24900PE",
            "instrument_token": 12345,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "instrument_type": "PE",
            "strike": 24900,
            "expiry": date(2026, 11, 26),
        }

        result = _build_observation_result(
            instrument,
            {"last_price": 15.0, "ohlc": {"close": 8.0}},
            {"Baseline": [
                {"Trading Symbol": "OTHERCONTRACT", "9:15 Price": 10.0}
            ]},
        )

        self.assertEqual(result["Baseline Source"], "SESSION_START")
        self.assertEqual(result["Session Start Price"], 15.0)
        self.assertNotIn("9:15 Price", result)

    def test_session_movers_keep_large_gain_when_recent_movement_is_negative(self):
        analysis = {
            "SENSEX26NOV81900PE": {
                "Trading Symbol": "SENSEX26NOV81900PE",
                "Underlying": "SENSEX",
                "Exchange": "BFO",
                "9:15 Price": 10.0,
                "Latest Price": 23.0,
                "Movement Since 9:15 %": 130.0,
                "Recent Movement %": -3.4,
                "Movement State": "MOVING",
            },
            "NIFTY26NOV25300PE": {
                "Trading Symbol": "NIFTY26NOV25300PE",
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "9:15 Price": 20.0,
                "Latest Price": 25.0,
                "Movement Since 9:15 %": 25.0,
                "Recent Movement %": 2.0,
                "Movement State": "DEVELOPING",
            },
            "NOBASELINE": {
                "Trading Symbol": "NOBASELINE",
                "Underlying": "SENSEX",
                "Exchange": "BFO",
                "9:15 Price": None,
                "Latest Price": 15.0,
                "Movement Since 9:15 %": None,
                "Recent Movement %": 8.0,
            },
            "NEGATIVESESSION": {
                "Trading Symbol": "NEGATIVESESSION",
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "9:15 Price": 20.0,
                "Latest Price": 19.0,
                "Movement Since 9:15 %": -5.0,
                "Recent Movement %": 1.0,
            },
        }

        movers = _get_session_movers(analysis)

        self.assertEqual(
            [item["Trading Symbol"] for item in movers],
            [
                "SENSEX26NOV81900PE",
                "NIFTY26NOV25300PE",
            ],
        )

        self.assertEqual(movers[0]["Underlying"], "SENSEX")
        self.assertEqual(movers[0]["Exchange"], "BFO")
        self.assertEqual(movers[0]["Movement Since 9:15 %"], 130.0)
        self.assertEqual(movers[0]["Recent Movement %"], -3.4)

        output = StringIO()
        with redirect_stdout(output):
            _print_session_movers(analysis)

        printed = output.getvalue()

        self.assertIn("SESSION MOVERS (GAIN SINCE 09:15)", printed)
        self.assertIn("SENSEX/BFO", printed)
        self.assertIn("Session +130.00%", printed)
        self.assertIn("Recent -3.40%", printed)
        self.assertLess(
            printed.index("SENSEX26NOV81900PE"),
            printed.index("NIFTY26NOV25300PE"),
        )
        self.assertNotIn("NOBASELINE", printed)
        self.assertNotIn("NEGATIVESESSION", printed)


    def test_universe_summary_includes_all_four_indices(self):
        metadata = {
            "NIFTY": {"Universe Count": 252},
            "BANKNIFTY": {"Universe Count": 42},
            "FINNIFTY": {"Universe Count": 42},
            "SENSEX": {"Universe Count": 42},
        }

        summary = _summarize_universe_by_underlying(metadata)

        self.assertEqual(
            summary,
            {
                "NIFTY": 252,
                "BANKNIFTY": 42,
                "FINNIFTY": 42,
                "SENSEX": 42,
            },
        )

    def test_universe_summary_defaults_missing_count_to_zero(self):
        metadata = {
            "NIFTY": {"Universe Count": 10},
            "BANKNIFTY": {},
        }

        self.assertEqual(
            _summarize_universe_by_underlying(metadata),
            {"NIFTY": 10, "BANKNIFTY": 0},
        )

    def test_safety_flags_remain_disabled(self):
        import modules.nifty_option_v21_2_19_persistent_observer as observer

        self.assertFalse(
            observer.LIVE_ORDER
        )

        self.assertFalse(
            observer.PAPER_TRADE
        )


if __name__ == "__main__":
    unittest.main()
