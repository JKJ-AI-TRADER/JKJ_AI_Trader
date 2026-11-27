"""Offline tests for the read-only V21.2.21 buyability scanner."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import unittest

from modules.jkj_v21_2_21_buyability_scan import scan_buyability


IST = ZoneInfo("Asia/Kolkata")
EXPIRY = date(2026, 11, 26)


class MockKite:
    """Provides synthetic NFO instruments and quotes; no broker connection."""

    def __init__(self, instruments, quote_configs):
        self._instruments = instruments
        self._quote_configs = quote_configs
        self.quote_calls = []
        self.instrument_calls = []

    def instruments(self, exchange):
        self.instrument_calls.append(exchange)
        return self._instruments

    def quote(self, keys):
        key = keys[0]
        self.quote_calls.append(key)
        symbol = key.split(":", 1)[1]
        config = self._quote_configs[symbol]

        trade_time = datetime.now(IST)
        if config.get("mode") == "stale":
            trade_time -= timedelta(seconds=60)

        return {
            key: {
                "instrument_token": config.get(
                    "quote_token", config["token"]
                ),
                "last_price": config["price"],
                "volume": 1000,
                "last_trade_time": trade_time,
            }
        }


def build_scenario(master_token_mismatch=False):
    definitions = [
        ("NIFTY26NOV26000CE", 100001, 26000, 120, "fresh"),
        ("NIFTY26NOV26100CE", 100002, 26100, 120, "stale"),
        ("NIFTY26NOV26200CE", 100003, 26200, 120, "token_mismatch"),
        ("NIFTY26NOV26300CE", 100004, 26300, 2000, "fresh"),
    ]

    candidates = []
    risk_records = []
    instruments = []
    quote_configs = {}

    for rank, (symbol, token, strike, price, mode) in enumerate(
        definitions, start=1
    ):
        candidate = {
            "Selection Rank": rank,
            "Trading Symbol": symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": token,
            "Expiry": EXPIRY,
            "Strike": strike,
            "Option Type": "CE",
        }
        candidates.append(candidate)

        risk_records.append({
            **candidate,
            "Status": "RISK_STOP_TARGETS_COMPLETE",
            "Entry Price": price,
            "Stop Price": price * 0.8,
            "Target 1": price * 1.2,
        })

        master_token = token
        if master_token_mismatch and rank == 1:
            master_token += 500

        instruments.append({
            "tradingsymbol": symbol,
            "name": "NIFTY",
            "exchange": "NFO",
            "instrument_token": master_token,
            "expiry": EXPIRY,
            "strike": strike,
            "instrument_type": "CE",
            "lot_size": 25,
        })

        quote_configs[symbol] = {
            "token": token,
            "price": price,
            "mode": mode,
        }

        if mode == "token_mismatch":
            quote_configs[symbol]["quote_token"] = token + 999

    d1_result = {"Qualified Candidates": candidates}
    risk_result = {
        "Status": "RISK_STOP_TARGETS_COMPLETE",
        "Results": risk_records,
    }

    kite = MockKite(instruments, quote_configs)
    return d1_result, risk_result, kite


class BuyabilityScanTests(unittest.TestCase):

    def test_buyable_stale_token_mismatch_and_allocation(self):
        d1, risk, kite = build_scenario()

        result = scan_buyability(
            d1,
            risk,
            kite,
            capital_allocation=25000,
            max_age_seconds=15,
        )

        self.assertEqual(result["Status"], "BUYABLE_CANDIDATES_FOUND")
        self.assertEqual(result["Candidates Considered"], 4)
        self.assertEqual(result["Buyable Candidate Count"], 1)
        self.assertEqual(result["Rejected Candidate Count"], 3)

        buyable = result["Buyable Candidates"][0]
        self.assertEqual(buyable["Selection Rank"], 1)
        self.assertEqual(buyable["Whole Lots"], 8)
        self.assertEqual(buyable["Quantity"], 200)
        self.assertEqual(buyable["Estimated Notional"], 24000.0)
        self.assertEqual(buyable["Unused Allocation"], 1000.0)
        self.assertEqual(buyable["Quantity"] % buyable["Lot Size"], 0)

        rejected = {
            item["Selection Rank"]: item
            for item in result["Rejected Candidates"]
        }
        self.assertEqual(
            rejected[2]["Validation Status"], "ENTRY_QUOTE_STALE"
        )
        self.assertEqual(
            rejected[3]["Validation Status"], "ENTRY_QUOTE_REJECTED"
        )
        self.assertIn("token mismatch", rejected[3]["Reason"].lower())
        self.assertEqual(
            rejected[4]["Validation Status"], "ALLOCATION_INSUFFICIENT"
        )

        self.assertEqual(kite.instrument_calls, ["NFO"])
        self.assertEqual(len(kite.quote_calls), 4)
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_current_instrument_master_identity_mismatch(self):
        d1, risk, kite = build_scenario(master_token_mismatch=True)

        result = scan_buyability(d1, risk, kite)

        self.assertEqual(result["Buyable Candidate Count"], 0)
        self.assertEqual(
            kite.quote_calls,
            [
                "NFO:NIFTY26NOV26100CE",
                "NFO:NIFTY26NOV26200CE",
                "NFO:NIFTY26NOV26300CE",
            ],
        )
        self.assertNotIn("NFO:NIFTY26NOV26000CE", kite.quote_calls)
        self.assertIn(
            "seven-field",
            result["Rejected Candidates"][0]["Reason"].lower(),
        )
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    def test_missing_kite_session_is_rejected(self):
        d1, risk, _ = build_scenario()

        result = scan_buyability(d1, risk, None)

        self.assertEqual(result["Status"], "BUYABILITY_SCAN_REJECTED")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
