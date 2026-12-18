"""
JKJ AI Trader
V21.2.22-B.1 → V21.2.16 Selected Candidate Adapter

Purpose:
    Restrict the existing V21.2.20 qualified-candidate result
    to the small set selected by V21.2.22-B.1.

Important:
    - Does NOT capture market data.
    - Does NOT create observations.
    - Does NOT rank candidates.
    - Does NOT make BUY/SELL decisions.
    - Does NOT place orders.
    - Does NOT paper trade.
    - Preserves the original V21.2.20 qualification records.
    - Preserves the existing V21.2.20 → V21.2.16 adapter contract.

Architecture:

    V21.2.20 Qualification
              +
    V21.2.22-B.1 Selection
              ↓
       This Adapter
              ↓
    Restricted Qualification Result
              ↓
    Existing V21.2.20 → V21.2.16 Adapter
"""

from __future__ import annotations

import math
from typing import Any, Dict

from modules.jkj_multi_index_config import expected_exchange


LIVE_ORDER = False
PAPER_TRADE = False


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


def _normalise_contract_identity(candidate):
    """Validate the complete seven-field broker contract identity."""
    if not isinstance(candidate, dict):
        return None, "Candidate must be a dictionary."

    for field in IDENTITY_FIELDS:
        if field not in candidate or candidate[field] in (None, ""):
            return None, f"Missing identity field: {field}."

    symbol = candidate["Trading Symbol"]
    underlying = candidate["Underlying"]
    exchange = candidate["Exchange"]

    if not isinstance(symbol, str) or not symbol.strip():
        return None, "Trading Symbol must be a non-empty string."
    if not isinstance(underlying, str) or not underlying.strip():
        return None, "Underlying must be a non-empty string."
    if not isinstance(exchange, str) or not exchange.strip():
        return None, "Exchange must be a non-empty string."

    symbol = symbol.strip()
    underlying = underlying.strip().upper()
    exchange = exchange.strip().upper()

    expected = expected_exchange(underlying)
    if expected is None:
        return None, f"Unsupported underlying: {underlying}."
    if exchange != expected:
        return None, (
            f"Exchange mismatch for {underlying}: "
            f"expected {expected}, received {exchange}."
        )

    token = candidate["Instrument Token"]
    if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
        return None, "Instrument Token must be a positive integer."

    expiry_value = candidate["Expiry"]
    if isinstance(expiry_value, str):
        expiry = expiry_value.strip()
    elif hasattr(expiry_value, "isoformat"):
        expiry = expiry_value.isoformat()
    else:
        expiry = ""

    if not expiry:
        return None, "Expiry must be a non-empty string or date."

    strike = candidate["Strike"]
    if isinstance(strike, bool) or not isinstance(strike, (int, float)):
        return None, "Strike must be a positive finite number."

    strike = float(strike)
    if not math.isfinite(strike) or strike <= 0:
        return None, "Strike must be a positive finite number."

    option_type = candidate["Option Type"]
    if not isinstance(option_type, str):
        return None, "Option Type must be CE or PE."
    option_type = option_type.strip().upper()
    if option_type not in {"CE", "PE"}:
        return None, "Option Type must be CE or PE."

    return (
        symbol,
        underlying,
        exchange,
        token,
        expiry,
        strike,
        option_type,
    ), None


def _adapter_rejected(reason):
    return {
        "Status": "REJECTED",
        "Reason": reason,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }



def build_selected_qualification_result(
    qualification_result: Dict[str, Any],
    selection_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build the qualification universe selected by V21.2.22-B.1.

    Existing V21.2.20-qualified candidates are accepted directly.

    A B.1-selected candidate that is not present in the current
    V21.2.20 qualified universe may enter through a controlled
    progressive-qualification bridge when its own B.1 evidence
    confirms positive movement, velocity, and acceleration.

    This does not make a trading decision.
    """

    if not isinstance(qualification_result, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Qualification result must be a dictionary.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if qualification_result.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Qualification result must be "
                "CANDIDATE_QUALIFICATION_COMPLETE."
            ),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not isinstance(selection_result, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Selection result must be a dictionary.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if selection_result.get("Status") != (
        "CANDIDATE_SELECTION_COMPLETE"
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Selection result must be "
                "CANDIDATE_SELECTION_COMPLETE."
            ),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    selected_candidates = selection_result.get(
        "Selected Candidates"
    )

    if not isinstance(selected_candidates, list):
        return {
            "Status": "REJECTED",
            "Reason": "Selected Candidates must be a list.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    qualified_candidates = qualification_result.get(
        "Qualified Candidates"
    )

    if not isinstance(qualified_candidates, list):
        return {
            "Status": "REJECTED",
            "Reason": "Qualified Candidates must be a list.",
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    selected_by_symbol = {}

    for candidate in selected_candidates:
        identity, error = _normalise_contract_identity(candidate)
        if error is not None:
            return _adapter_rejected(
                "Selected candidate identity validation failed: " + error
            )

        symbol = identity[0]
        if symbol in selected_by_symbol:
            return _adapter_rejected(
                f"Duplicate selected Trading Symbol detected: {symbol}."
            )

        selected_by_symbol[symbol] = (candidate, identity)

    qualified_by_symbol = {}

    for candidate in qualified_candidates:
        identity, error = _normalise_contract_identity(candidate)
        if error is not None:
            return _adapter_rejected(
                "Qualified candidate identity validation failed: " + error
            )

        symbol = identity[0]
        if symbol in qualified_by_symbol:
            return _adapter_rejected(
                f"Duplicate qualified Trading Symbol detected: {symbol}."
            )

        qualified_by_symbol[symbol] = (candidate, identity)

    restricted_candidates = []
    rejected_selections = []
    progressive_candidates = []

    def _positive_number(candidate, key):
        value = candidate.get(key)

        try:
            return float(value) > 0
        except (TypeError, ValueError):
            return False

    def _progressive_qualification(candidate):
        """
        Controlled B.1 -> qualification bridge.

        A recently developing candidate must still demonstrate:
        - valid trading identity,
        - positive recent movement,
        - positive velocity,
        - positive acceleration.

        No price target or trade decision is created here.
        """
        if not isinstance(candidate, dict):
            return None, "Selected candidate is not a dictionary."

        symbol = candidate.get("Trading Symbol")

        required_identity = (
            "Trading Symbol",
            "Underlying",
            "Exchange",
            "Instrument Token",
            "Expiry",
            "Strike",
            "Option Type",
        )

        missing_identity = [
            key
            for key in required_identity
            if candidate.get(key) in (None, "")
        ]

        if missing_identity:
            return None, (
                "Progressive qualification failed identity validation: "
                + ", ".join(missing_identity)
            )

        lifecycle_state = candidate.get("Lifecycle State")

        category = candidate.get("Category")

        if category not in {
            "CURRENT_DEVELOPING",
            "RECENT_DEVELOPING",
        }:
            return None, (
                "Selected candidate is not a recognized "
                "developing candidate."
            )

        if not _positive_number(candidate, "Recent Movement %"):
            return None, (
                "Developing candidate lacks positive recent movement."
            )

        if not _positive_number(
            candidate,
            "Velocity %/sec",
        ):
            return None, (
                "Developing candidate lacks positive velocity evidence."
            )

        if not _positive_number(
            candidate,
            "Acceleration %/sec2",
        ):
            return None, (
                "Developing candidate lacks positive acceleration evidence."
            )

        # V21.2 Movement Quality is an additional early-development
        # confirmation. It does not replace the existing positive
        # movement / velocity / acceleration safeguards.
        movement_quality_status = candidate.get(
            "Movement Quality Status"
        )
        movement_quality_developing = (
            candidate.get("Movement Quality Developing Move")
            is True
        )
        movement_quality_reversal = (
            candidate.get("Movement Quality Potential Reversal")
            is True
        )

        movement_quality_early_confirmation = (
            movement_quality_status
            in {
                "DEVELOPING_UP",
                "PULLBACK_AFTER_UP",
            }
            and movement_quality_developing
            and not movement_quality_reversal
        )

        qualification = (
            "STRONG_DEVELOPING_CANDIDATE"
            if category == "CURRENT_DEVELOPING"
            else "DEVELOPING_CANDIDATE"
        )

        record = dict(candidate)

        # Normalize B.1 lifecycle evidence into the canonical
        # V21.2.20/V21.2.22-C field names without removing the
        # original B.1 evidence fields.
        record["Recent Movement %"] = record.get(
            "Recent Movement %",
            record.get("Recent Movement %"),
        )
        record["Latest Velocity %/sec"] = record.get(
            "Latest Velocity %/sec",
            record.get("Velocity %/sec"),
        )
        record["Latest Acceleration %/sec2"] = record.get(
            "Latest Acceleration %/sec2",
            record.get("Acceleration %/sec2"),
        )

        record["Status"] = "CANDIDATE_QUALIFIED"
        record["Qualification"] = qualification
        if movement_quality_early_confirmation:
            record["Reason"] = (
                "Progressive qualification accepted a B.1 developing "
                "candidate based on positive movement, velocity, "
                "acceleration, and V21.2 Movement Quality evidence."
            )
            record["Movement Quality Early Confirmation"] = True
        else:
            record["Reason"] = (
                "Progressive qualification accepted a B.1 developing "
                "candidate based on positive movement, velocity, and "
                "acceleration evidence."
            )
            record["Movement Quality Early Confirmation"] = False
        record["Progressive Qualification"] = True
        record["Progressive Qualification Source"] = (
            "V21.2.22-B.1 Developing Candidate Evidence"
        )
        record["Lifecycle State"] = lifecycle_state
        record["Live Order"] = LIVE_ORDER
        record["Paper Trade"] = PAPER_TRADE

        return record, None

    for symbol, (selected_candidate, selected_identity) in (
        selected_by_symbol.items()
    ):
        qualified_entry = qualified_by_symbol.get(symbol)

        if qualified_entry is not None:
            qualified_candidate, qualified_identity = qualified_entry

            if selected_identity != qualified_identity:
                return _adapter_rejected(
                    "Selected candidate identity does not match the "
                    f"qualified candidate for Trading Symbol {symbol}."
                )

            restricted_candidates.append(qualified_candidate)
            continue

        # A genuinely new B.1 candidate may use the progressive bridge.
        # Its complete identity has already been validated above.
        progressive_candidate, progressive_reason = (
            _progressive_qualification(selected_candidate)
        )

        if progressive_candidate is not None:
            restricted_candidates.append(progressive_candidate)
            progressive_candidates.append(progressive_candidate)
            continue

        rejected_selections.append({
            "Trading Symbol": symbol,
            "Reason": progressive_reason,
            "Original Reason": (
                "Selected candidate was not present in "
                "V21.2.20 Qualified Candidates."
            ),
        })

    return {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Candidates": qualification_result.get(
            "Candidates",
            {},
        ),
        "Qualified Candidates": restricted_candidates,
        "Selection Applied": True,
        "Qualified Candidate Count": len(
            restricted_candidates
        ),
        "Original Qualified Candidate Count": len(
            qualified_candidates
        ),
        "Selected Candidate Count": len(
            selected_candidates
        ),
        "Accepted Selected Candidate Count": len(
            restricted_candidates
        ),
        "Rejected Selected Candidate Count": len(
            rejected_selections
        ),
        "Rejected Selected Candidates": rejected_selections,
        "Progressively Qualified Candidate Count": len(
            progressive_candidates
        ),
        "Progressively Qualified Candidates": (
            progressive_candidates
        ),
        "Selection Source": (
            "V21.2.22-B.1 Candidate Selection"
        ),
        "Original Qualification Source": (
            "V21.2.20 Candidate Qualification"
        ),
        "Progressive Qualification Source": (
            "V21.2.22-B.1 Developing Evidence Bridge"
        ),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }

def print_selected_qualification_summary(
    result: Dict[str, Any],
) -> None:
    """Print a compact handoff summary."""

    print("\n=== B.1 → V21.2.16 HANDOFF ===")
    print(f"Status: {result.get('Status')}")
    print(
        "Selected Candidates: "
        f"{result.get('Selected Candidate Count', 0)}"
    )
    print(
        "Accepted: "
        f"{result.get('Accepted Selected Candidate Count', 0)}"
    )
    print(
        "Rejected: "
        f"{result.get('Rejected Selected Candidate Count', 0)}"
    )

    for candidate in result.get("Qualified Candidates", []):
        print(
            f"  {candidate.get('Trading Symbol')} "
            f"{candidate.get('Qualification')}"
        )

    print(
        "Live Order: "
        f"{result.get('Live Order')}"
    )
    print(
        "Paper Trade: "
        f"{result.get('Paper Trade')}"
    )
