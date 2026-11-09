"""
JKJ AI Trader
Test — Intraday Option Momentum Adapter V5

35 regression tests:
- 8 original V4 tests
- 13 additional option-history tests
- 8 underlying-history tests
"""

import numpy as np
import pandas as pd

from modules.intraday_option_momentum_adapter import (
    prepare_option_momentum_data,
    prepare_underlying_momentum_data
)


print("=" * 55)
print("JKJ OPTION MOMENTUM ADAPTER V5 TEST")
print("=" * 55)


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

rows = []

for i in range(25):
    rows.append(
        {
            "Open": 100 + i,
            "High": 102 + i,
            "Low": 99 + i,
            "Close": 101 + i,
            "Volume": 100000 + (i * 5000),
        }
    )

valid_history = pd.DataFrame(rows).astype(float)


def report_test(number, description, result):
    print()
    print(f"TEST {number} — {description}")
    print("-" * 55)
    print("Status:", result["Status"])
    if result["Status"] == "INVALID":
        print("Reasons:", result["Reasons"])


def assert_invalid(result):
    assert result["Status"] == "INVALID"
    assert "Reasons" in result
    assert isinstance(result["Reasons"], list)
    assert len(result["Reasons"]) > 0


def assert_ready(result):
    assert result["Status"] == "READY"
    assert result["Data Status"] == "VALID"
    assert isinstance(result["Momentum Data"], pd.DataFrame)


# ---------------------------------------------------------
# ORIGINAL V4 TESTS — 1 TO 8
# ---------------------------------------------------------

# TEST 1 — VALID OPTION HISTORY

result = prepare_option_momentum_data(valid_history)

report_test(1, "VALID OPTION HISTORY", result)

assert_ready(result)
assert result["Bars"] == 25

print("PASS")


# TEST 2 — DATA STRUCTURE

print()
print("TEST 2 — DATA STRUCTURE")
print("-" * 55)

momentum_data = result["Momentum Data"]

print(momentum_data.head())

assert isinstance(momentum_data, pd.DataFrame)
assert list(momentum_data.columns) == [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume"
]
assert len(momentum_data) == 25

print("PASS")


# TEST 3 — NUMERIC CONVERSION

text_history = valid_history.copy()

for column in ["Open", "High", "Low", "Close", "Volume"]:
    text_history[column] = text_history[column].astype(str)

result = prepare_option_momentum_data(text_history)

report_test(3, "NUMERIC CONVERSION", result)

assert_ready(result)
assert pd.api.types.is_numeric_dtype(
    result["Momentum Data"]["Close"]
)
assert pd.api.types.is_numeric_dtype(
    result["Momentum Data"]["Volume"]
)

print("PASS")


# TEST 4 — INSUFFICIENT DATA

short_history = valid_history.head(10)

result = prepare_option_momentum_data(short_history)

report_test(4, "INSUFFICIENT DATA", result)

assert_invalid(result)

print("PASS")


# TEST 5 — MISSING COLUMN

missing_history = valid_history.drop(columns=["Volume"])

result = prepare_option_momentum_data(missing_history)

report_test(5, "MISSING COLUMN", result)

assert_invalid(result)

print("PASS")


# TEST 6 — INVALID CLOSE PRICE

invalid_price_history = valid_history.copy()
invalid_price_history.loc[0, "Close"] = 0

result = prepare_option_momentum_data(invalid_price_history)

report_test(6, "INVALID CLOSE PRICE", result)

assert_invalid(result)

print("PASS")


# TEST 7 — NEGATIVE VOLUME

invalid_volume_history = valid_history.copy()
invalid_volume_history.loc[0, "Volume"] = -100

result = prepare_option_momentum_data(invalid_volume_history)

report_test(7, "NEGATIVE VOLUME", result)

assert_invalid(result)

print("PASS")


# TEST 8 — INVALID INPUT TYPE

result = prepare_option_momentum_data("INVALID")

report_test(8, "INVALID INPUT TYPE", result)

assert_invalid(result)

print("PASS")


# ---------------------------------------------------------
# ADDITIONAL OPTION-HISTORY TESTS — 9 TO 21
# ---------------------------------------------------------

# TEST 9 — INFINITE OPEN

history = valid_history.copy()
history.loc[0, "Open"] = np.inf

result = prepare_option_momentum_data(history)

report_test(9, "INFINITE OPEN", result)

assert_invalid(result)

print("PASS")


# TEST 10 — INFINITE HIGH

history = valid_history.copy()
history.loc[0, "High"] = np.inf

result = prepare_option_momentum_data(history)

report_test(10, "INFINITE HIGH", result)

assert_invalid(result)

print("PASS")


# TEST 11 — NAN CLOSE

history = valid_history.copy()
history.loc[0, "Close"] = np.nan

result = prepare_option_momentum_data(history)

report_test(11, "NAN CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 12 — ZERO OPEN

history = valid_history.copy()
history.loc[0, "Open"] = 0

result = prepare_option_momentum_data(history)

report_test(12, "ZERO OPEN", result)

assert_invalid(result)

print("PASS")


# TEST 13 — NEGATIVE HIGH

history = valid_history.copy()
history.loc[0, "High"] = -1

result = prepare_option_momentum_data(history)

report_test(13, "NEGATIVE HIGH", result)

assert_invalid(result)

print("PASS")


# TEST 14 — NEGATIVE LOW

history = valid_history.copy()
history.loc[0, "Low"] = -1

result = prepare_option_momentum_data(history)

report_test(14, "NEGATIVE LOW", result)

assert_invalid(result)

print("PASS")


# TEST 15 — HIGH BELOW CLOSE

history = valid_history.copy()
history.loc[0, "High"] = 100

result = prepare_option_momentum_data(history)

report_test(15, "HIGH BELOW CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 16 — LOW ABOVE CLOSE

history = valid_history.copy()
history.loc[0, "Low"] = 102

result = prepare_option_momentum_data(history)

report_test(16, "LOW ABOVE CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 17 — NEGATIVE INFINITY IN VOLUME

history = valid_history.copy()
history.loc[0, "Volume"] = -np.inf

result = prepare_option_momentum_data(history)

report_test(17, "NEGATIVE INFINITY IN VOLUME", result)

assert_invalid(result)

print("PASS")


# TEST 18 — ZERO VOLUME ACCEPTED

history = valid_history.copy()
history.loc[0, "Volume"] = 0

result = prepare_option_momentum_data(history)

report_test(18, "ZERO VOLUME ACCEPTED", result)

assert_ready(result)

print("PASS")


# TEST 19 — EXACTLY 20 VALID BARS

history = valid_history.head(20).copy()

result = prepare_option_momentum_data(history)

report_test(19, "EXACTLY 20 VALID BARS", result)

assert_ready(result)
assert result["Bars"] == 20

print("PASS")


# TEST 20 — ORIGINAL INPUT REMAINS UNCHANGED

history = valid_history.copy(deep=True)
original = history.copy(deep=True)

result = prepare_option_momentum_data(history)

report_test(20, "ORIGINAL INPUT REMAINS UNCHANGED", result)

assert_ready(result)
pd.testing.assert_frame_equal(history, original)

print("PASS")


# TEST 21 — ONE INVALID CANDLE REJECTS ENTIRE HISTORY

history = valid_history.copy()
history.loc[12, "High"] = history.loc[12, "Close"] - 1

result = prepare_option_momentum_data(history)

report_test(
    21,
    "ONE INVALID CANDLE REJECTS ENTIRE HISTORY",
    result
)

assert_invalid(result)

print("PASS")


# ---------------------------------------------------------
# BOOLEAN AND COMPLEX OPTION-DATA TESTS — 30 TO 33
# ---------------------------------------------------------

# TEST 30 — BOOLEAN OPEN REJECTED

history = valid_history.astype(object)
history.loc[0, "Open"] = True

result = prepare_option_momentum_data(history)

report_test(30, "BOOLEAN OPEN REJECTED", result)
assert_invalid(result)
print("PASS")


# TEST 31 — COMPLEX OPEN REJECTED

history = valid_history.astype(object)
history.loc[0, "Open"] = 100 + 2j

result = prepare_option_momentum_data(history)

report_test(31, "COMPLEX OPEN REJECTED", result)
assert_invalid(result)
print("PASS")


# TEST 32 — BOOLEAN VOLUME REJECTED

history = valid_history.astype(object)
history.loc[0, "Volume"] = True

result = prepare_option_momentum_data(history)

report_test(32, "BOOLEAN VOLUME REJECTED", result)
assert_invalid(result)
print("PASS")


# TEST 33 — COMPLEX VOLUME REJECTED

history = valid_history.astype(object)
history.loc[0, "Volume"] = 1000 + 2j

result = prepare_option_momentum_data(history)

report_test(33, "COMPLEX VOLUME REJECTED", result)
assert_invalid(result)
print("PASS")


# ---------------------------------------------------------
# UNDERLYING-HISTORY TESTS — 22 TO 29
# ---------------------------------------------------------

underlying_history = pd.DataFrame(
    {
        "Close": [
            24000 + (i * 10)
            for i in range(20)
        ]
    }
).astype(float)


# TEST 22 — VALID UNDERLYING HISTORY

result = prepare_underlying_momentum_data(
    underlying_history
)

report_test(22, "VALID UNDERLYING HISTORY", result)

assert_ready(result)
assert result["Bars"] == 20
assert list(result["Momentum Data"].columns) == ["Close"]

print("PASS")


# TEST 23 — MISSING UNDERLYING CLOSE

history = underlying_history.rename(
    columns={"Close": "Last"}
)

result = prepare_underlying_momentum_data(history)

report_test(23, "MISSING UNDERLYING CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 24 — FEWER THAN SIX UNDERLYING BARS

history = underlying_history.head(5)

result = prepare_underlying_momentum_data(history)

report_test(24, "FEWER THAN SIX UNDERLYING BARS", result)

assert_invalid(result)

print("PASS")


# TEST 25 — NAN UNDERLYING CLOSE

history = underlying_history.copy()
history.loc[0, "Close"] = np.nan

result = prepare_underlying_momentum_data(history)

report_test(25, "NAN UNDERLYING CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 26 — INFINITE UNDERLYING CLOSE

history = underlying_history.copy()
history.loc[0, "Close"] = np.inf

result = prepare_underlying_momentum_data(history)

report_test(26, "INFINITE UNDERLYING CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 27 — ZERO UNDERLYING CLOSE

history = underlying_history.copy()
history.loc[0, "Close"] = 0

result = prepare_underlying_momentum_data(history)

report_test(27, "ZERO UNDERLYING CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 28 — NEGATIVE UNDERLYING CLOSE

history = underlying_history.copy()
history.loc[0, "Close"] = -100

result = prepare_underlying_momentum_data(history)

report_test(28, "NEGATIVE UNDERLYING CLOSE", result)

assert_invalid(result)

print("PASS")


# TEST 29 — UNDERLYING INPUT REMAINS UNCHANGED

history = underlying_history.copy(deep=True)
original = history.copy(deep=True)

result = prepare_underlying_momentum_data(history)

report_test(29, "UNDERLYING INPUT REMAINS UNCHANGED", result)

assert_ready(result)
pd.testing.assert_frame_equal(history, original)

print("PASS")


# ---------------------------------------------------------
# BOOLEAN AND COMPLEX UNDERLYING TESTS — 34 TO 35
# ---------------------------------------------------------

# TEST 34 — BOOLEAN UNDERLYING CLOSE REJECTED

history = underlying_history.astype(object)
history.loc[0, "Close"] = True

result = prepare_underlying_momentum_data(history)

report_test(34, "BOOLEAN UNDERLYING CLOSE REJECTED", result)
assert_invalid(result)
print("PASS")


# TEST 35 — COMPLEX UNDERLYING CLOSE REJECTED

history = underlying_history.astype(object)
history.loc[0, "Close"] = 24000 + 2j

result = prepare_underlying_momentum_data(history)

report_test(35, "COMPLEX UNDERLYING CLOSE REJECTED", result)
assert_invalid(result)
print("PASS")


# ---------------------------------------------------------
# FINAL SUMMARY
# ---------------------------------------------------------

print()
print("=" * 55)
print("JKJ OPTION MOMENTUM ADAPTER V5 TEST COMPLETE")
print("TOTAL TESTS: 35")
print("EXPECTED RESULT: ALL PASS")
print("=" * 55)
