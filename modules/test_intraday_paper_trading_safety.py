"""Offline safety tests for paper-position price updates and exits."""

import copy
import os
import tempfile
import unittest
import uuid
from pathlib import Path

from modules.intraday_paper_trading import (
    open_paper_trade,
    update_paper_price,
    process_paper_exit,
)


def make_open_trade():
    trade = open_paper_trade(
        trade_id=f"OFFLINE-SAFETY-{uuid.uuid4().hex}",
        symbol="NIFTY-TEST",
        instrument_type="options",
        entry_price=100.0,
        quantity=130,
        stop_loss=95.0,
        target=110.0,
        lot_size=65,
    )
    if not isinstance(trade, dict) or trade.get("Status") != "OPEN":
        raise AssertionError(f"Could not create offline test trade: {trade}")
    return trade


class PaperTradingPriceSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.previous_registry_path = os.environ.get(
            "JKJ_TRADE_ID_REGISTRY_PATH"
        )
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(
            Path(self.temp_dir.name) / "safety_test_trade_ids.sqlite3"
        )

    def tearDown(self):
        if self.previous_registry_path is None:
            os.environ.pop("JKJ_TRADE_ID_REGISTRY_PATH", None)
        else:
            os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = (
                self.previous_registry_path
            )

    def test_invalid_prices_do_not_mutate_update_paper_price(self):
        invalid_prices = (
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            False,
            "nan",
            "inf",
        )
        for price in invalid_prices:
            with self.subTest(price=repr(price)):
                trade = make_open_trade()
                before = copy.deepcopy(trade)
                result = update_paper_price(trade, price)
                self.assertEqual(result["Status"], "ERROR")
                self.assertEqual(trade, before)

    def test_invalid_prices_do_not_mutate_process_paper_exit(self):
        invalid_prices = (
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            False,
            "nan",
            "inf",
        )
        for price in invalid_prices:
            with self.subTest(price=repr(price)):
                trade = make_open_trade()
                before = copy.deepcopy(trade)
                result = process_paper_exit(
                    trade=trade,
                    current_price=price,
                    exit_signal="SAFETY_TEST",
                )
                self.assertEqual(result["Status"], "ERROR")
                self.assertEqual(trade, before)

    def test_rejected_sell_does_not_mutate_trade_record(self):
        invalid_cases = (
            {"gross_pnl": 999.0},
            {"costs": -1.0},
            {"slippage": float("nan")},
        )
        for extra in invalid_cases:
            with self.subTest(extra=extra):
                trade = make_open_trade()
                before = copy.deepcopy(trade)

                result = process_paper_exit(
                    trade=trade,
                    current_price=110.0,
                    exit_signal="EXIT — STOP LOSS",
                    **extra,
                )

                self.assertEqual(result["Status"], "ERROR")
                self.assertEqual(trade, before)

    def test_valid_price_update_still_works(self):
        trade = make_open_trade()
        result = update_paper_price(trade, 101.25)
        self.assertEqual(result["Status"], "UPDATED")
        self.assertEqual(trade["Current Price"], 101.25)


    def test_option_exit_rejects_missing_lot_size_without_mutation(self):
        trade = make_open_trade()
        trade.pop("Lot Size", None)
        before = copy.deepcopy(trade)

        result = process_paper_exit(
            trade=trade,
            current_price=108.0,
            exit_signal="WATCH — DETERIORATION WATCH",
            momentum_status="WEAK",
            volume_status="DECREASING",
        )

        self.assertEqual(result["Status"], "ERROR")
        self.assertEqual(trade, before)

    def test_option_exit_rejects_non_lot_remaining_quantity_without_mutation(self):
        trade = make_open_trade()
        trade["Current Quantity"] = 100
        before = copy.deepcopy(trade)

        result = process_paper_exit(
            trade=trade,
            current_price=108.0,
            exit_signal="WATCH — DETERIORATION WATCH",
            momentum_status="WEAK",
            volume_status="DECREASING",
        )

        self.assertEqual(result["Status"], "ERROR")
        self.assertEqual(trade, before)

    def test_valid_option_partial_exit_sells_one_whole_lot(self):
        trade = make_open_trade()

        result = process_paper_exit(
            trade=trade,
            current_price=108.0,
            exit_signal="WATCH — DETERIORATION WATCH",
            momentum_status="WEAK",
            volume_status="DECREASING",
        )

        self.assertEqual(result["Status"], "RECORDED")
        self.assertEqual(result["Exit Quantity"], 65)
        self.assertEqual(result["Remaining Quantity"], 65)
        self.assertEqual(trade["Current Quantity"], 65)
        self.assertEqual(trade["Lot Size"], 65)


if __name__ == "__main__":
    unittest.main(verbosity=2)
