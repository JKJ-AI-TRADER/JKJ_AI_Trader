"""Offline regression tests for V15.3 trade-record validation."""

import unittest
from unittest.mock import patch

from modules.nifty_option_paper_trade_coordinator import (
    create_qualified_paper_trade,
)


def make_exit_qualification():
    return {
        "Status": "EVALUATED",
        "Trading Symbol": "NIFTY26SEP25000CE",
        "Underlying": "NIFTY",
        "Expiry": "2026-09-24",
        "Strike": 25000,
        "Option Type": "CE",
        "Lot Size": 25,
        "Entry Price": 103.0,
        "Stop Price": 100.0,
        "Target 1": 106.0,
        "Target 2": 109.0,
        "Target 3": 112.0,
        "Risk Reward 1": 1.0,
        "Risk Reward 2": 2.0,
        "Risk Reward 3": 3.0,
        "Entry Qualification": "ENTRY_QUALIFIED",
        "Entry Risk Context": "CONTROLLED_RISK_CONTEXT",
        "Stop-Loss Context": "STOP_SUPPORTED",
        "Exit Structure": "EXIT_STRUCTURE_SUPPORTED",
    }


def open_record(**overrides):
    trade = {
        "Status": "OPEN",
        "Trade ID": "OFFLINE-V153-001",
        "Symbol": "NIFTY26SEP25000CE",
        "Original Quantity": 75,
        "Current Quantity": 75,
        "Lot Size": 25,
    }
    trade.update(overrides)
    return trade


class V153CoordinatorSafetyTests(unittest.TestCase):
    def attempt(self, mocked_record, instrument_token=None):
        qualification = make_exit_qualification()
        if instrument_token is not None:
            qualification["Instrument Token"] = instrument_token

        with patch(
            "modules.nifty_option_paper_trade_coordinator.open_paper_trade",
            return_value=mocked_record,
        ) as mocked_open:
            result = create_qualified_paper_trade(
                exit_qualification=qualification,
                quantity=75,
                trade_id="OFFLINE-V153-001",
                entry_time="2026-09-17 15:15:00",
            )

        mocked_open.assert_called_once()
        return result, mocked_open

    def test_matching_open_record_is_accepted(self):
        result, _ = self.attempt(open_record())

        self.assertEqual(result["Status"], "PAPER_TRADE_OPENED")

    def test_mismatched_trade_id_is_not_reported_as_opened(self):
        result, _ = self.attempt(
            open_record(**{"Trade ID": "UNEXPECTED-TRADE"})
        )

        self.assertNotEqual(result["Status"], "PAPER_TRADE_OPENED")

    def test_mismatched_symbol_is_not_reported_as_opened(self):
        result, _ = self.attempt(
            open_record(Symbol="UNEXPECTED-SYMBOL")
        )

        self.assertNotEqual(result["Status"], "PAPER_TRADE_OPENED")

    def test_mismatched_original_quantity_is_not_reported_as_opened(self):
        result, _ = self.attempt(
            open_record(**{"Original Quantity": 50})
        )

        self.assertNotEqual(result["Status"], "PAPER_TRADE_OPENED")


    def test_instrument_token_is_forwarded_and_verified(self):
        result, mocked_open = self.attempt(
            open_record(**{"Instrument Token": 123456}),
            instrument_token=123456,
        )

        self.assertEqual(result["Status"], "PAPER_TRADE_OPENED")
        self.assertEqual(
            mocked_open.call_args.kwargs["instrument_token"],
            123456,
        )
        self.assertEqual(
            mocked_open.call_args.kwargs["lot_size"], 25
        )
        self.assertEqual(
            result["Trade"]["Instrument Token"],
            123456,
        )

    def test_mismatched_instrument_token_is_rejected(self):
        result, _ = self.attempt(
            open_record(**{"Instrument Token": 654321}),
            instrument_token=123456,
        )

        self.assertEqual(result["Status"], "ERROR")
        self.assertIn("mismatched Instrument Token", result["Reason"])

    def test_missing_returned_instrument_token_is_rejected(self):
        result, _ = self.attempt(
            open_record(),
            instrument_token=123456,
        )

        self.assertEqual(result["Status"], "ERROR")
        self.assertIn("mismatched Instrument Token", result["Reason"])

    def test_legacy_tokenless_trade_remains_supported(self):
        result, mocked_open = self.attempt(open_record())

        self.assertEqual(result["Status"], "PAPER_TRADE_OPENED")
        self.assertNotIn(
            "instrument_token",
            mocked_open.call_args.kwargs,
        )


if __name__ == "__main__":
    unittest.main()