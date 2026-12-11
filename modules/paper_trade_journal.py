"""
JKJ AI Trader — Persistent Paper Trade Journal.

Stores complete paper-trade snapshots and lifecycle events in the
same SQLite database used by paper_trade_id_registry.

This module does not place orders or generate trading decisions.

Wisdom Before Wealth.
"""

import json
import math
import sqlite3
from datetime import datetime, timezone

from modules.paper_trade_id_registry import (
    _database_path,
    DuplicateTradeIDError,
)


class PaperTradeJournalError(Exception):
    """Raised when journal storage or validation fails."""


def _connect():
    """Open the configured database with a busy timeout."""
    path = _database_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(path), timeout=10)
    connection.execute("PRAGMA busy_timeout = 10000")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _now():
    return datetime.now(timezone.utc).isoformat()


def _serialize_trade(trade):
    """Serialize a complete trade record without allowing NaN or Infinity."""
    if not isinstance(trade, dict):
        raise PaperTradeJournalError("Trade record must be a dictionary")

    trade_id = trade.get("Trade ID")
    if not isinstance(trade_id, str) or not trade_id.strip():
        raise PaperTradeJournalError("Trade ID must be a non-empty string")

    if trade.get("Status") not in ("OPEN", "CLOSED"):
        raise PaperTradeJournalError("Trade status is invalid")

    try:
        persistent_trade = {
            key: value
            for key, value in trade.items()
            if key != "_journal_revision"
        }
        return json.dumps(
            persistent_trade,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError, OverflowError) as exc:
        raise PaperTradeJournalError(
            "Trade record cannot be safely serialized"
        ) from exc


def _ensure_schema(connection):
    """Create journal tables without changing the existing ID table."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS paper_trade_records (
            trade_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 1
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS paper_trade_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            event_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (trade_id)
                REFERENCES paper_trade_records (trade_id)
        )
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS
        idx_paper_trade_records_status
        ON paper_trade_records (status)
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS
        idx_paper_trade_events_trade_id
        ON paper_trade_events (trade_id, event_id)
        """
    )


def _insert_event(connection, trade_id, event_type, payload):
    event_json = json.dumps(
        payload,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    connection.execute(
        """
        INSERT INTO paper_trade_events
            (trade_id, event_type, event_json, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (trade_id, event_type, event_json, _now()),
    )


def open_trade_with_journal(trade):
    """
    Atomically reserve a Trade ID and save its initial snapshot.

    Raises:
        DuplicateTradeIDError: ID already reserved.
        PaperTradeJournalError: Storage or validation failure.
    """
    snapshot = _serialize_trade(trade)
    trade_id = trade["Trade ID"]

    if trade["Status"] != "OPEN":
        raise PaperTradeJournalError(
            "Only a new OPEN trade can be registered"
        )

    try:
        with _connect() as connection:
            _ensure_schema(connection)

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS paper_trade_ids (
                    trade_id TEXT PRIMARY KEY,
                    registered_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                )
                """
            )

            # Reserve new IDs, while allowing an existing reservation
            # to be consumed once by its first journal record.
            connection.execute(
                "INSERT OR IGNORE INTO paper_trade_ids (trade_id) VALUES (?)",
                (trade_id,),
            )

            existing_record = connection.execute(
                """
                SELECT 1
                FROM paper_trade_records
                WHERE trade_id = ?
                """,
                (trade_id,),
            ).fetchone()

            if existing_record is not None:
                raise DuplicateTradeIDError(
                    f"Trade ID already registered: {trade_id}"
                )

            connection.execute(
                """
                INSERT INTO paper_trade_records
                    (trade_id, status, snapshot_json, updated_at, revision)
                VALUES (?, ?, ?, ?, 1)
                """,
                (trade_id, "OPEN", snapshot, _now()),
            )

            _insert_event(
                connection,
                trade_id,
                "TRADE_OPENED",
                {
                    "Trade ID": trade_id,
                    "Symbol": trade.get("Symbol"),
                    "Entry Price": trade.get("Entry Price"),
                    "Original Quantity": trade.get("Original Quantity"),
                },
            )

        trade["_journal_revision"] = 1
        return True

    except DuplicateTradeIDError:
        raise
    except (PaperTradeJournalError, sqlite3.Error, OSError) as exc:
        raise PaperTradeJournalError(
            "Atomic trade registration failed; opening must fail closed"
        ) from exc


def save_trade_snapshot(trade):
    """
    Persist a complete updated snapshot and newly appended events.

    Existing exit-event and note history must remain an unchanged
    prefix. Snapshot and event changes commit in one transaction.
    """
    snapshot = _serialize_trade(trade)
    trade_id = trade["Trade ID"]
    expected_revision = trade.get("_journal_revision")

    if (
        isinstance(expected_revision, bool)
        or not isinstance(expected_revision, int)
        or expected_revision < 1
    ):
        raise PaperTradeJournalError(
            "Trade has no valid journal revision; update rejected"
        )

    try:
        with _connect() as connection:
            _ensure_schema(connection)

            row = connection.execute(
                """
                SELECT status, snapshot_json, revision
                FROM paper_trade_records
                WHERE trade_id = ?
                """,
                (trade_id,),
            ).fetchone()

            if row is None:
                raise PaperTradeJournalError(
                    "Cannot update a trade absent from the journal"
                )

            database_status = row[0]

            if row[2] != expected_revision:
                raise PaperTradeJournalError(
                    "Stale trade snapshot rejected; journal revision mismatch"
                )

            try:
                previous = json.loads(row[1])
            except (TypeError, ValueError) as exc:
                raise PaperTradeJournalError(
                    "Existing journal snapshot is corrupt"
                ) from exc

            if not isinstance(previous, dict):
                raise PaperTradeJournalError(
                    "Existing journal snapshot is invalid"
                )

            if previous.get("Trade ID") != trade_id:
                raise PaperTradeJournalError(
                    "Existing journal Trade ID mismatch"
                )

            if previous.get("Status") != database_status:
                raise PaperTradeJournalError(
                    "Database status and stored snapshot status disagree"
                )

            previous_status = previous.get("Status")
            new_status = trade.get("Status")

            if previous_status == "CLOSED":
                if snapshot != row[1]:
                    raise PaperTradeJournalError(
                        "A CLOSED trade is immutable and cannot be modified"
                    )
                return True

            if previous_status != "OPEN":
                raise PaperTradeJournalError(
                    "Existing trade lifecycle status is invalid"
                )

            if new_status not in ("OPEN", "CLOSED"):
                raise PaperTradeJournalError(
                    "Invalid trade lifecycle transition"
                )

            quantity = trade.get("Current Quantity")
            if (
                isinstance(quantity, bool)
                or not isinstance(quantity, int)
                or quantity < 0
            ):
                raise PaperTradeJournalError(
                    "Current Quantity must be a non-negative whole number"
                )

            if new_status == "OPEN" and quantity <= 0:
                raise PaperTradeJournalError(
                    "An OPEN trade must have positive remaining quantity"
                )

            if new_status == "CLOSED" and quantity != 0:
                raise PaperTradeJournalError(
                    "A trade can only be CLOSED when Current Quantity is zero"
                )

            for field, event_type in (
                ("Exit Events", "EXIT_EVENT"),
                ("Notes", "TRADE_NOTE"),
            ):
                old_items = previous.get(field, [])
                new_items = trade.get(field, [])

                if not isinstance(old_items, list) or \
                        not isinstance(new_items, list):
                    raise PaperTradeJournalError(
                        f"Invalid {field} history"
                    )

                if new_items[:len(old_items)] != old_items:
                    raise PaperTradeJournalError(
                        f"{field} history cannot be rewritten or removed"
                    )

                for item in new_items[len(old_items):]:
                    _insert_event(
                        connection,
                        trade_id,
                        event_type,
                        item,
                    )

            if previous.get("Status") != trade.get("Status"):
                _insert_event(
                    connection,
                    trade_id,
                    "STATUS_CHANGED",
                    {
                        "Previous Status": previous.get("Status"),
                        "New Status": trade.get("Status"),
                        "Exit Time": trade.get("Exit Time"),
                        "Exit Reason": trade.get("Exit Reason"),
                    },
                )

            cursor = connection.execute(
                """
                UPDATE paper_trade_records
                SET status = ?,
                    snapshot_json = ?,
                    updated_at = ?,
                    revision = revision + 1
                WHERE trade_id = ?
                  AND revision = ?
                """,
                (
                    trade["Status"],
                    snapshot,
                    _now(),
                    trade_id,
                    row[2],
                ),
            )

            if cursor.rowcount != 1:
                raise PaperTradeJournalError(
                    "Concurrent trade update detected; stale snapshot rejected"
                )

        trade["_journal_revision"] = row[2] + 1
        return True

    except PaperTradeJournalError:
        raise
    except (sqlite3.Error, OSError, TypeError, ValueError) as exc:
        raise PaperTradeJournalError(
            "Trade snapshot update failed; caller must restore in-memory state"
        ) from exc


def _validate_recovered_trade(trade, trade_id, status):
    """Validate essential V11 lifecycle fields before recovery."""
    if not isinstance(trade, dict):
        raise PaperTradeJournalError("Recovered trade must be a dictionary")

    if (
        trade.get("Trade ID") != trade_id
        or trade.get("Status") != status
        or status != "OPEN"
    ):
        raise PaperTradeJournalError("Recovered trade identity or status is invalid")

    symbol = trade.get("Symbol")
    if not isinstance(symbol, str) or not symbol.strip():
        raise PaperTradeJournalError("Recovered trade symbol is invalid")

    if "Instrument Token" in trade:
        instrument_token = trade["Instrument Token"]
        if (
            isinstance(instrument_token, bool)
            or not isinstance(instrument_token, int)
            or instrument_token <= 0
        ):
            raise PaperTradeJournalError(
                "Recovered trade Instrument Token must be a positive integer"
            )

    for field in ("Entry Price", "Peak Price"):
        value = trade.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise PaperTradeJournalError(
                f"Recovered trade {field} must be finite and positive"
            )

    original_quantity = trade.get("Original Quantity")
    current_quantity = trade.get("Current Quantity")

    for field, value in (
        ("Original Quantity", original_quantity),
        ("Current Quantity", current_quantity),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
        ):
            raise PaperTradeJournalError(
                f"Recovered trade {field} must be a positive whole number"
            )

    if current_quantity > original_quantity:
        raise PaperTradeJournalError(
            "Recovered current quantity exceeds original quantity"
        )

    if "Current Price" in trade:
        value = trade["Current Price"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
        ):
            raise PaperTradeJournalError(
                "Recovered current price must be finite and positive"
            )

    for field in (
        "Peak Profit %",
        "Gross P&L",
        "Trading Costs",
        "Slippage",
        "Net P&L",
    ):
        value = trade.get(field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise PaperTradeJournalError(
                f"Recovered trade {field} must be finite and numeric"
            )

    for field in ("Exit Events", "Notes"):
        if not isinstance(trade.get(field), list):
            raise PaperTradeJournalError(
                f"Recovered trade {field} must be a list"
            )


def recover_open_trades():
    """
    Return all valid OPEN trade snapshots.

    CLOSED trades are deliberately excluded. Corrupt or inconsistent
    records cause recovery to fail closed rather than being skipped.
    """
    try:
        with _connect() as connection:
            _ensure_schema(connection)

            rows = connection.execute(
                """
                SELECT trade_id, status, snapshot_json, revision
                FROM paper_trade_records
                WHERE status = 'OPEN'
                ORDER BY updated_at, trade_id
                """
            ).fetchall()

        recovered = []

        for trade_id, status, snapshot_json, revision in rows:
            try:
                trade = json.loads(snapshot_json)
            except (TypeError, ValueError) as exc:
                raise PaperTradeJournalError(
                    f"Corrupt snapshot encountered for Trade ID {trade_id}"
                ) from exc

            try:
                _validate_recovered_trade(trade, trade_id, status)
            except PaperTradeJournalError as exc:
                raise PaperTradeJournalError(
                    f"Inconsistent journal record for Trade ID {trade_id}"
                ) from exc

            trade["_journal_revision"] = revision
            recovered.append(trade)

        return recovered

    except PaperTradeJournalError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise PaperTradeJournalError(
            "Open-trade recovery failed closed"
        ) from exc


def get_trade_snapshot(trade_id):
    """Retrieve one complete trade snapshot, including CLOSED trades."""
    if not isinstance(trade_id, str) or not trade_id.strip():
        raise PaperTradeJournalError("Trade ID must be a non-empty string")

    try:
        with _connect() as connection:
            _ensure_schema(connection)

            row = connection.execute(
                """
                SELECT snapshot_json, revision
                FROM paper_trade_records
                WHERE trade_id = ?
                """,
                (trade_id,),
            ).fetchone()

        if row is None:
            return None

        trade = json.loads(row[0])

        if not isinstance(trade, dict) or trade.get("Trade ID") != trade_id:
            raise PaperTradeJournalError("Trade snapshot is inconsistent")

        trade["_journal_revision"] = row[1]
        return trade

    except PaperTradeJournalError:
        raise
    except (sqlite3.Error, OSError, TypeError, ValueError) as exc:
        raise PaperTradeJournalError(
            "Could not safely retrieve trade snapshot"
        ) from exc
