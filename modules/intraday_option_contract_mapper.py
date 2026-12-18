"""
JKJ AI Trader
Intraday Option Contract Mapper V3

Purpose:
Map logical option candidates to exact Zerodha broker contracts.

Supported indices:
- NIFTY   -> NFO
- BANKNIFTY -> NFO
- SENSEX  -> BFO

Safety:
- Read-only mapping.
- No quote fetching.
- No BUY/SELL decisions.
- No paper-trade initiation.
- No live order placement.
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation


EXPECTED_EXCHANGES = {
    "NIFTY": "NFO",
    "BANKNIFTY": "NFO",
    "FINNIFTY": "NFO",
    "SENSEX": "BFO",
}


def _result(status, matched=None, unmatched=None, reasons=None):
    matched = matched or []
    unmatched = unmatched or []

    return {
        "Status": status,
        "Matched Contracts": matched,
        "Unmatched Candidates": unmatched,
        "Matched Count": len(matched),
        "Unmatched Count": len(unmatched),
        "Reasons": reasons or [],
    }


def _normalize_expiry(value):
    """Normalize supported expiry representations to YYYY-MM-DD."""

    if isinstance(value, datetime):
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    if not isinstance(value, str):
        return None

    value = value.strip()

    if not value:
        return None

    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        pass

    for fmt in ("%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue

    return None


def _normalize_strike(value):
    try:
        strike = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if not strike.is_finite() or strike <= 0:
        return None

    return strike


def _positive_integer(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if not number.is_finite() or number <= 0:
        return None

    if number != number.to_integral_value():
        return None

    return int(number)


def map_option_contracts(candidates, instrument_records):
    """
    Safely map NIFTY, BANKNIFTY and SENSEX candidates
    to exact broker contracts.
    """

    if not isinstance(candidates, list):
        return _result(
            "INVALID",
            reasons=["Candidates must be a list."]
        )

    if not isinstance(instrument_records, list):
        return _result(
            "INVALID",
            reasons=["Instrument records must be a list."]
        )

    matched = []
    unmatched = []
    reasons = []

    seen_candidates = set()
    ambiguous = False

    for candidate in candidates:

        if not isinstance(candidate, dict):
            unmatched.append(candidate)
            reasons.append("Invalid candidate structure.")
            continue

        underlying = candidate.get("Underlying")

        if not isinstance(underlying, str) or not underlying.strip():
            unmatched.append(candidate)
            reasons.append("Invalid underlying.")
            continue

        underlying = underlying.strip().upper()

        if underlying not in EXPECTED_EXCHANGES:
            unmatched.append(candidate)
            reasons.append(
                f"Unsupported underlying: {underlying}."
            )
            continue

        expected_exchange = EXPECTED_EXCHANGES[underlying]

        exchange = candidate.get("Exchange")

        if not isinstance(exchange, str):
            unmatched.append(candidate)
            reasons.append("Explicit exchange is mandatory.")
            continue

        exchange = exchange.strip().upper()

        if exchange != expected_exchange:
            unmatched.append(candidate)
            reasons.append(
                f"{underlying} requires {expected_exchange}; "
                f"received {exchange}."
            )
            continue

        expiry = _normalize_expiry(candidate.get("Expiry"))

        if expiry is None:
            unmatched.append(candidate)
            reasons.append("Invalid or unsupported candidate expiry.")
            continue

        option_type = candidate.get("Option Type")

        if not isinstance(option_type, str):
            unmatched.append(candidate)
            reasons.append("Invalid option type.")
            continue

        option_type = option_type.strip().upper()

        if option_type not in ("CE", "PE"):
            unmatched.append(candidate)
            reasons.append("Option type must be CE or PE.")
            continue

        strike = _normalize_strike(candidate.get("Strike"))

        if strike is None:
            unmatched.append(candidate)
            reasons.append("Invalid candidate strike.")
            continue

        candidate_key = (
            underlying,
            expiry,
            strike,
            option_type,
            exchange,
        )

        if candidate_key in seen_candidates:
            unmatched.append(candidate)
            reasons.append(
                f"Duplicate logical candidate rejected: "
                f"{underlying} {expiry} {strike} {option_type}."
            )
            continue

        seen_candidates.add(candidate_key)

        matches = []

        for instrument in instrument_records:

            if not isinstance(instrument, dict):
                continue

            instrument_name = instrument.get("name")
            instrument_exchange = instrument.get("exchange")

            if not isinstance(instrument_name, str):
                continue

            if not isinstance(instrument_exchange, str):
                continue

            record_name = instrument_name.strip().upper()
            record_exchange = instrument_exchange.strip().upper()

            if (
                record_name != underlying
                or record_exchange != exchange
            ):
                continue

            record_expiry = _normalize_expiry(
                instrument.get("expiry")
            )

            if record_expiry != expiry:
                continue

            record_type = instrument.get("instrument_type")

            if (
                not isinstance(record_type, str)
                or record_type.strip().upper() != option_type
            ):
                continue

            record_strike = _normalize_strike(
                instrument.get("strike")
            )

            if record_strike != strike:
                continue

            matches.append(instrument)

        if len(matches) == 0:
            unmatched.append(candidate)
            reasons.append(
                f"No exact broker contract found for "
                f"{underlying} {expiry} {strike} "
                f"{option_type} {exchange}."
            )
            continue

        if len(matches) > 1:
            unmatched.append(candidate)
            ambiguous = True
            reasons.append(
                f"Ambiguous contract: {len(matches)} matching "
                f"broker records for {underlying} {expiry} "
                f"{strike} {option_type}."
            )
            continue

        instrument = matches[0]

        symbol = instrument.get("tradingsymbol")
        token = _positive_integer(
            instrument.get("instrument_token")
        )
        lot_size = _positive_integer(
            instrument.get("lot_size")
        )

        valid_symbol = (
            isinstance(symbol, str)
            and symbol.strip().upper().startswith(underlying)
            and symbol.strip().upper().endswith(option_type)
        )

        if not valid_symbol or token is None or lot_size is None:
            unmatched.append(candidate)
            reasons.append(
                "Incomplete or inconsistent broker record: "
                "valid trading symbol, positive integer token "
                "and positive integer lot size are mandatory."
            )
            continue

        matched.append({
            "Underlying": underlying,
            "Expiry": expiry,
            "Strike": float(strike),
            "Option Type": option_type,
            "Trading Symbol": symbol.strip(),
            "Instrument Token": token,
            "Lot Size": lot_size,
            "Exchange": exchange,
        })

    if ambiguous:
        status = "AMBIGUOUS"
    elif not matched:
        status = "NO MATCH"
    elif unmatched:
        status = "PARTIAL MATCH"
    else:
        status = "READY"

    reasons.insert(
        0,
        "V3 exact broker contract mapping completed. "
        "Read-only operation. No orders or paper trades initiated."
    )

    return _result(status, matched, unmatched, reasons)


def map_nifty_option_contracts(candidates, instrument_records):
    """
    Backward-compatible NIFTY-only interface.

    Uses the V3 generic mapper internally.
    """

    if not isinstance(candidates, list):
        return _result(
            "INVALID",
            reasons=["Candidates must be a list."]
        )

    if not isinstance(instrument_records, list):
        return _result(
            "INVALID",
            reasons=["Instrument records must be a list."]
        )

    normalized_candidates = []

    for candidate in candidates:

        if not isinstance(candidate, dict):
            normalized_candidates.append(candidate)
            continue

        underlying = candidate.get("Underlying")

        if (
            not isinstance(underlying, str)
            or underlying.strip().upper() != "NIFTY"
        ):
            normalized_candidates.append(candidate)
            continue

        normalized = dict(candidate)
        normalized["Exchange"] = "NFO"
        normalized_candidates.append(normalized)

    return map_option_contracts(
        normalized_candidates,
        instrument_records
    )
