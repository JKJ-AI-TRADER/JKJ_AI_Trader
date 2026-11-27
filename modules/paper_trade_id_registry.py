"""
Persistent registry for JKJ AI Trader paper-trade IDs.

This module does not place orders or create trades.
It atomically reserves each Trade ID at most once.

Wisdom Before Wealth.
"""

import os
import sqlite3
from pathlib import Path


DEFAULT_DATABASE = Path("database") / "paper_trade_ids.sqlite3"


class DuplicateTradeIDError(Exception):
    """Raised when a Trade ID has already been registered."""


class TradeIDRegistryError(Exception):
    """Raised when the registry cannot safely register a Trade ID."""


def _database_path():
    """Allow tests to use an isolated database without changing production."""
    configured = os.environ.get("JKJ_TRADE_ID_REGISTRY_PATH")
    return Path(configured) if configured else DEFAULT_DATABASE


def register_trade_id(trade_id):
    """
    Atomically register a Trade ID.

    Returns True when newly registered.
    Raises DuplicateTradeIDError when already registered.
    Raises TradeIDRegistryError when registration cannot be completed.
    """
    if not isinstance(trade_id, str) or not trade_id.strip():
        raise TradeIDRegistryError("Trade ID must be a non-empty string")

    path = _database_path()

    try:
        path.parent.mkdir(parents=True, exist_ok=True)

        with sqlite3.connect(str(path), timeout=10) as connection:
            connection.execute("PRAGMA busy_timeout = 10000")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS paper_trade_ids (
                    trade_id TEXT PRIMARY KEY,
                    registered_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                )
                """
            )

            try:
                connection.execute(
                    "INSERT INTO paper_trade_ids (trade_id) VALUES (?)",
                    (trade_id,),
                )
            except sqlite3.IntegrityError as exc:
                if "UNIQUE constraint failed" in str(exc) or \
                        "PRIMARY KEY" in str(exc):
                    raise DuplicateTradeIDError(
                        f"Trade ID has already been registered: {trade_id}"
                    ) from exc
                raise

        return True

    except DuplicateTradeIDError:
        raise
    except (OSError, sqlite3.Error) as exc:
        raise TradeIDRegistryError(
            "Could not safely register the Trade ID; fail closed"
        ) from exc
