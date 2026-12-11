from modules.intraday_option_entry_bridge import evaluate_option_entry


def strong_momentum():
    return {
        "Status": "READY",
        "Momentum Score": 82,
        "Momentum Status": "STRONG MOMENTUM",
        "Trade Candidate": True,
        "Exhaustion Penalty": 0,
    }


def normal_opportunity():
    return {
        "Status": "READY",
        "Decision": "ENTRY CANDIDATE",
        "Confidence": 85,
    }


def evaluate(**overrides):
    inputs = {
        "opportunity_result": normal_opportunity(),
        "momentum_result": strong_momentum(),
        "option_type": "CE",
        "entry_price": 100.00,
        "stop_loss_price": 99.00,
        "target_price": 110.00,
        "quantity": 75,
    }
    inputs.update(overrides)
    return evaluate_option_entry(**inputs)


print("TEST 1 — BOTH COST SCENARIOS RETURNED")
result = evaluate()
assert result["Decision"] == "ENTRY CANDIDATE"
assert "Cost Scenarios" in result
assert result["Cost Scenarios"]["Status"] == "READY"
assert result["Cost Scenarios"]["Target Scenario"]["Net P&L"] > 0
assert result["Cost Scenarios"]["Stop Loss Scenario"]["Net P&L"] < 0
print("PASS")


print("TEST 2 — MINIMUM NET PROFIT GATE")
result = evaluate(minimum_net_profit=1000.00)
assert result["Decision"] == "NO TRADE"
assert any("minimum" in reason.lower() or "profit" in reason.lower()
           for reason in result["Reasons"])
print("PASS")


print("TEST 3 — SLIPPAGE REDUCES TARGET PROFIT")
base = evaluate()
slipped = evaluate(slippage_per_side=0.20)
base_net = base["Cost Scenarios"]["Target Scenario"]["Net P&L"]
slipped_net = slipped["Cost Scenarios"]["Target Scenario"]["Net P&L"]
assert slipped_net < base_net
print("Base net:", base_net)
print("With slippage:", slipped_net)
print("PASS")


print("ALL ENTRY COST GATE TESTS PASSED")
