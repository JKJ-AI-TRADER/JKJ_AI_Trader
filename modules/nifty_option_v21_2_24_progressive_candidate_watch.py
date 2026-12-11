"""
JKJ AI TRADER
V21.2.24 - Progressive Candidate Watch

Purpose:
    Preserve developing option candidates that are not yet authorized
    for downstream trading decisions.

This module is an observation/preservation layer only.

It does NOT:
    - authorize entries
    - make BUY/SELL decisions
    - calculate position size
    - create paper trades
    - place live orders

Safety:
    LIVE_ORDER = False
    PAPER_TRADE = False
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False

WATCHABLE_LIFECYCLE_STATES = {
    "MOMENTUM_SHIFT_UP",
    "PERSISTING",
    "STRENGTHENING",
}


def create_progressive_watch_store() -> Dict[str, Dict[str, Any]]:
    """Create an empty progressive candidate watch store."""
    return {}


def _is_watchable(record: Dict[str, Any]) -> bool:
    if not isinstance(record, dict):
        return False

    lifecycle_state = record.get("State")

    return lifecycle_state in WATCHABLE_LIFECYCLE_STATES


def preserve_progressive_candidate(
    watch_store: Dict[str, Dict[str, Any]],
    lifecycle_record: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Preserve one lifecycle candidate for continued observation.

    Preservation is NOT trade authorization.
    """

    if not isinstance(watch_store, dict):
        raise TypeError("watch_store must be a dictionary")

    if not isinstance(lifecycle_record, dict):
        raise TypeError("lifecycle_record must be a dictionary")

    symbol = lifecycle_record.get("Trading Symbol")

    if not symbol:
        return {
            "Status": "NOT_PRESERVED",
            "Reason": "MISSING_TRADING_SYMBOL",
            "Trade Authorization": False,
            "Decision Permission": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    if not _is_watchable(lifecycle_record):
        return {
            "Status": "NOT_PRESERVED",
            "Trading Symbol": symbol,
            "Lifecycle State": lifecycle_record.get("State"),
            "Reason": "LIFECYCLE_STATE_NOT_WATCHABLE",
            "Trade Authorization": False,
            "Decision Permission": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    now = datetime.now().isoformat()

    existing = watch_store.get(symbol, {})

    # V21.2.19 stores current movement evidence inside
    # lifecycle_record["Latest"]. Preserve that evidence explicitly.
    latest = lifecycle_record.get("Latest", {})
    if not isinstance(latest, dict):
        latest = {}

    watch_store[symbol] = {
        "Trading Symbol": symbol,
        "Lifecycle State": lifecycle_record.get("State"),
        "Latest Price": latest.get(
            "Latest Price",
            existing.get("Latest Price"),
        ),
        "Recent Movement %": latest.get(
            "Recent Movement %",
            existing.get("Recent Movement %"),
        ),
        "Latest Velocity %/sec": latest.get(
            "Latest Velocity %/sec",
            existing.get("Latest Velocity %/sec"),
        ),
        "Latest Acceleration %/sec2": latest.get(
            "Latest Acceleration %/sec2",
            existing.get("Latest Acceleration %/sec2"),
        ),
        "Observation Count": latest.get(
            "Observation Count",
            existing.get("Observation Count"),
        ),
        "Peak Movement %": lifecycle_record.get(
            "Peak Movement %",
            existing.get("Peak Movement %"),
        ),
        "Current Recovery %": lifecycle_record.get(
            "Current Recovery %",
            existing.get("Current Recovery %"),
        ),
        "Maximum Recovery %": lifecycle_record.get(
            "Maximum Recovery %",
            existing.get("Maximum Recovery %"),
        ),
        "First Watched": existing.get("First Watched", now),
        "Last Updated": now,
        "Watch Count": int(existing.get("Watch Count", 0) or 0) + 1,
        "Progressive Status": "PROGRESSIVE_WATCH",
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }

    return {
        "Status": "PROGRESSIVE_CANDIDATE_PRESERVED",
        "Trading Symbol": symbol,
        "Lifecycle State": lifecycle_record.get("State"),
        "Progressive Status": "PROGRESSIVE_WATCH",
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }


def preserve_progressive_candidates(
    watch_store: Dict[str, Dict[str, Any]],
    lifecycle_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Preserve all currently watchable lifecycle candidates."""

    if not isinstance(watch_store, dict):
        raise TypeError("watch_store must be a dictionary")

    if not isinstance(lifecycle_store, dict):
        raise TypeError("lifecycle_store must be a dictionary")

    preserved = []
    not_preserved = []

    for symbol, record in lifecycle_store.items():

        if not isinstance(record, dict):
            continue

        if "Trading Symbol" not in record:
            record = dict(record)
            record["Trading Symbol"] = symbol

        result = preserve_progressive_candidate(
            watch_store,
            record,
        )

        if result.get("Status") == "PROGRESSIVE_CANDIDATE_PRESERVED":
            preserved.append(result)
        else:
            not_preserved.append(result)

    return {
        "Status": "PROGRESSIVE_WATCH_COMPLETE",
        "Preserved Count": len(preserved),
        "Not Preserved Count": len(not_preserved),
        "Preserved Candidates": preserved,
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }


def get_progressive_watch_summary(
    watch_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Return a safe summary of the progressive watch store."""

    if not isinstance(watch_store, dict):
        return {
            "Status": "PROGRESSIVE_WATCH_SUMMARY",
            "Watched Candidates": 0,
            "Trade Authorization": False,
            "Decision Permission": False,
            "Paper Trade": False,
            "Live Order": False,
        }

    return {
        "Status": "PROGRESSIVE_WATCH_SUMMARY",
        "Watched Candidates": len(watch_store),
        "Symbols": sorted(watch_store.keys()),
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }
