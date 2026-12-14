"""
JKJ AI Trader
Intraday Option Paper Coordinator V9 Test

Wisdom Before Wealth.

Purpose:
Test the V9 Option Paper Coordinator independently.

No broker.
No Zerodha.
No live orders.
"""

from modules.intraday_option_paper_coordinator import (
    open_option_paper_position
)

from unittest.mock import patch
import modules.intraday_option_paper_coordinator as coordinator_module


# ---------------------------------------------------------
# TEST HELPERS
# ---------------------------------------------------------

def strong_entry_result():
    return {
        "Status": "READY",
        "Decision": "STRONG ENTRY CANDIDATE",
        "Momentum Score": 90,
    }


def normal_entry_result():
    return {
        "Status": "READY",
        "Decision": "ENTRY CANDIDATE",
        "Momentum Score": 82,
    }


def no_trade_result():
    return {
        "Status": "READY",
        "Decision": "NO TRADE",
        "Momentum Score": 70,
    }


def run_success_case(**arguments):
    quantity = int(arguments["quantity"])
    lot_size = arguments["lot_size"]

    simulated_trade = {
        "Status": "OPEN",
        "Trade ID": "TEST-V9-SUCCESS",
        "Lot Size": lot_size,
        "Original Quantity": quantity,
        "Current Quantity": quantity,
    }

    with patch.object(
        coordinator_module,
        "open_paper_trade",
        return_value=simulated_trade,
    ) as mocked_open:
        result = open_option_paper_position(**arguments)

    return result, mocked_open


# ---------------------------------------------------------
# TEST 1 — STRONG OPTION PAPER ENTRY
# ---------------------------------------------------------

print()
print("TEST 1 — STRONG OPTION PAPER ENTRY")
print("-" * 55)

result, mocked_open = run_success_case(
    entry_result=strong_entry_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=95.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Trading Symbol:", result["Trading Symbol"])
print("Option Type:", result["Option Type"])
print("Entry Price:", result["Entry Price"])
print("Quantity:", result["Quantity"])
print("Stop Loss:", result["Stop Loss"])
print("Target Price:", result["Target Price"])

assert result["Status"] == "READY"
assert result["Decision"] == "PAPER TRADE OPENED"
assert result["Trading Symbol"] == "NIFTY15SEP2623300CE"
assert result["Option Type"] == "CE"
assert result["Entry Price"] == 100.00
assert result["Quantity"] == 75
assert mocked_open.called
assert mocked_open.call_args.kwargs["quantity"] == 75
assert mocked_open.call_args.kwargs["lot_size"] == 25

assert result["Stop Loss"] == 95.00
assert result["Target Price"] == 112.50
assert isinstance(result["Paper Trade"], dict)
assert mocked_open.called
assert mocked_open.call_args.kwargs["quantity"] == 75
assert mocked_open.call_args.kwargs["lot_size"] == 25


print("PASS")


# ---------------------------------------------------------
# TEST 2 — NORMAL OPTION PAPER ENTRY
# ---------------------------------------------------------

print()
print("TEST 2 — NORMAL OPTION PAPER ENTRY")
print("-" * 55)

result, mocked_open = run_success_case(
    entry_result=normal_entry_result(),
    trading_symbol="NIFTY15SEP2623400PE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23400,
    option_type="PE",
    entry_price=120.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=114.00,
    target_price=132.00,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])

assert result["Status"] == "READY"
assert result["Decision"] == "PAPER TRADE OPENED"
assert result["Option Type"] == "PE"
assert result["Quantity"] == 75

print("PASS")


# ---------------------------------------------------------
# TEST 3 — NO TRADE MUST NOT OPEN PAPER POSITION
# ---------------------------------------------------------

print()
print("TEST 3 — NO TRADE MUST NOT OPEN PAPER POSITION")
print("-" * 55)

result = open_option_paper_position(
    entry_result=no_trade_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=95.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"
assert "Paper Trade" not in result

print("PASS")


# ---------------------------------------------------------
# TEST 4 — INVALID ENTRY RESULT
# ---------------------------------------------------------

print()
print("TEST 4 — INVALID ENTRY RESULT")
print("-" * 55)

result = open_option_paper_position(
    entry_result="INVALID",
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=95.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 5 — INVALID OPTION TYPE
# ---------------------------------------------------------

print()
print("TEST 5 — INVALID OPTION TYPE")
print("-" * 55)

result = open_option_paper_position(
    entry_result=strong_entry_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="XX",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=95.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 6 — INVALID QUANTITY
# ---------------------------------------------------------

print()
print("TEST 6 — INVALID QUANTITY")
print("-" * 55)

result = open_option_paper_position(
    entry_result=strong_entry_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=0,
    stop_loss_price=95.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 7 — INVALID STOP LOSS
# ---------------------------------------------------------

print()
print("TEST 7 — INVALID STOP LOSS")
print("-" * 55)

result = open_option_paper_position(
    entry_result=strong_entry_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=105.00,
    target_price=112.50,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 8 — INVALID TARGET
# ---------------------------------------------------------

print()
print("TEST 8 — INVALID TARGET")
print("-" * 55)

result = open_option_paper_position(
    entry_result=strong_entry_result(),
    trading_symbol="NIFTY15SEP2623300CE",
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    entry_price=100.00,
    quantity=75,
    lot_size=25,
    stop_loss_price=95.00,
    target_price=98.00,
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# NUMERIC EDGE-CASE VALIDATION TESTS
# ---------------------------------------------------------

import math
from unittest.mock import patch
import modules.intraday_option_paper_coordinator as coordinator_module


def run_numeric_edge_case(**overrides):
    arguments = {
        "entry_result": strong_entry_result(),
        "trading_symbol": "NIFTY15SEP2623300CE",
        "underlying": "NIFTY",
        "expiry": "2026-09-15",
        "strike": 23300,
        "option_type": "CE",
        "entry_price": 100.0,
        "quantity": 75,
        "lot_size": 25,
        "stop_loss_price": 95.0,
        "target_price": 112.5,
    }
    arguments.update(overrides)

    with patch.object(
        coordinator_module,
        "open_paper_trade",
        return_value={"Status": "OPEN", "Trade ID": "TEST-EDGE"},
    ) as mocked_open:
        result = open_option_paper_position(**arguments)

    return result, mocked_open


print()
print("NUMERIC EDGE-CASE VALIDATION TESTS")
print("-" * 55)

invalid_cases = [
    ("NaN entry price", {"entry_price": float("nan")}),
    ("Infinite entry price", {"entry_price": float("inf")}),
    ("Infinite stop loss", {"stop_loss_price": float("inf")}),
    ("NaN target price", {"target_price": float("nan")}),
    ("Boolean entry price", {"entry_price": True}),
    ("Boolean quantity", {"quantity": True}),
    ("Boolean stop loss", {"stop_loss_price": False}),
    ("Boolean target price", {"target_price": True}),
    ("Fractional quantity", {"quantity": 65.5}),
    ("Zero quantity", {"quantity": 0}),
    ("Negative quantity", {"quantity": -5}),
    ("Missing lot size", {"lot_size": None}),
    ("Boolean lot size", {"lot_size": True}),
    ("Zero lot size", {"lot_size": 0}),
    ("Quantity not a lot multiple", {"quantity": 70}),
]

for label, overrides in invalid_cases:
    result, mocked_open = run_numeric_edge_case(**overrides)
    assert result["Decision"] == "NO TRADE", (
        f"{label}: expected NO TRADE, got {result!r}"
    )
    assert not mocked_open.called, (
        f"{label}: trade engine was called for invalid input"
    )
    print(f"PASS — {label}")

result, mocked_open = run_numeric_edge_case(quantity=65.0, lot_size=65)
assert result["Decision"] == "PAPER TRADE OPENED", (
    f"Whole-number float quantity should be accepted: {result!r}"
)
assert result["Quantity"] == 65, (
    f"Quantity was not normalized to integer 65: {result!r}"
)
assert isinstance(result["Quantity"], int), (
    f"Expected integer quantity, got {type(result['Quantity']).__name__}"
)
assert mocked_open.called, "Expected valid input to reach the mocked engine"
assert mocked_open.call_args.kwargs["quantity"] == 65
assert mocked_open.call_args.kwargs["lot_size"] == 65
print("PASS — whole-number float quantity normalized to integer")


# ---------------------------------------------------------
# COMPLETE
# ---------------------------------------------------------

print()
print("=" * 55)
print("JKJ OPTION PAPER COORDINATOR V9 TEST COMPLETE")
print("=" * 55)
# ---------------------------------------------------------
# TEST 9 — FAILED TRADE CREATION MUST NOT REPORT SUCCESS
# ---------------------------------------------------------

from unittest.mock import patch
import modules.intraday_option_paper_coordinator as coordinator_module

print()
print("TEST 9 — FAILED TRADE CREATION MUST NOT REPORT SUCCESS")
print("-" * 55)

with patch.object(
    coordinator_module,
    "open_paper_trade",
    return_value={
        "Status": "ERROR",
        "Reason": "Simulated trade-creation failure",
    },
):
    result = open_option_paper_position(
        entry_result=strong_entry_result(),
        trading_symbol="NIFTY15SEP2623300CE",
        underlying="NIFTY",
        expiry="2026-09-15",
        strike=23300,
        option_type="CE",
        entry_price=100.00,
        quantity=75,
        lot_size=25,
        stop_loss_price=95.00,
        target_price=112.50,
    )

print("Status:", result["Status"])
print("Decision:", result["Decision"])

assert result["Decision"] != "PAPER TRADE OPENED", (
    "Coordinator incorrectly reported success after trade creation failed."
)

print("PASS")
