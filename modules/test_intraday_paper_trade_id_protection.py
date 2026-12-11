"""Offline integration tests for persistent paper-trade ID protection."""

import os
import tempfile
import unittest
from pathlib import Path

from modules.intraday_paper_trading import open_paper_trade
from modules.paper_trade_id_registry import register_trade_id


class PaperTradeIDProtectionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.previous_registry_path = os.environ.get(
            "JKJ_TRADE_ID_REGISTRY_PATH"
        )
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(
            Path(self.temp_dir.name) / "trade_ids.sqlite3"
        )

    def tearDown(self):
        if self.previous_registry_path is None:
            os.environ.pop("JKJ_TRADE_ID_REGISTRY_PATH", None)
        else:
            os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = (
                self.previous_registry_path
            )

    def open_valid_trade(self, trade_id):
        return open_paper_trade(
            trade_id=trade_id,
            symbol="OFFLINE-TEST",
            instrument_type="EQUITY",
            entry_price=100.0,
            quantity=1,
        )

    def test_valid_trade_record_can_be_created(self):
        trade = self.open_valid_trade("OFFLINE-VALID-001")
        self.assertEqual(trade.get("Status"), "OPEN")

    def test_duplicate_id_is_rejected_by_open_paper_trade(self):
        trade_id = "OFFLINE-DUPLICATE-001"

        first_trade = self.open_valid_trade(trade_id)
        second_trade = self.open_valid_trade(trade_id)

        self.assertEqual(first_trade.get("Status"), "OPEN")
        self.assertEqual(second_trade.get("Status"), "ERROR")
        self.assertEqual(
            second_trade.get("Reason"),
            "Duplicate Trade ID rejected",
        )

    def test_invalid_trade_details_do_not_need_registry_reservation(self):
        trade = open_paper_trade(
            trade_id="OFFLINE-INVALID-001",
            symbol="OFFLINE-TEST",
            instrument_type="EQUITY",
            entry_price=-1,
            quantity=1,
        )
        self.assertEqual(trade.get("Status"), "ERROR")

        # The ID should remain available because the record was invalid.
        self.assertTrue(register_trade_id("OFFLINE-INVALID-001"))

    def test_registry_failure_blocks_open_paper_trade(self):
        blocked_parent = Path(self.temp_dir.name) / "blocked"
        blocked_parent.write_text("not a directory")
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(
            blocked_parent / "trade_ids.sqlite3"
        )

        trade = self.open_valid_trade("OFFLINE-FAIL-CLOSED-001")

        self.assertEqual(trade.get("Status"), "ERROR")
        self.assertEqual(
            trade.get("Reason"),
            "Trade ID registry unavailable; trade opening blocked",
        )


    def test_pre_reserved_id_can_be_opened_once_and_duplicate_is_rejected(self):
        trade_id = "OFFLINE-PRE-RESERVED-001"

        self.assertTrue(register_trade_id(trade_id))

        first_trade = self.open_valid_trade(trade_id)
        second_trade = self.open_valid_trade(trade_id)

        self.assertEqual(first_trade.get("Status"), "OPEN")
        self.assertEqual(second_trade.get("Status"), "ERROR")
        self.assertEqual(
            second_trade.get("Reason"),
            "Duplicate Trade ID rejected",
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
