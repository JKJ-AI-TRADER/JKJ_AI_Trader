"""Fail-closed NIFTY-only entry filter for the V21.2.22-B pipeline."""

from copy import deepcopy
from typing import Any, Dict

from modules.nifty_option_contract_identity import (
    normalise_contract_identity,
)


LIVE_ORDER = False
PAPER_TRADE = False


def filter_nifty_entry_candidates(
    refresh_result: Dict[str, Any],
    qualification_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Retain only B-v2 candidates with an exact seven-field identity
    match in V21.2.20 qualification and NIFTY/NFO classification.

    Original inputs and ranking records are never modified.
    """

    def rejected(reason):
        return {
            "Status": "NIFTY_ENTRY_FILTER_REJECTED",
            "Reason": reason,
            "NIFTY Candidates": [],
            "Excluded Candidates": [],
            "Rejected Candidates": [],
            "Live Order": False,
            "Paper Trade": False,
        }

    if not isinstance(refresh_result, dict):
        return rejected("B-v2 refresh result is invalid.")

    if refresh_result.get("Status") != (
        "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE"
    ):
        return rejected("B-v2 refresh is not complete.")

    if (
        refresh_result.get("Live Order") is not False
        or refresh_result.get("Paper Trade") is not False
    ):
        return rejected("B-v2 safety flags are invalid.")

    if not isinstance(qualification_result, dict):
        return rejected("V21.2.20 qualification result is invalid.")

    if qualification_result.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return rejected("V21.2.20 qualification is not complete.")

    if (
        qualification_result.get("Live Order") is not False
        or qualification_result.get("Paper Trade") is not False
    ):
        return rejected("Qualification safety flags are invalid.")

    candidates = refresh_result.get("Candidates")
    qualified = qualification_result.get("Qualified Candidates")

    if not isinstance(candidates, list):
        return rejected("B-v2 Candidates must be a list.")

    if not isinstance(qualified, list):
        return rejected("Qualified Candidates must be a list.")

    qualified_by_identity = {}

    for item in qualified:
        if not isinstance(item, dict):
            return rejected("Qualified candidate record is invalid.")

        identity, error = normalise_contract_identity(item)

        if error:
            return rejected(
                f"Qualified candidate identity is invalid: {error}"
            )

        if identity in qualified_by_identity:
            return rejected("Duplicate qualified contract identity.")

        qualified_by_identity[identity] = item

    accepted = []
    excluded = []
    rejected_candidates = []
    seen_identities = set()

    for item in candidates:
        if not isinstance(item, dict):
            rejected_candidates.append({
                "Reason": "B-v2 candidate record is not a dictionary.",
            })
            continue

        symbol = item.get("Trading Symbol")
        identity, error = normalise_contract_identity(item)

        if error:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": f"Candidate identity invalid: {error}",
            })
            continue

        if identity in seen_identities:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": "Duplicate B-v2 contract identity.",
            })
            continue

        seen_identities.add(identity)

        if identity[1] != "NIFTY" or identity[2] != "NFO":
            excluded.append({
                "Trading Symbol": symbol,
                "Underlying": identity[1],
                "Exchange": identity[2],
                "Reason": "Outside the NIFTY/NFO entry pipeline.",
            })
            continue

        if identity not in qualified_by_identity:
            rejected_candidates.append({
                "Trading Symbol": symbol,
                "Reason": (
                    "No exact seven-field V21.2.20 qualification match."
                ),
            })
            continue

        accepted.append(deepcopy(item))

    filtered_refresh = deepcopy(refresh_result)
    filtered_refresh["Candidates"] = accepted
    filtered_refresh["Candidate Count"] = len(accepted)

    category_counts = {}
    for item in accepted:
        category = item.get("Category")
        if isinstance(category, str):
            category_counts[category] = (
                category_counts.get(category, 0) + 1
            )

    filtered_refresh["Category Counts"] = category_counts

    return {
        "Status": "NIFTY_ENTRY_FILTER_COMPLETE",
        "Original Candidate Count": len(candidates),
        "NIFTY Candidate Count": len(accepted),
        "Excluded Other-Index Count": len(excluded),
        "Rejected Candidate Count": len(rejected_candidates),
        "NIFTY Candidates": deepcopy(accepted),
        "Excluded Candidates": excluded,
        "Rejected Candidates": rejected_candidates,
        "Filtered Refresh Result": filtered_refresh,
        "Live Order": False,
        "Paper Trade": False,
    }
