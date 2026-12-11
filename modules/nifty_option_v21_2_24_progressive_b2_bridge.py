"""
JKJ AI Trader
V21.2.24 Progressive Watch -> B.2 Re-evaluation Bridge

Purpose:
    Re-evaluate materially strengthened Progressive Watch candidates
    through the existing V21.2.20 qualification boundary and the
    existing V21.2.22-B.1/B.2 contract.

Safety:
    - Observation/evidence routing only.
    - No BUY/SELL decision.
    - No sizing.
    - No stop/target.
    - No paper trade.
    - No live order.
    - Does not modify D.1 authorization.
"""

from __future__ import annotations

from typing import Any, Dict, List

from modules.nifty_option_v21_2_20_candidate_qualification import (
    qualify_candidate,
)

LIVE_ORDER = False
PAPER_TRADE = False

MAX_PROGRESSIVE_REEVALUATION_CANDIDATES = 3


def _is_re_evaluation_required(
    evaluation: Dict[str, Any],
) -> bool:
    return (
        isinstance(evaluation, dict)
        and evaluation.get("Re-Evaluation Status")
        == "RE_EVALUATION_REQUIRED"
    )


def build_progressive_re_evaluation_selection(
    reevaluation_results: List[Dict[str, Any]],
    lifecycle_store: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Convert materially strengthened Progressive Watch candidates
    into a B.1-compatible selection result.

    Only candidates that independently satisfy the existing
    V21.2.20 qualification boundary are allowed through.

    This function does not perform ranking or trading decisions.
    """

    if not isinstance(reevaluation_results, list):
        return {
            "Status": "REJECTED",
            "Reason": "Re-evaluation results must be a list.",
            "Selected Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if not isinstance(lifecycle_store, dict):
        return {
            "Status": "REJECTED",
            "Reason": "Lifecycle store must be a dictionary.",
            "Selected Candidates": [],
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    selected: List[Dict[str, Any]] = []
    seen_symbols = set()

    for evaluation in reevaluation_results:
        if not _is_re_evaluation_required(evaluation):
            continue

        symbol = evaluation.get("Trading Symbol")

        if not isinstance(symbol, str) or not symbol.strip():
            continue

        if symbol in seen_symbols:
            continue

        lifecycle_record = lifecycle_store.get(symbol)

        if not isinstance(lifecycle_record, dict):
            continue

        # IMPORTANT:
        # Re-run the existing V21.2.20 qualification boundary.
        # Do not manufacture a qualification for MOMENTUM_SHIFT_UP.
        qualification = qualify_candidate(
            lifecycle_record
        )

        if not isinstance(qualification, dict):
            continue

        if qualification.get("Qualification") not in {
            "DEVELOPING_CANDIDATE",
            "STRONG_DEVELOPING_CANDIDATE",
        }:
            continue

        candidate = dict(qualification)

        # Preserve explicit provenance.
        candidate["Progressive Re-Evaluation"] = True
        candidate["Re-Evaluation Status"] = (
            evaluation.get("Re-Evaluation Status")
        )
        candidate["Re-Evaluation Reason"] = (
            evaluation.get("Reason")
        )

        selected.append(candidate)
        seen_symbols.add(symbol)

        if len(selected) >= (
            MAX_PROGRESSIVE_REEVALUATION_CANDIDATES
        ):
            break

    return {
        "Status": "CANDIDATE_SELECTION_COMPLETE",
        "Selected Candidates": selected,
        "Selection Applied": True,
        "Selected Count": len(selected),
        "Eligible Candidate Count": len(selected),
        "Maximum Selected Candidates": (
            MAX_PROGRESSIVE_REEVALUATION_CANDIDATES
        ),
        "Selection Source": (
            "V21.2.24_PROGRESSIVE_RE_EVALUATION"
        ),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def build_progressive_re_evaluation_report(
    reevaluation_results: List[Dict[str, Any]],
    selection_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Produce an observation-only audit report.

    No execution permission is created here.
    """

    selected = (
        selection_result.get("Selected Candidates", [])
        if isinstance(selection_result, dict)
        else []
    )

    return {
        "Status": "PROGRESSIVE_B2_BRIDGE_READY",
        "Re-Evaluation Candidates": len(
            reevaluation_results
            if isinstance(reevaluation_results, list)
            else []
        ),
        "Qualified For B2": len(selected),
        "Selected Candidates": [
            item.get("Trading Symbol")
            for item in selected
            if isinstance(item, dict)
        ],
        "Trade Authorization": False,
        "Decision Permission": False,
        "Paper Trade": False,
        "Live Order": False,
    }
