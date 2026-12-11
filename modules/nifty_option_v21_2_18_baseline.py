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

from modules.jkj_multi_index_config import (
    INDEX_CONFIG,
    expected_exchange,
    spot_key,
)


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


def _build_nifty_multi_expiry_universe(
    instruments: List[Dict[str, Any]],
    nifty_spot: float,
    expiry_count: int = 6,
    strikes_each_side: int = 15,
    exchange: str = "NFO",
):
    """Build a nearby-strike NIFTY option universe across multiple expiries."""
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    expiries = sorted(
        {
            item.get("expiry")
            for item in instruments
            if isinstance(item, dict)
            and item.get("name") == "NIFTY"
            and item.get("exchange", exchange) == exchange
            and item.get("instrument_type") in ("CE", "PE")
            and item.get("expiry") is not None
            and item.get("expiry") >= today
        }
    )[:expiry_count]

    universe = []

    for expiry in expiries:
        option_rows = [
            item
            for item in instruments
            if isinstance(item, dict)
            and item.get("name") == "NIFTY"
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
            continue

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

        expiry_universe = [
            item
            for item in option_rows
            if float(item.get("strike", 0)) in selected_strikes
            and item.get("tradingsymbol")
        ]

        expiry_universe.sort(
            key=lambda item: (
                float(item.get("strike", 0)),
                item.get("instrument_type", ""),
            )
        )

        universe.extend(expiry_universe)

    return expiries, universe



def _build_option_universe(
    instruments: List[Dict[str, Any]],
    nifty_spot: float,
    strikes_each_side: int = 15,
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
    strikes_each_side: int = 15,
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

    # Approved four-index baseline universe.
    # NIFTY remains the required primary baseline; the other approved
    # indexes are captured independently and fail closed if unavailable.
    index_data = {}
    required_underlying = "NIFTY"
    exchange_instrument_cache = {}

    for underlying, config in INDEX_CONFIG.items():
        exchange = expected_exchange(underlying)
        index_spot_key = spot_key(underlying)

        if not exchange or not index_spot_key:
            index_data[underlying] = {
                "Exchange": exchange,
                "Spot": None,
                "Expiry": None,
                "Universe": [],
                "Reason": "Index configuration is incomplete.",
            }
            continue

        if underlying == required_underlying:
            index_instruments = instruments
            if not isinstance(index_instruments, list) or not index_instruments:
                try:
                    index_instruments = kite.instruments(exchange)
                    if isinstance(index_instruments, list) and index_instruments:
                        exchange_instrument_cache[exchange] = index_instruments
                except Exception as exc:
                    return {
                        "Status": "BASELINE_INSTRUMENTS_UNAVAILABLE",
                        "Reason": (
                            f"{exchange} instrument retrieval failed: "
                            f"{type(exc).__name__}"
                        ),
                        "Live Order": False,
                        "Paper Trade": False,
                    }
            elif isinstance(index_instruments, list) and index_instruments:
                exchange_instrument_cache[exchange] = index_instruments
        elif exchange in exchange_instrument_cache:
            index_instruments = exchange_instrument_cache[exchange]
        else:
            try:
                index_instruments = kite.instruments(exchange)
                if isinstance(index_instruments, list) and index_instruments:
                    exchange_instrument_cache[exchange] = index_instruments
            except Exception as exc:
                if underlying == required_underlying:
                    return {
                        "Status": "BASELINE_INSTRUMENTS_UNAVAILABLE",
                        "Reason": (
                            f"{exchange} instrument retrieval failed: "
                            f"{type(exc).__name__}"
                        ),
                        "Live Order": False,
                        "Paper Trade": False,
                    }

                index_data[underlying] = {
                    "Exchange": exchange,
                    "Spot": None,
                    "Expiry": None,
                    "Universe": [],
                    "Reason": (
                        f"{exchange} instrument retrieval failed: "
                        f"{type(exc).__name__}"
                    ),
                }
                continue

        if not isinstance(index_instruments, list) or not index_instruments:
            if underlying == required_underlying:
                return {
                    "Status": "BASELINE_INSTRUMENTS_UNAVAILABLE",
                    "Reason": (
                        f"{exchange} instrument metadata is missing or invalid."
                    ),
                    "Live Order": False,
                    "Paper Trade": False,
                }

            index_data[underlying] = {
                "Exchange": exchange,
                "Spot": None,
                "Expiry": None,
                "Universe": [],
                "Reason": (
                    f"{exchange} instrument metadata is missing or invalid."
                ),
            }
            continue

        spot_diagnostic = {}
        index_spot = _get_index_spot(
            kite,
            index_spot_key,
            diagnostic=spot_diagnostic,
        )

        # Preserve the existing bounded retry semantics for NIFTY.
        if underlying == required_underlying and index_spot is None:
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
                index_spot = _get_index_spot(
                    kite,
                    index_spot_key,
                    diagnostic=retry_diagnostic,
                )
                if index_spot is None:
                    spot_diagnostic.update(retry_diagnostic)
            else:
                spot_diagnostic["Reason"] = (
                    f"{spot_diagnostic.get('Reason', f'{underlying} spot lookup failed')} "
                    "Retry skipped because fewer than 16 seconds remain in "
                    "the protected capture window."
                )

        if index_spot is None:
            index_data[underlying] = {
                "Exchange": exchange,
                "Spot": None,
                "Expiry": None,
                "Universe": [],
                "Reason": spot_diagnostic.get(
                    "Reason",
                    f"{underlying} spot lookup returned no usable price.",
                ),
            }
            if underlying == required_underlying:
                return {
                    "Status": "NIFTY_SPOT_UNAVAILABLE",
                    "Reason": spot_diagnostic.get(
                        "Reason",
                        "NIFTY spot lookup returned no usable price.",
                    ),
                    "Live Order": False,
                    "Paper Trade": False,
                }
            continue

        if underlying == "NIFTY":
            expiries, universe = _build_nifty_multi_expiry_universe(
                index_instruments,
                index_spot,
                expiry_count=6,
                strikes_each_side=strikes_each_side,
                exchange=exchange,
            )
            expiry = expiries[0] if expiries else None
        else:
            expiry, universe = _build_option_universe(
                index_instruments,
                index_spot,
                strikes_each_side,
                underlying=underlying,
                exchange=exchange,
            )

        if not universe:
            index_data[underlying] = {
                "Exchange": exchange,
                "Spot": index_spot,
                "Expiry": expiry,
                "Universe": [],
                "Reason": (
                    f"No valid {underlying}/{exchange} option universe was found."
                ),
            }
            if underlying == required_underlying:
                return {
                    "Status": "OPTION_UNIVERSE_UNAVAILABLE",
                    "NIFTY Spot": index_spot,
                    "Expiry": expiry,
                    "Live Order": False,
                    "Paper Trade": False,
                }
            continue

        index_data[underlying] = {
            "Exchange": exchange,
            "Spot": index_spot,
            "Expiry": expiry,
            "Universe": universe,
            "Reason": None,
        }

    nifty_data = index_data.get("NIFTY", {})
    nifty_spot = nifty_data.get("Spot")
    nifty_expiry = nifty_data.get("Expiry")
    nifty_universe = nifty_data.get("Universe", [])

    if not nifty_universe:
        return {
            "Status": "OPTION_UNIVERSE_UNAVAILABLE",
            "NIFTY Spot": nifty_spot,
            "Expiry": nifty_expiry,
            "Live Order": False,
            "Paper Trade": False,
        }

    quote_symbols = []
    for underlying, data in index_data.items():
        exchange = data.get("Exchange")
        for item in data.get("Universe", []):
            symbol = item.get("tradingsymbol")
            if symbol and exchange:
                quote_symbols.append(f"{exchange}:{symbol}")

    if not quote_symbols:
        return {
            "Status": "BASELINE_OPTION_QUOTES_UNAVAILABLE",
            "Reason": "No quoteable option symbols were found.",
            "Live Order": False,
            "Paper Trade": False,
        }

    quote_fallback_used = False

    try:
        quote_data = {}
        for start in range(0, len(quote_symbols), 100):
            batch = quote_symbols[start:start + 100]
            batch_data = kite.quote(batch)
            if isinstance(batch_data, dict):
                quote_data.update(batch_data)
    except Exception as combined_error:
        # Preserve the existing safety principle: a failed combined request
        # must not discard an independently valid NIFTY baseline.
        nifty_symbols = [
            f"NFO:{item['tradingsymbol']}"
            for item in nifty_universe
            if item.get("tradingsymbol")
        ]

        quote_fallback_used = True

        try:
            quote_data = {}
            for start in range(0, len(nifty_symbols), 100):
                batch = nifty_symbols[start:start + 100]
                batch_data = kite.quote(batch)
                if isinstance(batch_data, dict):
                    quote_data.update(batch_data)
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

        for underlying, data in index_data.items():
            if underlying != required_underlying and data.get("Universe"):
                data["Reason"] = (
                    "Combined quote request failed; non-NIFTY quotes "
                    "were not accepted in the fallback: "
                    f"{type(combined_error).__name__}"
                )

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
    coverage = {}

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
                "Underlying Spot": float(spot),
            }

            # Preserve legacy spot fields where downstream code expects them.
            if underlying == "NIFTY":
                record["NIFTY Spot"] = float(spot)
            elif underlying == "SENSEX":
                record["SENSEX Spot"] = float(spot)

            records.append(record)

        return records

    for underlying, data in index_data.items():
        exchange = data.get("Exchange")
        universe = data.get("Universe", [])
        spot = data.get("Spot")

        if not exchange or not universe or spot is None:
            continue

        if quote_fallback_used and underlying != required_underlying:
            continue

        records = collect_records(
            universe,
            exchange,
            underlying,
            spot,
        )
        baseline.extend(records)

        baseline_count = len(records)
        universe_count = len(universe)

        if baseline_count == universe_count and universe_count > 0:
            status = "CAPTURED"
        elif baseline_count > 0:
            status = "PARTIAL"
        else:
            status = "INCOMPLETE"

        reason = data.get("Reason")
        if status != "CAPTURED":
            reason = reason or (
                f"Captured {baseline_count} of "
                f"{universe_count} {underlying} contracts."
            )

        coverage[underlying] = {
            "Underlying": underlying,
            "Exchange": exchange,
            "Status": status,
            "Spot": spot,
            "Expiry": data.get("Expiry"),
            "Universe Count": universe_count,
            "Baseline Count": baseline_count,
        }

        if reason:
            coverage[underlying]["Reason"] = reason

    # Ensure every approved index has an explicit coverage entry.
    for underlying, config in INDEX_CONFIG.items():
        if underlying not in coverage:
            data = index_data.get(underlying, {})
            coverage[underlying] = {
                "Underlying": underlying,
                "Exchange": config["exchange"],
                "Status": "INCOMPLETE",
                "Spot": data.get("Spot"),
                "Expiry": data.get("Expiry"),
                "Universe Count": len(data.get("Universe", [])),
                "Baseline Count": 0,
                "Reason": data.get(
                    "Reason",
                    f"No valid {underlying}/{config['exchange']} baseline quotes were collected.",
                ),
            }

    index_coverage = coverage

    nifty_coverage = index_coverage["NIFTY"]
    nifty_baseline_count = nifty_coverage["Baseline Count"]

    if nifty_baseline_count == 0:
        return {
            "Status": "BASELINE_CAPTURE_INCOMPLETE",
            "Baseline Time": BASELINE_TIME,
            "Captured At": captured_text,
            "Reason": (
                "No valid NIFTY/NFO option quote records were collected."
            ),
            "NIFTY Spot": nifty_spot,
            "SENSEX Spot": index_data.get("SENSEX", {}).get("Spot"),
            "Expiry": nifty_expiry,
            "NIFTY Expiry": nifty_expiry,
            "SENSEX Expiry": index_data.get("SENSEX", {}).get("Expiry"),
            "Universe Count": len(nifty_universe),
            "Baseline Count": len(baseline),
            "NIFTY Baseline Count": nifty_baseline_count,
            "Index Coverage": index_coverage,
            "Baseline": baseline,
            "Live Order": False,
            "Paper Trade": False,
        }

    result = {
        "Status": "BASELINE_CAPTURE_COMPLETE",
        "Baseline Type": "GENUINE_915",
        "Baseline Time": BASELINE_TIME,
        "Captured At": captured_text,
        "NIFTY Spot": nifty_spot,
        "SENSEX Spot": index_data.get("SENSEX", {}).get("Spot"),
        "Expiry": nifty_expiry,
        "NIFTY Expiry": nifty_expiry,
        "SENSEX Expiry": index_data.get("SENSEX", {}).get("Expiry"),
        # Preserve legacy Universe Count as NIFTY-only.
        "Universe Count": len(nifty_universe),
        "NIFTY Universe Count": len(nifty_universe),
        "SENSEX Universe Count": len(
            index_data.get("SENSEX", {}).get("Universe", [])
        ),
        "Total Universe Count": sum(
            len(data.get("Universe", []))
            for data in index_data.values()
        ),
        "Baseline Count": len(baseline),
        "NIFTY Baseline Count": nifty_baseline_count,
        "SENSEX Baseline Count": index_coverage["SENSEX"]["Baseline Count"],
        "NIFTY Capture Status": index_coverage["NIFTY"]["Status"],
        "SENSEX Capture Status": index_coverage["SENSEX"]["Status"],
        "Index Coverage": index_coverage,
        "Baseline": baseline,
        "Live Order": False,
        "Paper Trade": False,
    }

    for underlying, data in index_data.items():
        if underlying in ("NIFTY", "SENSEX"):
            continue
        result[f"{underlying} Spot"] = data.get("Spot")
        result[f"{underlying} Expiry"] = data.get("Expiry")
        result[f"{underlying} Universe Count"] = len(data.get("Universe", []))
        result[f"{underlying} Baseline Count"] = index_coverage[underlying][
            "Baseline Count"
        ]
        result[f"{underlying} Capture Status"] = index_coverage[underlying][
            "Status"
        ]

    return result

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
