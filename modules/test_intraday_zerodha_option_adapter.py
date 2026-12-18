"""
JKJ AI Trader
Multi-index tests for Zerodha Option Market Adapter.

Tests:
- NIFTY -> NFO
- BANKNIFTY -> NFO
- SENSEX -> BFO
- unsupported underlying rejected
- legacy NIFTY default remains NFO
"""

import unittest

from modules.intraday_zerodha_option_adapter import (
    adapt_zerodha_option_quote,
)


def make_quote(exchange, symbol):
    return {
        f"{exchange}:{symbol}": {
            "last_price": 125.5,
            "ohlc": {
                "open": 120.0,
                "high": 130.0,
                "low": 118.0,
                "close": 121.0,
            },
            "volume": 10000,
            "oi": 50000,
            "last_trade_time": "2026-11-10T09:20:00+05:30",
        }
    }


class TestZerodhaOptionAdapter(unittest.TestCase):

    def test_nifty_uses_nfo(self):
        result = adapt_zerodha_option_quote(
            make_quote("NFO", "NIFTY26NOV25000CE"),
            "NIFTY26NOV25000CE",
            12345,
            underlying="NIFTY",
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["Underlying"], "NIFTY")
        self.assertEqual(result["Exchange"], "NFO")
        self.assertEqual(result["Current Price"], 125.5)

    def test_banknifty_uses_nfo(self):
        result = adapt_zerodha_option_quote(
            make_quote("NFO", "BANKNIFTY26NOV56000CE"),
            "BANKNIFTY26NOV56000CE",
            22345,
            underlying="BANKNIFTY",
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["Underlying"], "BANKNIFTY")
        self.assertEqual(result["Exchange"], "NFO")
        self.assertEqual(result["Current Price"], 125.5)

    def test_sensex_uses_bfo(self):
        result = adapt_zerodha_option_quote(
            make_quote("BFO", "SENSEX26NOV81000PE"),
            "SENSEX26NOV81000PE",
            32345,
            underlying="SENSEX",
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["Underlying"], "SENSEX")
        self.assertEqual(result["Exchange"], "BFO")
        self.assertEqual(result["Current Price"], 125.5)

    def test_finnifty_uses_nfo(self):
        result = adapt_zerodha_option_quote(
            make_quote("NFO", "FINNIFTY26NOV25000CE"),
            "FINNIFTY26NOV25000CE",
            42345,
            underlying="FINNIFTY",
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["Underlying"], "FINNIFTY")
        self.assertEqual(result["Exchange"], "NFO")
        self.assertEqual(result["Current Price"], 125.5)

    def test_naive_trade_time_is_interpreted_as_ist(self):
        quote = make_quote("NFO", "NIFTY26NOV25000CE")
        quote["NFO:NIFTY26NOV25000CE"]["last_trade_time"] = "2026-11-10 09:20:00"
        result = adapt_zerodha_option_quote(quote, "NIFTY26NOV25000CE", 12345)
        self.assertEqual(result["Last Trade Time"], "2026-11-10T09:20:00+05:30")

    def test_aware_utc_trade_time_is_converted_to_ist(self):
        quote = make_quote("NFO", "NIFTY26NOV25000CE")
        quote["NFO:NIFTY26NOV25000CE"]["last_trade_time"] = "2026-11-10T03:50:00+00:00"
        result = adapt_zerodha_option_quote(quote, "NIFTY26NOV25000CE", 12345)
        self.assertEqual(result["Last Trade Time"], "2026-11-10T09:20:00+05:30")

    def test_legacy_default_remains_nifty_nfo(self):
        result = adapt_zerodha_option_quote(
            make_quote("NFO", "NIFTY26NOV25000CE"),
            "NIFTY26NOV25000CE",
            52345,
        )

        self.assertIsInstance(result, dict)
        self.assertEqual(result["Underlying"], "NIFTY")
        self.assertEqual(result["Exchange"], "NFO")
        self.assertEqual(result["Current Price"], 125.5)


if __name__ == "__main__":
    unittest.main()
