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


def _get_index_spot(kite, spot_key, diagnostic=None) -> Optional[float]:
    """Get one index spot quote and optionally record lookup failures."""
    try:
        data = kite.ltp(spot_key)
        item = data.get(spot_key, {})

        if item.get("last_price") is not None:
            price = float(item["last_price"])
            if math.isfinite(price) and price > 0:
                return price

        if isinstance(diagnostic, dict):
            diagnostic["Reason"] = (
                f"{spot_key} response did not contain a valid last_price."
            )

    except Exception as exc:
        if isinstance(diagnostic, dict):
            diagnostic["Reason"] = f"{type(exc).__name__}: {exc}"

    return None


def _get_nifty_spot(kite, diagnostic=None) -> Optional[float]:
    return _get_index_spot(
        kite,
        "NSE:NIFTY 50",
        diagnostic=diagnostic,
    )


def _get_sensex_spot(kite, diagnostic=None) -> Optional[float]:
    return _get_index_spot(
        kite,
        "BSE:SENSEX",
        diagnostic=diagnostic,
    )


def _get_current_expiry(
    instruments: List[Dict[str, Any]],
    underlying: str = "NIFTY",
    exchange: str = "NFO",
):
    """Return the nearest available expiry for the requested index."""
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    expiries = sorted(
        {
            item.get("expiry")
            for item in instruments
            if isinstance(item, dict)
            and item.get("name") == underlying
            and item.get("exchange", exchange) == exchange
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
    underlying: str = "NIFTY",
    exchange: str = "NFO",
):
    """Build a nearby-strike option universe for either supported index."""
    expiry = _get_current_expiry(
        instruments,
        underlying=underlying,
        exchange=exchange,
    )

    if expiry is None:
        return None, []

    option_rows = [
        item
        for item in instruments
        if isinstance(item, dict)
        and item.get("name") == underlying
        and item.get("exchange", exchange) == exchange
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

    low = max(0, atm_index - strikes_each_side)
    high = min(
        len(strikes),
        atm_index + strikes_each_side + 1,
    )

    selected_strikes = set(strikes[low:high])

    universe = [
        item
        for item in option_rows
        if float(item.get("strike", 0)) in selected_strikes
        and item.get("tradingsymbol")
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
    Capture genuine 09:15 option prices for NIFTY/NFO and SENSEX/BFO.

    NIFTY remains the required baseline. SENSEX is captured independently;
    an unavailable BFO universe or quote set does not invalidate valid NIFTY
    records. No synthetic opening prices are created.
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

    # NIFTY/NFO remains the required baseline and retains the existing
    # optional pre-market instrument-data handoff.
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

    nifty_spot_diagnostic = {}
    nifty_spot = _get_nifty_spot(
        kite,
        diagnostic=nifty_spot_diagnostic,
    )

    # Preserve the existing single bounded retry for NIFTY spot.
    if nifty_spot is None:
        retry_at = datetime.now(ZoneInfo("Asia/Kolkata"))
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

        if seconds_remaining >= 16:
            retry_diagnostic = {}
            nifty_spot = _get_nifty_spot(
                kite,
                diagnostic=retry_diagnostic,
            )
            if nifty_spot is None:
                nifty_spot_diagnostic.update(retry_diagnostic)
        else:
            nifty_spot_diagnostic["Reason"] = (
                f"{nifty_spot_diagnostic.get('Reason', 'NIFTY spot lookup failed')} "
                "Retry skipped because fewer than 16 seconds remain in "
                "the protected capture window."
            )

    if nifty_spot is None:
        return {
            "Status": "NIFTY_SPOT_UNAVAILABLE",
            "Reason": nifty_spot_diagnostic.get(
                "Reason",
                "NIFTY spot lookup returned no usable price.",
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    nifty_expiry, nifty_universe = _build_option_universe(
        instruments,
        nifty_spot,
        strikes_each_side,
        underlying="NIFTY",
        exchange="NFO",
    )

    if not nifty_universe:
        return {
            "Status": "OPTION_UNIVERSE_UNAVAILABLE",
            "NIFTY Spot": nifty_spot,
            "Expiry": nifty_expiry,
            "Live Order": False,
            "Paper Trade": False,
        }

    # SENSEX/BFO is an independent optional capture.
    sensex_instruments = None
    sensex_spot = None
    sensex_expiry = None
    sensex_universe = []
    sensex_reason = None

    try:
        sensex_instruments = kite.instruments("BFO")
    except Exception as exc:
        sensex_reason = (
            "BFO instrument retrieval failed: "
            f"{type(exc).__name__}"
        )

    if isinstance(sensex_instruments, list) and sensex_instruments:
        sensex_spot_diagnostic = {}
        sensex_spot = _get_sensex_spot(
            kite,
            diagnostic=sensex_spot_diagnostic,
        )

        if sensex_spot is None:
            sensex_reason = sensex_spot_diagnostic.get(
                "Reason",
                "SENSEX spot unavailable.",
            )
        else:
            sensex_expiry, sensex_universe = _build_option_universe(
                sensex_instruments,
                sensex_spot,
                strikes_each_side,
                underlying="SENSEX",
                exchange="BFO",
            )

            if not sensex_universe:
                sensex_reason = (
                    "No valid SENSEX/BFO option universe was found."
                )
    elif sensex_reason is None:
        sensex_reason = (
            "BFO instrument metadata is missing or invalid."
        )

    nifty_symbols = [
        f"NFO:{item['tradingsymbol']}"
        for item in nifty_universe
        if item.get("tradingsymbol")
    ]
    sensex_symbols = [
        f"BFO:{item['tradingsymbol']}"
        for item in sensex_universe
        if item.get("tradingsymbol")
    ]

    if not nifty_symbols:
        return {
            "Status": "OPTION_UNIVERSE_UNAVAILABLE",
            "NIFTY Spot": nifty_spot,
            "Expiry": nifty_expiry,
            "Reason": "NIFTY universe contains no quoteable symbols.",
            "Live Order": False,
            "Paper Trade": False,
        }

    quote_symbols = nifty_symbols + sensex_symbols
    quote_fallback_used = False

    try:
        quote_data = kite.quote(quote_symbols)
        if not isinstance(quote_data, dict):
            quote_data = {}
    except Exception as combined_error:
        # A failed combined request must not discard a separately valid
        # NIFTY baseline merely because the optional BFO request failed.
        if not sensex_symbols:
            return {
                "Status": "BASELINE_OPTION_QUOTES_UNAVAILABLE",
                "Reason": (
                    "Failed to retrieve NFO option quotes: "
                    f"{type(combined_error).__name__}"
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

        quote_fallback_used = True
        sensex_reason = (
            "Combined quote request failed; SENSEX quotes not accepted: "
            f"{type(combined_error).__name__}"
        )

        try:
            quote_data = kite.quote(nifty_symbols)
            if not isinstance(quote_data, dict):
                quote_data = {}
        except Exception as nifty_quote_error:
            return {
                "Status": "BASELINE_OPTION_QUOTES_UNAVAILABLE",
                "Reason": (
                    "NIFTY-only fallback quote request failed: "
                    f"{type(nifty_quote_error).__name__}"
                ),
                "Live Order": False,
                "Paper Trade": False,
            }

    captured_at = datetime.now(ZoneInfo("Asia/Kolkata"))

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

    captured_text = captured_at.isoformat(timespec="seconds")
    baseline = []
    nifty_baseline_count = 0
    sensex_baseline_count = 0

    def collect_records(universe, exchange, underlying, spot):
        records = []

        for instrument in universe:
            symbol = instrument.get("tradingsymbol")
            if not symbol:
                continue

            quote_item = quote_data.get(f"{exchange}:{symbol}")
            if not isinstance(quote_item, dict):
                continue

            current_price = quote_item.get("last_price")

            if (
                isinstance(current_price, bool)
                or not isinstance(current_price, (int, float))
                or not math.isfinite(current_price)
                or current_price <= 0
            ):
                continue

            previous_close = _get_previous_close(quote_item)
            if previous_close is not None and (
                not math.isfinite(previous_close)
                or previous_close <= 0
            ):
                previous_close = None

            record = {
                "Trading Symbol": symbol,
                "Underlying": underlying,
                "Exchange": exchange,
                "Instrument Token": instrument.get("instrument_token"),
                "Option Type": instrument.get("instrument_type"),
                "Strike": float(instrument.get("strike", 0)),
                "Expiry": instrument.get("expiry"),
                "Baseline Time": BASELINE_TIME,
                "Captured At": captured_text,
                "9:15 Price": float(current_price),
                "Previous Close": previous_close,
            }

            if underlying == "NIFTY":
                record["NIFTY Spot"] = spot
            else:
                record["SENSEX Spot"] = spot

            records.append(record)

        return records

    nifty_records = collect_records(
        nifty_universe,
        "NFO",
        "NIFTY",
        nifty_spot,
    )
    baseline.extend(nifty_records)
    nifty_baseline_count = len(nifty_records)

    if sensex_universe and not quote_fallback_used:
        sensex_records = collect_records(
            sensex_universe,
            "BFO",
            "SENSEX",
            sensex_spot,
        )
        baseline.extend(sensex_records)
        sensex_baseline_count = len(sensex_records)

        if not sensex_records:
            sensex_reason = (
                "No valid SENSEX/BFO option quotes were returned."
            )

    elif sensex_symbols and quote_fallback_used:
        sensex_reason = sensex_reason or (
            "SENSEX quotes were not included in the accepted fallback."
        )

    nifty_coverage = {
        "Underlying": "NIFTY",
        "Exchange": "NFO",
        "Status": (
            "CAPTURED"
            if len(nifty_universe) > 0
            and nifty_baseline_count == len(nifty_universe)
            else "PARTIAL"
            if nifty_baseline_count > 0
            else "INCOMPLETE"
        ),
        "Spot": nifty_spot,
        "Expiry": nifty_expiry,
        "Universe Count": len(nifty_universe),
        "Baseline Count": nifty_baseline_count,
    }

    sensex_coverage = {
        "Underlying": "SENSEX",
        "Exchange": "BFO",
        "Status": (
            "CAPTURED"
            if len(sensex_universe) > 0
            and sensex_baseline_count == len(sensex_universe)
            else "PARTIAL"
            if sensex_baseline_count > 0
            else "INCOMPLETE"
        ),
        "Spot": sensex_spot,
        "Expiry": sensex_expiry,
        "Universe Count": len(sensex_universe),
        "Baseline Count": sensex_baseline_count,
    }

    if nifty_coverage["Status"] != "CAPTURED":
        nifty_coverage["Reason"] = (
            f"Captured {nifty_baseline_count} of "
            f"{len(nifty_universe)} NIFTY contracts."
        )

    if sensex_coverage["Status"] != "CAPTURED":
        sensex_coverage["Reason"] = (
            sensex_reason
            or (
                f"Captured {sensex_baseline_count} of "
                f"{len(sensex_universe)} SENSEX contracts."
            )
        )

    index_coverage = {
        "NIFTY": nifty_coverage,
        "SENSEX": sensex_coverage,
    }

    # NIFTY remains required for a successful baseline save.
    if not nifty_baseline_count:
        return {
            "Status": "BASELINE_CAPTURE_INCOMPLETE",
            "Baseline Time": BASELINE_TIME,
            "Captured At": captured_text,
            "Reason": (
                "No valid NIFTY/NFO option quote records were collected."
            ),
            "NIFTY Spot": nifty_spot,
            "SENSEX Spot": sensex_spot,
            "Expiry": nifty_expiry,
            "NIFTY Expiry": nifty_expiry,
            "SENSEX Expiry": sensex_expiry,
            "Universe Count": len(nifty_universe),
            "Baseline Count": len(baseline),
            "NIFTY Baseline Count": nifty_baseline_count,
            "SENSEX Baseline Count": sensex_baseline_count,
            "Index Coverage": index_coverage,
            "Baseline": baseline,
            "Live Order": False,
            "Paper Trade": False,
        }

    return {
        "Status": "BASELINE_CAPTURE_COMPLETE",
        "Baseline Type": "GENUINE_915",
        "Baseline Time": BASELINE_TIME,
        "Captured At": captured_text,
        "NIFTY Spot": nifty_spot,
        "SENSEX Spot": sensex_spot,
        "Expiry": nifty_expiry,
        "NIFTY Expiry": nifty_expiry,
        "SENSEX Expiry": sensex_expiry,
        # Preserve the legacy Universe Count as NIFTY-only.
        "Universe Count": len(nifty_universe),
        "NIFTY Universe Count": len(nifty_universe),
        "SENSEX Universe Count": len(sensex_universe),
        "Total Universe Count": (
            len(nifty_universe) + len(sensex_universe)
        ),
        "Baseline Count": len(baseline),
        "NIFTY Baseline Count": nifty_baseline_count,
        "SENSEX Baseline Count": sensex_baseline_count,
        "NIFTY Capture Status": nifty_coverage["Status"],
        "SENSEX Capture Status": sensex_coverage["Status"],
        "Index Coverage": index_coverage,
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
