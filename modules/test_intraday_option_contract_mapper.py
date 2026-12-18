"""
JKJ AI Trader
Test — Intraday Option Contract Mapper V2
"""

from modules.intraday_option_contract_mapper import (
    map_nifty_option_contracts,
    map_option_contracts
)


print("=" * 41)
print("JKJ OPTION CONTRACT MAPPER V2 TEST")
print("=" * 41)


# ---------------------------------------------------------
# TEST DATA
# ---------------------------------------------------------

candidates = [
    {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23200,
        "Option Type": "CE",
        "Distance From ATM": -100,
    },
    {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23200,
        "Option Type": "PE",
        "Distance From ATM": -100,
    },
    {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23300,
        "Option Type": "CE",
        "Distance From ATM": 0,
    },
    {
        "Underlying": "NIFTY",
        "Expiry": "2026-09-15",
        "Strike": 23300,
        "Option Type": "PE",
        "Distance From ATM": 0,
    },
]


instrument_records = [
    {
        "name": "NIFTY",
        "expiry": "2026-09-15",
        "strike": 23200,
        "instrument_type": "CE",
        "tradingsymbol": "NIFTY15SEP2623200CE",
        "instrument_token": 111111,
        "lot_size": 75,
        "exchange": "NFO",
    },
    {
        "name": "NIFTY",
        "expiry": "2026-09-15",
        "strike": 23200,
        "instrument_type": "PE",
        "tradingsymbol": "NIFTY15SEP2623200PE",
        "instrument_token": 111112,
        "lot_size": 75,
        "exchange": "NFO",
    },
    {
        "name": "NIFTY",
        "expiry": "2026-09-15",
        "strike": 23300,
        "instrument_type": "CE",
        "tradingsymbol": "NIFTY15SEP2623300CE",
        "instrument_token": 111113,
        "lot_size": 75,
        "exchange": "NFO",
    },
    {
        "name": "NIFTY",
        "expiry": "2026-09-15",
        "strike": 23300,
        "instrument_type": "PE",
        "tradingsymbol": "NIFTY15SEP2623300PE",
        "instrument_token": 111114,
        "lot_size": 75,
        "exchange": "NFO",
    },
]


# ---------------------------------------------------------
# TEST 1 — FULL MATCH
# ---------------------------------------------------------

print()
print("TEST 1 — FULL CONTRACT MATCH")
print("-" * 41)

result = map_nifty_option_contracts(
    candidates,
    instrument_records
)

print("Status:", result["Status"])
print("Matched Count:", result["Matched Count"])
print("Unmatched Count:", result["Unmatched Count"])

assert result["Status"] == "READY"
assert result["Matched Count"] == 4
assert result["Unmatched Count"] == 0

print("PASS")


# ---------------------------------------------------------
# TEST 2 — CONTRACT DETAILS
# ---------------------------------------------------------

print()
print("TEST 2 — CONTRACT DETAILS")
print("-" * 41)

for contract in result["Matched Contracts"]:
    print(contract)

    assert contract["Underlying"] == "NIFTY"
    assert contract["Exchange"] == "NFO"
    assert contract["Lot Size"] == 75
    assert contract["Trading Symbol"]
    assert contract["Instrument Token"]

print("PASS")


# ---------------------------------------------------------
# TEST 3 — PARTIAL MATCH
# ---------------------------------------------------------

print()
print("TEST 3 — PARTIAL MATCH")
print("-" * 41)

partial_records = instrument_records[:2]

result = map_nifty_option_contracts(
    candidates,
    partial_records
)

print("Status:", result["Status"])
print("Matched Count:", result["Matched Count"])
print("Unmatched Count:", result["Unmatched Count"])

assert result["Status"] == "PARTIAL MATCH"
assert result["Matched Count"] == 2
assert result["Unmatched Count"] == 2

print("PASS")


# ---------------------------------------------------------
# TEST 4 — NO MATCH
# ---------------------------------------------------------

print()
print("TEST 4 — NO MATCH")
print("-" * 41)

wrong_records = [
    {
        "name": "BANKNIFTY",
        "expiry": "2026-09-15",
        "strike": 52000,
        "instrument_type": "CE",
        "tradingsymbol": "BANKNIFTY15SEP2652000CE",
        "instrument_token": 222222,
        "lot_size": 30,
        "exchange": "NFO",
    }
]

result = map_nifty_option_contracts(
    candidates,
    wrong_records
)

print("Status:", result["Status"])
print("Matched Count:", result["Matched Count"])
print("Unmatched Count:", result["Unmatched Count"])

assert result["Status"] == "NO MATCH"
assert result["Matched Count"] == 0
assert result["Unmatched Count"] == 4

print("PASS")


# ---------------------------------------------------------
# TEST 5 — INVALID INPUT
# ---------------------------------------------------------

print()
print("TEST 5 — INVALID INPUT")
print("-" * 41)

result = map_nifty_option_contracts(
    "INVALID",
    instrument_records
)

print("Status:", result["Status"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


print()
print("=" * 41)
print("JKJ OPTION CONTRACT MAPPER V2 TEST COMPLETE")
print("=" * 41)

# ---------------------------------------------------------
# GENERIC MULTI-INDEX MAPPER TESTS
# ---------------------------------------------------------

print()
print("TEST 6 — BANKNIFTY GENERIC MATCH")
print("-" * 41)

bank_candidate = [{
    "Underlying": "BANKNIFTY",
    "Expiry": "2030-01-01",
    "Strike": 52000,
    "Option Type": "CE",
    "Exchange": "NFO",
}]

bank_record = [{
    "name": "BANKNIFTY",
    "expiry": "2030-01-01",
    "strike": 52000,
    "instrument_type": "CE",
    "tradingsymbol": "BANKNIFTY30JAN52000CE",
    "instrument_token": 222222,
    "lot_size": 30,
    "exchange": "NFO",
}]

bank_result = map_option_contracts(bank_candidate, bank_record)

assert bank_result["Status"] == "READY"
assert bank_result["Matched Count"] == 1
assert bank_result["Matched Contracts"][0]["Exchange"] == "NFO"
assert bank_result["Matched Contracts"][0]["Underlying"] == "BANKNIFTY"
print("PASS — BANKNIFTY matched on NFO")


print()
print("TEST 7 — SENSEX GENERIC MATCH")
print("-" * 41)

sensex_candidate = [{
    "Underlying": "SENSEX",
    "Expiry": "2030-01-01",
    "Strike": 81000,
    "Option Type": "PE",
    "Exchange": "BFO",
}]

sensex_record = [{
    "name": "SENSEX",
    "expiry": "2030-01-01",
    "strike": 81000,
    "instrument_type": "PE",
    "tradingsymbol": "SENSEX30JAN81000PE",
    "instrument_token": 333333,
    "lot_size": 20,
    "exchange": "BFO",
}]

sensex_result = map_option_contracts(sensex_candidate, sensex_record)

assert sensex_result["Status"] == "READY"
assert sensex_result["Matched Count"] == 1
assert sensex_result["Matched Contracts"][0]["Exchange"] == "BFO"
assert sensex_result["Matched Contracts"][0]["Underlying"] == "SENSEX"
print("PASS — SENSEX matched on BFO")


print()
print("TEST 8 — WRONG EXCHANGE REJECTION")
print("-" * 41)

wrong_exchange_result = map_option_contracts(
    sensex_candidate,
    [{
        **sensex_record[0],
        "exchange": "NFO",
    }]
)

assert wrong_exchange_result["Status"] == "NO MATCH"
assert wrong_exchange_result["Matched Count"] == 0
assert wrong_exchange_result["Unmatched Count"] == 1
print("PASS — SENSEX candidate rejected against NFO record")


print()
print("TEST 9 — MISSING EXCHANGE REJECTION")
print("-" * 41)

missing_exchange_candidate = [{
    "Underlying": "BANKNIFTY",
    "Expiry": "2030-01-01",
    "Strike": 52000,
    "Option Type": "CE",
}]

missing_exchange_result = map_option_contracts(
    missing_exchange_candidate,
    bank_record
)

assert missing_exchange_result["Status"] == "NO MATCH"
assert missing_exchange_result["Matched Count"] == 0
assert missing_exchange_result["Unmatched Count"] == 1
print("PASS — candidate without exchange rejected")

# ---------------------------------------------------------
# TEST 10 — FINNIFTY GENERIC MATCH
# ---------------------------------------------------------

print()
print("TEST 10 — FINNIFTY GENERIC MATCH")
print("-" * 41)

finnifty_candidate = [{
    "Underlying": "FINNIFTY",
    "Expiry": "2030-01-01",
    "Strike": 26000,
    "Option Type": "CE",
    "Exchange": "NFO",
}]

finnifty_record = [{
    "name": "FINNIFTY",
    "expiry": "2030-01-01",
    "strike": 26000,
    "instrument_type": "CE",
    "tradingsymbol": "FINNIFTY30JAN26000CE",
    "instrument_token": 444444,
    "lot_size": 40,
    "exchange": "NFO",
}]

finnifty_result = map_option_contracts(
    finnifty_candidate,
    finnifty_record
)

assert finnifty_result["Status"] == "READY"
assert finnifty_result["Matched Count"] == 1

finnifty_contract = finnifty_result["Matched Contracts"][0]

assert finnifty_contract["Underlying"] == "FINNIFTY"
assert finnifty_contract["Exchange"] == "NFO"
assert finnifty_contract["Instrument Token"] == 444444
assert finnifty_contract["Lot Size"] == 40

print("PASS — FINNIFTY matched on NFO")
print("PASS — Lot size sourced from instrument record")
