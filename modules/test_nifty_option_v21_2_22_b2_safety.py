"""Offline safety tests for V21.2.22-B.2 detailed evidence collection.

No Zerodha authentication, network access, live orders, or paper trades.
"""

import io
import math
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest.mock import patch

from modules import nifty_option_v21_2_22_b2_detailed_evidence as b2
from modules import nifty_option_v21_2_22_b1_candidate_selection as b1


def valid_candidate(symbol="NIFTY03NOV2623000CE", token=12345):
    option_type = "PE" if symbol.endswith("PE") else "CE"
    return {
        "Trading Symbol": symbol,
        "Underlying": "NIFTY",
        "Exchange": "NFO",
        "Instrument Token": token,
        "Expiry": datetime(2026, 11, 3).date(),
        "Strike": 23000,
        "Option Type": option_type,
        "Selection Rank": 1,
        "Category": "CURRENT_DEVELOPING",
        "Lifecycle State": "DEVELOPING",
    }


def valid_instrument(symbol="NIFTY03NOV2623000CE", token=12345):
    return {
        "tradingsymbol": symbol,
        "instrument_token": token,
        "exchange": "NFO",
        "lot_size": 65,
        "name": "NIFTY",
        "instrument_type": "CE",
        "expiry": datetime(2026, 11, 3).date(),
        "strike": 23000,
    }


def valid_quote():
    return {
        "Current Price": 120.0,
        "Volume": 15000,
        "Open Interest": 250000,
        "Previous Close": 110.0,
        "Last Trade Time": datetime.now().astimezone().isoformat(),
    }


class FakeKite:
    def __init__(self, instruments=None, spot=23050.0):
        self._instruments = instruments or [
            valid_instrument()
        ]
        self._spot = spot

    def instruments(self, exchange):
        assert exchange == "NFO"
        return self._instruments

    def ltp(self, symbols):
        assert symbols == "NSE:NIFTY 50"
        return {"NSE:NIFTY 50": {"last_price": self._spot}}

    def quote(self, symbols):
        instrument_tokens = {
            item["tradingsymbol"]: item["instrument_token"]
            for item in self._instruments
        }
        return {
            symbol: {
                "instrument_token": instrument_tokens.get(
                    symbol.removeprefix("NFO:")
                ),
                "last_price": 120.0,
                "volume": 15000,
                "oi": 250000,
                "ohlc": {"close": 110.0},
                "last_trade_time": datetime.now().astimezone(),
            }
            for symbol in symbols
        }


class TestB2RecordValidation(unittest.TestCase):
    def setUp(self):
        self.candidate = valid_candidate()
        self.instrument = valid_instrument()
        self.quote = valid_quote()

    def build(self, **changes):
        quote = dict(self.quote)
        quote.update(changes)
        return b2._build_record(
            self.candidate,
            self.instrument,
            quote,
            23050.0,
        )

    def build_with_expiry(self, expiry):
        instrument = dict(self.instrument)
        instrument["expiry"] = expiry
        return b2._build_record(
            self.candidate,
            instrument,
            self.quote,
            23050.0,
        )

    def test_valid_record_is_recorded(self):
        record, error = self.build()
        self.assertIsNone(error)
        self.assertEqual(record["Status"], "RECORDED")
        self.assertEqual(record["Expiry"], "2026-11-03")
        self.assertFalse(record["Live Order"])
        self.assertFalse(record["Paper Trade"])

    def test_record_includes_verified_nfo_exchange(self):
        record, error = self.build()
        self.assertIsNone(error)
        self.assertEqual(record["Exchange"], "NFO")

    def test_rejects_candidate_token_that_disagrees_with_broker(self):
        self.candidate["Instrument Token"] = 99999
        record, error = self.build()
        self.assertIsNone(record)
        self.assertIn("identity does not match", error)

    def test_rejects_candidate_exchange_that_disagrees_with_broker(self):
        self.candidate["Exchange"] = "BFO"
        record, error = self.build()
        self.assertIsNone(record)
        self.assertIn("identity does not match", error)

    def test_rejects_instrument_with_wrong_exchange(self):
        self.instrument["exchange"] = "BFO"
        record, error = self.build()
        self.assertIsNone(record)
        self.assertIn("exchange must be NFO", error)

    def test_normalizes_datetime_expiry_to_iso_string(self):
        expiry = datetime(2026, 11, 3, 15, 30)
        record, error = self.build_with_expiry(expiry)
        self.assertIsNone(error)
        self.assertEqual(record["Expiry"], "2026-11-03")

    def test_accepts_iso_date_string_expiry(self):
        record, error = self.build_with_expiry("2026-11-03")
        self.assertIsNone(error)
        self.assertEqual(record["Expiry"], "2026-11-03")

    def test_rejects_missing_or_invalid_expiry(self):
        for expiry in (None, "", 20261103, "not-a-date", "20261103", "2026-13-03"):
            with self.subTest(expiry=expiry):
                record, reason = self.build_with_expiry(expiry)
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_non_finite_current_price(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                record, reason = self.build(**{"Current Price": value})
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_non_positive_current_price(self):
        for value in (0, -1):
            with self.subTest(value=value):
                record, reason = self.build(**{"Current Price": value})
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_non_finite_volume(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                record, reason = self.build(Volume=value)
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_negative_volume(self):
        record, reason = self.build(Volume=-1)
        self.assertIsNone(record)
        self.assertTrue(reason)

    def test_rejects_non_finite_open_interest(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                record, reason = self.build(**{"Open Interest": value})
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_negative_open_interest(self):
        record, reason = self.build(**{"Open Interest": -1})
        self.assertIsNone(record)
        self.assertTrue(reason)

    def test_rejects_boolean_numeric_values(self):
        for field in ("Current Price", "Volume", "Open Interest"):
            with self.subTest(field=field):
                record, reason = self.build(**{field: True})
                self.assertIsNone(record)
                self.assertTrue(reason)

    def test_rejects_non_finite_nifty_spot(self):
        for value in (float("nan"), float("inf"), 0, -1):
            with self.subTest(value=value):
                record, reason = b2._build_record(
                    self.candidate,
                    self.instrument,
                    self.quote,
                    value,
                )
                self.assertIsNone(record)
                self.assertTrue(reason)


class TestB2CandidateAndInstrumentIntegrity(unittest.TestCase):
    def test_rejects_duplicate_selected_symbols(self):
        result = {
            "Status": "CANDIDATE_SELECTION_COMPLETE",
            "Selected Candidates": [
                valid_candidate(),
                valid_candidate(),
            ],
        }
        candidates, error = b2._validate_selected_candidates(result)
        self.assertIsNone(candidates)
        self.assertTrue(error)

    def test_rejects_empty_candidate_symbol(self):
        result = {
            "Status": "CANDIDATE_SELECTION_COMPLETE",
            "Selected Candidates": [
                valid_candidate(""),
            ],
        }
        candidates, error = b2._validate_selected_candidates(result)
        self.assertIsNone(candidates)
        self.assertTrue(error)

    def test_rejects_duplicate_nfo_instrument_symbols(self):
        kite = FakeKite(instruments=[
            valid_instrument(token=12345),
            valid_instrument(token=67890),
        ])
        with self.assertRaises((ValueError, RuntimeError)):
            b2._build_instrument_map(kite, "NIFTY")

    def test_rejects_invalid_instrument_token(self):
        for token in (0, -1, True, 1.5, None):
            with self.subTest(token=token):
                kite = FakeKite(instruments=[
                    valid_instrument(token=token)
                ])
                with self.assertRaises((ValueError, RuntimeError)):
                    b2._build_instrument_map(kite, "NIFTY")


class TestB2CollectorSafety(unittest.TestCase):
    def test_malformed_ohlc_does_not_crash_collector(self):
        class MalformedOHLCKite(FakeKite):
            def quote(self, symbols):
                response = super().quote(symbols)
                for quote in response.values():
                    quote["ohlc"] = None
                return response

        kite = MalformedOHLCKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_rejects_missing_raw_quote(self):
        class MissingQuoteKite(FakeKite):
            def quote(self, symbols):
                return {}

        kite = MissingQuoteKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            result["Observations"]["NIFTY03NOV2623000CE"],
            [],
        )
        self.assertEqual(len(result["Rejected Observations"]), 12)
        self.assertTrue(all(
            item["Trading Symbol"] == "NIFTY03NOV2623000CE"
            and item["Observation Number"] in (1, 2, 3, 4)
            and item["Attempt"] in (1, 2, 3)
            and item["Timestamp"]
            and item["Reason"]
            for item in result["Rejected Observations"]
        ))

    def test_missing_quote_recovers_on_first_retry(self):
        class MissingOnceKite(FakeKite):
            def __init__(self):
                super().__init__()
                self.quote_calls = 0

            def quote(self, symbols):
                self.quote_calls += 1
                if self.quote_calls == 1:
                    return {}
                return super().quote(symbols)

        kite = MissingOnceKite()
        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "DETAILED_EVIDENCE_COMPLETE")
        self.assertEqual(len(result["Observations"]["NIFTY03NOV2623000CE"]), 4)
        self.assertEqual(kite.quote_calls, 5)
        self.assertEqual(len(result["Rejected Observations"]), 1)
        self.assertEqual(result["Rejected Observations"][0]["Attempt"], 1)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_incomplete_zero_volume_quote_recovers_on_retry(self):
        class ZeroVolumeOnceKite(FakeKite):
            def __init__(self):
                super().__init__()
                self.quote_calls = 0

            def quote(self, symbols):
                self.quote_calls += 1
                response = super().quote(symbols)
                if self.quote_calls == 1:
                    for quote in response.values():
                        quote["volume"] = 0
                return response

        kite = ZeroVolumeOnceKite()
        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "DETAILED_EVIDENCE_COMPLETE")
        self.assertEqual(len(result["Observations"]["NIFTY03NOV2623000CE"]), 4)
        self.assertEqual(kite.quote_calls, 5)
        self.assertEqual(result["Rejected Observations"][0]["Attempt"], 1)

    def test_rejects_incorrect_raw_instrument_token(self):
        class WrongTokenKite(FakeKite):
            def __init__(self):
                super().__init__()
                self.quote_calls = 0

            def quote(self, symbols):
                self.quote_calls += 1
                response = super().quote(symbols)
                for quote in response.values():
                    quote["instrument_token"] = 99999
                return response

        kite = WrongTokenKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            result["Observations"]["NIFTY03NOV2623000CE"],
            [],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
        self.assertEqual(kite.quote_calls, 4)

    def test_rejects_missing_last_trade_timestamp(self):
        class MissingTimestampKite(FakeKite):
            def quote(self, symbols):
                response = super().quote(symbols)
                for quote in response.values():
                    quote["last_trade_time"] = None
                return response

        kite = MissingTimestampKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            result["Observations"]["NIFTY03NOV2623000CE"],
            [],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_rejects_stale_quote(self):
        class StaleQuoteKite(FakeKite):
            def quote(self, symbols):
                response = super().quote(symbols)
                stale_time = datetime.now().astimezone() - timedelta(
                    seconds=600
                )
                for quote in response.values():
                    quote["last_trade_time"] = stale_time
                return response

        kite = StaleQuoteKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            result["Observations"]["NIFTY03NOV2623000CE"],
            [],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_completes_four_valid_observations(self):
        kite = FakeKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [valid_candidate()],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "DETAILED_EVIDENCE_COMPLETE")
        self.assertEqual(
            len(result["Observations"]["NIFTY03NOV2623000CE"]),
            4,
        )
        self.assertEqual(result["Rejected Observations"], [])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_early_reversal_warning_does_not_interrupt_collection(self):
        class SequencePriceKite(FakeKite):
            def __init__(self):
                super().__init__()
                self.prices = iter([120.0, 122.0, 124.0, 121.0])

            def quote(self, symbols):
                response = super().quote(symbols)
                price = next(self.prices)
                for quote in response.values():
                    quote["last_price"] = price
                return response

        kite = SequencePriceKite()
        output = io.StringIO()

        with patch.object(b2.time, "sleep"):
            with redirect_stdout(output):
                result = b2.collect_detailed_evidence(
                    kite,
                    {
                        "Status": "CANDIDATE_SELECTION_COMPLETE",
                        "Selected Candidates": [valid_candidate()],
                    },
                    observation_count=4,
                    interval_seconds=1,
                )

        self.assertEqual(
            result["Status"],
            "DETAILED_EVIDENCE_COMPLETE",
        )
        self.assertEqual(
            len(result["Observations"]["NIFTY03NOV2623000CE"]),
            4,
        )
        self.assertIn(
            "Direction Sequence: UP -> UP -> DOWN",
            output.getvalue(),
        )
        self.assertIn(
            "EARLY REVERSAL WARNING",
            output.getvalue(),
        )
        self.assertIn(
            "Diagnostic only; collection continues.",
            output.getvalue(),
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_one_candidate_failure_rejects_entire_collection(self):
        ce = valid_candidate("NIFTY03NOV2623000CE")
        pe = valid_candidate("NIFTY03NOV2623000PE", token=54321)

        pe_instrument = valid_instrument(
            "NIFTY03NOV2623000PE",
            token=54321,
        )
        pe_instrument["instrument_type"] = "PE"

        class OneCandidateMissingKite(FakeKite):
            def __init__(self):
                super().__init__(
                    instruments=[
                        valid_instrument(),
                        pe_instrument,
                    ]
                )

            def quote(self, symbols):
                response = super().quote(symbols)
                for key in list(response):
                    if "3000PE" in key:
                        response.pop(key)
                return response

        kite = OneCandidateMissingKite()

        with patch.object(b2.time, "sleep"):
            result = b2.collect_detailed_evidence(
                kite,
                {
                    "Status": "CANDIDATE_SELECTION_COMPLETE",
                    "Selected Candidates": [ce, pe],
                },
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            len(result["Observations"]["NIFTY03NOV2623000CE"]),
            4,
        )
        self.assertEqual(
            result["Observations"]["NIFTY03NOV2623000PE"],
            [],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_rejects_invalid_nifty_spot(self):
        for spot in (float("nan"), float("inf"), 0, -1):
            with self.subTest(spot=spot):
                kite = FakeKite(spot=spot)
                with patch.object(b2.time, "sleep"):
                    result = b2.collect_detailed_evidence(
                        kite,
                        {
                            "Status": "CANDIDATE_SELECTION_COMPLETE",
                            "Selected Candidates": [valid_candidate()],
                        },
                        observation_count=4,
                        interval_seconds=1,
                    )
                self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_invalid_observation_count_parameters(self):
        for value in (4.5, True, "4", 3, None):
            with self.subTest(value=value):
                result = b2.collect_detailed_evidence(
                    FakeKite(),
                    {
                        "Status": "CANDIDATE_SELECTION_COMPLETE",
                        "Selected Candidates": [valid_candidate()],
                    },
                    observation_count=value,
                    interval_seconds=1,
                )
                self.assertEqual(result["Status"], "REJECTED")
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_rejects_invalid_interval_parameters(self):
        for value in (1.5, True, "1", 0, -1, None):
            with self.subTest(value=value):
                result = b2.collect_detailed_evidence(
                    FakeKite(),
                    {
                        "Status": "CANDIDATE_SELECTION_COMPLETE",
                        "Selected Candidates": [valid_candidate()],
                    },
                    observation_count=4,
                    interval_seconds=value,
                )
                self.assertEqual(result["Status"], "REJECTED")
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_preserves_no_live_or_paper_execution(self):
        self.assertIs(b2.LIVE_ORDER, False)
        self.assertIs(b2.PAPER_TRADE, False)


class TestB1ToB2Integration(unittest.TestCase):
    def test_selected_candidate_flows_through_b1_and_b2(self):
        b2_candidate = valid_candidate()
        b2_candidate.update({
            "Ranking Score": 90.0,
            "Observations Since Evidence": 0,
            "Current Movement %": 1.0,
            "Current Velocity %/sec": 0.1,
            "Current Acceleration %/sec2": 0.01,
        })

        b1_result = b1.select_candidates({
            "Status": "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE",
            "Candidates": [b2_candidate],
        })

        self.assertEqual(
            b1_result["Status"],
            "CANDIDATE_SELECTION_COMPLETE",
        )
        self.assertEqual(b1_result["Selected Count"], 1)
        self.assertIs(b1_result.get("Selection Applied"), True)
        self.assertEqual(
            b1_result["Selected Candidates"][0]["Trading Symbol"],
            b2_candidate["Trading Symbol"],
        )

        with patch.object(b2.time, "sleep"):
            b2_result = b2.collect_detailed_evidence(
                FakeKite(),
                b1_result,
                observation_count=4,
                interval_seconds=1,
            )

        self.assertEqual(
            b2_result["Status"],
            "DETAILED_EVIDENCE_COMPLETE",
        )
        self.assertEqual(b2_result["Candidate Count"], 1)
        self.assertEqual(
            len(b2_result["Observations"][b2_candidate["Trading Symbol"]]),
            4,
        )
        self.assertFalse(b1_result["Live Order"])
        self.assertFalse(b1_result["Paper Trade"])
        self.assertFalse(b2_result["Live Order"])
        self.assertFalse(b2_result["Paper Trade"])

    def test_b1_excludes_ineligible_candidate_before_b2(self):
        candidate = valid_candidate()
        candidate["Category"] = "NOT_ELIGIBLE"

        b1_result = b1.select_candidates({
            "Status": "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE",
            "Candidates": [candidate],
        })

        self.assertEqual(
            b1_result["Status"],
            "CANDIDATE_SELECTION_COMPLETE",
        )
        self.assertEqual(b1_result["Selected Count"], 0)

        b2_result = b2.collect_detailed_evidence(
            FakeKite(),
            b1_result,
            observation_count=4,
            interval_seconds=1,
        )

        self.assertEqual(
            b2_result["Status"],
            "NO_SELECTED_CANDIDATES",
        )
        self.assertEqual(b2_result["Observation Count"], 0)
        self.assertFalse(b2_result["Live Order"])
        self.assertFalse(b2_result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
