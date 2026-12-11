"""Regression tests for V12.6 observation interval alignment."""

import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_15_momentum_bridge as bridge


IDENTITY = (
    "NIFTY26DEC25600PE",
    "NIFTY",
    "2026-12-31",
    25600,
    "PE",
)


def build_observation():
    observation_identity = {
        "Trading Symbol": IDENTITY[0],
        "Underlying": IDENTITY[1],
        "Exchange": "NFO",
        "Instrument Token": 260001,
        "Expiry": IDENTITY[2],
        "Strike": IDENTITY[3],
        "Option Type": IDENTITY[4],
    }
    return [
        {**observation_identity, "Observation": 1},
        {**observation_identity, "Observation": 2},
        {**observation_identity, "Observation": 3},
        {**observation_identity, "Observation": 4},
    ]


def run_bridge(
    direction_statuses,
    combined_statuses,
    identity_change=None,
):
    direction_calls = iter(direction_statuses)
    combined_calls = iter(combined_statuses)

    def direction_result(previous, current):
        status = next(direction_calls)
        return {
            "Status": status,
            "Option Direction": "UP",
        }

    def combined_result(previous, current):
        status = next(combined_calls)
        return {
            "Status": status,
            "Interval": current["Observation"] - 1,
            "Option Direction": "UP",
            "NIFTY Direction": "UP",
            "Movement Relationship": "ALIGNED",
            "Volume Behaviour": "INCREASING",
            "Open Interest Behaviour": "INCREASING",
        }

    session = {
        "Status": "UNIFIED_OBSERVATION_COMPLETE",
        "Observation Count": 4,
        "Observations By Contract": {
            IDENTITY: build_observation(),
        },
    }

    if identity_change is not None:
        field, value = identity_change
        session["Observations By Contract"][IDENTITY][1][field] = value

    with (
        patch.object(
            bridge,
            "evaluate_movement_quality",
            return_value={"Status": "EVALUATED"},
        ),
        patch.object(
            bridge,
            "_build_direction_result",
            side_effect=direction_result,
        ),
        patch.object(
            bridge,
            "_build_combined_interpretation",
            side_effect=combined_result,
        ),
    ):
        return bridge.evaluate_unified_observation_momentum(session)


class TestMomentumIntervalAlignment(unittest.TestCase):

    def test_invalid_latest_combined_does_not_fall_back(self):
        result = run_bridge(
            ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
            ["INTERPRETED", "INTERPRETED", "REJECTED"],
        )

        candidate = result["Results"][0]

        self.assertEqual(candidate["Status"], "NOT_EVALUATED")
        self.assertIn(
            "earlier evidence cannot be substituted",
            candidate["Reason"],
        )
        self.assertEqual(
            candidate["Latest Combined Interpretation"]["Interval"],
            3,
        )
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])

    def test_invalid_direction_interval_breaks_sequence(self):
        result = run_bridge(
            ["INTERPRETED", "REJECTED", "INTERPRETED"],
            ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
        )

        candidate = result["Results"][0]

        self.assertEqual(candidate["Status"], "NOT_EVALUATED")
        self.assertIn(
            "invalid movement interval",
            candidate["Reason"],
        )
        self.assertEqual(
            candidate["Momentum Sequence"]["Status"],
            "REJECTED",
        )
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])

    def test_valid_latest_combined_remains_available(self):
        result = run_bridge(
            ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
            ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
        )

        candidate = result["Results"][0]

        self.assertEqual(
            candidate["Latest Combined Interpretation"]["Interval"],
            3,
        )
        self.assertEqual(
            candidate["Momentum Sequence"]["Persistence Status"],
            "PERSISTENT",
        )
        self.assertEqual(candidate["Status"], "CONFIRMED")
        self.assertFalse(candidate["Live Order"])
        self.assertFalse(candidate["Paper Trade"])


    def test_changed_observation_identity_is_rejected(self):
        for field, value in (
            ("Instrument Token", 999999),
            ("Exchange", "BFO"),
        ):
            with self.subTest(field=field):
                result = run_bridge(
                    ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
                    ["INTERPRETED", "INTERPRETED", "INTERPRETED"],
                    identity_change=(field, value),
                )
                candidate = result["Results"][0]

                self.assertEqual(candidate["Status"], "NOT_EVALUATED")
                self.assertIn("identity", candidate["Reason"].lower())
                self.assertFalse(candidate["Live Order"])
                self.assertFalse(candidate["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
