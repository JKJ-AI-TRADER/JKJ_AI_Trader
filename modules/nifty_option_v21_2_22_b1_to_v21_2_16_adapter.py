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

from typing import Any, Dict


LIVE_ORDER = False
PAPER_TRADE = False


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

    selected_symbols = []

    for candidate in selected_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if symbol and symbol not in selected_symbols:
            selected_symbols.append(symbol)

    qualified_by_symbol = {}

    for candidate in qualified_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if symbol:
            qualified_by_symbol[symbol] = candidate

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

    for symbol in selected_symbols:
        candidate = qualified_by_symbol.get(symbol)

        if candidate is not None:
            restricted_candidates.append(candidate)
            continue

        # Candidate was not in the current V21.2.20 qualified
        # universe. Try the controlled progressive bridge using
        # the evidence already produced by B.1.
        selected_candidate = next(
            (
                item
                for item in selected_candidates
                if isinstance(item, dict)
                and item.get("Trading Symbol") == symbol
            ),
            None,
        )

        progressive_candidate, progressive_reason = (
            _progressive_qualification(selected_candidate)
        )

        if progressive_candidate is not None:
            restricted_candidates.append(
                progressive_candidate
            )
            progressive_candidates.append(
                progressive_candidate
            )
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
