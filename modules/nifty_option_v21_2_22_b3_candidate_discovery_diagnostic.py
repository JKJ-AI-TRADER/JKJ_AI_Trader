"""
V21.2.22-B.3 Candidate Discovery Diagnostic

Purpose:
    Diagnose why strong developing candidates may not reach B.1 selection.

This module is OBSERVATION ONLY.

It does NOT:
    - change B.1 selection
    - change B.2
    - change V12.6
    - change C
    - change D
    - change D.1
    - enable paper trading
    - enable live orders

It compares:
    1. Evidence-observation strength
    2. Current/latest-observation strength
    3. Candidate category
    4. Evidence age
    5. Existing B.1 ranking
"""

from __future__ import annotations

from typing import Any, Dict, List


LIVE_ORDER = False
PAPER_TRADE = False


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


def _strength(
    movement: float,
    velocity: float,
    acceleration: float,
) -> float:
    return movement + velocity + acceleration


def build_discovery_diagnostic(
    b2_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build a read-only diagnostic from the completed B.2 refresh result.

    No candidate selection is changed.
    """

    if not isinstance(b2_result, dict):
        return {
            "Status": "INVALID_B2_RESULT",
            "Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    source_candidates = b2_result.get("Candidates", [])

    if not isinstance(source_candidates, list):
        return {
            "Status": "INVALID_B2_CANDIDATES",
            "Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    diagnostics: List[Dict[str, Any]] = []

    for candidate in source_candidates:
        if not isinstance(candidate, dict):
            continue

        evidence_movement = _number(
            candidate.get("Recent Movement %")
        )
        evidence_velocity = _number(
            candidate.get("Velocity %/sec")
        )
        evidence_acceleration = _number(
            candidate.get("Acceleration %/sec2")
        )

        current_movement = _number(
            candidate.get("Current Movement %")
        )
        current_velocity = _number(
            candidate.get("Current Velocity %/sec")
        )
        current_acceleration = _number(
            candidate.get("Current Acceleration %/sec2")
        )

        evidence_score = _strength(
            evidence_movement,
            evidence_velocity,
            evidence_acceleration,
        )

        current_score = _strength(
            current_movement,
            current_velocity,
            current_acceleration,
        )

        diagnostics.append(
            {
                "Trading Symbol":
                    candidate.get("Trading Symbol"),

                "Category":
                    candidate.get("Category"),

                "Lifecycle State":
                    candidate.get("Lifecycle State"),

                "Evidence Observation":
                    candidate.get("Evidence Observation"),

                "Observations Since Evidence":
                    candidate.get(
                        "Observations Since Evidence",
                        0,
                    ),

                "Evidence Movement %":
                    evidence_movement,

                "Evidence Velocity %/sec":
                    evidence_velocity,

                "Evidence Acceleration %/sec2":
                    evidence_acceleration,

                "Evidence Ranking Score":
                    evidence_score,

                "Current Movement %":
                    current_movement,

                "Current Velocity %/sec":
                    current_velocity,

                "Current Acceleration %/sec2":
                    current_acceleration,

                "Current Strength Score":
                    current_score,

                "Current vs Evidence Delta":
                    current_score - evidence_score,

                "Existing B.2 Rank":
                    candidate.get("Rank"),

                "Live Order": False,
                "Paper Trade": False,
            }
        )

    # Diagnostic ordering:
    # strongest CURRENT evidence first.
    # This does NOT alter B.1.
    diagnostics.sort(
        key=lambda item: (
            -item["Current Strength Score"],
            -item["Current Movement %"],
            item["Trading Symbol"] or "",
        )
    )

    for rank, item in enumerate(diagnostics, start=1):
        item["Diagnostic Rank"] = rank

    return {
        "Status":
            "B3_CANDIDATE_DISCOVERY_DIAGNOSTIC_COMPLETE",

        "Candidate Count":
            len(diagnostics),

        "Candidates":
            diagnostics,

        "Live Order":
            False,

        "Paper Trade":
            False,
    }



def build_b1_selection_audit(
    source_result: Dict[str, Any],
    selection_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Observation-only forensic audit of the B.1 shortlist.

    Reconstructs the B.1 eligibility/order from the original candidate
    population and compares every eligible candidate with the candidates
    actually selected by B.1.

    This function does NOT change B.1 selection and does not authorize
    trading or paper trading.
    """

    if not isinstance(source_result, dict):
        return {
            "Status": "B1_SELECTION_AUDIT_INVALID_SOURCE",
            "Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    if not isinstance(selection_result, dict):
        return {
            "Status": "B1_SELECTION_AUDIT_INVALID_SELECTION",
            "Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    source_candidates = source_result.get("Candidates", [])
    selected_candidates = selection_result.get(
        "Selected Candidates",
        [],
    )

    if not isinstance(source_candidates, list):
        source_candidates = []

    if not isinstance(selected_candidates, list):
        selected_candidates = []

    selected_symbols = {
        candidate.get("Trading Symbol")
        for candidate in selected_candidates
        if isinstance(candidate, dict)
    }

    try:
        maximum_selected = int(
            selection_result.get(
                "Maximum Selected Candidates",
                3,
            )
        )
    except (TypeError, ValueError):
        maximum_selected = 3

    eligible = []
    rejected = []

    for candidate in source_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")
        category = candidate.get("Category")

        if category not in CATEGORY_PRIORITY:
            rejected.append({
                "Trading Symbol": symbol,
                "B1 Selected": False,
                "Eligibility": "INELIGIBLE",
                "Exclusion Reason": "CATEGORY",
                "Category": category,
            })
            continue

        age = _number(
            candidate.get(
                "Observations Since Evidence",
                0,
            )
        )

        if (
            category == "RECENT_DEVELOPING"
            and age > 2
        ):
            rejected.append({
                "Trading Symbol": symbol,
                "B1 Selected": False,
                "Eligibility": "INELIGIBLE",
                "Exclusion Reason": "AGE",
                "Category": category,
                "Selection Age": age,
            })
            continue

        item = dict(candidate)

        item["Selection Priority"] = CATEGORY_PRIORITY[
            category
        ]
        item["Selection Age"] = age

        eligible.append(item)

    eligible.sort(
        key=lambda item: (
            item["Selection Priority"],
            item["Selection Age"],
            -_number(item.get("Ranking Score", 0.0)),
            item.get("Trading Symbol", ""),
        )
    )

    audit_candidates = []

    selected_order = {
        candidate.get("Trading Symbol"): index
        for index, candidate in enumerate(
            selected_candidates,
            start=1,
        )
        if isinstance(candidate, dict)
    }

    for index, candidate in enumerate(
        eligible,
        start=1,
    ):
        symbol = candidate.get("Trading Symbol")
        selected = symbol in selected_symbols

        current_movement = _number(
            candidate.get("Current Movement %")
        )
        current_velocity = _number(
            candidate.get("Current Velocity %/sec")
        )
        current_acceleration = _number(
            candidate.get("Current Acceleration %/sec2")
        )

        evidence_movement = _number(
            candidate.get("Recent Movement %")
        )
        evidence_velocity = _number(
            candidate.get("Velocity %/sec")
        )
        evidence_acceleration = _number(
            candidate.get("Acceleration %/sec2")
        )

        current_strength = _strength(
            current_movement,
            current_velocity,
            current_acceleration,
        )

        evidence_strength = _strength(
            evidence_movement,
            evidence_velocity,
            evidence_acceleration,
        )

        if selected:
            exclusion_reason = "SELECTED"
        else:
            exclusion_reason = (
                "SHORTLIST_LIMIT"
                if index > maximum_selected
                else "SELECTION_MISMATCH"
            )

        audit_candidates.append({
            "Trading Symbol": symbol,
            "B1 Selected": selected,
            "B1 Selection Rank": selected_order.get(symbol),
            "Audit Eligible Rank": index,
            "Category": candidate.get("Category"),
            "Lifecycle State": candidate.get("Lifecycle State"),
            "Selection Priority": candidate.get(
                "Selection Priority"
            ),
            "Selection Age": candidate.get(
                "Selection Age"
            ),
            "Ranking Score": _number(
                candidate.get("Ranking Score")
            ),
            "Recent Movement %": evidence_movement,
            "Velocity %/sec": evidence_velocity,
            "Acceleration %/sec2": evidence_acceleration,
            "Current Movement %": current_movement,
            "Current Velocity %/sec": current_velocity,
            "Current Acceleration %/sec2":
                current_acceleration,
            "Evidence Strength Score":
                evidence_strength,
            "Current Strength Score":
                current_strength,
            "Current vs Evidence Delta":
                current_strength - evidence_strength,
            "Observations Since Evidence":
                candidate.get(
                    "Observations Since Evidence",
                    0,
                ),
            "Exclusion Reason": exclusion_reason,
            "Strong Unselected":
                (
                    not selected
                    and current_movement > 20.0
                    and current_velocity > 0.0
                ),
            "Live Order": False,
            "Paper Trade": False,
        })

    strong_unselected = [
        item
        for item in audit_candidates
        if item["Strong Unselected"]
    ]

    selected_current_strength = [
        item["Current Strength Score"]
        for item in audit_candidates
        if item["B1 Selected"]
    ]

    strongest_selected = (
        max(selected_current_strength)
        if selected_current_strength
        else 0.0
    )

    stronger_unselected_than_selected = [
        item
        for item in strong_unselected
        if item["Current Strength Score"]
        > strongest_selected
    ]

    return {
        "Status":
            "B3_B1_SELECTION_AUDIT_COMPLETE",
        "Source Candidate Count":
            len(source_candidates),
        "Eligible Candidate Count":
            len(eligible),
        "Selected Candidate Count":
            len(selected_candidates),
        "Maximum Selected Candidates":
            maximum_selected,
        "Strong Unselected Count":
            len(strong_unselected),
        "Unselected Stronger Than Strongest Selected":
            len(stronger_unselected_than_selected),
        "Potential Shortlist Bottleneck":
            len(stronger_unselected_than_selected) > 0,
        "Candidates":
            audit_candidates,
        "Ineligible Candidates":
            rejected,
        "Live Order": False,
        "Paper Trade": False,
    }


def print_b1_selection_audit(
    result: Dict[str, Any],
    limit: int = 20,
) -> None:
    print()
    print("=" * 150)
    print("V21.2.22-B.3 B.1 SELECTION AUDIT")
    print("=" * 150)

    print("Status:", result.get("Status"))
    print(
        "Source Candidates:",
        result.get("Source Candidate Count", 0),
    )
    print(
        "Eligible Candidates:",
        result.get("Eligible Candidate Count", 0),
    )
    print(
        "Selected Candidates:",
        result.get("Selected Candidate Count", 0),
    )
    print(
        "Strong Unselected:",
        result.get("Strong Unselected Count", 0),
    )
    print(
        "Unselected Stronger Than Strongest Selected:",
        result.get(
            "Unselected Stronger Than Strongest Selected",
            0,
        ),
    )
    print(
        "Potential Shortlist Bottleneck:",
        result.get(
            "Potential Shortlist Bottleneck",
            False,
        ),
    )
    print(
        "Safety: LIVE_ORDER=False | PAPER_TRADE=False"
    )

    candidates = result.get("Candidates", [])

    if not candidates:
        print("No eligible candidates available for audit.")
        return

    print()
    print(
        "ELIGIBLE RANK | B1 | SYMBOL"
        " | CATEGORY | AGE | SCORE"
        " | CURRENT MOVE | CURRENT VELOCITY"
        " | CURRENT ACCELERATION"
        " | REASON | STRONG"
    )
    print("-" * 150)

    for item in candidates[:limit]:
        print(
            f"{item['Audit Eligible Rank']:>13} | "
            f"{'YES' if item['B1 Selected'] else 'NO':>2} | "
            f"{str(item['Trading Symbol']):<22} | "
            f"{str(item['Category']):<18} | "
            f"{item['Selection Age']:>3.0f} | "
            f"{item['Ranking Score']:>8.4f} | "
            f"{item['Current Movement %']:>11.2f} | "
            f"{item['Current Velocity %/sec']:>14.4f} | "
            f"{item['Current Acceleration %/sec2']:>18.4f} | "
            f"{item['Exclusion Reason']:<18} | "
            f"{'YES' if item['Strong Unselected'] else 'NO'}"
        )

def print_discovery_diagnostic(
    result: Dict[str, Any],
    limit: int = 15,
) -> None:

    print()
    print("=" * 150)
    print("V21.2.22-B.3 CANDIDATE DISCOVERY DIAGNOSTIC")
    print("=" * 150)

    print("Status:", result.get("Status"))
    print("Candidate Count:", result.get("Candidate Count", 0))
    print("Diagnostic Limit:", limit)
    print("Safety: LIVE_ORDER=False | PAPER_TRADE=False")

    candidates = result.get("Candidates", [])

    if not candidates:
        print("No candidates available for diagnostic.")
        return

    print()
    print(
        "DRANK | SYMBOL"
        " | CATEGORY"
        " | EVIDENCE AGE"
        " | EVIDENCE MOVE"
        " | CURRENT MOVE"
        " | EVIDENCE SCORE"
        " | CURRENT SCORE"
        " | SCORE DELTA"
        " | B2 RANK"
    )

    print("-" * 150)

    for item in candidates[:limit]:

        print(
            f"{item['Diagnostic Rank']:>5} | "
            f"{str(item['Trading Symbol']):<22} | "
            f"{str(item['Category']):<18} | "
            f"{item['Observations Since Evidence']:>11} | "
            f"{item['Evidence Movement %']:>12.2f} | "
            f"{item['Current Movement %']:>11.2f} | "
            f"{item['Evidence Ranking Score']:>14.4f} | "
            f"{item['Current Strength Score']:>13.4f} | "
            f"{item['Current vs Evidence Delta']:>10.4f} | "
            f"{str(item['Existing B.2 Rank']):>6}"
        )

    print()
    print(
        "Interpretation:"
    )
    print(
        "  Evidence Score = the strength currently used by B.1 ranking."
    )
    print(
        "  Current Score  = strength from the latest observation."
    )
    print(
        "  Positive Score Delta means the candidate is stronger NOW"
        " than the evidence snapshot used for ranking."
    )
    print(
        "  This diagnostic does not change B.1 selection."
    )


def analyze_discovery_bottleneck(
    result: Dict[str, Any],
) -> Dict[str, Any]:

    candidates = result.get("Candidates", [])

    if not isinstance(candidates, list):
        return {
            "Status": "INVALID_DIAGNOSTIC_RESULT",
        }

    positive_delta = [
        item
        for item in candidates
        if _number(
            item.get("Current vs Evidence Delta")
        ) > 0
    ]

    strong_current = [
        item
        for item in candidates
        if _number(
            item.get("Current Movement %")
        ) > 20.0
    ]

    return {
        "Status":
            "B3_BOTTLENECK_ANALYSIS_COMPLETE",

        "Candidate Count":
            len(candidates),

        "Candidates Stronger Now Than Evidence":
            len(positive_delta),

        "Candidates With Current Movement > 20%":
            len(strong_current),

        "Potential Evidence Staleness":
            len(positive_delta) > 0,

        "Potential Shortlist Bottleneck":
            len(candidates) > 3,
    }


if __name__ == "__main__":
    print(
        "V21.2.22-B.3 is a diagnostic module."
    )
    print(
        "Import build_discovery_diagnostic() after B.2"
        " to inspect candidate-selection pressure."
    )
