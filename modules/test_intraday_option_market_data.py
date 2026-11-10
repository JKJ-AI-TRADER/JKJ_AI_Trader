"""
JKJ AI Trader
Test — Intraday Option Market Data Provider V3
"""

from modules.intraday_option_market_data import (
    create_option_market_data
)


print("=" * 45)
print("JKJ OPTION MARKET DATA V3 TEST")
print("=" * 45)


# ---------------------------------------------------------
# TEST 1 — VALID CE MARKET DATA
# ---------------------------------------------------------

print()
print("TEST 1 — VALID CE MARKET DATA")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623300CE",
    instrument_token=111113,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    current_price=125.50,
    open_price=100.00,
    high_price=130.00,
    low_price=98.00,
    volume=250000,
    timestamp="2026-09-11T10:00:00"
)

print("Status:", result["Status"])
print("Trading Symbol:", result["Trading Symbol"])
print("Current Price:", result["Current Price"])
print("Price Change %:", result["Price Change %"])
print("Intraday Range %:", result["Intraday Range %"])
print("Volume:", result["Volume"])

assert result["Status"] == "READY"
assert result["Data Status"] == "VALID"
assert result["Option Type"] == "CE"
assert result["Current Price"] == 125.50
assert result["Price Change"] == 25.50
assert result["Price Change %"] == 25.5
assert result["Intraday Range"] == 32.0
assert result["Volume"] == 250000

print("PASS")


# ---------------------------------------------------------
# TEST 2 — VALID PE MARKET DATA
# ---------------------------------------------------------

print()
print("TEST 2 — VALID PE MARKET DATA")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623300PE",
    instrument_token=111114,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="PE",
    current_price=175.00,
    open_price=150.00,
    high_price=180.00,
    low_price=145.00,
    volume=350000,
    timestamp="2026-09-11T10:01:00"
)

print("Status:", result["Status"])
print("Trading Symbol:", result["Trading Symbol"])
print("Option Type:", result["Option Type"])
print("Current Price:", result["Current Price"])
print("Price Change %:", result["Price Change %"])

assert result["Status"] == "READY"
assert result["Option Type"] == "PE"
assert result["Current Price"] == 175.00
assert result["Price Change %"] == 16.6667

print("PASS")


# ---------------------------------------------------------
# TEST 3 — NEGATIVE PRICE MOVEMENT
# ---------------------------------------------------------

print()
print("TEST 3 — NEGATIVE PRICE MOVEMENT")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623400CE",
    instrument_token=111115,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23400,
    option_type="CE",
    current_price=80.00,
    open_price=100.00,
    high_price=105.00,
    low_price=75.00,
    volume=150000,
    timestamp="2026-09-11T10:02:00"
)

print("Status:", result["Status"])
print("Price Change:", result["Price Change"])
print("Price Change %:", result["Price Change %"])

assert result["Status"] == "READY"
assert result["Price Change"] == -20.0
assert result["Price Change %"] == -20.0

print("PASS")


# ---------------------------------------------------------
# TEST 4 — INVALID OPTION TYPE
# ---------------------------------------------------------

print()
print("TEST 4 — INVALID OPTION TYPE")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623300XX",
    instrument_token=111116,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="XX",
    current_price=100.00,
    open_price=100.00,
    high_price=105.00,
    low_price=95.00,
    volume=100000
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 5 — INVALID PRICE
# ---------------------------------------------------------

print()
print("TEST 5 — INVALID PRICE")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623300CE",
    instrument_token=111113,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    current_price=0,
    open_price=100.00,
    high_price=105.00,
    low_price=95.00,
    volume=100000
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 6 — INVALID VOLUME
# ---------------------------------------------------------

print()
print("TEST 6 — INVALID VOLUME")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="NIFTY15SEP2623300CE",
    instrument_token=111113,
    underlying="NIFTY",
    expiry="2026-09-15",
    strike=23300,
    option_type="CE",
    current_price=100.00,
    open_price=100.00,
    high_price=105.00,
    low_price=95.00,
    volume=-100
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


print()
print("=" * 45)
print("JKJ OPTION MARKET DATA V3 TEST COMPLETE")
print("=" * 45)
# ---------------------------------------------------------
# TEST 7 — VALID BANKNIFTY CE
# ---------------------------------------------------------

print()
print("TEST 7 — VALID BANKNIFTY CE")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="BANKNIFTY15SEP2651000CE",
    instrument_token=211113,
    underlying="BANKNIFTY",
    expiry="2026-09-15",
    strike=51000,
    option_type="CE",
    current_price=250.00,
    open_price=230.00,
    high_price=260.00,
    low_price=220.00,
    volume=150000
)

print("Status:", result["Status"])
print("Underlying:", result["Underlying"])
print("Option Type:", result["Option Type"])
print("Current Price:", result["Current Price"])
print("Volume:", result["Volume"])
print("Data Status:", result["Data Status"])

assert result["Status"] == "READY"
assert result["Data Status"] == "VALID"
assert result["Underlying"] == "BANKNIFTY"
assert result["Option Type"] == "CE"
assert result["Current Price"] == 250.00
assert result["Volume"] == 150000

print("PASS")


# ---------------------------------------------------------
# TEST 8 — VALID SENSEX PE
# ---------------------------------------------------------

print()
print("TEST 8 — VALID SENSEX PE")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="SENSEX15SEP2680000PE",
    instrument_token=311113,
    underlying="SENSEX",
    expiry="2026-09-15",
    strike=80000,
    option_type="PE",
    current_price=180.00,
    open_price=190.00,
    high_price=200.00,
    low_price=170.00,
    volume=125000
)

print("Status:", result["Status"])
print("Underlying:", result["Underlying"])
print("Option Type:", result["Option Type"])
print("Current Price:", result["Current Price"])
print("Volume:", result["Volume"])
print("Data Status:", result["Data Status"])

assert result["Status"] == "READY"
assert result["Data Status"] == "VALID"
assert result["Underlying"] == "SENSEX"
assert result["Option Type"] == "PE"
assert result["Current Price"] == 180.00
assert result["Volume"] == 125000

print("PASS")


# ---------------------------------------------------------
# TEST 9 — UNSUPPORTED UNDERLYING
# ---------------------------------------------------------

print()
print("TEST 9 — UNSUPPORTED UNDERLYING")
print("-" * 45)

result = create_option_market_data(
    trading_symbol="FINNIFTY15SEP2625000CE",
    instrument_token=411113,
    underlying="FINNIFTY",
    expiry="2026-09-15",
    strike=25000,
    option_type="CE",
    current_price=100.00,
    open_price=95.00,
    high_price=110.00,
    low_price=90.00,
    volume=100000
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"
assert any(
    "Unsupported underlying" in reason
    for reason in result["Reasons"]
)

print("PASS")


print()
print("=" * 45)
print("JKJ OPTION MARKET DATA V3 TEST COMPLETE")
print("=" * 45)
