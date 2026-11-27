"""
JKJ AI Trader
V12.4 — Recovered Paper-Position Manager

Fail-closed recovery and monitoring of existing V11 paper positions.
No live orders, no entries, and no automatic retries.
"""

from modules.nifty_option_v17_5_zerodha_contract_validation import (
    validate_zerodha_contract,
)
from modules.intraday_zerodha_option_adapter import adapt_zerodha_option_quote
from modules.intraday_option_market_data import create_option_market_data
from modules.intraday_option_real_market_observer import observe_option_market
from modules.intraday_option_observation_record import create_option_observation_record
from modules.paper_trade_journal import get_trade_snapshot


def _result(status, reason, **extra):
    return {"Status": status, "Reason": reason, **extra}


def _positive_int(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
    )


def _finite_positive(value):
    import math
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value > 0
    )


def _validate_trade(trade):
    if not isinstance(trade, dict):
        return "Recovered trade is not a dictionary."

    required = (
        "Trade ID", "Status", "Symbol", "Instrument Token",
        "Expiry", "Strike", "Option Type", "Underlying",
        "Entry Price", "Original Quantity", "Current Quantity",
    )
    if any(field not in trade for field in required):
        return "Recovered trade is missing required fields."

    if trade["Status"] != "OPEN":
        return "Recovered trade is not OPEN."
    if not isinstance(trade["Trade ID"], str) or not trade["Trade ID"].strip():
        return "Trade ID is invalid."
    if not isinstance(trade["Symbol"], str) or not trade["Symbol"].strip():
        return "Trading symbol is invalid."
    if not _positive_int(trade["Instrument Token"]):
        return "Instrument token must be a positive integer."
    if trade["Underlying"] != "NIFTY":
        return "Only NIFTY option positions are supported."
    if trade["Option Type"] not in ("CE", "PE"):
        return "Option type must be CE or PE."
    if not _finite_positive(trade["Strike"]):
        return "Strike is invalid."
    if not _finite_positive(trade["Entry Price"]):
        return "Entry price is invalid."
    for field in ("Original Quantity", "Current Quantity"):
        if not _positive_int(trade[field]):
            return f"{field} must be a positive integer."
    if trade["Current Quantity"] > trade["Original Quantity"]:
        return "Current quantity exceeds original quantity."
    return None


def _safe_instrument_match(instruments, trade):
    if not isinstance(instruments, list):
        return None, "NFO instrument master is not a list."

    matches = [
        item for item in instruments
        if isinstance(item, dict)
        and item.get("tradingsymbol") == trade["Symbol"]
    ]
    if len(matches) != 1:
        return None, "Expected exactly one matching NFO instrument."

    item = matches[0]
    if not _positive_int(item.get("instrument_token")):
        return None, "NFO instrument token is invalid."
    if not isinstance(item.get("expiry"), str) or not item["expiry"]:
        return None, "NFO expiry is invalid."
    if not _finite_positive(item.get("strike")):
        return None, "NFO strike is invalid."
    if item.get("instrument_type") not in ("CE", "PE"):
        return None, "NFO option type is invalid."
    if not _positive_int(item.get("lot_size")):
        return None, "NFO lot size is invalid."

    expected = {
        "tradingsymbol": trade["Symbol"],
        "instrument_token": trade["Instrument Token"],
        "expiry": trade["Expiry"],
        "strike": trade["Strike"],
        "instrument_type": trade["Option Type"],
        "lot_size": item["lot_size"],
    }
    validation = validate_zerodha_contract(instruments, expected)
    if not isinstance(validation, dict) or validation.get("Status") != "CONTRACT_VALIDATED":
        return None, "Current NFO contract validation failed."
    return item, None


def recover_and_monitor_open_positions(
    kite,
    recover_open_trades,
    load_nfo_instruments,
    fetch_quotes,
    monitor_position,
    process_exit,
):
    """Recover, validate and monitor open V11 paper positions sequentially."""

    try:
        trades = recover_open_trades()
    except Exception:
        return _result("ERROR", "Open paper-trade recovery failed.")

    if not isinstance(trades, list):
        return _result("ERROR", "Recovery did not return a trade list.")
    if not trades:
        return _result("NO_OPEN_POSITIONS", "No open paper positions.")

    try:
        instruments = load_nfo_instruments(kite)
    except Exception:
        return _result("ERROR", "NFO instrument master could not be loaded.")

    if not isinstance(instruments, list):
        return _result("ERROR", "NFO instrument master is invalid.")

    completed = 0
    for trade in trades:
        reason = _validate_trade(trade)
        if reason:
            return _result("BLOCKED", reason, Completed_Positions=completed)

        instrument, reason = _safe_instrument_match(instruments, trade)
        if reason:
            return _result("BLOCKED", reason, Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        try:
            raw_quote = fetch_quotes(kite, trade["Symbol"])
        except Exception:
            return _result("ERROR", "Quote request failed.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        quote_key = f"NFO:{trade['Symbol']}"
        if not isinstance(raw_quote, dict) or not isinstance(raw_quote.get(quote_key), dict):
            return _result("BLOCKED", "Expected raw broker quote is missing.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        adapted = adapt_zerodha_option_quote(
            raw_quote, trade["Symbol"], trade["Instrument Token"],
            underlying="NIFTY",
        )
        if not isinstance(adapted, dict) or adapted.get("Status") in {"INVALID", "INCOMPLETE"}:
            return _result("BLOCKED", "Broker quote could not be adapted.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        raw = raw_quote[quote_key]
        if not isinstance(raw.get("ohlc"), dict):
            return _result("BLOCKED", "Quote OHLC data is invalid.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        market = create_option_market_data(
            trading_symbol=trade["Symbol"],
            instrument_token=trade["Instrument Token"],
            underlying="NIFTY",
            expiry=trade["Expiry"],
            strike=trade["Strike"],
            option_type=trade["Option Type"],
            current_price=raw.get("last_price"),
            open_price=raw["ohlc"].get("open"),
            high_price=raw["ohlc"].get("high"),
            low_price=raw["ohlc"].get("low"),
            volume=raw.get("volume"),
            timestamp=raw.get("last_trade_time"),
        )
        if not isinstance(market, dict) or market.get("Status") != "READY":
            return _result("BLOCKED", "V3 market-data validation failed.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        observed = observe_option_market(market)
        if (
            not isinstance(observed, dict)
            or observed.get("Status") != "READY"
            or observed.get("Data Status") != "VALID"
            or observed.get("Trading Symbol") != trade["Symbol"]
            or observed.get("Instrument Token") != trade["Instrument Token"]
        ):
            return _result("BLOCKED", "V12.2 market observation is not valid.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        recorded = create_option_observation_record(observed)
        if (
            not isinstance(recorded, dict)
            or recorded.get("Status") != "RECORDED"
            or recorded.get("Data Status") != "VALID"
            or recorded.get("Trading Symbol") != trade["Symbol"]
            or recorded.get("Instrument Token") != trade["Instrument Token"]
        ):
            return _result("BLOCKED", "Observation recording failed.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        try:
            monitored = monitor_position(recorded, trade)
        except Exception:
            return _result("ERROR", "Paper-position monitoring failed.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        if not isinstance(monitored, dict) or monitored.get("Status") != "MONITORED":
            return _result("BLOCKED", "V12.3 paper-monitor bridge rejected the observation.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        v10 = monitored.get("V10 Result")
        if not isinstance(v10, dict):
            return _result("BLOCKED", "V10 monitor result is invalid.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        decision = v10.get("Decision")
        if decision == "HOLD":
            exit_signal = "HOLD"
        elif decision == "PARTIAL EXIT":
            return _result("BLOCKED", "V10 partial exit requires explicit V11 quantity reconciliation.", Trade_ID=trade["Trade ID"], Completed_Positions=completed)
        elif decision == "EXIT":
            exit_result = v10.get("Exit Result")
            if not isinstance(exit_result, dict):
                return _result("BLOCKED", "V10 exit reason is unavailable.",
                               Trade_ID=trade["Trade ID"],
                               Completed_Positions=completed)
            exit_reason = exit_result.get("Exit Reason")
            mapping = {
                "STOP LOSS": "STOP LOSS",
                "TARGET REACHED": "TARGET",
                "MOMENTUM REVERSAL": "MOMENTUM REVERSAL",
                "TIME EXIT": "TIME EXIT",
            }
            exit_signal = mapping.get(exit_reason)
            if exit_signal is None:
                return _result("BLOCKED", "V10 exit reason has no approved V11 mapping.",
                               Trade_ID=trade["Trade ID"],
                               Completed_Positions=completed)
        else:
            return _result("BLOCKED", "V10 decision is not recognized.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        try:
            exit_result = process_exit(
                trade=trade,
                current_price=recorded["Current Price"],
                exit_signal=exit_signal,
            )
        except Exception:
            return _result("ERROR", "V11 paper-exit processing raised an exception.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        if not isinstance(exit_result, dict) or exit_result.get("Status") not in {"HOLD", "RECORDED"}:
            return _result("ERROR", "V11 paper-exit result is not confirmed.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        try:
            persisted = get_trade_snapshot(trade["Trade ID"])
        except Exception:
            return _result("ERROR", "Persisted trade snapshot could not be verified.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        if not isinstance(persisted, dict):
            return _result("ERROR", "Persisted trade snapshot is missing.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)
        if exit_result.get("Status") == "HOLD":
            expected_quantity = trade.get("Current Quantity")
            expected_status = "OPEN"
        else:
            expected_quantity = exit_result.get("Remaining Quantity")
            expected_status = exit_result.get("Trade Status")

        persisted_quantity = persisted.get("Current Quantity")
        if (
            persisted.get("Trade ID") != trade["Trade ID"]
            or expected_status not in {"OPEN", "CLOSED"}
            or expected_quantity is None
            or isinstance(expected_quantity, bool)
            or not isinstance(expected_quantity, int)
            or expected_quantity < 0
            or isinstance(persisted_quantity, bool)
            or not isinstance(persisted_quantity, int)
            or persisted_quantity != expected_quantity
            or persisted.get("Status") != expected_status
            or (expected_status == "OPEN" and persisted_quantity <= 0)
            or (expected_status == "CLOSED" and persisted_quantity != 0)
        ):
            return _result("ERROR", "Persisted position does not reconcile with V11 result.",
                           Trade_ID=trade["Trade ID"],
                           Completed_Positions=completed)

        if decision == "HOLD" and exit_result.get("Status") == "RECORDED":
            return _result(
                "DECISION_MISMATCH",
                "V10 HOLD conflicted with a V11 recorded paper exit. Journal reconciled; no retry attempted.",
                Trade_ID=trade["Trade ID"],
                Persisted_Status=persisted.get("Status"),
                Persisted_Quantity=persisted_quantity,
                Completed_Positions=completed,
            )

        completed += 1

    return _result("COMPLETED", "All recovered positions were processed.",
                   Completed_Positions=completed)
