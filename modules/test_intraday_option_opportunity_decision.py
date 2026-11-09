"""
JKJ AI Trader
Test — Intraday Option Opportunity Decision V8
"""

from modules.intraday_option_opportunity_decision import (
    decide_option_opportunity
)


print("=" * 55)
print("JKJ OPTION OPPORTUNITY DECISION V8 TEST")
print("=" * 55)


# ---------------------------------------------------------
# HELPER
# ---------------------------------------------------------

def momentum(
    score=90,
    candidate=True,
    exhaustion=0,
    status="STRONG MOMENTUM",
):
    return {
        "Status": "READY",
        "Underlying": "NIFTY",
        "Momentum Score": score,
        "Momentum Status": status,
        "Trade Candidate": candidate,
        "Exhaustion Score": exhaustion,
    }


def enrichment(
    alignment="SUPPORTIVE",
    liquidity="EXCELLENT",
    economics="VIABLE",
    underlying_momentum="HEALTHY",
):
    return {
        "Status": "READY",
        "Underlying": "NIFTY",
        "Option Alignment": alignment,
        "Liquidity Status": liquidity,
        "Economic Status": economics,
        "Underlying Momentum": underlying_momentum,
    }


# ---------------------------------------------------------
# TEST 1 — STRONG ENTRY CANDIDATE
# ---------------------------------------------------------

print()
print("TEST 1 — STRONG ENTRY CANDIDATE")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=90,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="EXCELLENT",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])

assert result["Status"] == "READY"
assert result["Decision"] == "STRONG ENTRY CANDIDATE"
assert result["Confidence"] == 90

print("PASS")


# ---------------------------------------------------------
# TEST 2 — NORMAL ENTRY CANDIDATE
# ---------------------------------------------------------

print()
print("TEST 2 — ENTRY CANDIDATE")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=82,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="GOOD",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])

assert result["Status"] == "READY"
assert result["Decision"] == "ENTRY CANDIDATE"
assert result["Confidence"] == 85

print("PASS")


# ---------------------------------------------------------
# TEST 3 — EXHAUSTION CAUTION
# ---------------------------------------------------------

print()
print("TEST 3 — EXHAUSTION CAUTION")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=88,
        candidate=True,
        exhaustion=-11,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="GOOD",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "ENTRY CANDIDATE"
assert result["Confidence"] == 80

print("PASS")


# ---------------------------------------------------------
# TEST 4 — SEVERE EXHAUSTION
# ---------------------------------------------------------

print()
print("TEST 4 — SEVERE EXHAUSTION")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=95,
        candidate=True,
        exhaustion=-13,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="EXCELLENT",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"
assert result["Confidence"] == 100

print("PASS")


# ---------------------------------------------------------
# TEST 5 — AGAINST UNDERLYING
# ---------------------------------------------------------

print()
print("TEST 5 — OPTION AGAINST UNDERLYING")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=92,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="AGAINST",
        liquidity="EXCELLENT",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"
assert result["Confidence"] == 90

print("PASS")


# ---------------------------------------------------------
# TEST 6 — POOR LIQUIDITY
# ---------------------------------------------------------

print()
print("TEST 6 — POOR LIQUIDITY")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=92,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="POOR",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"
assert result["Confidence"] == 100

print("PASS")


# ---------------------------------------------------------
# TEST 7 — NON-VIABLE ECONOMICS
# ---------------------------------------------------------

print()
print("TEST 7 — NON-VIABLE ECONOMICS")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=92,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="EXCELLENT",
        economics="NOT VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"
assert result["Confidence"] == 100

print("PASS")


# ---------------------------------------------------------
# TEST 8 — INFORMATION PENDING
# ---------------------------------------------------------

print()
print("TEST 8 — INFORMATION PENDING")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=90,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="PENDING",
        economics="PENDING",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "WATCH"
assert result["Confidence"] == 70

print("PASS")


# ---------------------------------------------------------
# TEST 9 — MOMENTUM BELOW THRESHOLD
# ---------------------------------------------------------

print()
print("TEST 9 — LOW MOMENTUM")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=65,
        candidate=False,
        exhaustion=0,
        status="DEVELOPING",
    ),
    enrichment(
        alignment="SUPPORTIVE",
        liquidity="EXCELLENT",
        economics="VIABLE",
        underlying_momentum="HEALTHY",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])

assert result["Status"] == "READY"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 10 — MIXED / CAUTIOUS
# ---------------------------------------------------------

print()
print("TEST 10 — MIXED CONFIRMATION")
print("-" * 55)

result = decide_option_opportunity(
    momentum(
        score=84,
        candidate=True,
        exhaustion=0,
    ),
    enrichment(
        alignment="MIXED",
        liquidity="ACCEPTABLE",
        economics="VIABLE",
        underlying_momentum="WEAK",
    ),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Confidence:", result["Confidence"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "READY"
assert result["Decision"] == "WATCH"
assert result["Confidence"] == 65

print("PASS")


# ---------------------------------------------------------
# TEST 11 — INVALID MOMENTUM INPUT
# ---------------------------------------------------------

print()
print("TEST 11 — INVALID MOMENTUM INPUT")
print("-" * 55)

result = decide_option_opportunity(
    "INVALID",
    enrichment(),
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 12 — INVALID ENRICHMENT INPUT
# ---------------------------------------------------------

print()
print("TEST 12 — INVALID ENRICHMENT INPUT")
print("-" * 55)

result = decide_option_opportunity(
    momentum(),
    "INVALID",
)

print("Status:", result["Status"])
print("Decision:", result["Decision"])
print("Reasons:", result["Reasons"])

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 13 — MULTI-INDEX IDENTITY
# ---------------------------------------------------------

print()
print("TEST 13 — MULTI-INDEX IDENTITY")
print("-" * 55)

for underlying in ("NIFTY", "BANKNIFTY", "SENSEX"):
    momentum_data = momentum()
    enrichment_data = enrichment()

    momentum_data["Underlying"] = underlying
    enrichment_data["Underlying"] = underlying

    result = decide_option_opportunity(
        momentum_data,
        enrichment_data,
    )

    assert result["Status"] == "READY"
    assert result["Underlying"] == underlying

    print(underlying, "->", result["Decision"], "| Identity:", result["Underlying"])

print("PASS")


# ---------------------------------------------------------
# TEST 14 — MISMATCHED INDEX IDENTITY
# ---------------------------------------------------------

print()
print("TEST 14 — MISMATCHED INDEX IDENTITY")
print("-" * 55)

momentum_data = momentum()
enrichment_data = enrichment()

momentum_data["Underlying"] = "NIFTY"
enrichment_data["Underlying"] = "BANKNIFTY"

result = decide_option_opportunity(
    momentum_data,
    enrichment_data,
)

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 15 — UNSUPPORTED INDEX IDENTITY
# ---------------------------------------------------------

print()
print("TEST 15 — UNSUPPORTED INDEX IDENTITY")
print("-" * 55)

momentum_data = momentum()
enrichment_data = enrichment()

momentum_data["Underlying"] = "FINNIFTY"
enrichment_data["Underlying"] = "FINNIFTY"

result = decide_option_opportunity(
    momentum_data,
    enrichment_data,
)

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 16 — MISSING INDEX IDENTITY
# ---------------------------------------------------------

print()
print("TEST 16 — MISSING INDEX IDENTITY")
print("-" * 55)

momentum_data = momentum()
enrichment_data = enrichment()

del momentum_data["Underlying"]

result = decide_option_opportunity(
    momentum_data,
    enrichment_data,
)

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 17 — INVALID NUMERIC VALUES
# ---------------------------------------------------------

print()
print("TEST 17 — INVALID NUMERIC VALUES")
print("-" * 55)

invalid_values = (
    None,
    "90",
    True,
    float("nan"),
    float("inf"),
    10 ** 1000,
    -1,
    101,
)

for value in invalid_values:
    momentum_data = momentum()
    momentum_data["Momentum Score"] = value

    result = decide_option_opportunity(
        momentum_data,
        enrichment(),
    )

    assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 18 — INVALID EXHAUSTION VALUES
# ---------------------------------------------------------

print()
print("TEST 18 — INVALID EXHAUSTION VALUES")
print("-" * 55)

invalid_values = (
    None,
    "-5",
    True,
    float("nan"),
    float("inf"),
    10 ** 1000,
    -15.1,
    0.1,
)

for value in invalid_values:
    momentum_data = momentum()
    momentum_data["Exhaustion Score"] = value

    result = decide_option_opportunity(
        momentum_data,
        enrichment(),
    )

    assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 19 — STRICT BOOLEAN CANDIDATE
# ---------------------------------------------------------

print()
print("TEST 19 — STRICT BOOLEAN CANDIDATE")
print("-" * 55)

for value in ("False", "True", 0, 1, None):
    momentum_data = momentum()
    momentum_data["Trade Candidate"] = value

    result = decide_option_opportunity(
        momentum_data,
        enrichment(),
    )

    assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 20 — CONTRADICTORY MOMENTUM
# ---------------------------------------------------------

print()
print("TEST 20 — CONTRADICTORY MOMENTUM")
print("-" * 55)

momentum_data = momentum(
    score=90,
    candidate=False,
    status="STRONG MOMENTUM",
)

result = decide_option_opportunity(
    momentum_data,
    enrichment(),
)

assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 21 — INVALID ENRICHMENT CATEGORIES
# ---------------------------------------------------------

print()
print("TEST 21 — INVALID ENRICHMENT CATEGORIES")
print("-" * 55)

invalid_cases = (
    ("Option Alignment", "UNKNOWN"),
    ("Liquidity Status", "UNKNOWN"),
    ("Economic Status", "UNKNOWN"),
    ("Underlying Momentum", "UNKNOWN"),
    ("Option Alignment", ["SUPPORTIVE"]),
    ("Liquidity Status", {}),
    ("Economic Status", None),
    ("Underlying Momentum", ["HEALTHY"]),
)

for field, value in invalid_cases:
    enrichment_data = enrichment()
    enrichment_data[field] = value

    result = decide_option_opportunity(
        momentum(),
        enrichment_data,
    )

    assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 22 — MISSING REQUIRED FIELDS
# ---------------------------------------------------------

print()
print("TEST 22 — MISSING REQUIRED FIELDS")
print("-" * 55)

for field in (
    "Momentum Score",
    "Momentum Status",
    "Trade Candidate",
    "Exhaustion Score",
):
    momentum_data = momentum()
    del momentum_data[field]

    result = decide_option_opportunity(
        momentum_data,
        enrichment(),
    )

    assert result["Status"] == "INVALID"

for field in (
    "Option Alignment",
    "Liquidity Status",
    "Economic Status",
    "Underlying Momentum",
):
    enrichment_data = enrichment()
    del enrichment_data[field]

    result = decide_option_opportunity(
        momentum(),
        enrichment_data,
    )

    assert result["Status"] == "INVALID"

print("PASS")


# ---------------------------------------------------------
# TEST 23 — UPSTREAM ENRICHMENT INVALID
# ---------------------------------------------------------

print()
print("TEST 23 — UPSTREAM ENRICHMENT INVALID")
print("-" * 55)

enrichment_data = enrichment()
enrichment_data["Status"] = "INVALID"

result = decide_option_opportunity(
    momentum(),
    enrichment_data,
)

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


# ---------------------------------------------------------
# TEST 24 — UNKNOWN ENRICHMENT STATUS
# ---------------------------------------------------------

print()
print("TEST 24 — UNKNOWN ENRICHMENT STATUS")
print("-" * 55)

enrichment_data = enrichment()
enrichment_data["Status"] = "UNKNOWN"

result = decide_option_opportunity(
    momentum(),
    enrichment_data,
)

assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"

print("PASS")


print()
print("=" * 55)
print("JKJ OPTION OPPORTUNITY DECISION V8 TEST COMPLETE")
print("=" * 55)
