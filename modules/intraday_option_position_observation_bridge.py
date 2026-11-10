"""
JKJ AI Trader
Real-Market Paper Position Observation Bridge

Purpose:
    Maintain a short-lived in-memory observation history for an
    existing OPEN paper position and derive position-level market
    context from two consecutive real-market observations.

Safety:
    - No live orders.
    - No paper entries.
    - No journal mutation.
    - Does not use paper-trade entry price as a movement baseline.
    - First observation fails closed with INSUFFICIENT_HISTORY.
    - Reuses the existing movement analyzer and position-context evaluator.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional


from modules.intraday_option_observation_record import (
    create_option_observation_record,
)
from modules.intraday_option_movement_adapter import (
    analyze_option_movement,
)
from modules.intraday_option_position_context import (
    evaluate_position_context,
)


class PositionObservationHistory:
    """
    In-memory previous-observation store for one monitoring process.

    History is intentionally not persisted to the paper journal.
    A process restart therefore requires a fresh observation pair.
    """

    def __init__(self):
        self._previous_by_trade_id: Dict[str, Dict[str, Any]] = {}

    def clear(self, trade_id: str) -> None:
        self._previous_by_trade_id.pop(str(trade_id), None)

    def get_previous(self, trade_id: str) -> Optional[Dict[str, Any]]:
        return self._previous_by_trade_id.get(str(trade_id))

    def record(
        self,
        trade_id: str,
        observation: Dict[str, Any],
    ) -> None:
        self._previous_by_trade_id[str(trade_id)] = observation


def _validate_market_identity(
    validated_option_data: Dict[str, Any],
    paper_trade: Dict[str, Any],
) -> Optional[str]:
    identity_pairs = (
        ("Trading Symbol", "Symbol"),
        ("Instrument Token", "Instrument Token"),
        ("Underlying", "Underlying"),
    )

    for market_field, trade_field in identity_pairs:
        market_value = validated_option_data.get(market_field)
        trade_value = paper_trade.get(trade_field)

        if market_value is None:
            return (
                f"Market-data identity missing: "
                f"{market_field} is required for position identity validation."
            )

        if market_value != trade_value:
            return (
                f"Market-data identity mismatch: "
                f"{market_field}={market_value!r} "
                f"does not match paper-trade {trade_field}={trade_value!r}."
            )

    return None


def _trade_id(paper_trade: Dict[str, Any]) -> Optional[str]:
    value = paper_trade.get("Trade ID")

    if value is None:
        return None

    value = str(value).strip()

    return value if value else None


def _build_position_observation(
    validated_option_data: Dict[str, Any],
    paper_trade: Dict[str, Any],
    underlying_spot: Any,
    timestamp: datetime,
) -> Dict[str, Any]:
    """
    Build the movement-analyzer-compatible RECORDED observation.

    The stable V12.1 recorder is used as the base record. Position-specific
    identity and underlying spot fields are then added without modifying that
    existing recorder.
    """

    recorded = create_option_observation_record(
        validated_option_data,
    )

    if recorded.get("Status") != "RECORDED":
        return {
            "Status": "REJECTED",
            "Reason": "Validated option data could not create a RECORDED observation.",
            "Recorder Result": recorded,
        }

    identity_fields = {
        "Trading Symbol": paper_trade.get("Symbol"),
        "Instrument Token": paper_trade.get("Instrument Token"),
        "Underlying": paper_trade.get("Underlying"),
        "Expiry": paper_trade.get("Expiry"),
        "Strike": paper_trade.get("Strike"),
        "Option Type": paper_trade.get("Option Type"),
    }

    for field, value in identity_fields.items():
        if value is not None:
            recorded[field] = value

    recorded["Underlying Spot Price"] = underlying_spot
    recorded["Timestamp"] = timestamp.isoformat()

    return recorded


def evaluate_position_observation(
    history: PositionObservationHistory,
    paper_trade: Dict[str, Any],
    validated_option_data: Dict[str, Any],
    underlying_spot: Any,
    current_time: datetime,
) -> Dict[str, Any]:
    """
    Convert one fresh real-market observation into position context.

    First observation:
        INSUFFICIENT_HISTORY

    Second and subsequent observations:
        movement analysis -> position context
    """

    if not isinstance(history, PositionObservationHistory):
        return {
            "Status": "REJECTED",
            "Reason": "History must be a PositionObservationHistory instance.",
        }

    if not isinstance(paper_trade, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Paper trade must be a dictionary.",
        }

    if paper_trade.get("Status") != "OPEN":
        return {
            "Status": "REJECTED",
            "Reason": "Paper trade must be OPEN.",
        }

    trade_id = _trade_id(paper_trade)

    if trade_id is None:
        return {
            "Status": "REJECTED",
            "Reason": "Open paper trade is missing Trade ID.",
        }

    identity_error = _validate_market_identity(
        validated_option_data=validated_option_data,
        paper_trade=paper_trade,
    )

    if identity_error is not None:
        return {
            "Status": "POSITION_IDENTITY_BLOCKED",
            "Reason": identity_error,
            "Trade ID": trade_id,
            "Decision": None,
            "Journal Mutation": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    observation = _build_position_observation(
        validated_option_data=validated_option_data,
        paper_trade=paper_trade,
        underlying_spot=underlying_spot,
        timestamp=current_time,
    )

    if observation.get("Status") != "RECORDED":
        return observation

    previous = history.get_previous(trade_id)

    if previous is None:
        # The first valid observation establishes the initial baseline.
        history.record(trade_id, observation)

        return {
            "Status": "INSUFFICIENT_HISTORY",
            "Reason": (
                "First real-market observation recorded; "
                "a second observation is required before movement analysis."
            ),
            "Trade ID": trade_id,
            "Current Observation": observation,
            "Previous Observation Available": False,
            "Decision": None,
            "Journal Mutation": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    movement = analyze_option_movement(
        previous_observation=previous,
        current_observation=observation,
    )

    if movement.get("Status") != "ANALYZED":
        return {
            "Status": "POSITION_MOVEMENT_BLOCKED",
            "Reason": movement.get("Reason"),
            "Movement Result": movement,
            "Trade ID": trade_id,
            "Decision": None,
            "Journal Mutation": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    # Movement analysis confirms that the current observation is a valid
    # consecutive observation. Advance the baseline only now.
    history.record(trade_id, observation)

    context = evaluate_position_context(movement)

    if context.get("Status") != "CONTEXT_EVALUATED":
        return {
            "Status": "POSITION_CONTEXT_BLOCKED",
            "Reason": context.get("Reason")
            or context.get("Reasons"),
            "Movement Result": movement,
            "Context Result": context,
            "Trade ID": trade_id,
            "Decision": None,
            "Journal Mutation": False,
            "Live Order": False,
            "Paper Trade": False,
        }

    return {
        "Status": "POSITION_CONTEXT_READY",
        "Trade ID": trade_id,
        "Movement Result": movement,
        "Context Result": context,
        "Momentum Status": context.get("Momentum Status"),
        "Volume Status": context.get("Volume Status"),
        "Underlying Status": context.get("Underlying Status"),
        "Structure Status": context.get("Structure Status"),
        "Decision": None,
        "Journal Mutation": False,
        "Live Order": False,
        "Paper Trade": False,
    }
