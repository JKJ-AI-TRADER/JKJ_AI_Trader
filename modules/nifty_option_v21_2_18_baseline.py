"""
JKJ AI TRADER
V21.2.18 - NIFTY Option 9:15 AM Baseline

Purpose:
    Capture and maintain the market-open baseline for the
    current NIFTY option universe.

Design:
    - Observation only.
    - No trading decisions.
    - No live orders.
    - No paper trades.

The baseline allows later analysis of:

    Current Price vs 9:15 Price
    Current Price vs Previous Close
    Recent movement vs Current Price
"""

from __future__ import annotations

from datetime import datetime, time
import math
from zoneinfo import ZoneInfo
from typing import Any, Dict, List, Optional


BASELINE_TIME = "09:15"

BASELINE_CAPTURE_START = time(9, 15, 0)
BASELINE_CAPTURE_END = time(9, 16, 0)


def _get_nifty_spot(kite, diagnostic=None) -> Optional[float]:
    """Get current NIFTY spot price and optionally record lookup failures."""

    try:
        data = kite.ltp("NSE:NIFTY 50")
        item = data.get("NSE:NIFTY 50", {})

        if item.get("last_price") is not None:
            return float(item["last_price"])

        if isinstance(diagnostic, dict):
            diagnostic["Reason"] = (
                "NIFTY spot response did not contain a last_price."
            )

    except Exception as exc:
        if isinstance(diagnostic, dict):
            diagnostic["Reason"] = (
                f"{type(exc).__name__}: {exc}"
            )

    return None


def _get_current_expiry(
    instruments: List[Dict[str, Any]]
):
    """Return the nearest available NIFTY option expiry."""

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    expiries = sorted(
        {
            item.get("expiry")
            for item in instruments
            if item.get("name") == "NIFTY"
            and item.get("instrument_type") in ("CE", "PE")
            and item.get("expiry") is not None
            and item.get("expiry") >= today
        }
    )

    return expiries[0] if expiries else None


def _build_option_universe(
    instruments: List[Dict[str, Any]],
    nifty_spot: float,
    strikes_each_side: int = 10,
):
    """
    Build the same nearby-strike universe used by V21.2.18.
    """

    expiry = _get_current_expiry(instruments)

    if expiry is None:
        return None, []

    option_rows = [
        item
        for item in instruments
        if item.get("name") == "NIFTY"
        and item.get("expiry") == expiry
        and item.get("instrument_type") in ("CE", "PE")
    ]

    strikes = sorted(
        {
            float(item["strike"])
            for item in option_rows
            if item.get("strike") is not None
        }
    )

    if not strikes:
        return expiry, []

    atm_index = min(
        range(len(strikes)),
        key=lambda i: abs(strikes[i] - nifty_spot),
    )

    low = max(
        0,
        atm_index - strikes_each_side,
    )

    high = min(
        len(strikes),
        atm_index + strikes_each_side + 1,
    )

    selected_strikes = set(
        strikes[low:high]
    )

    universe = [
        item
        for item in option_rows
        if float(item.get("strike", 0))
        in selected_strikes
    ]

    universe.sort(
        key=lambda item: (
            float(item.get("strike", 0)),
            item.get("instrument_type", ""),
        )
    )

    return expiry, universe


def _get_previous_close(
    quote_item: Dict[str, Any]
) -> Optional[float]:

    ohlc = quote_item.get("ohlc") or {}

    close = ohlc.get("close")

    if close is None:
        return None

    try:
        return float(close)
    except Exception:
        return None


def capture_915_baseline(
    kite,
    strikes_each_side: int = 10,
    instruments=None,
) -> Dict[str, Any]:
    """
    Capture the current option prices as the genuine 9:15 baseline.

    Capture is permitted only during the controlled 09:15:00-09:16:00
    market-open window.
    """

    now = datetime.now(ZoneInfo("Asia/Kolkata"))

    if not (
        BASELINE_CAPTURE_START
        <= now.time()
        <= BASELINE_CAPTURE_END
    ):
        return {
            "Status": "BASELINE_CAPTURE_OUTSIDE_WINDOW",
            "Baseline Time": BASELINE_TIME,
            "Captured At": now.isoformat(timespec="seconds"),
            "Reason": (
                "Genuine 09:15 baseline can only be captured "
                "between 09:15:00 and 09:16:00."
            ),
            "Live Order": False,
            "Paper Trade": False,
        }


    if instruments is None:
        try:
            instruments = kite.instruments("NFO")
        except Exception as exc:
            return {
                "Status": "BASELINE_INSTRUMENTS_UNAVAILABLE",
                "Reason": (
                    "Failed to retrieve NFO instruments: "
                    f"{type(exc).__name__}"
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

    if not isinstance(instruments, list) or not instruments:
        return {
            "Status": "BASELINE_INSTRUMENTS_UNAVAILABLE",
            "Reason": "NFO instrument metadata is missing or invalid.",
            "Live Order": False,
            "Paper Trade": False,
        }

    spot_diagnostic = {}
    nifty_spot = _get_nifty_spot(kite, diagnostic=spot_diagnostic)

    # Allow one bounded retry after a failed spot lookup, but only when
    # enough time remains for the request before the protected window ends.
    if nifty_spot is None:
        retry_at = datetime.now(ZoneInfo("Asia/Kolkata"))
        # Calculate from the real timestamp's clock fields. This also
        # works with the datetime.now() mocks used by offline tests.
        deadline_seconds = (
            BASELINE_CAPTURE_END.hour * 3600
            + BASELINE_CAPTURE_END.minute * 60
            + BASELINE_CAPTURE_END.second
        )
        current_seconds = (
            retry_at.hour * 3600
            + retry_at.minute * 60
            + retry_at.second
            + retry_at.microsecond / 1_000_000
        )
        seconds_remaining = deadline_seconds - current_seconds

        # Reserve time for the retry and a subsequent option-quote request.
        if seconds_remaining >= 16:
            retry_diagnostic = {}
            nifty_spot = _get_nifty_spot(
                kite,
                diagnostic=retry_diagnostic,
            )
            if nifty_spot is None:
                spot_diagnostic.update(retry_diagnostic)
        else:
            spot_diagnostic["Reason"] = (
                f"{spot_diagnostic.get('Reason', 'NIFTY spot lookup failed')} "
                "Retry skipped because fewer than 16 seconds remain in "
                "the protected capture window."
            )

    if nifty_spot is None:
        return {
            "Status": "NIFTY_SPOT_UNAVAILABLE",
            "Reason": spot_diagnostic.get(
                "Reason", "NIFTY spot lookup returned no usable price."
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    expiry, universe = _build_option_universe(
        instruments,
        nifty_spot,
        strikes_each_side,
    )


    if not universe:
        return {
            "Status": "OPTION_UNIVERSE_UNAVAILABLE",
            "NIFTY Spot": nifty_spot,
            "Expiry": expiry,
            "Live Order": False,
            "Paper Trade": False,
        }

    symbols = [
        f"NFO:{item['tradingsymbol']}"
        for item in universe
        if item.get("tradingsymbol")
    ]

    try:
        quote_data = kite.quote(symbols)
    except Exception as exc:
        return {
            "Status": "BASELINE_OPTION_QUOTES_UNAVAILABLE",
            "Reason": f"Failed to retrieve option quotes: {type(exc).__name__}",
            "Live Order": False,
            "Paper Trade": False,
        }

    captured_at = datetime.now(ZoneInfo("Asia/Kolkata"))

    # Reject a quote response that finishes outside the protected window.
    # Never label a late snapshot as a genuine 09:15 baseline.
    if not (
        BASELINE_CAPTURE_START
        <= captured_at.time()
        <= BASELINE_CAPTURE_END
    ):
        return {
            "Status": "BASELINE_CAPTURE_OUTSIDE_WINDOW",
            "Baseline Time": BASELINE_TIME,
            "Captured At": captured_at.isoformat(timespec="seconds"),
            "Reason": (
                "Quote retrieval completed outside the protected "
                "09:15:00–09:16:00 IST capture window."
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    baseline = []

    for instrument in universe:

        symbol = instrument.get("tradingsymbol")

        if not symbol:
            continue

        quote_item = quote_data.get(
            f"NFO:{symbol}"
        )

        if not quote_item:
            continue

        current_price = quote_item.get("last_price")

        # Reject invalid prices instead of storing misleading baseline data.
        if (
            isinstance(current_price, bool)
            or not isinstance(current_price, (int, float))
            or not math.isfinite(current_price)
            or current_price <= 0
        ):
            continue

        previous_close = _get_previous_close(quote_item)
        if previous_close is not None and (
            not math.isfinite(previous_close) or previous_close <= 0
        ):
            previous_close = None

        baseline.append(
            {
                "Trading Symbol": symbol,
                "Option Type": instrument.get(
                    "instrument_type"
                ),
                "Strike": float(
                    instrument.get("strike", 0)
                ),
                "Expiry": instrument.get(
                    "expiry"
                ),
                "Baseline Time": BASELINE_TIME,
                "Captured At": captured_at.isoformat(
                    timespec="seconds"
                ),
                "9:15 Price": float(
                    current_price
                ),
                "Previous Close": previous_close,
            }
        )

    # A capture with no valid option records is not a successful baseline.
    if not baseline:
        return {
            "Status": "BASELINE_CAPTURE_INCOMPLETE",
            "Baseline Time": BASELINE_TIME,
            "Captured At": captured_at.isoformat(timespec="seconds"),
            "Reason": "No valid option quote records were collected.",
            "NIFTY Spot": nifty_spot,
            "Expiry": expiry,
            "Universe Count": len(universe),
            "Baseline Count": 0,
            "Live Order": False,
            "Paper Trade": False,
        }

    return {
        "Status": "BASELINE_CAPTURE_COMPLETE",
        "Baseline Type": "GENUINE_915",
        "Baseline Time": BASELINE_TIME,
        "Captured At": captured_at.isoformat(
            timespec="seconds"
        ),
        "NIFTY Spot": nifty_spot,
        "Expiry": expiry,
        "Universe Count": len(universe),
        "Baseline Count": len(baseline),
        "Baseline": baseline,
        "Live Order": False,
        "Paper Trade": False,
    }


def calculate_movement_from_baseline(
    baseline_record: Dict[str, Any],
    current_price: float,
) -> Dict[str, Any]:
    """
    Calculate current movement relative to the 9:15 baseline.
    """

    baseline_price = baseline_record.get(
        "9:15 Price"
    )

    if not baseline_price or baseline_price <= 0:
        movement_pct = 0.0
    else:
        movement_pct = (
            (current_price - baseline_price)
            / baseline_price
        ) * 100.0

    previous_close = baseline_record.get(
        "Previous Close"
    )

    if previous_close and previous_close > 0:
        daily_change_pct = (
            (current_price - previous_close)
            / previous_close
        ) * 100.0
    else:
        daily_change_pct = 0.0

    return {
        "Trading Symbol": baseline_record.get(
            "Trading Symbol"
        ),
        "Option Type": baseline_record.get(
            "Option Type"
        ),
        "Strike": baseline_record.get(
            "Strike"
        ),
        "Expiry": baseline_record.get(
            "Expiry"
        ),
        "9:15 Price": baseline_price,
        "Current Price": current_price,
        "Movement Since 9:15 %": round(
            movement_pct,
            2,
        ),
        "Daily Change %": round(
            daily_change_pct,
            2,
        ),
    }
