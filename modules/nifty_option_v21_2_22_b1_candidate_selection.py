"""
JKJ AI Trader
V21.2.22-B.1 - Candidate Selection

Purpose:
    Select a small number of the strongest observational candidates
    from the validated V21.2.22-B v2 candidate output.

Safety:
    - Observation only
    - No BUY/SELL decisions
    - No live orders
    - No paper trades
    - No position sizing

Candidate != Trade.
"""

from __future__ import annotations

from typing import Any, Dict, List


LIVE_ORDER = False
PAPER_TRADE = False

MAX_SELECTED_CANDIDATES = 3
MAX_RECENT_DEVELOPING_AGE = 2

CATEGORY_PRIORITY = {
    "CURRENT_DEVELOPING": 0,
    "RECENT_DEVELOPING": 1,
    "RECOVERY": 2,
}


def _number(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _passes_freshness_gate(candidate: Dict[str, Any]) -> tuple[bool, str]:
    """
    B.1 freshness/lifecycle protection.

    Ranking remains based on the existing B refresh evidence.
    This gate only checks whether the candidate is still developing
    at the latest available observation before allowing it into B.2.

    Observation/selection layer only.
    No trading authorization is created here.
    """

    lifecycle_state = str(
        candidate.get("Lifecycle State") or ""
    ).strip().upper()

    # A candidate that has already entered retreat/reversal/flat
    # must not consume a B.1 selection slot.
    rejected_states = {
        "RETREAT",
        "REVERSING",
        "FLAT",
    }

    if lifecycle_state in rejected_states:
        return False, f"REJECT_{lifecycle_state}"

    current_movement = _number(
        candidate.get("Current Movement %")
    )
    current_velocity = _number(
        candidate.get("Current Velocity %/sec")
    )
    current_acceleration = _number(
        candidate.get("Current Acceleration %/sec2")
    )

    # The current observation must still show positive developing
    # movement. We intentionally do not introduce new thresholds.
    if current_movement <= 0.0:
        return False, "REJECT_NON_POSITIVE_CURRENT_MOVEMENT"

    if current_velocity <= 0.0:
        return False, "REJECT_NON_POSITIVE_CURRENT_VELOCITY"

    if current_acceleration <= 0.0:
        return False, "REJECT_NON_POSITIVE_CURRENT_ACCELERATION"

    return True, "FRESH_DEVELOPING"


def select_candidates(
    b2_result: Dict[str, Any],
    max_candidates: int = MAX_SELECTED_CANDIDATES,
) -> Dict[str, Any]:
    """
    Select a small observational shortlist from B v2.

    This function does not make a trading decision.
    """

    if not isinstance(b2_result, dict):
        return {
            "Status": "INVALID_B2_RESULT",
            "Selected Candidates": [],
            "Selected Count": 0,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if b2_result.get("Status") != (
        "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE"
    ):
        return {
            "Status": "INVALID_B2_STATUS",
            "Selected Candidates": [],
            "Selected Count": 0,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    candidates = b2_result.get("Candidates", [])

    if not isinstance(candidates, list):
        candidates = []

    try:
        limit = int(max_candidates)
    except (TypeError, ValueError):
        limit = MAX_SELECTED_CANDIDATES

    if limit <= 0:
        limit = MAX_SELECTED_CANDIDATES

    eligible: List[Dict[str, Any]] = []

    for candidate in candidates:

        if not isinstance(candidate, dict):
            continue

        category = candidate.get("Category")

        if category not in CATEGORY_PRIORITY:
            continue

        age = _number(
            candidate.get(
                "Observations Since Evidence",
                0,
            )
        )

        if (
            category == "RECENT_DEVELOPING"
            and age > MAX_RECENT_DEVELOPING_AGE
        ):
            continue

        item = dict(candidate)

        item["Selection Priority"] = CATEGORY_PRIORITY[
            category
        ]

        item["Selection Age"] = age

        eligible.append(item)

    eligible.sort(
        key=lambda item: (
            -_number(
                item.get("Ranking Score", 0.0)
            ),
            item["Selection Priority"],
            item["Selection Age"],
            item.get("Trading Symbol", ""),
        )
    )

    # ------------------------------------------------------------------
    # B.1 freshness/lifecycle gate
    #
    # Preserve the existing B.1 ranking order, but do not allow a
    # candidate that has already retreated to consume one of the
    # limited B.1 selection slots. Continue down the ranked list
    # and promote the next fresh candidate.
    # ------------------------------------------------------------------

    selected: List[Dict[str, Any]] = []
    freshness_audit: List[Dict[str, Any]] = []

    for candidate in eligible:
        if len(selected) >= limit:
            break

        fresh, freshness_status = _passes_freshness_gate(candidate)

        audit_item = {
            "Trading Symbol": candidate.get("Trading Symbol"),
            "Selection Rank Before Freshness Gate": (
                len(freshness_audit) + 1
            ),
            "Lifecycle State": candidate.get("Lifecycle State"),
            "Current Movement %": candidate.get(
                "Current Movement %"
            ),
            "Current Velocity %/sec": candidate.get(
                "Current Velocity %/sec"
            ),
            "Current Acceleration %/sec2": candidate.get(
                "Current Acceleration %/sec2"
            ),
            "Freshness Gate": freshness_status,
        }

        freshness_audit.append(audit_item)

        candidate["Freshness Gate"] = freshness_status

        if not fresh:
            continue

        selected.append(candidate)

    for rank, candidate in enumerate(
        selected,
        start=1,
    ):
        candidate["Selection Rank"] = rank

    return {
        "Status": "CANDIDATE_SELECTION_COMPLETE",
        "Selected Candidates": selected,
        "Selection Applied": True,
        "Selected Count": len(selected),
        "Eligible Candidate Count": len(eligible),
        "Freshness Gate Applied": True,
        "Freshness Gate Audit": freshness_audit,
        "Fresh Candidates Available": len(selected),
        "Maximum Selected Candidates": limit,
        "Maximum Recent Developing Age":
            MAX_RECENT_DEVELOPING_AGE,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def print_selected_candidates(
    result: Dict[str, Any],
) -> None:

    print()
    print("=" * 110)
    print("V21.2.22-B.1 CANDIDATE SELECTION")
    print("=" * 110)

    print("Status:", result.get("Status"))
    print(
        "Selected Candidates:",
        result.get("Selected Count", 0),
    )
    print(
        "Eligible Candidates:",
        result.get("Eligible Candidate Count", 0),
    )

    print(
        "Safety:",
        "LIVE_ORDER=False | PAPER_TRADE=False",
    )

    candidates = result.get(
        "Selected Candidates",
        [],
    )

    if not candidates:
        print()
        print("No candidates selected.")
        return

    print()
    print(
        "RANK | SYMBOL"
        " | CATEGORY"
        " | CURRENT STATE"
        " | AGE"
        " | MOVEMENT %"
        " | VELOCITY"
        " | ACCELERATION"
        " | SCORE"
    )

    print("-" * 110)

    for candidate in candidates:

        print(
            f"{candidate['Selection Rank']:>4} | "
            f"{candidate['Trading Symbol']:<22} | "
            f"{candidate['Category']:<20} | "
            f"{candidate['Lifecycle State']:<18} | "
            f"{candidate['Selection Age']:>3.0f} | "
            f"{candidate['Recent Movement %']:>9.2f} | "
            f"{candidate['Velocity %/sec']:>9.4f} | "
            f"{candidate['Acceleration %/sec2']:>11.4f} | "
            f"{candidate['Ranking Score']:>8.4f}"
        )
