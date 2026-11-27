"""Offline tests for persistent paper-trade ID registration."""

import os
import tempfile
import unittest
from pathlib import Path

from modules.paper_trade_id_registry import (
    DuplicateTradeIDError,
    TradeIDRegistryError,
    register_trade_id,
)


class PaperTradeIDRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "trade_ids.sqlite3"
        self.previous_path = os.environ.get(
            "JKJ_TRADE_ID_REGISTRY_PATH"
        )
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(self.db_path)

    def tearDown(self):
        if self.previous_path is None:
            os.environ.pop("JKJ_TRADE_ID_REGISTRY_PATH", None)
        else:
            os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = self.previous_path

    def test_new_id_registers_successfully(self):
        self.assertTrue(register_trade_id("OFFLINE-NEW-001"))

    def test_duplicate_id_is_rejected(self):
        register_trade_id("OFFLINE-DUPLICATE-001")

        with self.assertRaises(DuplicateTradeIDError):
            register_trade_id("OFFLINE-DUPLICATE-001")

    def test_id_remains_registered_after_reopening_registry(self):
        register_trade_id("OFFLINE-RESTART-001")

        # The next call opens the SQLite database again.
        with self.assertRaises(DuplicateTradeIDError):
            register_trade_id("OFFLINE-RESTART-001")

    def test_empty_id_is_rejected(self):
        for value in ("", "   ", None, 123):
            with self.subTest(value=value):
                with self.assertRaises(TradeIDRegistryError):
                    register_trade_id(value)

    def test_storage_failure_fails_closed(self):
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(
            Path(self.temp_dir.name) / "missing_parent" / "not_a_directory"
            / "trade_ids.sqlite3"
        )
        blocked_path = Path(self.temp_dir.name) / "missing_parent"
        blocked_path.mkdir()
        blocked_path.joinpath("not_a_directory").write_text("block")

        with self.assertRaises(TradeIDRegistryError):
            register_trade_id("OFFLINE-STORAGE-FAILURE-001")


if __name__ == "__main__":
    unittest.main(verbosity=2)
