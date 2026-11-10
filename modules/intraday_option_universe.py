"""
JKJ AI Trader
Intraday Option Universe Engine V1

Wisdom Before Wealth.

Purpose:
    Build a small, focused NIFTY option universe around
    the current ATM strike.

This engine does NOT:
    - fetch live prices
    - connect to Zerodha
    - place orders
    - make BUY decisions
    - calculate momentum

It only identifies which option contracts should be
examined by the next stage.

Initial universe:
    ATM - 2 strikes
    ATM - 1 strike
    ATM
    ATM + 1 strike
    ATM + 2 strikes

Both:
    CE
    PE
"""


def calculate_atm_strike(
    spot_price,
    strike_step
):
    """
    Calculate the nearest ATM strike.
    """

    try:
        spot_price = float(spot_price)
        strike_step = float(strike_step)

    except (TypeError, ValueError):

        raise ValueError(
            "Spot price and strike step must be numeric."
        )

    if spot_price <= 0:
        raise ValueError(
            "Spot price must be greater than zero."
        )

    if strike_step <= 0:
        raise ValueError(
            "Strike step must be greater than zero."
        )

    atm_strike = round(
        spot_price / strike_step
    ) * strike_step

    return int(atm_strike)


def build_option_universe(
    underlying,
    spot_price,
    strike_step,
    expiry,
    strikes_each_side=2,
    exchange=None
):
    """
    Build an option universe for a specified index.

    This function is data-source independent. The caller must
    supply the correct spot, strike interval and expiry.
    """

    reasons = []
    warnings = []

    if not isinstance(underlying, str) or not underlying.strip():
        return {
            "Status": "INVALID",
            "Underlying": underlying,
            "Spot Price": spot_price,
            "ATM Strike": None,
            "Strike Step": strike_step,
            "Expiry": expiry,
            "Candidates": [],
            "Candidate Count": 0,
            "Reasons": ["A valid underlying name is required."],
            "Warnings": []
        }

    underlying = underlying.strip().upper()

    try:
        spot_price = float(spot_price)
        strike_step = float(strike_step)
        strikes_each_side = int(strikes_each_side)
    except (TypeError, ValueError):
        return {
            "Status": "INVALID",
            "Underlying": underlying,
            "Spot Price": spot_price,
            "ATM Strike": None,
            "Strike Step": strike_step,
            "Expiry": expiry,
            "Candidates": [],
            "Candidate Count": 0,
            "Reasons": ["Invalid numeric input."],
            "Warnings": []
        }

    if not isinstance(exchange, str) or not exchange.strip():
        reason = "Exchange is mandatory. Specify NFO or BFO."
    else:
        exchange = exchange.strip().upper()

        expected_exchanges = {
            "NIFTY": "NFO",
            "BANKNIFTY": "NFO",
            "SENSEX": "BFO",
        }

        if exchange not in ("NFO", "BFO"):
            reason = "Exchange must be NFO or BFO."
        elif underlying not in expected_exchanges:
            reason = f"Unsupported underlying: {underlying}."
        elif exchange != expected_exchanges[underlying]:
            reason = (
                f"{underlying} requires "
                f"{expected_exchanges[underlying]}, not {exchange}."
            )
        else:
            reason = None

    if reason is None:
        if spot_price <= 0:
            reason = "Spot price must be greater than zero."
        elif strike_step <= 0:
            reason = "Strike step must be greater than zero."
        elif not expiry:
            reason = "Expiry is required."
        elif strikes_each_side < 0:
            reason = "Strikes each side cannot be negative."

    if reason:
        return {
            "Status": "INVALID",
            "Underlying": underlying,
            "Spot Price": spot_price,
            "ATM Strike": None,
            "Strike Step": strike_step,
            "Expiry": expiry,
            "Candidates": [],
            "Candidate Count": 0,
            "Reasons": [reason],
            "Warnings": []
        }

    atm_strike = calculate_atm_strike(
        spot_price,
        strike_step
    )

    reasons.append(
        f"{underlying} spot {spot_price:.2f} mapped "
        f"to ATM strike {atm_strike}."
    )

    strikes = [
        int(atm_strike + (offset * strike_step))
        for offset in range(
            -strikes_each_side,
            strikes_each_side + 1
        )
    ]

    candidates = []

    for strike in strikes:
        for option_type in ("CE", "PE"):
            candidates.append({
                "Underlying": underlying,
                "Expiry": expiry,
                "Strike": strike,
                "Option Type": option_type,
                "Distance From ATM": strike - atm_strike
            })

            if exchange is not None:
                candidates[-1]["Exchange"] = exchange

    reasons.append(
        f"Universe contains {len(strikes)} strikes and "
        f"{len(candidates)} option contracts."
    )

    warnings.append(
        "Contracts are candidates only. Liquidity, spread, "
        "momentum and cost checks must be performed before entry."
    )

    return {
        "Status": "READY",
        "Underlying": underlying,
        "Spot Price": spot_price,
        "ATM Strike": atm_strike,
        "Strike Step": strike_step,
        "Expiry": expiry,
        "Exchange": exchange,
        "Strikes": strikes,
        "Candidates": candidates,
        "Candidate Count": len(candidates),
        "Reasons": reasons,
        "Warnings": warnings
    }


def build_nifty_option_universe(
    spot_price,
    strike_step,
    expiry,
    strikes_each_side=2
):
    """Backward-compatible NIFTY universe builder."""

    return build_option_universe(
        underlying="NIFTY",
        spot_price=spot_price,
        strike_step=strike_step,
        expiry=expiry,
        strikes_each_side=strikes_each_side,
        exchange="NFO"
    )
