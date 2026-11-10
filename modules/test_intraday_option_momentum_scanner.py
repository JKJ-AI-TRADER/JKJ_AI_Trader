"""
JKJ AI Trader
Test — Intraday Option Momentum Scanner V5
"""

import pandas as pd

from modules.intraday_option_momentum_scanner import (
    scan_option_momentum
)


print("=" * 50)
print("JKJ OPTION MOMENTUM SCANNER V5 TEST")
print("=" * 50)


# ---------------------------------------------------------
# HELPER — CREATE OPTION HISTORY
# ---------------------------------------------------------

def create_history(
    start_price,
    price_step,
    volume_start,
    volume_step
):
    rows = []

    for i in range(30):

        open_price = (
            start_price
            + (i * price_step)
        )

        close_price = (
            open_price
            + price_step
        )

        high_price = close_price + 1
        low_price = open_price - 1

        volume = (
            volume_start
            + (i * volume_step)
        )

        rows.append(
            {
                "Open": open_price,
                "High": high_price,
                "Low": low_price,
                "Close": close_price,
                "Volume": volume,
            }
        )

    return pd.DataFrame(rows)


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

option_histories = {

    "NIFTY15SEP2623300CE":
        create_history(
            100,
            2.0,
            100000,
            10000
        ),

    "NIFTY15SEP2623300PE":
        create_history(
            100,
            1.0,
            100000,
            3000
        ),

    "NIFTY15SEP2623400CE":
        create_history(
            100,
            0.2,
            100000,
            500
        ),

    "NIFTY15SEP2623200PE":
        create_history(
            100,
            -0.2,
            100000,
            -500
        ),
}


option_context = {

    "NIFTY15SEP2623300CE": {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23300,
        "Option Type": "CE",
    },

    "NIFTY15SEP2623300PE": {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23300,
        "Option Type": "PE",
    },

    "NIFTY15SEP2623400CE": {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23400,
        "Option Type": "CE",
    },

    "NIFTY15SEP2623200PE": {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23200,
        "Option Type": "PE",
    },
}


# ---------------------------------------------------------
# TEST 1 — SCAN OPTIONS
# ---------------------------------------------------------

print()
print("TEST 1 — OPTION MOMENTUM SCAN")
print("-" * 50)

result = scan_option_momentum(
    option_histories,
    option_context
)

print("Status:", result["Status"])
print("Scanned Count:", result["Scanned Count"])
print("Result Count:", result["Result Count"])

assert result["Status"] == "READY"
assert result["Scanned Count"] == 4
assert result["Result Count"] == 4

print("PASS")


# ---------------------------------------------------------
# TEST 2 — RANKING
# ---------------------------------------------------------

print()
print("TEST 2 — MOMENTUM RANKING")
print("-" * 50)

for item in result["Ranked Opportunities"]:
    print(
        "Rank:",
        item["Rank"],
        "|",
        item["Trading Symbol"],
        "| Score:",
        item["Momentum Score"],
        "| Status:",
        item["Momentum Status"]
    )

scores = [
    item["Momentum Score"]
    for item in result["Ranked Opportunities"]
]

assert scores == sorted(
    scores,
    reverse=True
)

assert (
    result["Ranked Opportunities"][0]
    ["Trading Symbol"]
    == "NIFTY15SEP2623300CE"
)

print("PASS")


# ---------------------------------------------------------
# TEST 3 — RESULT STRUCTURE
# ---------------------------------------------------------

print()
print("TEST 3 — RESULT STRUCTURE")
print("-" * 50)

top_result = result["Ranked Opportunities"][0]

print(top_result)

assert "Trading Symbol" in top_result
assert "Underlying" in top_result
assert "Expiry" in top_result
assert "Strike" in top_result
assert "Option Type" in top_result
assert "Momentum Score" in top_result
assert "Momentum Status" in top_result
assert "Trade Candidate" in top_result
assert "Exhaustion Score" in top_result
assert "Rank" in top_result

assert top_result["Underlying"] == "NIFTY"
assert top_result["Strike"] == 23300
assert top_result["Option Type"] == "CE"

print("PASS")


# ---------------------------------------------------------
# TEST 4 — EMPTY INPUT
# ---------------------------------------------------------

print()
print("TEST 4 — EMPTY INPUT")
print("-" * 50)

result = scan_option_momentum(
    {}
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 5 — INVALID INPUT
# ---------------------------------------------------------

print()
print("TEST 5 — INVALID INPUT")
print("-" * 50)

result = scan_option_momentum(
    "INVALID"
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 6 — INVALID CONTEXT
# ---------------------------------------------------------

print()
print("TEST 6 — INVALID CONTEXT")
print("-" * 50)

result = scan_option_momentum(
    option_histories,
    option_context="INVALID"
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


print()
print("=" * 50)
print("JKJ OPTION MOMENTUM SCANNER V5 TEST COMPLETE")
print("=" * 50)
# =========================================================
# V6 TESTS — MULTI-INDEX AND VALIDATION
# =========================================================

from unittest.mock import patch


print()
print("=" * 55)
print("JKJ OPTION MOMENTUM SCANNER V6 ADDITIONAL TESTS")
print("=" * 55)


# ---------------------------------------------------------
# TEST 7 — MULTI-INDEX SUPPORT
# ---------------------------------------------------------

print()
print("TEST 7 — MULTI-INDEX SUPPORT")
print("-" * 50)

multi_histories = {
    "NIFTY_TEST_CE": create_history(100, 2.0, 100000, 10000),
    "BANKNIFTY_TEST_CE": create_history(200, 1.5, 100000, 8000),
    "SENSEX_TEST_CE": create_history(300, 1.0, 100000, 5000),
}

multi_context = {
    "NIFTY_TEST_CE": {"Underlying": "NIFTY"},
    "BANKNIFTY_TEST_CE": {"Underlying": "BANKNIFTY"},
    "SENSEX_TEST_CE": {"Underlying": "SENSEX"},
}

result = scan_option_momentum(
    multi_histories,
    multi_context
)

print("Status:", result["Status"])
print("Result Count:", result["Result Count"])

assert result["Status"] == "READY"
assert result["Result Count"] == 3
assert {
    item["Underlying"]
    for item in result["Ranked Opportunities"]
} == {"NIFTY", "BANKNIFTY", "SENSEX"}

print("PASS")


# ---------------------------------------------------------
# TEST 8 — MISSING INDEX IDENTITY
# ---------------------------------------------------------

print()
print("TEST 8 — MISSING INDEX IDENTITY")
print("-" * 50)

result = scan_option_momentum(
    {"MISSING_IDENTITY": create_history(100, 1, 100000, 1000)},
    {}
)

print("Status:", result["Status"])
print("Rejected:", result["Rejected Count"])

assert result["Status"] == "NO VALID CANDIDATES"
assert result["Result Count"] == 0
assert result["Rejected Count"] == 1

print("PASS")


# ---------------------------------------------------------
# TEST 9 — UNSUPPORTED INDEX
# ---------------------------------------------------------

print()
print("TEST 9 — UNSUPPORTED INDEX")
print("-" * 50)

result = scan_option_momentum(
    {"UNKNOWN_INDEX_CE": create_history(100, 1, 100000, 1000)},
    {"UNKNOWN_INDEX_CE": {"Underlying": "UNKNOWN"}}
)

assert result["Result Count"] == 0
assert result["Rejected Count"] == 1
assert "Unsupported underlying" in result["Rejected Candidates"][0]["Reasons"][0]

print("PASS")


# ---------------------------------------------------------
# TEST 10 — PARTIAL ACCEPTANCE
# ---------------------------------------------------------

print()
print("TEST 10 — PARTIAL ACCEPTANCE")
print("-" * 50)

partial_histories = {
    "VALID_NIFTY": create_history(100, 1, 100000, 1000),
    "INVALID_ID": create_history(100, 1, 100000, 1000),
    "VALID_SENSEX": create_history(200, 1, 100000, 1000),
}

partial_context = {
    "VALID_NIFTY": {"Underlying": "NIFTY"},
    "VALID_SENSEX": {"Underlying": "SENSEX"},
}

result = scan_option_momentum(
    partial_histories,
    partial_context
)

print("Results:", result["Result Count"])
print("Rejected:", result["Rejected Count"])

assert result["Result Count"] == 2
assert result["Rejected Count"] == 1
assert result["Scanned Count"] == 3

print("PASS")


# ---------------------------------------------------------
# TEST 11 — INSUFFICIENT HISTORY IS NO TRADE
# ---------------------------------------------------------

print()
print("TEST 11 — INSUFFICIENT HISTORY")
print("-" * 50)

short_history = create_history(100, 1, 100000, 1000).head(10)

result = scan_option_momentum(
    {"SHORT_HISTORY": short_history},
    {"SHORT_HISTORY": {"Underlying": "NIFTY"}}
)

item = result["Ranked Opportunities"][0]

print("Momentum Score:", item["Momentum Score"])
print("Momentum Status:", item["Momentum Status"])

assert result["Result Count"] == 1
assert result["Rejected Count"] == 0
assert item["Momentum Score"] == 0
assert item["Momentum Status"] == "NO TRADE"
assert item["Trade Candidate"] is False

print("PASS")


# ---------------------------------------------------------
# TEST 12 — MALFORMED ENGINE OUTPUTS
# ---------------------------------------------------------

print()
print("TEST 12 — MALFORMED ENGINE OUTPUTS")
print("-" * 50)

valid_context = {
    "BAD_STATUS": {"Underlying": "NIFTY"},
    "BAD_TRADE_FLAG": {"Underlying": "NIFTY"},
    "BAD_EXHAUSTION": {"Underlying": "NIFTY"},
    "BAD_REASONS": {"Underlying": "NIFTY"},
    "BAD_WARNINGS": {"Underlying": "NIFTY"},
    "MISSING_EXHAUSTION": {"Underlying": "NIFTY"},
    "INVALID_EXHAUSTION_RANGE": {"Underlying": "NIFTY"},
}

malformed_outputs = [
    {
        "Momentum Score": 50,
        "Momentum Status": None,
        "Trade Candidate": False,
        "Exhaustion Penalty": 0,
        "Reasons": [],
        "Warnings": [],
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": "False",
        "Exhaustion Penalty": 0,
        "Reasons": [],
        "Warnings": [],
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Exhaustion Penalty": float("nan"),
        "Reasons": [],
        "Warnings": [],
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Exhaustion Penalty": 0,
        "Reasons": "invalid",
        "Warnings": [],
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Exhaustion Penalty": 0,
        "Reasons": [],
        "Warnings": "invalid",
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Reasons": [],
        "Warnings": [],
    },
    {
        "Momentum Score": 50,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Exhaustion Penalty": -16,
        "Reasons": [],
        "Warnings": [],
    },
]

for symbol, mocked_output in zip(valid_context, malformed_outputs):
    with patch(
        "modules.intraday_option_momentum_scanner.analyse_intraday_momentum",
        return_value=mocked_output
    ):
        result = scan_option_momentum(
            {symbol: create_history(100, 1, 100000, 1000)},
            {symbol: valid_context[symbol]}
        )

        assert result["Result Count"] == 0
        assert result["Rejected Count"] == 1

print("All seven malformed engine outputs rejected.")
print("PASS")


# ---------------------------------------------------------
# TEST 13 — EXTREMELY LARGE SCORE
# ---------------------------------------------------------

print()
print("TEST 13 — EXTREMELY LARGE SCORE")
print("-" * 50)

large_score_output = {
    "Momentum Score": 10 ** 10000,
    "Momentum Status": "NO TRADE",
    "Trade Candidate": False,
    "Exhaustion Penalty": 0,
    "Reasons": [],
    "Warnings": [],
}

with patch(
    "modules.intraday_option_momentum_scanner.analyse_intraday_momentum",
    return_value=large_score_output
):
    result = scan_option_momentum(
        {"HUGE_SCORE": create_history(100, 1, 100000, 1000)},
        {"HUGE_SCORE": {"Underlying": "NIFTY"}}
    )

assert result["Result Count"] == 0
assert result["Rejected Count"] == 1

print("PASS")


# ---------------------------------------------------------
# TEST 14 — ENGINE EXCEPTION ISOLATION
# ---------------------------------------------------------

print()
print("TEST 14 — ENGINE EXCEPTION ISOLATION")
print("-" * 50)

def controlled_engine(history):
    if history is None:
        raise RuntimeError("Simulated engine failure")

    return {
        "Momentum Score": 25,
        "Momentum Status": "NO TRADE",
        "Trade Candidate": False,
        "Exhaustion Penalty": 0,
        "Reasons": [],
        "Warnings": [],
    }

with patch(
    "modules.intraday_option_momentum_scanner.analyse_intraday_momentum",
    side_effect=controlled_engine
):
    result = scan_option_momentum(
        {
            "ENGINE_FAILURE": None,
            "ENGINE_SUCCESS": create_history(100, 1, 100000, 1000),
        },
        {
            "ENGINE_FAILURE": {"Underlying": "NIFTY"},
            "ENGINE_SUCCESS": {"Underlying": "BANKNIFTY"},
        }
    )

assert result["Result Count"] == 1
assert result["Rejected Count"] == 1
assert result["Ranked Opportunities"][0]["Underlying"] == "BANKNIFTY"

print("PASS")


print()
print("=" * 55)
print("JKJ OPTION MOMENTUM SCANNER V6 TESTS COMPLETE")
print("=" * 55)
