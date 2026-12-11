"""
JKJ AI Trader
V21.2.22-D.1 — Evidence-Gated Entry Bridge

Purpose:
    Pass only V21.2.22-D accepted candidates toward the
    existing entry-qualification layer.

Safety:
    Observation / qualification bridge only.
    No live orders.
    No paper trades.
    No BUY/SELL decisions.
    No position sizing.
    No stop/target calculation.
"""

import math
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False
MARKET_TIMEZONE = ZoneInfo('Asia/Kolkata')


IDENTITY_FIELDS = (
    "Trading Symbol", "Underlying", "Exchange",
    "Instrument Token", "Expiry", "Strike", "Option Type",
)


def _normalise_contract_identity(candidate, session_date):
    """Validate all seven fields and return a comparable identity tuple."""
    if not isinstance(candidate, dict):
        return None, "Candidate must be a dictionary."

    for field in ("Trading Symbol", "Underlying", "Exchange"):
        value = candidate.get(field)
        if not isinstance(value, str) or not value.strip():
            return None, f"Missing or invalid identity field: {field}."

    token = candidate.get("Instrument Token")
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token must be a positive integer."

    expiry_value = candidate.get("Expiry")
    if isinstance(expiry_value, datetime):
        parsed_expiry = expiry_value.date()
    elif isinstance(expiry_value, date):
        parsed_expiry = expiry_value
    elif isinstance(expiry_value, str):
        expiry = expiry_value.strip()
        try:
            parsed_expiry = date.fromisoformat(expiry)
        except ValueError:
            return None, "Expiry must be a valid YYYY-MM-DD date."
        if parsed_expiry.isoformat() != expiry:
            return None, "Expiry must use YYYY-MM-DD format."
    else:
        return None, "Missing or invalid identity field: Expiry."

    if parsed_expiry < session_date:
        return None, (
            f"Expired contract: expiry {parsed_expiry.isoformat()} "
            f"is before session date {session_date.isoformat()}."
        )

    expiry = parsed_expiry.isoformat()

    strike = candidate.get("Strike")
    if isinstance(strike, bool) or not isinstance(strike, (int, float)):
        return None, "Strike must be a positive finite number."

    strike = float(strike)
    if not math.isfinite(strike) or strike <= 0:
        return None, "Strike must be a positive finite number."

    option_type = candidate.get("Option Type")
    if not isinstance(option_type, str):
        return None, "Option Type must be CE or PE."
    option_type = option_type.strip().upper()
    if option_type not in {"CE", "PE"}:
        return None, "Option Type must be CE or PE."

    return (
        candidate["Trading Symbol"].strip(),
        candidate["Underlying"].strip().upper(),
        candidate["Exchange"].strip().upper(),
        token,
        expiry,
        strike,
        option_type,
    ), None



def build_entry_bridge(
    final_evidence_result: Dict[str, Any],
    session_date=None,
) -> Dict[str, Any]:
    """
    Accept only candidates that passed V21.2.22-D and have
    a valid expiry on or after the India market-session date.
    """

    if session_date is None:
        session_date = datetime.now(MARKET_TIMEZONE).date()
    elif isinstance(session_date, datetime):
        session_date = session_date.date()
    elif isinstance(session_date, str):
        try:
            session_date = date.fromisoformat(session_date)
        except ValueError:
            session_date = None

    if not isinstance(session_date, date):
        return {
            "Status": "ENTRY_BRIDGE_REJECTED",
            "Reason": "Invalid session_date; expected YYYY-MM-DD.",
            "Accepted Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    if final_evidence_result.get("Status") != (
        "FINAL_EVIDENCE_GATE_COMPLETE"
    ):
        return {
            "Status": "ENTRY_BRIDGE_REJECTED",
            "Reason": "Invalid V21.2.22-D result.",
            "Accepted Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    accepted = final_evidence_result.get(
        "Accepted Candidates",
        [],
    )

    rejected = final_evidence_result.get(
        "Rejected Candidates",
        [],
    )

    if not isinstance(accepted, list):
        return {
            "Status": "ENTRY_BRIDGE_REJECTED",
            "Reason": "D.1 Accepted Candidates must be a list.",
            "Accepted Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    if not isinstance(rejected, list):
        rejected = []

    bridge_candidates = []
    bridge_rejections = list(rejected)

    for candidate in accepted:
        identity, error = _normalise_contract_identity(candidate, session_date)
        if error:
            bridge_rejections.append({
                "Trading Symbol": (
                    candidate.get("Trading Symbol")
                    if isinstance(candidate, dict) else None
                ),
                "Reason": "D.1 identity rejected: " + error,
            })
            continue

        bridge_candidate = {
            field: candidate.get(field) for field in IDENTITY_FIELDS
        }
        bridge_candidate.update({
            "Lifecycle": candidate.get("Lifecycle"),
            "Qualification": candidate.get("Qualification"),
            "V12.6 Persistence": candidate.get("V12.6 Persistence"),
            "V12.6 Direction": candidate.get("V12.6 Direction"),
            "V12.6 Confirmation": candidate.get("V12.6 Confirmation"),
            "Overall Movement %": candidate.get("Overall Movement %"),
            "Latest Movement %": candidate.get("Latest Movement %"),
            "Evidence Gate": "PASSED",
            "Entry Evaluation": "PENDING",
            "Live Order": False,
            "Paper Trade": False,
        })
        bridge_candidates.append(bridge_candidate)

    return {
        "Status": "EVIDENCE_GATED_ENTRY_BRIDGE_COMPLETE",
        "Accepted Candidate Count": len(bridge_candidates),
        "Rejected Candidate Count": len(bridge_rejections),
        "Accepted Candidates": bridge_candidates,
        "Rejected Candidates": bridge_rejections,
        "Next Stage": "EXISTING_ENTRY_QUALIFICATION",
        "Live Order": False,
        "Paper Trade": False,
    }


if __name__ == "__main__":
    print("V21.2.22-D.1 Evidence-Gated Entry Bridge")
    print("Bridge only — no trading execution")
    print("Live Order: False")
    print("Paper Trade: False")
