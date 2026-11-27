"""
JKJ AI Trader
NIFTY Option Contract Selector — Stage 1

Purpose:
Select a small set of NIFTY option contracts around
the current NIFTY spot price.

This stage does NOT:
- collect live option prices
- calculate momentum
- calculate opportunity scores
- make BUY/SELL decisions
- place orders
- modify main.py
"""

import math

def select_nearby_contracts(
    instruments,
    nifty_spot,
    expiry,
    contracts_per_side=2,
):
    """
    Select nearby CE and PE contracts around NIFTY spot.

    Parameters
    ----------
    instruments : list
        Zerodha NFO instrument records.

    nifty_spot : float
        Current NIFTY spot price.

    expiry : str or date
        Required option expiry. Accepts a YYYY-MM-DD string
        or a Python date object from Zerodha.

    contracts_per_side : int
        Number of CE and PE contracts to select.

    Returns
    -------
    dict
        Selection result.
    """

    if not isinstance(instruments, list):
        return {
            "Status": "REJECTED",
            "Reason": "Instruments must be a list.",
        }

    if isinstance(nifty_spot, bool) or not isinstance(nifty_spot, (int, float)):
        return {
            "Status": "REJECTED",
            "Reason": "NIFTY spot must be numeric.",
        }

    if not math.isfinite(nifty_spot):
        return {
            "Status": "REJECTED",
            "Reason": "NIFTY spot must be finite.",
        }

    if nifty_spot <= 0:
        return {
            "Status": "REJECTED",
            "Reason": "NIFTY spot must be greater than zero.",
        }

    if expiry is None:
        return {
        "Status": "REJECTED",
        "Reason": "Expiry is required.",
    }

    if isinstance(contracts_per_side, bool) or not isinstance(contracts_per_side, int):
        return {
            "Status": "REJECTED",
            "Reason": "Contracts per side must be an integer.",
        }

    if contracts_per_side <= 0:
        return {
            "Status": "REJECTED",
            "Reason": "Contracts per side must be greater than zero.",
        }

    expiry_options = [
        item
        for item in instruments
        if isinstance(item, dict)
        and item.get("name") == "NIFTY"
        and str(item.get("expiry")) == str(expiry)
        and item.get("instrument_type") in ("CE", "PE")
    ]

    if not expiry_options:
        return {
            "Status": "REJECTED",
            "Reason": "No NIFTY option contracts found for the selected expiry.",
        }

    seen_symbols = set()
    seen_tokens = set()

    for item in expiry_options:
        strike = item.get("strike")
        symbol = item.get("tradingsymbol")
        token = item.get("instrument_token")

        if (
            isinstance(strike, bool)
            or not isinstance(strike, (int, float))
            or not math.isfinite(strike)
            or strike <= 0
        ):
            return {
                "Status": "REJECTED",
                "Reason": "Option strike must be a finite positive number.",
            }

        if not isinstance(symbol, str) or not symbol.strip():
            return {
                "Status": "REJECTED",
                "Reason": "Option trading symbol is missing or invalid.",
            }

        if isinstance(token, bool) or not isinstance(token, int) or token <= 0:
            return {
                "Status": "REJECTED",
                "Reason": "Option instrument token is missing or invalid.",
            }

        if symbol in seen_symbols or token in seen_tokens:
            return {
                "Status": "REJECTED",
                "Reason": "Duplicate option contract identity detected.",
            }

        seen_symbols.add(symbol)
        seen_tokens.add(token)

    ce_contracts = [
        item
        for item in expiry_options
        if item.get("instrument_type") == "CE"
    ]

    pe_contracts = [
        item
        for item in expiry_options
        if item.get("instrument_type") == "PE"
    ]

    ce_contracts.sort(
        key=lambda item: abs(
            item.get("strike") - nifty_spot
        )
    )

    pe_contracts.sort(
        key=lambda item: abs(
            item.get("strike") - nifty_spot
        )
    )

    if (
        len(ce_contracts) < contracts_per_side
        or len(pe_contracts) < contracts_per_side
    ):
        return {
            "Status": "REJECTED",
            "Reason": "Insufficient valid CE or PE contracts for the requested selection.",
        }

    selected_ce = ce_contracts[
        :contracts_per_side
    ]

    selected_pe = pe_contracts[
        :contracts_per_side
    ]

    selected_contracts = (
        selected_ce + selected_pe
    )

    if len(selected_contracts) == 0:
        return {
            "Status": "REJECTED",
            "Reason": "No contracts could be selected.",
        }

    return {
        "Status": "SELECTED",
        "NIFTY Spot": nifty_spot,
        "Expiry": expiry,
        "Contracts Per Side": contracts_per_side,
        "Contracts": selected_contracts,
    }