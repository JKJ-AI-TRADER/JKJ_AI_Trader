"""
JKJ AI Trader
V21.2.23.3 Underlying Confirmation Gate

Purpose:
- Confirm that option movement is directionally supported
  by the NIFTY underlying.
- Apply the same standard to CE and PE.
- Distinguish supported movement from unsupported movement.

Rules:
    CE -> NIFTY rising + CE rising
    PE -> NIFTY falling + PE rising

This is NOT a BUY signal.

Safety:
- NO LIVE ORDERS
- NO PAPER TRADES
- NO POSITION SIZING
- NO STOP / TARGET
"""

import math
from typing import Any, Dict, List

LIVE_ORDER = False
PAPER_TRADE = False

MIN_NIFTY_MOVE_PCT = 0.02
MIN_OPTION_MOVE_PCT = 0.0


def _finite_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _valid_integrity_metadata(result):
    if not isinstance(result, dict):
        return False, "Invalid early-entry result."

    if result.get("Status") != "EARLY_ENTRY_OBSERVATION_COMPLETE":
        return False, "Early-entry observation did not complete."

    if result.get("Observation Integrity") != "COMPLETE":
        return False, "Observation integrity is not COMPLETE."

    expected_cycles = result.get("Expected Observation Cycles")
    completed_cycles = result.get("Completed Observation Cycles")
    expected_observations = result.get("Expected Candidate Observations")
    valid_observations = result.get("Valid Candidate Observations")

    values = (
        expected_cycles,
        completed_cycles,
        expected_observations,
        valid_observations,
    )
    if any(
        isinstance(value, bool) or not isinstance(value, int)
        for value in values
    ):
        return False, "Integrity counts must be integers."

    if expected_cycles <= 0 or completed_cycles != expected_cycles:
        return False, "Observation cycle counts are incomplete or inconsistent."

    if expected_observations <= 0 or valid_observations != expected_observations:
        return False, "Candidate observation counts are incomplete or inconsistent."

    candidates = result.get("Early Entry Candidates")
    if not isinstance(candidates, list):
        return False, "Early Entry Candidates must be a list."

    if any(not isinstance(candidate, dict) for candidate in candidates):
        return False, "Candidate list contains an invalid entry."

    return True, None


def evaluate_underlying_confirmation(
    candidate: Dict[str, Any],
) -> Dict[str, Any]:

    rejected = {
        "Status": "UNDERLYING_CONFIRMATION_REJECTED",
        "Reason": "Invalid candidate evidence.",
        "Confirmation": "INVALID_DATA",
        "Entry Evaluation": "REJECTED_INVALID_DATA",
        "Live Order": False,
        "Paper Trade": False,
    }

    if not isinstance(candidate, dict):
        return rejected

    option_type = candidate.get("Option Type")
    symbol = candidate.get("Trading Symbol", "UNKNOWN")

    if option_type not in ("CE", "PE"):
        return {
            **rejected,
            "Trading Symbol": symbol,
            "Reason": "Invalid option type.",
        }

    option_raw = candidate.get("Total Observation Movement %")
    nifty_raw = candidate.get("NIFTY Session Movement %")

    if option_raw is None or nifty_raw is None:
        return {
            "Status": "UNDERLYING_CONFIRMATION_COMPLETE",
            "Trading Symbol": symbol,
            "Option Type": option_type,
            "Option Movement": option_raw,
            "NIFTY Movement": nifty_raw,
            "Confirmation": "INSUFFICIENT_DATA",
            "Entry Evaluation": "PENDING",
            "Live Order": False,
            "Paper Trade": False,
        }

    option_move = _finite_number(option_raw)
    nifty_move = _finite_number(nifty_raw)

    if option_move is None or nifty_move is None:
        return {
            **rejected,
            "Trading Symbol": symbol,
            "Option Type": option_type,
            "Reason": "Movement evidence must be finite numeric values.",
        }

    option_positive = option_move > MIN_OPTION_MOVE_PCT

    if option_type == "CE":
        underlying_supports = nifty_move >= MIN_NIFTY_MOVE_PCT
        expected_direction = "UP"
    else:
        underlying_supports = nifty_move <= -MIN_NIFTY_MOVE_PCT
        expected_direction = "DOWN"

    if option_positive and underlying_supports:
        confirmation = "CONFIRMED"
        entry_evaluation = "PENDING_EVIDENCE"
    elif option_positive:
        confirmation = "NOT_CONFIRMED"
        entry_evaluation = "REJECTED_UNDERLYING_CONFLICT"
    else:
        confirmation = "OPTION_MOVEMENT_NOT_POSITIVE"
        entry_evaluation = "REJECTED"

    return {
        "Status": "UNDERLYING_CONFIRMATION_COMPLETE",
        "Trading Symbol": symbol,
        "Option Type": option_type,
        "Expected NIFTY Direction": expected_direction,
        "Option Movement": option_move,
        "NIFTY Movement": nifty_move,
        "Confirmation": confirmation,
        "Entry Evaluation": entry_evaluation,
        "Live Order": False,
        "Paper Trade": False,
    }


def evaluate_underlying_confirmation_gate(
    early_entry_result: Dict[str, Any],
) -> Dict[str, Any]:

    valid, reason = _valid_integrity_metadata(early_entry_result)
    if not valid:
        return {
            "Status": "UNDERLYING_CONFIRMATION_GATE_REJECTED",
            "Reason": reason,
            "Confirmed Candidates": [],
            "Rejected Candidates": [],
            "Confirmed Candidate Count": 0,
            "Rejected Candidate Count": 0,
            "Live Order": False,
            "Paper Trade": False,
        }

    candidates = early_entry_result["Early Entry Candidates"]
    confirmed = []
    rejected = []

    for candidate in candidates:
        result = evaluate_underlying_confirmation(candidate)
        enriched = {
            **candidate,
            "Underlying Confirmation": result.get("Confirmation"),
            "Expected NIFTY Direction": result.get("Expected NIFTY Direction"),
            "Entry Evaluation": result.get("Entry Evaluation"),
            "Live Order": False,
            "Paper Trade": False,
        }

        if result.get("Confirmation") == "CONFIRMED":
            confirmed.append(enriched)
        else:
            rejected.append(enriched)

    print()
    print("=" * 70)
    print("V21.2.23.3 UNDERLYING CONFIRMATION GATE")
    print("=" * 70)
    print(f"Early Entry Candidates: {len(candidates)}")
    print(f"Underlying Confirmed: {len(confirmed)}")
    print(f"Underlying Rejected: {len(rejected)}")

    if confirmed:
        print()
        print("CONFIRMED:")
        for item in confirmed:
            print(
                f"  {item.get('Trading Symbol', 'UNKNOWN')} | "
                f"{item.get('Option Type', 'UNKNOWN')} | "
                f"Option Move={item.get('Total Observation Movement %', 0.0):.2f}% | "
                f"NIFTY Move={item.get('NIFTY Session Movement %', 0.0):+.2f}%"
            )

    if rejected:
        print()
        print("REJECTED / NOT CONFIRMED:")
        for item in rejected:
            option_move = _finite_number(item.get("Total Observation Movement %"))
            nifty_move = _finite_number(item.get("NIFTY Session Movement %"))
            option_display = f"{option_move:.2f}%" if option_move is not None else "N/A"
            nifty_display = f"{nifty_move:+.2f}%" if nifty_move is not None else "N/A"
            print(
                f"  {item.get('Trading Symbol', 'UNKNOWN')} | "
                f"{item.get('Option Type', 'UNKNOWN')} | "
                f"Option Move={option_display} | NIFTY Move={nifty_display}"
            )

    print()
    print("IMPORTANT:")
    print("Underlying confirmation is NOT a BUY signal.")
    print("Evidence gate still required.")
    print("Risk evaluation still required.")
    print("Live Order: False")
    print("Paper Trade: False")

    return {
        "Status": "UNDERLYING_CONFIRMATION_GATE_COMPLETE",
        "Confirmed Candidates": confirmed,
        "Rejected Candidates": rejected,
        "Confirmed Candidate Count": len(confirmed),
        "Rejected Candidate Count": len(rejected),
        "Source": "V21.2.23.2 Early Entry Observation",
        "Next Stage": "V21.2.22 Evidence Reconciliation",
        "Observation Integrity": "COMPLETE",
        "Live Order": False,
        "Paper Trade": False,
    }


def _synthetic_test():

    ce = {
        "Trading Symbol": "TESTCE",
        "Option Type": "CE",
        "Total Observation Movement %": 3.0,
        "NIFTY Session Movement %": 0.10,
    }

    pe = {
        "Trading Symbol": "TESTPE",
        "Option Type": "PE",
        "Total Observation Movement %": 3.0,
        "NIFTY Session Movement %": -0.10,
    }

    conflict = {
        "Trading Symbol": "TESTCONFLICT",
        "Option Type": "PE",
        "Total Observation Movement %": 3.0,
        "NIFTY Session Movement %": 0.10,
    }

    assert (
        evaluate_underlying_confirmation(ce)[
            "Confirmation"
        ]
        == "CONFIRMED"
    )

    assert (
        evaluate_underlying_confirmation(pe)[
            "Confirmation"
        ]
        == "CONFIRMED"
    )

    assert (
        evaluate_underlying_confirmation(conflict)[
            "Confirmation"
        ]
        == "NOT_CONFIRMED"
    )

    early_entry = {
        "Status": "EARLY_ENTRY_OBSERVATION_COMPLETE",
        "Observation Integrity": "COMPLETE",
        "Expected Observation Cycles": 4,
        "Completed Observation Cycles": 4,
        "Expected Candidate Observations": 12,
        "Valid Candidate Observations": 12,
        "Early Entry Candidates": [ce, pe, conflict],
    }

    result = evaluate_underlying_confirmation_gate(
        early_entry
    )

    assert result["Status"] == (
        "UNDERLYING_CONFIRMATION_GATE_COMPLETE"
    )

    assert result["Confirmed Candidate Count"] == 2
    assert result["Rejected Candidate Count"] == 1
    assert result["Live Order"] is False
    assert result["Paper Trade"] is False

    print()
    print(
        "V21.2.23.3 SYNTHETIC TEST: PASS"
    )


if __name__ == "__main__":
    _synthetic_test()
