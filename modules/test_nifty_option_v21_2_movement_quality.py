"""
Tests for V21.2 Movement Quality.
"""

from modules.nifty_option_v21_2_movement_quality import (
    evaluate_movement_quality,
)


def make_observation(price, symbol="SENSEX26D0383700CE"):
    return {
        "Status": "RECORDED",
        "Trading Symbol": symbol,
        "Underlying": "SENSEX",
        "Expiry": "2026-12-03",
        "Strike": 83700.0,
        "Option Type": "CE",
        "Current Price": price,
        "Timestamp": "2026-12-03T09:15:00",
    }


# 1. Strong persistent upward movement.
result = evaluate_movement_quality([
    make_observation(100.0),
    make_observation(105.0),
    make_observation(110.0),
    make_observation(115.0),
])

assert result["Status"] == "PERSISTENT_UP"
assert result["Persistent Move"] is True
assert result["Developing Move"] is False
print("PASS: Persistent upward movement")


# 2. The exact type of sequence we observed in the real-market test:
#    +1.50, +7.30, -0.15 approximately.
result = evaluate_movement_quality([
    make_observation(127.05),
    make_observation(128.55),
    make_observation(135.85),
    make_observation(135.70),
])

assert result["Status"] == "PULLBACK_AFTER_UP"
assert result["Developing Move"] is True
assert result["Potential Reversal"] is False
assert result["Direction Sequence"] == ["UP", "UP", "DOWN"]
assert result["Latest Pullback Ratio"] <= 0.25
print("PASS: Small pullback after strong upward development")


# 3. A materially larger decline must not be treated as a minor pullback.
result = evaluate_movement_quality([
    make_observation(127.05),
    make_observation(128.55),
    make_observation(135.85),
    make_observation(120.00),
])

assert result["Status"] == "REVERSING"
assert result["Potential Reversal"] is True
assert result["Developing Move"] is False
print("PASS: Material reversal detected")


# 4. Persistent downward movement.
result = evaluate_movement_quality([
    make_observation(100.0),
    make_observation(95.0),
    make_observation(90.0),
    make_observation(85.0),
])

assert result["Status"] == "PERSISTENT_DOWN"
assert result["Persistent Move"] is True
print("PASS: Persistent downward movement")


# 5. Developing upward sequence with a pause.
result = evaluate_movement_quality([
    make_observation(100.0),
    make_observation(105.0),
    make_observation(105.0),
])

assert result["Status"] == "DEVELOPING_UP"
assert result["Developing Move"] is True
print("PASS: Developing upward move with pause")


# 6. Insufficient observations.
result = evaluate_movement_quality([
    make_observation(100.0),
    make_observation(105.0),
])

assert result["Status"] == "INSUFFICIENT_DATA"
print("PASS: Insufficient observation protection")


# 7. Existing V12.6 confirmation must never be overridden.
result = evaluate_movement_quality([
    make_observation(100.0),
    make_observation(105.0),
    make_observation(110.0),
    make_observation(108.0),
])

assert result["V12.6 Confirmation Override"] is False
print("PASS: V12.6 confirmation remains untouched")


print("=" * 70)
print("V21.2 MOVEMENT QUALITY TESTS: PASS")
print("=" * 70)
