"""
JKJ AI Trader
V21.2.19-A - Persistent Intraday Observation Engine

Purpose:
    Maintain one persistent observation session for the NIFTY
    option universe and analyze the developing movement of every
    observed contract.

Safety:
    - Observation only
    - NO live orders
    - NO paper trades
    - NO entry decisions
    - NO exit decisions

Design:
    - One option universe for the session
    - Initial snapshot establishes observation starting prices
    - Repeated LTP observations every N seconds
    - Full universe stored using V21.2.18.5.3
    - Movement analyzed using V21.2.18.5.4
    - Candidate history preserved separately
"""

from __future__ import annotations

import time
import math
from datetime import datetime
from typing import Any, Dict, List

from modules.nifty_option_v21_2_18_5_3_intraday_observation_store import (
    create_intraday_observation_store,
    record_scan_observations,
    get_intraday_store_summary,
)

from modules.nifty_option_v21_2_18_5_4_intraday_movement_analyzer import (
    analyze_intraday_store,
)

from modules.nifty_option_v21_2_18_early_surge_scanner import (
    _build_universe,
    _get_nifty_spot,
)

from modules.nifty_option_v21_2_18_baseline_store import (
    load_today_baseline,
)

from modules.nifty_option_v21_2_19_candidate_lifecycle import (
    update_candidate_lifecycle,
    print_lifecycle_summary,
)
from modules.nifty_option_v21_2_19_recovery_intelligence import (
    build_recovery_candidates,
    print_recovery_candidates,
)
from modules.nifty_option_v21_2_19_recovery_journey import (
    update_recovery_journey,
    print_recovery_journey,
    get_recovery_journey_summary,
)

from modules.jkj_multi_index_config import (
    INDEX_CONFIG,
    is_supported_underlying,
    expected_exchange,
    spot_key,
)

from modules.nifty_option_v21_2_23_multi_expiry_discovery import (
    _get_near_term_expiries,
    _build_multi_expiry_universe,
    DEFAULT_EXPIRIES as NIFTY_DISCOVERY_EXPIRIES,
)

LIVE_ORDER = False
PAPER_TRADE = False

DEFAULT_INTERVAL_SECONDS = 15
DEFAULT_MAX_OBSERVATIONS = 4
DEFAULT_STRIKES_EACH_SIDE = 10

# Minimum recent movement used only for observation/watch classification.
RECENT_MOVEMENT_WATCH_THRESHOLD = 0.50


def _timestamp() -> str:
    return datetime.now().astimezone().isoformat(
        timespec="seconds"
    )




def _summarize_universe_by_underlying(index_metadata):
    return {
        underlying: metadata.get("Universe Count", 0)
        for underlying, metadata in index_metadata.items()
    }


def _get_index_spot(kite, underlying: str):
    """Return the live spot price for a supported index."""
    config = INDEX_CONFIG.get(underlying)

    if config is None:
        return None

    try:
        data = kite.ltp(config["spot_key"])
        item = data.get(config["spot_key"], {})
        value = item.get("last_price")

        if value is None:
            return None

        return float(value)

    except Exception:
        return None


def _expiry_as_date(value):
    """Normalize broker expiry values to a date."""
    if value is None:
        return None

    if hasattr(value, "date"):
        try:
            return value.date()
        except Exception:
            pass

    return value


def _select_current_expiry(
    instruments,
    underlying: str,
):
    """Select the nearest valid expiry for one supported index."""

    today = datetime.now().date()

    expiries = []

    for item in instruments:
        if item.get("name") != underlying:
            continue

        if item.get("instrument_type") not in {"CE", "PE"}:
            continue

        expiry = _expiry_as_date(
            item.get("expiry")
        )

        if expiry is None:
            continue

        try:
            if expiry >= today:
                expiries.append(expiry)
        except TypeError:
            continue

    if not expiries:
        return None

    return min(expiries)


def _build_index_universe(
    instruments,
    spot: float,
    underlying: str,
    strikes_each_side: int,
):
    """
    Build an actual broker-listed option universe for one index.

    Important:
        - Uses actual strikes from Kite instruments.
        - Does not synthesize strikes.
        - Selects CE + PE around ATM.
        - Carries Underlying and Exchange identity.
    """

    config = INDEX_CONFIG.get(underlying)

    if config is None:
        return None, []

    expiry = _select_current_expiry(
        instruments,
        underlying,
    )

    if expiry is None:
        return None, []

    rows = []

    for item in instruments:
        if item.get("name") != underlying:
            continue

        if item.get("instrument_type") not in {"CE", "PE"}:
            continue

        item_expiry = _expiry_as_date(
            item.get("expiry")
        )

        if item_expiry != expiry:
            continue

        try:
            strike = float(item.get("strike"))
        except (TypeError, ValueError):
            continue

        row = dict(item)
        row["Underlying"] = underlying
        row["Exchange"] = config["exchange"]

        rows.append(row)

    if not rows:
        return expiry, []

    strikes = sorted(
        {
            float(item["strike"])
            for item in rows
        }
    )

    if not strikes:
        return expiry, []

    atm_index = min(
        range(len(strikes)),
        key=lambda i: abs(
            strikes[i] - float(spot)
        ),
    )

    low = max(
        0,
        atm_index - int(strikes_each_side),
    )

    high = min(
        len(strikes),
        atm_index + int(strikes_each_side) + 1,
    )

    selected_strikes = set(
        strikes[low:high]
    )

    universe = [
        item
        for item in rows
        if float(item["strike"])
        in selected_strikes
    ]

    universe.sort(
        key=lambda item: (
            float(item.get("strike", 0)),
            item.get("instrument_type", ""),
        )
    )

    return expiry, universe


def _build_multi_index_universe(
    kite,
    strikes_each_side: int,
):
    """
    Build the combined V21.2.19 observation universe.

    V21.2.19 supports the approved four-index universe:
        NIFTY     -> NFO
        BANKNIFTY -> NFO
        FINNIFTY  -> NFO
        SENSEX    -> BFO
    """

    combined = []
    metadata = {}

    for underlying in INDEX_CONFIG:

        exchange = INDEX_CONFIG[
            underlying
        ]["exchange"]

        print()
        print(
            f"Loading {exchange} instruments "
            f"for {underlying}..."
        )

        try:
            instruments = kite.instruments(exchange)
        except Exception as instrument_error:
            print(
                f"{exchange} instrument request failed: "
                f"{type(instrument_error).__name__}"
            )
            metadata[underlying] = {
                "Status": "INSTRUMENTS_UNAVAILABLE",
                "Exchange": exchange,
                "Spot": None,
                "Expiry": None,
                "Universe Count": 0,
                "Reason": f"Failed to load {exchange} instruments.",
                "Error Type": type(instrument_error).__name__,
            }
            continue

        print(
            f"{exchange} instruments loaded: "
            f"{len(instruments)}"
        )

        spot = _get_index_spot(
            kite,
            underlying,
        )

        if spot is None:
            print(
                f"{underlying} Spot: "
                f"UNAVAILABLE"
            )
            metadata[underlying] = {
                "Status": "SPOT_UNAVAILABLE",
                "Exchange": exchange,
                "Spot": None,
                "Expiry": None,
                "Universe Count": 0,
            }
            continue

        if underlying == "NIFTY":
            # NIFTY uses the validated V21.2.23 multi-expiry selector.
            # Other indices retain their existing single-expiry path.
            expiries = _get_near_term_expiries(
                instruments,
                expiry_count=NIFTY_DISCOVERY_EXPIRIES,
            )

            universe = _build_multi_expiry_universe(
                instruments,
                spot,
                expiries,
                strikes_each_side=strikes_each_side,
            )

            # Normalize the V21.2.23 contract identity for V21.2.19.
            for contract in universe:
                contract["Underlying"] = "NIFTY"
                contract["Exchange"] = "NFO"

            expiry = expiries[0] if expiries else None
            selected_expiries = [
                str(value) for value in expiries
            ]
        else:
            expiry, universe = (
                _build_index_universe(
                    instruments,
                    spot,
                    underlying,
                    strikes_each_side,
                )
            )
            selected_expiries = (
                [str(expiry)] if expiry is not None else []
            )

        print(
            f"{underlying} Spot: "
            f"{spot}"
        )

        print(
            f"{underlying} Expiry: "
            f"{expiry}"
        )

        print(
            f"{underlying} Observation Universe: "
            f"{len(universe)} contracts"
        )

        metadata[underlying] = {
            "Status": (
                "READY"
                if universe
                else "UNIVERSE_UNAVAILABLE"
            ),
            "Exchange": exchange,
            "Spot": spot,
            "Expiry": expiry,
            "Expiries": selected_expiries,
            "Expiry Count": len(selected_expiries),
            "Universe Count": len(universe),
        }

        combined.extend(
            universe
        )

    # NIFTY is the required primary observation universe.
    # SENSEX alone must never substitute for NIFTY downstream.
    if metadata.get("NIFTY", {}).get("Universe Count", 0) <= 0:
        return [], metadata

    return combined, metadata


def _quote_initial_data_multi(
    kite,
    universe,
):
    """Fetch initial LTP/quote data using each contract's exchange."""

    keys = [
        f"{item['Exchange']}:{item['tradingsymbol']}"
        for item in universe
    ]

    if not keys:
        return {}

    return kite.ltp(
        keys
    )


def _ltp_batch_multi(
    kite,
    universe,
):
    """Fetch current LTPs using each contract's exchange."""

    keys = [
        f"{item['Exchange']}:{item['tradingsymbol']}"
        for item in universe
    ]

    if not keys:
        return {}

    data = kite.ltp(
        keys
    )

    return {
        key: item.get("last_price")
        for key, item in data.items()
        if item.get("last_price") is not None
    }


def _build_observation_result(instrument, quote_item, baseline):
    """
    Build one observation record.

    A genuine 9:15 price is included only when today's stored
    GENUINE_915 baseline exists. Otherwise this observation is
    explicitly treated as session-start data.
    """

    symbol = instrument.get("tradingsymbol")
    latest_price = quote_item.get("last_price")

    ohlc = quote_item.get("ohlc", {}) or {}
    previous_close = ohlc.get("close")

    baseline_price = None

    if isinstance(baseline, dict):
        contracts = baseline.get("Baseline")

        if not isinstance(contracts, list):
            contracts = baseline.get("Contracts")

        if not isinstance(contracts, list):
            contracts = baseline.get("Results", [])

        if not isinstance(contracts, list):
            contracts = []

        for item in contracts:
            if not isinstance(item, dict):
                continue

            if item.get("Trading Symbol") == symbol:
                baseline_price = item.get("9:15 Price")
                break

    result = {
        "Trading Symbol": symbol,
        "Instrument Token": instrument.get("instrument_token"),
        "Underlying": instrument.get(
            "Underlying",
            "NIFTY",
        ),
        "Exchange": instrument.get(
            "Exchange",
            "NFO",
        ),
        "Option Type": instrument.get("instrument_type"),
        "Strike": instrument.get("strike"),
        "Expiry": str(instrument.get("expiry")),
        "Previous Close": previous_close,
        "Latest Price": latest_price,
        "Observation Timestamp": _timestamp(),
        "Live Order": False,
        "Paper Trade": False,
    }

    # Only genuine stored 9:15 data may populate this field.
    if baseline_price is not None:
        result["9:15 Price"] = baseline_price
        result["Baseline Source"] = "GENUINE_915"
    else:
        result["Session Start Price"] = latest_price
        result["Baseline Source"] = "SESSION_START"

    return result


def _classify_observation(
    movement: Dict[str, Any],
) -> str:
    """
    Observation-only classification.

    This does not represent a trade signal.
    """

    count = movement.get("Observation Count", 0)

    if count < 3:
        return "INSUFFICIENT_DATA"

    movement_state = movement.get(
        "Movement State",
        "STABLE",
    )

    recent_movement = movement.get(
        "Recent Movement %",
    )

    if recent_movement is None:
        return "WATCHING"

    if movement_state == "ACCELERATING":
        return "ACCELERATING"

    if movement_state == "DEVELOPING":
        return "DEVELOPING"

    if movement_state == "MOVING":
        return "MOVING"

    if abs(recent_movement) >= RECENT_MOVEMENT_WATCH_THRESHOLD:
        return "WATCHING"

    return "STABLE"


def _get_session_movers(
    analysis: Dict[str, Dict[str, Any]],
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Return positive full-session movers with genuine 09:15 prices."""

    if not isinstance(analysis, dict):
        return []

    try:
        limit = max(0, int(limit))
    except (TypeError, ValueError):
        limit = 10

    ranked = []

    for symbol, movement in analysis.items():
        if not isinstance(movement, dict):
            continue

        session_pct = movement.get("Movement Since 9:15 %")
        baseline_price = movement.get("9:15 Price")
        latest_price = movement.get("Latest Price")

        values = (session_pct, baseline_price, latest_price)

        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            for value in values
        ):
            continue

        if not all(math.isfinite(float(value)) for value in values):
            continue

        if session_pct <= 0 or baseline_price <= 0 or latest_price <= 0:
            continue

        record = dict(movement)
        record["Trading Symbol"] = (
            movement.get("Trading Symbol") or symbol
        )

        ranked.append((float(session_pct), symbol, record))

    ranked.sort(
        key=lambda item: (-item[0], item[1])
    )

    return [
        item[2]
        for item in ranked[:limit]
    ]


def _print_session_movers(
    analysis: Dict[str, Dict[str, Any]],
    limit: int = 10,
) -> None:
    """Print the strongest positive moves from the genuine 09:15 baseline."""

    movers = _get_session_movers(analysis, limit=limit)

    print()
    print("SESSION MOVERS (GAIN SINCE 09:15)")
    print("-" * 110)

    if not movers:
        print("No positive full-session movers with genuine 09:15 baselines.")
        return

    for movement in movers:
        symbol = movement.get("Trading Symbol", "UNKNOWN")
        underlying = movement.get("Underlying", "UNKNOWN")
        exchange = movement.get("Exchange", "UNKNOWN")

        recent = movement.get("Recent Movement %")
        if (
            isinstance(recent, (int, float))
            and not isinstance(recent, bool)
            and math.isfinite(float(recent))
        ):
            recent_text = f"{float(recent):+.2f}%"
        else:
            recent_text = "N/A"

        state = movement.get("Movement State", "UNKNOWN")

        print(
            f"{symbol} | "
            f"{underlying}/{exchange} | "
            f"09:15 {movement['9:15 Price']:.2f} | "
            f"Current {movement['Latest Price']:.2f} | "
            f"Session {movement['Movement Since 9:15 %']:+.2f}% | "
            f"Recent {recent_text} | "
            f"{state}"
        )


def _print_top_movers(
    analysis: Dict[str, Dict[str, Any]],
    limit: int = 10,
) -> None:

    ranked = []

    for symbol, movement in analysis.items():

        recent = movement.get(
            "Recent Movement %"
        )

        if recent is None:
            continue

        ranked.append(
            (
                abs(float(recent)),
                symbol,
                movement,
            )
        )

    ranked.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    print()
    print("ACTIVE MOMENTUM (RECENT MOVEMENT)")
    print("-" * 90)

    if not ranked:
        print("No movement data available.")
        return

    for _, symbol, movement in ranked[:limit]:

        recent = movement.get(
            "Recent Movement %",
            0,
        )

        velocity = movement.get(
            "Latest Velocity %/sec"
        )

        acceleration = movement.get(
            "Latest Acceleration %/sec2"
        )

        state = _classify_observation(
            movement
        )

        print(
            f"{symbol} | "
            f"Price {movement.get('Latest Price', 0):.2f} | "
            f"Recent {recent:+.2f}% | "
            f"Velocity "
            f"{velocity if velocity is not None else 'N/A'} | "
            f"Acceleration "
            f"{acceleration if acceleration is not None else 'N/A'} | "
            f"{state}"
        )


def _print_active_movement(
    analysis: Dict[str, Dict[str, Any]],
) -> None:

    active = []

    for symbol, movement in analysis.items():

        state = _classify_observation(
            movement
        )

        if state in {
            "ACCELERATING",
            "DEVELOPING",
        }:

            active.append(
                (
                    symbol,
                    movement,
                    state,
                )
            )

    active.sort(
        key=lambda item: abs(
            item[1].get(
                "Recent Movement %",
                0,
            )
        ),
        reverse=True,
    )

    print()
    print("ACTIVE DEVELOPING MOVEMENT")
    print("-" * 90)

    if not active:
        print("None")
        return

    for symbol, movement, state in active[:10]:

        print(
            f"{symbol} | "
            f"{movement.get('Latest Price', 0):.2f} | "
            f"Recent "
            f"{movement.get('Recent Movement %', 0):+.2f}% | "
            f"Velocity "
            f"{movement.get('Latest Velocity %/sec', 'N/A')} | "
            f"Acceleration "
            f"{movement.get('Latest Acceleration %/sec2', 'N/A')} | "
            f"{state}"
        )


def run_persistent_observer(
    kite,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    max_observations: int = DEFAULT_MAX_OBSERVATIONS,
    strikes_each_side: int = DEFAULT_STRIKES_EACH_SIDE,
    observation_store=None,
    lifecycle_store=None,
    recovery_journey_store=None,
) -> Dict[str, Any]:
    """
    Run one persistent observation session.

    All contracts remain in one observation store for the
    duration of this session.
    """

    print()
    print("=" * 70)
    print("JKJ V21.2.19-A PERSISTENT INTRADAY OBSERVER")
    print("=" * 70)

    print(f"Started: {_timestamp()}")
    print(f"Interval: {interval_seconds}s")
    print(f"Maximum Observations: {max_observations}")
    print(f"Strikes Each Side: {strikes_each_side}")
    print("Mode: OBSERVATION ONLY")
    print("Live Order: False")
    print("Paper Trade: False")

    # ---------------------------------------------------------
    # Prepare combined NIFTY + SENSEX universe once
    # ---------------------------------------------------------

    universe, index_metadata = (
        _build_multi_index_universe(
            kite,
            strikes_each_side,
        )
    )

    nifty_metadata = index_metadata.get(
        "NIFTY",
        {},
    )

    sensex_metadata = index_metadata.get(
        "SENSEX",
        {},
    )

    nifty_spot = nifty_metadata.get(
        "Spot"
    )

    nifty_expiry = nifty_metadata.get(
        "Expiry"
    )

    sensex_spot = sensex_metadata.get(
        "Spot"
    )

    sensex_expiry = sensex_metadata.get(
        "Expiry"
    )

    if not universe:

        return {
            "Status": "OPTION_UNIVERSE_UNAVAILABLE",
            "Index Metadata": index_metadata,
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    print()
    print(
        "COMBINED OBSERVATION UNIVERSE: "
        f"{len(universe)} contracts"
    )

    print(
        f"NIFTY contracts: "
        f"{nifty_metadata.get('Universe Count', 0)}"
    )

    print(
        f"SENSEX contracts: "
        f"{sensex_metadata.get('Universe Count', 0)}"
    )

    # ---------------------------------------------------------
    # Genuine 09:15 baseline
    # ---------------------------------------------------------

    stored_baseline = load_today_baseline()

    print(
        "09:15 baseline:",
        "AVAILABLE"
        if stored_baseline is not None
        else "NOT AVAILABLE",
    )

    # ---------------------------------------------------------
    # Initial snapshot
    # ---------------------------------------------------------

    print()
    print("Getting initial option snapshot...")

    initial_quote = _quote_initial_data_multi(
        kite,
        universe,
    )

    print(
        f"Initial quote received: "
        f"{len(initial_quote)} contracts"
    )

    if not initial_quote:

        return {
            "Status": "INITIAL_QUOTE_EMPTY",
            "NIFTY Spot": nifty_spot,
            "Expiry": nifty_expiry,
            "Expiries": nifty_metadata.get("Expiries", []),
            "Live Order": LIVE_ORDER,
            "Paper Trade": PAPER_TRADE,
        }

    if observation_store is None:
        observation_store = create_intraday_observation_store()

    if lifecycle_store is None:
        lifecycle_store = {}

    if recovery_journey_store is None:
        recovery_journey_store = {}

    # ---------------------------------------------------------
    # Record initial observation
    # ---------------------------------------------------------

    initial_results = []

    for instrument in universe:

        key = (
            f"{instrument['Exchange']}:"
            f"{instrument['tradingsymbol']}"
        )

        quote_item = initial_quote.get(key)

        if not quote_item:
            continue

        observation = _build_observation_result(
            instrument,
            quote_item,
            stored_baseline,
        )

        if observation:
            initial_results.append(
                observation
            )

    record_scan_observations(
        observation_store,
        {
            "Results": initial_results,
        },
    )

    print(
        f"Initial observations recorded: "
        f"{len(initial_results)}"
    )

    # ---------------------------------------------------------
    # Repeated observations
    # ---------------------------------------------------------

    observation_history = []

    for observation_number in range(
        1,
        max_observations + 1,
    ):

        print()
        print("=" * 70)
        print(
            f"OBSERVATION "
            f"{observation_number}/"
            f"{max_observations}"
        )
        print(
            f"Timestamp: {_timestamp()}"
        )
        print("=" * 70)

        try:

            prices = _ltp_batch_multi(
                kite,
                universe,
            )

        except Exception as exc:

            print(
                f"LTP ERROR: "
                f"{type(exc).__name__}: {exc}"
            )

            observation_history.append(
                {
                    "Observation": observation_number,
                    "Status": "LTP_ERROR",
                    "Error": str(exc),
                    "Timestamp": _timestamp(),
                }
            )

            time.sleep(
                interval_seconds
            )

            continue

        current_results = []

        for instrument in universe:

            symbol = instrument.get(
                "tradingsymbol"
            )

            if not symbol:
                continue

            key = (
                f"{instrument.get('Exchange', 'NFO')}:"
                f"{symbol}"
            )

            latest_price = prices.get(key)

            if latest_price is None:
                continue

            current_results.append(
                {
                    "Trading Symbol": symbol,
                    "Instrument Token": instrument.get("instrument_token"),
                    "Underlying": instrument.get(
                        "Underlying",
                        "NIFTY",
                    ),
                    "Exchange": instrument.get(
                        "Exchange",
                        "NFO",
                    ),
                    "Option Type": instrument.get(
                        "instrument_type"
                    ),
                    "Strike": float(
                        instrument.get(
                            "strike",
                            0,
                        )
                    ),
                    "Expiry": instrument.get(
                        "expiry"
                    ),
                    "Latest Price": float(
                        latest_price
                    ),
                    "Observation Timestamp": (
                        _timestamp()
                    ),
                    "Live Order": False,
                    "Paper Trade": False,
                }
            )

        record_result = record_scan_observations(
            observation_store,
            {
                "Results": current_results,
            },
        )

        analysis = analyze_intraday_store(
            observation_store
        )
        update_candidate_lifecycle(
            lifecycle_store,
            analysis,
        )

        print_lifecycle_summary(
            lifecycle_store
        )

        print_recovery_candidates(
            lifecycle_store
        )

        recovery_candidates = build_recovery_candidates(
            lifecycle_store
        )

        update_recovery_journey(
            recovery_journey_store,
            recovery_candidates,
        )

        print_recovery_journey(
            recovery_journey_store
        )

        observation_history.append(
            {
                "Observation": observation_number,
                "Timestamp": _timestamp(),
                "LTP Count": len(prices),
                "Recorded": record_result.get(
                    "Observations Recorded",
                    0,
                ),
                "Session Movers": _get_session_movers(analysis),
                "Analysis": analysis,
            }
        )

        print(
            f"LTP response: "
            f"{len(prices)}/"
            f"{len(universe)}"
        )

        print(
            f"Observations recorded: "
            f"{record_result.get('Observations Recorded', 0)}"
        )

        _print_active_movement(
            analysis
        )

        _print_session_movers(
            analysis
        )

        _print_top_movers(
            analysis
        )

        if observation_number < max_observations:

            print()
            print(
                f"Waiting "
                f"{interval_seconds}s..."
            )

            time.sleep(
                interval_seconds
            )

    # ---------------------------------------------------------
    # Final summary
    # ---------------------------------------------------------

    store_summary = (
        get_intraday_store_summary(
            observation_store
        )
    )

    final_analysis = analyze_intraday_store(
        observation_store
    )

    print()
    print("=" * 70)
    print("V21.2.19-A OBSERVATION COMPLETE")
    print("=" * 70)

    print(
        f"Tracked Symbols: "
        f"{store_summary['Tracked Symbols']}"
    )

    print(
        f"Total Observations: "
        f"{store_summary['Total Observations']}"
    )

    _print_active_movement(
        final_analysis
    )

    _print_session_movers(
        final_analysis
    )

    _print_top_movers(
        final_analysis
    )

    return {
        "Status": "PERSISTENT_OBSERVER_COMPLETE",
        "NIFTY Spot": nifty_spot,
        "NIFTY Expiry": nifty_expiry,
        "SENSEX Spot": sensex_spot,
        "SENSEX Expiry": sensex_expiry,
        "Index Metadata": index_metadata,
        "Universe Count": len(universe),
        "Universe By Underlying": (
            _summarize_universe_by_underlying(index_metadata)
        ),
        "Observation Count": max_observations,
        "Interval Seconds": interval_seconds,
        "Store Summary": store_summary,
        "Observation History": observation_history,
        "Observation Store": observation_store,
        "Session Movers": _get_session_movers(final_analysis),
        "Final Analysis": final_analysis,
        "Candidate Lifecycle": lifecycle_store,
        "Recovery Journey": get_recovery_journey_summary(
            recovery_journey_store
        ),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


if __name__ == "__main__":

    print(
        "This module requires an authenticated Kite session."
    )
    print(
        "Use run_persistent_observer(kite, ...) "
        "from the JKJ runtime."
    )
