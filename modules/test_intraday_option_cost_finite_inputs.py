import math

from modules.intraday_option_entry_bridge import (
    evaluate_option_entry,
    evaluate_option_trade_cost_scenarios,
)


def momentum():
    return {
        "Status": "READY",
        "Momentum Score": 82,
        "Momentum Status": "STRONG MOMENTUM",
        "Trade Candidate": True,
        "Exhaustion Penalty": 0,
    }


def opportunity():
    return {
        "Status": "READY",
        "Decision": "ENTRY CANDIDATE",
        "Confidence": 85,
    }


def evaluate_entry_case(**overrides):
    values = {
        "opportunity_result": opportunity(),
        "momentum_result": momentum(),
        "option_type": "CE",
        "entry_price": 100,
        "stop_loss_price": 99,
        "target_price": 110,
        "quantity": 75,
    }
    values.update(overrides)
    return evaluate_option_entry(**values)


print("TEST 1 — NAN SLIPPAGE")
result = evaluate_option_trade_cost_scenarios(
    100, 99, 110, 75, slippage_per_side=math.nan
)
assert result["Status"] == "INVALID"
print("PASS")

print("TEST 2 — INFINITE SLIPPAGE")
result = evaluate_option_trade_cost_scenarios(
    100, 99, 110, 75, slippage_per_side=math.inf
)
assert result["Status"] == "INVALID"
print("PASS")

print("TEST 3 — NAN MINIMUM PROFIT")
result = evaluate_entry_case(minimum_net_profit=math.nan)
assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"
print("PASS")

print("TEST 4 — INFINITE MINIMUM PROFIT")
result = evaluate_entry_case(minimum_net_profit=math.inf)
assert result["Status"] == "INVALID"
assert result["Decision"] == "NO TRADE"
print("PASS")

print("ALL FINITE-INPUT TESTS PASSED")
