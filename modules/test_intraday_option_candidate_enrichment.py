"""
JKJ AI Trader
Test — Intraday Option Candidate Enrichment V7
"""

from modules.intraday_option_candidate_enrichment import (
    enrich_option_candidate
)


print("=" * 52)
print("JKJ OPTION CANDIDATE ENRICHMENT V7 TEST")
print("=" * 52)


# ---------------------------------------------------------
# BASE TEST DATA
# ---------------------------------------------------------

option_data = {
    "Trading Symbol": "NIFTY15SEP2623300CE",
    "Underlying": "NIFTY",
    "Expiry": "2026-09-15",
    "Strike": 23300,
    "Option Type": "CE",
    "Current Price": 125.50,
    "Volume": 250000,
}


underlying_data = {
    "Underlying": "NIFTY",
    "Current Price": 23420.00,
    "MA20": 23380.00,
    "MA50": 23320.00,
    "RSI": 58.00,
}


# ---------------------------------------------------------
# TEST 1 — BULLISH CE
# ---------------------------------------------------------

print()
print("TEST 1 — BULLISH CE ENRICHMENT")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
    spread_percentage=0.10,
    remaining_profit_percentage=2.50,
    risk_reward_ratio=2.00,
)

print("Status:", result["Status"])
print("Trading Symbol:", result["Trading Symbol"])
print("Underlying Trend:", result["Underlying Trend"])
print("Option Alignment:", result["Option Alignment"])
print("Underlying Momentum:", result["Underlying Momentum"])
print("Liquidity Status:", result["Liquidity Status"])
print("Economic Status:", result["Economic Status"])

assert result["Status"] == "READY"
assert result["Underlying Trend"] == "BULLISH"
assert result["Option Alignment"] == "SUPPORTIVE"
assert result["Underlying Momentum"] == "HEALTHY"
assert result["Liquidity Status"] == "EXCELLENT"
assert result["Economic Status"] == "VIABLE"

print("PASS")


# ---------------------------------------------------------
# TEST 2 — BEARISH PE
# ---------------------------------------------------------

print()
print("TEST 2 — BEARISH PE ENRICHMENT")
print("-" * 52)

pe_option_data = {
    "Trading Symbol": "NIFTY15SEP2623300PE",
    "Underlying": "NIFTY",
    "Expiry": "2026-09-15",
    "Strike": 23300,
    "Option Type": "PE",
    "Current Price": 175.00,
    "Volume": 350000,
}


bearish_underlying = {
    "Underlying": "NIFTY",
    "Current Price": 23200.00,
    "MA20": 23300.00,
    "MA50": 23400.00,
    "RSI": 35.00,
}


result = enrich_option_candidate(
    option_data=pe_option_data,
    underlying_data=bearish_underlying,
    spread_percentage=0.20,
    remaining_profit_percentage=3.00,
    risk_reward_ratio=2.00,
)

print("Status:", result["Status"])
print("Underlying Trend:", result["Underlying Trend"])
print("Option Alignment:", result["Option Alignment"])
print("Underlying Momentum:", result["Underlying Momentum"])
print("Liquidity Status:", result["Liquidity Status"])
print("Economic Status:", result["Economic Status"])

assert result["Status"] == "READY"
assert result["Underlying Trend"] == "BEARISH"
assert result["Option Alignment"] == "SUPPORTIVE"
assert result["Underlying Momentum"] == "WEAK"
assert result["Liquidity Status"] == "GOOD"
assert result["Economic Status"] == "VIABLE"

print("PASS")


# ---------------------------------------------------------
# TEST 3 — MIXED MARKET
# ---------------------------------------------------------

print()
print("TEST 3 — MIXED MARKET")
print("-" * 52)

mixed_underlying = {
    "Underlying": "NIFTY",
    "Current Price": 23350.00,
    "MA20": 23320.00,
    "MA50": 23380.00,
    "RSI": 50.00,
}


result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=mixed_underlying,
    spread_percentage=0.40,
    remaining_profit_percentage=1.00,
    risk_reward_ratio=1.60,
)

print("Status:", result["Status"])
print("Underlying Trend:", result["Underlying Trend"])
print("Option Alignment:", result["Option Alignment"])
print("Underlying Momentum:", result["Underlying Momentum"])
print("Liquidity Status:", result["Liquidity Status"])
print("Economic Status:", result["Economic Status"])

assert result["Status"] == "READY"
assert result["Underlying Trend"] == "MIXED"
assert result["Option Alignment"] == "MIXED"
assert result["Underlying Momentum"] == "HEALTHY"
assert result["Liquidity Status"] == "ACCEPTABLE"
assert result["Economic Status"] == "VIABLE"

print("PASS")


# ---------------------------------------------------------
# TEST 4 — ECONOMIC INFORMATION PENDING
# ---------------------------------------------------------

print()
print("TEST 4 — ECONOMIC INFORMATION PENDING")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
)

print("Status:", result["Status"])
print("Liquidity Status:", result["Liquidity Status"])
print("Economic Status:", result["Economic Status"])

assert result["Status"] == "READY"
assert result["Liquidity Status"] == "PENDING"
assert result["Economic Status"] == "PENDING"

print("PASS")


# ---------------------------------------------------------
# TEST 5 — POOR LIQUIDITY
# ---------------------------------------------------------

print()
print("TEST 5 — POOR LIQUIDITY")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
    spread_percentage=1.00,
    remaining_profit_percentage=3.00,
    risk_reward_ratio=2.00,
)

print("Status:", result["Status"])
print("Liquidity Status:", result["Liquidity Status"])

assert result["Status"] == "READY"
assert result["Liquidity Status"] == "POOR"

print("PASS")


# ---------------------------------------------------------
# TEST 6 — NON-VIABLE ECONOMICS
# ---------------------------------------------------------

print()
print("TEST 6 — NON-VIABLE ECONOMICS")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
    spread_percentage=0.10,
    remaining_profit_percentage=0.00,
    risk_reward_ratio=1.00,
)

print("Status:", result["Status"])
print("Economic Status:", result["Economic Status"])

assert result["Status"] == "READY"
assert result["Economic Status"] == "NOT VIABLE"

print("PASS")


# ---------------------------------------------------------
# TEST 7 — INVALID OPTION DATA
# ---------------------------------------------------------

print()
print("TEST 7 — INVALID OPTION DATA")
print("-" * 52)

result = enrich_option_candidate(
    option_data="INVALID",
    underlying_data=underlying_data,
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 8 — INVALID UNDERLYING DATA
# ---------------------------------------------------------

print()
print("TEST 8 — INVALID UNDERLYING DATA")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data="INVALID",
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 9 — INVALID SPREAD
# ---------------------------------------------------------

print()
print("TEST 9 — INVALID SPREAD")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
    spread_percentage=-0.10,
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 10 — INVALID RISK/REWARD
# ---------------------------------------------------------

print()
print("TEST 10 — INVALID RISK/REWARD")
print("-" * 52)

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_data,
    risk_reward_ratio=-1.00,
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


print()
print("=" * 52)
print("JKJ OPTION CANDIDATE ENRICHMENT V7 TEST COMPLETE")
print("=" * 52)

# ---------------------------------------------------------
# TEST 11 — BANKNIFTY SUPPORT
# ---------------------------------------------------------

print()
print("TEST 11 — BANKNIFTY SUPPORT")
print("-" * 52)

banknifty_option = {
    **option_data,
    "Trading Symbol": "BANKNIFTY26NOV59000CE",
    "Underlying": "BANKNIFTY",
    "Strike": 59000,
}

banknifty_underlying = {
    **underlying_data,
    "Underlying": "BANKNIFTY",
}

result = enrich_option_candidate(
    option_data=banknifty_option,
    underlying_data=banknifty_underlying,
    spread_percentage=0.10,
    remaining_profit_percentage=2.50,
    risk_reward_ratio=2.00,
)

print("Status:", result["Status"])
print("Underlying:", result.get("Underlying"))

assert result["Status"] == "READY"
assert result["Underlying"] == "BANKNIFTY"

print("PASS")


# ---------------------------------------------------------
# TEST 12 — SENSEX SUPPORT
# ---------------------------------------------------------

print()
print("TEST 12 — SENSEX SUPPORT")
print("-" * 52)

sensex_option = {
    **option_data,
    "Trading Symbol": "SENSEX26NOV81000CE",
    "Underlying": "SENSEX",
    "Strike": 81000,
}

sensex_underlying = {
    **underlying_data,
    "Underlying": "SENSEX",
}

result = enrich_option_candidate(
    option_data=sensex_option,
    underlying_data=sensex_underlying,
    spread_percentage=0.10,
    remaining_profit_percentage=2.50,
    risk_reward_ratio=2.00,
)

print("Status:", result["Status"])
print("Underlying:", result.get("Underlying"))

assert result["Status"] == "READY"
assert result["Underlying"] == "SENSEX"

print("PASS")


# ---------------------------------------------------------
# TEST 13 — UNDERLYING IDENTITY MISMATCH
# ---------------------------------------------------------

print()
print("TEST 13 — UNDERLYING IDENTITY MISMATCH")
print("-" * 52)

result = enrich_option_candidate(
    option_data=banknifty_option,
    underlying_data=underlying_data,
)

assert result["Status"] == "INVALID"
assert "identity mismatch" in result["Reasons"][0].lower()
print("PASS")


# ---------------------------------------------------------
# TEST 14 — MISSING UNDERLYING IDENTITY
# ---------------------------------------------------------

print()
print("TEST 14 — MISSING UNDERLYING IDENTITY")
print("-" * 52)

underlying_without_identity = {
    key: value
    for key, value in underlying_data.items()
    if key != "Underlying"
}

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=underlying_without_identity,
)

assert result["Status"] == "INVALID"
assert "identity" in result["Reasons"][0].lower()
print("PASS")


# ---------------------------------------------------------
# TEST 15 — NON-FINITE UNDERLYING VALUE
# ---------------------------------------------------------

print()
print("TEST 15 — NON-FINITE UNDERLYING VALUE")
print("-" * 52)

invalid_underlying = {
    **underlying_data,
    "MA20": float("nan"),
}

result = enrich_option_candidate(
    option_data=option_data,
    underlying_data=invalid_underlying,
)

assert result["Status"] == "INVALID"
print("PASS")


# ---------------------------------------------------------
# TEST 16 — UNSUPPORTED UNDERLYING
# ---------------------------------------------------------

print()
print("TEST 16 — UNSUPPORTED UNDERLYING")
print("-" * 52)

unsupported_option = {
    **option_data,
    "Trading Symbol": "FINNIFTY26NOV25000CE",
    "Underlying": "FINNIFTY",
}

result = enrich_option_candidate(
    option_data=unsupported_option,
    underlying_data=underlying_data,
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert "Unsupported underlying" in result["Reasons"][0]

print("PASS")

# ---------------------------------------------------------
# TEST 17–24 — NUMERIC EDGE-CASE VALIDATION
# ---------------------------------------------------------

print()
print("TEST 17–24 — NUMERIC EDGE-CASE VALIDATION")
print("-" * 52)

numeric_edge_cases = [
    (
        "Boolean option price",
        {**option_data, "Current Price": True},
        underlying_data,
        {},
    ),
    (
        "Boolean option volume",
        {**option_data, "Volume": True},
        underlying_data,
        {},
    ),
    (
        "Infinite option strike",
        {**option_data, "Strike": float("inf")},
        underlying_data,
        {},
    ),
    (
        "NaN option price",
        {**option_data, "Current Price": float("nan")},
        underlying_data,
        {},
    ),
    (
        "Boolean underlying RSI",
        option_data,
        {**underlying_data, "RSI": True},
        {},
    ),
    (
        "NaN spread",
        option_data,
        underlying_data,
        {"spread_percentage": float("nan")},
    ),
    (
        "Infinite remaining profit",
        option_data,
        underlying_data,
        {"remaining_profit_percentage": float("inf")},
    ),
    (
        "Boolean risk/reward",
        option_data,
        underlying_data,
        {"risk_reward_ratio": True},
    ),
]

for name, test_option, test_underlying, optional_values in numeric_edge_cases:
    result = enrich_option_candidate(
        option_data=test_option,
        underlying_data=test_underlying,
        **optional_values,
    )

    assert result["Status"] == "INVALID", (
        f"FAIL: {name} was not rejected. Result: {result}"
    )
    print(f"PASS — {name}")

print("All numeric edge-case tests passed.")
