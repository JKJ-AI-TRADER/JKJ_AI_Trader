"""Offline integration tests for persistent paper-trade lifecycle."""

import copy
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from modules.intraday_paper_trading import (
    open_paper_trade,
    update_paper_price,
    process_paper_exit,
)
import modules.paper_trade_journal as paper_trade_journal
from modules.paper_trade_id_registry import register_trade_id

from modules.paper_trade_journal import (
    PaperTradeJournalError,
    get_trade_snapshot,
    recover_open_trades,
    save_trade_snapshot,
)


class PaperTradeJournalLifecycleTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.previous_registry_path = os.environ.get(
            "JKJ_TRADE_ID_REGISTRY_PATH"
        )
        os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = str(
            Path(self.temp_dir.name) / "lifecycle.sqlite3"
        )

    def tearDown(self):
        if self.previous_registry_path is None:
            os.environ.pop("JKJ_TRADE_ID_REGISTRY_PATH", None)
        else:
            os.environ["JKJ_TRADE_ID_REGISTRY_PATH"] = (
                self.previous_registry_path
            )

    def open_trade(self):
        return open_paper_trade(
            trade_id=f"JOURNAL-{uuid.uuid4().hex}",
            symbol="NIFTY-TEST",
            instrument_type="OPTIONS",
            entry_price=100.0,
            quantity=10,
            stop_loss=95.0,
            target=110.0,
        )

    def test_open_trade_is_persisted_and_recoverable(self):
        trade = self.open_trade()

        self.assertEqual(trade["Status"], "OPEN")
        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored, trade)

        recovered = recover_open_trades()
        self.assertIn(trade, recovered)

    def test_pre_reserved_trade_survives_database_reopen_and_recovery(self):
        trade_id = "JOURNAL-PRE-RESERVED-RESTART-001"

        self.assertTrue(register_trade_id(trade_id))

        trade = open_paper_trade(
            trade_id=trade_id,
            symbol="NIFTY-TEST",
            instrument_type="OPTIONS",
            entry_price=100.0,
            quantity=10,
            stop_loss=95.0,
            target=110.0,
        )

        self.assertEqual(trade["Status"], "OPEN")
        self.assertEqual(trade["Trade ID"], trade_id)

        # A second opening with the same ID must be rejected.
        duplicate = open_paper_trade(
            trade_id=trade_id,
            symbol="NIFTY-TEST",
            instrument_type="OPTIONS",
            entry_price=100.0,
            quantity=10,
            stop_loss=95.0,
            target=110.0,
        )
        self.assertEqual(duplicate["Status"], "ERROR")

        # Explicitly close a database connection before recovery.
        connection = paper_trade_journal._connect()
        connection.close()

        # Recovery uses a fresh connection to the same temporary database.
        recovered = recover_open_trades()

        matching = [
            item for item in recovered
            if item.get("Trade ID") == trade_id
        ]

        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["Status"], "OPEN")
        self.assertEqual(matching[0]["Trade ID"], trade_id)
        self.assertEqual(matching[0]["Current Quantity"], 10)

    def test_price_update_is_persisted(self):
        trade = self.open_trade()

        result = update_paper_price(trade, 103.50)

        self.assertEqual(result["Status"], "UPDATED")
        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored["Current Price"], 103.50)
        self.assertEqual(stored["Peak Price"], trade["Peak Price"])

    def test_price_update_rolls_back_when_journal_fails(self):
        trade = self.open_trade()
        before = copy.deepcopy(trade)

        with patch(
            "modules.intraday_paper_trading.save_trade_snapshot",
            side_effect=PaperTradeJournalError("simulated failure"),
        ):
            result = update_paper_price(trade, 104.0)

        self.assertEqual(result["Status"], "ERROR")
        self.assertEqual(trade, before)
        self.assertEqual(
            get_trade_snapshot(trade["Trade ID"]),
            before,
        )

    def test_partial_sell_is_persisted(self):
        trade = self.open_trade()

        result = process_paper_exit(
            trade=trade,
            current_price=105.0,
            exit_signal="WEAKNESS",
            momentum_status="WEAK",
            volume_status="WEAK",
        )

        self.assertEqual(result["Status"], "RECORDED")
        self.assertEqual(result["Exit Quantity"], 3)
        self.assertEqual(trade["Current Quantity"], 7)
        self.assertEqual(trade["Status"], "OPEN")

        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored, trade)
        self.assertEqual(len(stored["Exit Events"]), 1)

        recovered = recover_open_trades()
        self.assertIn(trade, recovered)

    def test_final_sell_closes_trade_and_removes_it_from_recovery(self):
        trade = self.open_trade()

        partial = process_paper_exit(
            trade=trade,
            current_price=105.0,
            exit_signal="WEAKNESS",
            momentum_status="WEAK",
            volume_status="WEAK",
        )
        self.assertEqual(partial["Status"], "RECORDED")
        self.assertEqual(trade["Current Quantity"], 7)

        final = process_paper_exit(
            trade=trade,
            current_price=94.0,
            exit_signal="STOP LOSS",
        )

        self.assertEqual(final["Status"], "RECORDED")
        self.assertEqual(final["Exit Quantity"], 7)
        self.assertEqual(trade["Current Quantity"], 0)
        self.assertEqual(trade["Status"], "CLOSED")

        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored, trade)
        self.assertEqual(stored["Status"], "CLOSED")
        self.assertEqual(len(stored["Exit Events"]), 2)

        recovered_ids = {
            item["Trade ID"] for item in recover_open_trades()
        }
        self.assertNotIn(trade["Trade ID"], recovered_ids)

    def test_exit_rolls_back_when_journal_fails(self):
        trade = self.open_trade()
        before = copy.deepcopy(trade)

        with patch(
            "modules.intraday_paper_trading.save_trade_snapshot",
            side_effect=PaperTradeJournalError("simulated failure"),
        ):
            result = process_paper_exit(
                trade=trade,
                current_price=105.0,
                exit_signal="WEAKNESS",
                momentum_status="WEAK",
                volume_status="WEAK",
            )

        self.assertEqual(result["Status"], "ERROR")
        self.assertEqual(trade, before)
        self.assertEqual(
            get_trade_snapshot(trade["Trade ID"]),
            before,
        )


    def test_concurrent_update_rejects_stale_snapshot(self):
        trade = self.open_trade()

        stale_snapshot = copy.deepcopy(trade)
        newer_snapshot = copy.deepcopy(trade)

        stale_snapshot["Current Price"] = 101.0
        stale_snapshot["Peak Price"] = 101.0

        newer_snapshot["Current Price"] = 103.0
        newer_snapshot["Peak Price"] = 103.0

        original_now = paper_trade_journal._now
        interleaved = {"completed": False}

        def interleave_concurrent_save():
            if not interleaved["completed"]:
                interleaved["completed"] = True
                save_trade_snapshot(newer_snapshot)

            return original_now()

        with patch(
            "modules.paper_trade_journal._now",
            side_effect=interleave_concurrent_save,
        ):
            with self.assertRaises(PaperTradeJournalError):
                save_trade_snapshot(stale_snapshot)

        self.assertTrue(interleaved["completed"])

        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored, newer_snapshot)
        self.assertEqual(stored["Current Price"], 103.0)
        self.assertEqual(stored["Peak Price"], 103.0)

    def test_completed_newer_update_rejects_old_snapshot(self):
        trade = self.open_trade()
        stale_snapshot = copy.deepcopy(trade)
        original_revision = stale_snapshot["_journal_revision"]

        result = update_paper_price(trade, 103.0)
        self.assertEqual(result["Status"], "UPDATED")
        self.assertEqual(
            trade["_journal_revision"],
            original_revision + 1,
        )

        stale_snapshot["Current Price"] = 101.0
        stale_snapshot["Peak Price"] = 101.0

        with self.assertRaises(PaperTradeJournalError):
            save_trade_snapshot(stale_snapshot)

        stored = get_trade_snapshot(trade["Trade ID"])
        self.assertEqual(stored["Current Price"], 103.0)
        self.assertEqual(
            stored["_journal_revision"],
            original_revision + 1,
        )
        self.assertEqual(
            stale_snapshot["_journal_revision"],
            original_revision,
        )

    def test_journal_revision_is_not_persisted_in_json(self):
        trade = self.open_trade()

        with paper_trade_journal._connect() as connection:
            row = connection.execute(
                """
                SELECT snapshot_json, revision
                FROM paper_trade_records
                WHERE trade_id = ?
                """,
                (trade["Trade ID"],),
            ).fetchone()

        self.assertNotIn("_journal_revision", row[0])
        self.assertEqual(row[1], trade["_journal_revision"])

    def test_recovery_preserves_instrument_token(self):
        trade = self.open_trade()
        trade["Instrument Token"] = 123456
        self.assertTrue(save_trade_snapshot(trade))

        recovered = recover_open_trades()
        match = next(item for item in recovered if item["Trade ID"] == trade["Trade ID"])
        self.assertEqual(match["Instrument Token"], 123456)

    def test_recovery_accepts_legacy_trade_without_instrument_token(self):
        trade = self.open_trade()
        self.assertNotIn("Instrument Token", trade)
        recovered = recover_open_trades()
        match = next(item for item in recovered if item["Trade ID"] == trade["Trade ID"])
        self.assertNotIn("Instrument Token", match)

    def test_recovery_rejects_invalid_instrument_tokens(self):
        invalid_tokens = (0, -1, True, False, "123456", 123.0)
        for token in invalid_tokens:
            with self.subTest(token=repr(token)):
                trade = self.open_trade()
                trade["Instrument Token"] = token
                snapshot = paper_trade_journal.json.dumps(
                    trade, allow_nan=False, separators=(",", ":"), sort_keys=True
                )
                with paper_trade_journal._connect() as connection:
                    paper_trade_journal._ensure_schema(connection)
                    connection.execute(
                        "UPDATE paper_trade_records SET snapshot_json = ? WHERE trade_id = ?",
                        (snapshot, trade["Trade ID"]),
                    )
                with self.assertRaises(PaperTradeJournalError):
                    recover_open_trades()

    def test_recovery_rejects_open_trade_with_zero_quantity(self):
        trade = self.open_trade()
        trade["Current Quantity"] = 0

        snapshot = paper_trade_journal.json.dumps(
            trade,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )

        with paper_trade_journal._connect() as connection:
            paper_trade_journal._ensure_schema(connection)
            connection.execute(
                """
                UPDATE paper_trade_records
                SET snapshot_json = ?
                WHERE trade_id = ?
                """,
                (snapshot, trade["Trade ID"]),
            )

        with self.assertRaises(PaperTradeJournalError):
            recover_open_trades()

    def test_journal_rejects_orphan_lifecycle_event(self):
        with paper_trade_journal._connect() as connection:
            paper_trade_journal._ensure_schema(connection)

            foreign_keys_enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

            self.assertEqual(foreign_keys_enabled, 1)

            with self.assertRaises(paper_trade_journal.sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO paper_trade_events (
                        trade_id,
                        event_type,
                        event_json,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "MISSING-TRADE-REFERENCE",
                        "TEST_EVENT",
                        "{}",
                        "2026-11-03T00:00:00+00:00",
                    ),
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
