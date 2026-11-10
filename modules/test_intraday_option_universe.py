from modules.intraday_option_universe import (
    calculate_atm_strike,
    build_nifty_option_universe,
)


print("\n=========================================")
print("JKJ OPTION UNIVERSE ENGINE V1 TEST")
print("=========================================")


# ---------------------------------------------------------
# TEST 1 — ATM calculation
# ---------------------------------------------------------

atm = calculate_atm_strike(
    spot_price=23291.50,
    strike_step=50
)

print("\nTEST 1 — ATM STRIKE")
print("-----------------------------------------")
print("ATM Strike:", atm)

if atm == 23300:
    print("PASS")
else:
    print("FAIL")


# ---------------------------------------------------------
# TEST 2 — Build NIFTY option universe
# ---------------------------------------------------------

result = build_nifty_option_universe(
    spot_price=23291.50,
    strike_step=50,
    expiry="2026-09-15",
    strikes_each_side=2
)

print("\nTEST 2 — OPTION UNIVERSE")
print("-----------------------------------------")

print("Status:", result["Status"])
print("Spot Price:", result["Spot Price"])
print("ATM Strike:", result["ATM Strike"])
print("Strike Step:", result["Strike Step"])
print("Expiry:", result["Expiry"])
print("Strikes:", result["Strikes"])
print("Candidate Count:", result["Candidate Count"])

if (
    result["Status"] == "READY"
    and result["ATM Strike"] == 23300
    and result["Candidate Count"] == 10
):
    print("PASS")
else:
    print("FAIL")


# ---------------------------------------------------------
# TEST 3 — Candidate structure
# ---------------------------------------------------------

print("\nTEST 3 — CANDIDATE STRUCTURE")
print("-----------------------------------------")

for candidate in result["Candidates"]:
    print(candidate)

valid_structure = all(
    candidate["Underlying"] == "NIFTY"
    and candidate["Expiry"] == "2026-09-15"
    and candidate["Option Type"] in ("CE", "PE")
    for candidate in result["Candidates"]
)

if valid_structure:
    print("PASS")
else:
    print("FAIL")


# ---------------------------------------------------------
# TEST 4 — Invalid input
# ---------------------------------------------------------

invalid_result = build_nifty_option_universe(
    spot_price=0,
    strike_step=50,
    expiry="2026-09-15"
)

print("\nTEST 4 — INVALID INPUT")
print("-----------------------------------------")
print("Status:", invalid_result["Status"])
print("Reason:", invalid_result["Reasons"])

if invalid_result["Status"] == "INVALID":
    print("PASS")
else:
    print("FAIL")


print("\n=========================================")
print("JKJ OPTION UNIVERSE V1 TEST COMPLETE")
print("=========================================")

# ---------------------------------------------------------
# GENERIC MULTI-INDEX UNIVERSE TESTS
# ---------------------------------------------------------

from modules.intraday_option_universe import build_option_universe

print("\\nTEST 5 — BANKNIFTY GENERIC UNIVERSE")
print("-----------------------------------------")

bank_result = build_option_universe(
    underlying="BANKNIFTY",
    spot_price=52000,
    strike_step=100,
    expiry="2030-01-01",
    strikes_each_side=2,
    exchange="NFO"
)

assert bank_result["Status"] == "READY"
assert bank_result["Underlying"] == "BANKNIFTY"
assert bank_result["Candidate Count"] == 10
assert all(
    item["Underlying"] == "BANKNIFTY"
    for item in bank_result["Candidates"]
)
print("PASS — BANKNIFTY candidates generated independently")


print("\\nTEST 6 — SENSEX GENERIC UNIVERSE")
print("-----------------------------------------")

sensex_result = build_option_universe(
    underlying="SENSEX",
    spot_price=81000,
    strike_step=100,
    expiry="2030-01-01",
    strikes_each_side=2,
    exchange="BFO"
)

assert sensex_result["Status"] == "READY"
assert sensex_result["Underlying"] == "SENSEX"
assert sensex_result["Candidate Count"] == 10
assert all(
    item["Underlying"] == "SENSEX"
    for item in sensex_result["Candidates"]
)
print("PASS — SENSEX candidates generated independently")


print("\\nTEST 7 — INVALID UNDERLYING")
print("-----------------------------------------")

invalid_underlying = build_option_universe(
    underlying="",
    spot_price=81000,
    strike_step=100,
    expiry="2030-01-01"
)

assert invalid_underlying["Status"] == "INVALID"
assert invalid_underlying["Candidate Count"] == 0
print("PASS — invalid underlying rejected")


# ---------------------------------------------------------
# EXCHANGE VALIDATION TESTS
# ---------------------------------------------------------

print("\\nTEST 8 — BANKNIFTY EXCHANGE")
print("-----------------------------------------")

bank_exchange = build_option_universe(
    underlying="BANKNIFTY",
    spot_price=52000,
    strike_step=100,
    expiry="2030-01-01",
    strikes_each_side=2,
    exchange="NFO"
)

assert bank_exchange["Status"] == "READY"
assert bank_exchange["Exchange"] == "NFO"
assert all(
    item.get("Exchange") == "NFO"
    for item in bank_exchange["Candidates"]
)
print("PASS — BANKNIFTY candidates carry NFO")


print("\\nTEST 9 — SENSEX EXCHANGE")
print("-----------------------------------------")

sensex_exchange = build_option_universe(
    underlying="SENSEX",
    spot_price=81000,
    strike_step=100,
    expiry="2030-01-01",
    strikes_each_side=2,
    exchange="BFO"
)

assert sensex_exchange["Status"] == "READY"
assert sensex_exchange["Exchange"] == "BFO"
assert all(
    item.get("Exchange") == "BFO"
    for item in sensex_exchange["Candidates"]
)
print("PASS — SENSEX candidates carry BFO")


print("\\nTEST 10 — INVALID EXCHANGE")
print("-----------------------------------------")

invalid_exchange = build_option_universe(
    underlying="SENSEX",
    spot_price=81000,
    strike_step=100,
    expiry="2030-01-01",
    exchange="NSE"
)

assert invalid_exchange["Status"] == "INVALID"
assert invalid_exchange["Candidate Count"] == 0
print("PASS — unsupported exchange rejected")


# ---------------------------------------------------------
# TEST 11 — MISSING EXCHANGE
# ---------------------------------------------------------

missing_exchange = build_option_universe(
    underlying="NIFTY",
    spot_price=23291.50,
    strike_step=50,
    expiry="2030-01-01"
)

assert missing_exchange["Status"] == "INVALID"
assert missing_exchange["Candidate Count"] == 0
print("PASS — Missing exchange rejected")


# ---------------------------------------------------------
# TEST 12 — MISMATCHED EXCHANGE
# ---------------------------------------------------------

mismatched_exchange = build_option_universe(
    underlying="SENSEX",
    spot_price=81000,
    strike_step=100,
    expiry="2030-01-01",
    exchange="NFO"
)

assert mismatched_exchange["Status"] == "INVALID"
assert mismatched_exchange["Candidate Count"] == 0
print("PASS — Mismatched exchange rejected")


# ---------------------------------------------------------
# TEST 13 — NIFTY EXCHANGE COMPATIBILITY
# ---------------------------------------------------------

assert result["Status"] == "READY"
assert result["Exchange"] == "NFO"
assert all(
    item["Exchange"] == "NFO"
    for item in result["Candidates"]
)
print("PASS — Legacy NIFTY wrapper uses NFO")
