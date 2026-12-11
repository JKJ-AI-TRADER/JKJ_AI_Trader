"""Offline tests for baseline capture timing. No Zerodha API calls."""

import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from modules.nifty_option_v21_2_18_baseline import capture_915_baseline

IST = ZoneInfo("Asia/Kolkata")


def fake_instrument(
    name="NIFTY",
    tradingsymbol="NIFTYTEST",
    strike=23000.0,
    expiry=None,
):
    return {
        "name": name,
        "instrument_type": "CE",
        "expiry": expiry or datetime(2026, 12, 1).date(),
        "strike": strike,
        "tradingsymbol": tradingsymbol,
    }


class BaselineCaptureOfflineTests(unittest.TestCase):
    def make_kite(self):
        kite = MagicMock()

        def instruments_for(exchange):
            if exchange == "NFO":
                return [
                    fake_instrument(
                        name="NIFTY",
                        tradingsymbol="NIFTYTEST",
                    ),
                    fake_instrument(
                        name="BANKNIFTY",
                        tradingsymbol="BANKNIFTYTEST",
                        strike=50000.0,
                    ),
                    fake_instrument(
                        name="FINNIFTY",
                        tradingsymbol="FINNIFTYTEST",
                        strike=25000.0,
                    ),
                ]
            if exchange == "BFO":
                return [
                    fake_instrument(
                        name="SENSEX",
                        tradingsymbol="SENSEXTEST",
                        strike=84000.0,
                    )
                ]
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for
        kite.ltp.return_value = {
            "NSE:NIFTY 50": {"last_price": 23000.0},
            "NSE:NIFTY BANK": {"last_price": 50000.0},
            "NSE:NIFTY FIN SERVICE": {"last_price": 25000.0},
            "BSE:SENSEX": {"last_price": 84000.0},
        }
        kite.quote.return_value = {
            "NFO:NIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
            "NFO:BANKNIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
            "NFO:FINNIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
            "BFO:SENSEXTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
        }
        return kite


    def test_default_universe_uses_15_strikes_each_side(self):
        """Production default must select 31 strikes / 62 contracts."""
        from datetime import date, timedelta

        from modules.nifty_option_v21_2_18_baseline import (
            _build_option_universe,
        )

        future_expiry = date.today() + timedelta(days=7)

        instruments = []

        # 31 strikes = ATM + 15 strikes on each side.
        # Both CE and PE are required.
        for strike in range(24000, 27001, 100):
            call = fake_instrument(
                name="NIFTY",
                tradingsymbol=f"NIFTY{strike}CE",
                strike=float(strike),
                expiry=future_expiry,
            )
            call["instrument_type"] = "CE"
            call["exchange"] = "NFO"
            instruments.append(call)

            put = fake_instrument(
                name="NIFTY",
                tradingsymbol=f"NIFTY{strike}PE",
                strike=float(strike),
                expiry=future_expiry,
            )
            put["instrument_type"] = "PE"
            put["exchange"] = "NFO"
            instruments.append(put)

        expiry, universe = _build_option_universe(
            instruments,
            nifty_spot=25500.0,
        )

        strikes = {float(item["strike"]) for item in universe}

        calls = [
            item for item in universe
            if item.get("instrument_type") == "CE"
        ]

        puts = [
            item for item in universe
            if item.get("instrument_type") == "PE"
        ]

        self.assertEqual(expiry, future_expiry)
        self.assertEqual(len(strikes), 31)
        self.assertEqual(len(calls), 31)
        self.assertEqual(len(puts), 31)
        self.assertEqual(len(universe), 62)
        self.assertEqual(min(strikes), 24000.0)
        self.assertEqual(max(strikes), 27000.0)

    def test_capture_before_915_skips_api(self):
        kite = self.make_kite()
        too_early = datetime(2026, 10, 9, 9, 14, 59, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = too_early
            result = capture_915_baseline(kite)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_OUTSIDE_WINDOW")
        kite.instruments.assert_not_called()
        kite.quote.assert_not_called()
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_capture_start_outside_window_skips_api(self):
        kite = self.make_kite()
        outside = datetime(2026, 10, 9, 9, 17, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = outside
            result = capture_915_baseline(kite)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_OUTSIDE_WINDOW")
        kite.instruments.assert_not_called()
        kite.quote.assert_not_called()
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_quote_completion_after_window_is_rejected(self):
        kite = self.make_kite()
        start = datetime(2026, 10, 9, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 9, 9, 16, 1, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, start, start, finish]
            result = capture_915_baseline(kite)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_OUTSIDE_WINDOW")
        self.assertEqual(kite.quote.call_count, 1)
        self.assertNotIn("Baseline", result)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_empty_quote_response_is_not_reported_as_complete(self):
        kite = self.make_kite()
        kite.quote.return_value = {}
        start = datetime(2026, 10, 16, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 16, 9, 15, 20, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, start, start, finish]
            result = capture_915_baseline(kite, strikes_each_side=0)
        self.assertEqual(result["Status"], "BASELINE_CAPTURE_INCOMPLETE")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
    def test_invalid_option_price_is_not_reported_as_complete(self):
        kite = self.make_kite()
        kite.quote.return_value = {
            "NFO:NIFTYTEST": {
                "last_price": float("nan"),
                "ohlc": {"close": 98.0},
            }
        }
        start = datetime(2026, 10, 16, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 16, 9, 15, 20, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, start, start, finish]
            result = capture_915_baseline(kite, strikes_each_side=0)
        self.assertEqual(result["Status"], "BASELINE_CAPTURE_INCOMPLETE")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
    def test_capture_finishing_inside_window_is_accepted(self):
        kite = self.make_kite()
        start = datetime(2026, 10, 9, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 9, 9, 15, 20, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, start, start, finish]
            result = capture_915_baseline(kite, strikes_each_side=0)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["Captured At"], finish.isoformat(timespec="seconds"))
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
    def test_instruments_timeout_fails_safely(self):
        kite = self.make_kite()
        kite.instruments.side_effect = TimeoutError("simulated timeout")
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite)
        self.assertEqual(result["Status"], "BASELINE_INSTRUMENTS_UNAVAILABLE")
        self.assertIn("Reason", result)
        self.assertIn("TimeoutError", result["Reason"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])
    def test_nifty_spot_timeout_fails_safely(self):
        kite = self.make_kite()
        kite.ltp.side_effect = TimeoutError("simulated timeout")
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite)

        self.assertEqual(result["Status"], "NIFTY_SPOT_UNAVAILABLE")
        self.assertIn("Reason", result)
        self.assertIn("TimeoutError", result["Reason"])
        self.assertEqual(kite.ltp.call_count, 2)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_nifty_spot_retry_recovers_after_transient_failure(self):
        kite = self.make_kite()
        kite.ltp.side_effect = [
            TimeoutError("simulated transient timeout"),
            {"NSE:NIFTY 50": {"last_price": 23000.0}},
        ]
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 23, 9, 15, 20, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, finish]
            result = capture_915_baseline(kite, strikes_each_side=0)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(kite.ltp.call_count, 5)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_nifty_spot_retry_skipped_when_window_is_nearly_over(self):
        kite = self.make_kite()
        kite.ltp.side_effect = TimeoutError("simulated timeout")
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)
        near_deadline = datetime(2026, 10, 23, 9, 15, 50, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, near_deadline]
            result = capture_915_baseline(kite)

        self.assertEqual(result["Status"], "NIFTY_SPOT_UNAVAILABLE")
        self.assertIn("Retry skipped", result["Reason"])
        self.assertEqual(kite.ltp.call_count, 1)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_option_quote_timeout_fails_safely(self):
        kite = self.make_kite()
        kite.quote.side_effect = TimeoutError("simulated timeout")
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite)
        self.assertNotEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_supplied_instruments_skip_duplicate_download(self):
        kite = self.make_kite()
        instruments = [fake_instrument()]
        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)
        finish = datetime(2026, 10, 23, 9, 15, 20, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.side_effect = [start, start, start, start, start, finish]
            result = capture_915_baseline(
                kite,
                strikes_each_side=0,
                instruments=instruments,
            )

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        # Supplied NFO data avoids a duplicate NFO download.
        # The independent BFO lookup is still attempted.
        kite.instruments.assert_called_once_with("BFO")
        self.assertEqual(kite.ltp.call_count, 4)
        kite.ltp.assert_any_call("NSE:NIFTY 50")
        kite.ltp.assert_any_call("NSE:NIFTY BANK")
        kite.ltp.assert_any_call("NSE:NIFTY FIN SERVICE")
        kite.ltp.assert_any_call("BSE:SENSEX")
        kite.quote.assert_called_once()
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_capture_includes_all_four_approved_indexes(self):
        kite = self.make_kite()

        banknifty_instrument = {
            "name": "BANKNIFTY",
            "exchange": "NFO",
            "instrument_type": "CE",
            "expiry": datetime(2026, 12, 1).date(),
            "strike": 52000.0,
            "tradingsymbol": "BANKNIFTYTEST",
            "instrument_token": 98766,
        }

        finnifty_instrument = {
            "name": "FINNIFTY",
            "exchange": "NFO",
            "instrument_type": "CE",
            "expiry": datetime(2026, 12, 1).date(),
            "strike": 25000.0,
            "tradingsymbol": "FINNIFTYTEST",
            "instrument_token": 98767,
        }

        sensex_instrument = {
            "name": "SENSEX",
            "exchange": "BFO",
            "instrument_type": "PE",
            "expiry": datetime(2026, 10, 27).date(),
            "strike": 82100.0,
            "tradingsymbol": "SENSEXTEST",
            "instrument_token": 98765,
        }

        def instruments_for(exchange):
            if exchange == "NFO":
                return [
                    fake_instrument(),
                    banknifty_instrument,
                    finnifty_instrument,
                ]
            if exchange == "BFO":
                return [sensex_instrument]
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for

        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 23000.0}},
            {"NSE:NIFTY BANK": {"last_price": 52000.0}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 25000.0}},
            {"BSE:SENSEX": {"last_price": 82100.0}},
        ]

        kite.quote.return_value = {
            "NFO:NIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
            "NFO:BANKNIFTYTEST": {
                "last_price": 150.0,
                "ohlc": {"close": 145.0},
            },
            "NFO:FINNIFTYTEST": {
                "last_price": 120.0,
                "ohlc": {"close": 115.0},
            },
            "BFO:SENSEXTEST": {
                "last_price": 200.0,
                "ohlc": {"close": 190.0},
            },
        }

        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(
                kite,
                strikes_each_side=0,
                instruments=instruments_for("NFO"),
            )

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["NIFTY Baseline Count"], 1)
        self.assertEqual(result["BANKNIFTY Baseline Count"], 1)
        self.assertEqual(result["FINNIFTY Baseline Count"], 1)
        self.assertEqual(result["SENSEX Baseline Count"], 1)
        self.assertEqual(result["Baseline Count"], 4)

        self.assertEqual(result["NIFTY Capture Status"], "CAPTURED")
        self.assertEqual(result["BANKNIFTY Capture Status"], "CAPTURED")
        self.assertEqual(result["FINNIFTY Capture Status"], "CAPTURED")
        self.assertEqual(result["SENSEX Capture Status"], "CAPTURED")

        records = {
            item["Trading Symbol"]: item
            for item in result["Baseline"]
        }

        self.assertEqual(records["NIFTYTEST"]["Underlying"], "NIFTY")
        self.assertEqual(records["NIFTYTEST"]["Exchange"], "NFO")

        self.assertEqual(records["BANKNIFTYTEST"]["Underlying"], "BANKNIFTY")
        self.assertEqual(records["BANKNIFTYTEST"]["Exchange"], "NFO")

        self.assertEqual(records["FINNIFTYTEST"]["Underlying"], "FINNIFTY")
        self.assertEqual(records["FINNIFTYTEST"]["Exchange"], "NFO")

        self.assertEqual(records["SENSEXTEST"]["Underlying"], "SENSEX")
        self.assertEqual(records["SENSEXTEST"]["Exchange"], "BFO")
        self.assertEqual(records["SENSEXTEST"]["9:15 Price"], 200.0)

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_bfo_instrument_failure_keeps_nifty_baseline(self):
        kite = self.make_kite()

        def instruments_for(exchange):
            if exchange == "NFO":
                return [fake_instrument()]
            if exchange == "BFO":
                raise TimeoutError("simulated BFO timeout")
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for

        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite, strikes_each_side=0)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["NIFTY Baseline Count"], 1)
        self.assertEqual(result["SENSEX Baseline Count"], 0)
        self.assertEqual(result["SENSEX Capture Status"], "INCOMPLETE")
        self.assertIn(
            "TimeoutError",
            result["Index Coverage"]["SENSEX"]["Reason"],
        )
        self.assertEqual(
            result["Baseline"][0]["Exchange"],
            "NFO",
        )

    def test_missing_sensex_quotes_keeps_nifty_baseline(self):
        kite = self.make_kite()
        sensex_instrument = {
            "name": "SENSEX",
            "exchange": "BFO",
            "instrument_type": "PE",
            "expiry": datetime(2026, 10, 27).date(),
            "strike": 82100.0,
            "tradingsymbol": "SENSEXTEST",
            "instrument_token": 98765,
        }

        def instruments_for(exchange):
            if exchange == "NFO":
                return [fake_instrument()]
            if exchange == "BFO":
                return [sensex_instrument]
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for
        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 23000.0}},
            {"BSE:SENSEX": {"last_price": 82100.0}},
        ]
        # NIFTY quote exists, but the BFO quote is missing.
        kite.quote.return_value = {
            "NFO:NIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            }
        }

        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite, strikes_each_side=0)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["NIFTY Baseline Count"], 1)
        self.assertEqual(result["SENSEX Baseline Count"], 0)
        self.assertEqual(result["SENSEX Capture Status"], "INCOMPLETE")
        self.assertEqual(len(result["Baseline"]), 1)
        self.assertEqual(result["Baseline"][0]["Exchange"], "NFO")

    def test_partial_sensex_quotes_report_partial_coverage(self):
        kite = self.make_kite()

        sensex_instruments = [
            {
                "name": "SENSEX",
                "exchange": "BFO",
                "instrument_type": "PE",
                "expiry": datetime(2026, 10, 27).date(),
                "strike": 82100.0,
                "tradingsymbol": "SENSEXTEST82100PE",
                "instrument_token": 98765,
            },
            {
                "name": "SENSEX",
                "exchange": "BFO",
                "instrument_type": "PE",
                "expiry": datetime(2026, 10, 27).date(),
                "strike": 82200.0,
                "tradingsymbol": "SENSEXTEST82200PE",
                "instrument_token": 98766,
            },
        ]

        def instruments_for(exchange):
            if exchange == "NFO":
                return [fake_instrument()]
            if exchange == "BFO":
                return sensex_instruments
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for
        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 23000.0}},
            {"NSE:NIFTY BANK": {"last_price": 52000.0}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 25000.0}},
            {"BSE:SENSEX": {"last_price": 82100.0}},
        ]
        kite.quote.return_value = {
            "NFO:NIFTYTEST": {
                "last_price": 100.0,
                "ohlc": {"close": 98.0},
            },
            "BFO:SENSEXTEST82100PE": {
                "last_price": 200.0,
                "ohlc": {"close": 190.0},
            },
        }

        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite, strikes_each_side=1)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["SENSEX Universe Count"], 2)
        self.assertEqual(result["SENSEX Baseline Count"], 1)
        self.assertEqual(result["SENSEX Capture Status"], "PARTIAL")
        self.assertEqual(
            result["Index Coverage"]["SENSEX"]["Status"],
            "PARTIAL",
        )
        self.assertIn(
            "Captured 1 of 2",
            result["Index Coverage"]["SENSEX"]["Reason"],
        )

    def test_combined_quote_failure_falls_back_to_nifty_only(self):
        kite = self.make_kite()
        sensex_instrument = {
            "name": "SENSEX",
            "exchange": "BFO",
            "instrument_type": "PE",
            "expiry": datetime(2026, 10, 27).date(),
            "strike": 82100.0,
            "tradingsymbol": "SENSEXTEST",
            "instrument_token": 98765,
        }

        def instruments_for(exchange):
            if exchange == "NFO":
                return [fake_instrument()]
            if exchange == "BFO":
                return [sensex_instrument]
            raise AssertionError(f"Unexpected exchange: {exchange}")

        kite.instruments.side_effect = instruments_for
        kite.ltp.side_effect = [
            {"NSE:NIFTY 50": {"last_price": 23000.0}},
            {"NSE:NIFTY BANK": {"last_price": 52000.0}},
            {"NSE:NIFTY FIN SERVICE": {"last_price": 25000.0}},
            {"BSE:SENSEX": {"last_price": 82100.0}},
        ]
        kite.quote.side_effect = [
            TimeoutError("simulated combined quote timeout"),
            {
                "NFO:NIFTYTEST": {
                    "last_price": 100.0,
                    "ohlc": {"close": 98.0},
                }
            },
        ]

        start = datetime(2026, 10, 23, 9, 15, 0, tzinfo=IST)

        with patch(
            "modules.nifty_option_v21_2_18_baseline.datetime"
        ) as mocked_datetime:
            mocked_datetime.now.return_value = start
            result = capture_915_baseline(kite, strikes_each_side=0)

        self.assertEqual(result["Status"], "BASELINE_CAPTURE_COMPLETE")
        self.assertEqual(result["NIFTY Baseline Count"], 1)
        self.assertEqual(result["SENSEX Baseline Count"], 0)
        self.assertEqual(result["SENSEX Capture Status"], "INCOMPLETE")
        self.assertEqual(kite.quote.call_count, 2)

        first_quote_keys = set(kite.quote.call_args_list[0][0][0])
        second_quote_keys = set(kite.quote.call_args_list[1][0][0])

        self.assertEqual(
            first_quote_keys,
            {"NFO:NIFTYTEST", "BFO:SENSEXTEST"},
        )
        self.assertEqual(second_quote_keys, {"NFO:NIFTYTEST"})

if __name__ == "__main__":
    unittest.main(verbosity=2)
