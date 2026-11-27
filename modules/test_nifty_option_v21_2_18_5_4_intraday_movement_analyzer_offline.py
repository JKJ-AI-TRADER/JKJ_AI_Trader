"""Offline safety tests for the V21.2.18.5.4 movement analyzer."""

import math
import unittest
from datetime import datetime, timedelta, timezone

from modules.nifty_option_v21_2_18_5_4_intraday_movement_analyzer import (
    analyze_intraday_movement,
)


def make_observations(prices, timestamps=None, baseline=100.0):
    start = datetime(2026, 9, 29, 9, 15, 0)
    if timestamps is None:
        timestamps = [
            (start + timedelta(seconds=10 * index)).isoformat()
            for index in range(len(prices))
        ]
    return [
        {
            "Trading Symbol": "TESTCE",
            "9:15 Price": baseline,
            "Latest Price": price,
            "Observation Timestamp": timestamp,
        }
        for price, timestamp in zip(prices, timestamps)
    ]


class IntradayMovementAnalyzerOfflineTests(unittest.TestCase):

    def test_valid_genuine_baseline_preserves_existing_calculation(self):
        result = analyze_intraday_movement(
            make_observations([100.0, 101.0, 103.0, 106.0])
        )
        self.assertEqual(result["Status"], "MOVEMENT_ANALYSIS")
        self.assertEqual(result["Observation Count"], 4)
        self.assertEqual(result["9:15 Price"], 100.0)
        self.assertEqual(result["Latest Price"], 106.0)
        self.assertEqual(result["Movement Since 9:15 %"], 6.0)
        self.assertEqual(result["Recent Movement %"], 6.0)
        self.assertEqual(result["Movement State"], "ACCELERATING")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_invalid_observed_prices_reject_entire_analysis(self):
        for invalid in (True, False, 0, -1, float("nan"),
                        float("inf"), float("-inf"), "not-a-price"):
            with self.subTest(price=invalid):
                observations = make_observations([100.0, 101.0, 103.0])
                observations[1]["Latest Price"] = invalid
                result = analyze_intraday_movement(observations)
                self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
                self.assertIsNone(result["Recent Movement %"])
                self.assertIsNone(result["Latest Velocity %/sec"])

    def test_invalid_genuine_baseline_is_not_accepted(self):
        for invalid in (True, 0, -1, float("nan"),
                        float("inf"), float("-inf")):
            with self.subTest(baseline=invalid):
                observations = make_observations([100.0, 101.0, 103.0])
                for item in observations:
                    item["9:15 Price"] = invalid
                result = analyze_intraday_movement(observations)
                self.assertIsNone(result["9:15 Price"])
                self.assertIsNone(result["Movement Since 9:15 %"])

    def test_missing_baseline_remains_distinct_from_session_start(self):
        observations = make_observations([100.0, 101.0, 103.0])
        for item in observations:
            item.pop("9:15 Price")
        result = analyze_intraday_movement(observations)
        self.assertIsNone(result["9:15 Price"])
        self.assertIsNone(result["Movement Since 9:15 %"])
        self.assertEqual(result["Observation Count"], 3)

    def test_missing_timestamp_rejects_entire_analysis(self):
        observations = make_observations([100.0, 101.0, 103.0])
        observations[1]["Observation Timestamp"] = None
        result = analyze_intraday_movement(observations)
        self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
        self.assertIsNone(result["Recent Movement %"])

    def test_mixed_timezone_awareness_is_handled_safely(self):
        observations = make_observations([100.0, 101.0, 103.0])
        observations[1]["Observation Timestamp"] = (
            "2026-09-29T09:15:10+05:30"
        )
        result = analyze_intraday_movement(observations)
        self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
        self.assertIsNone(result["Recent Movement %"])

    def test_duplicate_timestamps_are_rejected(self):
        observations = make_observations([100.0, 101.0, 103.0])
        observations[2]["Observation Timestamp"] = (
            observations[1]["Observation Timestamp"]
        )
        result = analyze_intraday_movement(observations)
        self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
        self.assertIsNone(result["Latest Velocity %/sec"])

    def test_fewer_than_minimum_observations_remain_insufficient(self):
        result = analyze_intraday_movement(
            make_observations([100.0, 101.0])
        )
        self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
        self.assertEqual(result["Observation Count"], 2)

    def test_non_list_input_is_handled_safely(self):
        result = analyze_intraday_movement(None)
        self.assertEqual(result["Movement State"], "INSUFFICIENT_DATA")
        self.assertEqual(result["Observation Count"], 0)

    def test_irregular_observation_intervals_use_actual_elapsed_time(self):
        start = datetime(2026, 9, 29, 9, 15, 0)
        timestamps = [
            (start + timedelta(seconds=offset)).isoformat()
            for offset in (0, 10, 30, 60)
        ]
        result = analyze_intraday_movement(
            make_observations(
                [100.0, 101.0, 103.0, 106.0],
                timestamps=timestamps,
            )
        )

        velocity_2 = ((103.0 - 101.0) / 101.0) * 100.0 / 20.0
        velocity_3 = ((106.0 - 103.0) / 103.0) * 100.0 / 30.0
        expected_acceleration = (velocity_3 - velocity_2) / 30.0

        self.assertTrue(
            math.isclose(
                result["Latest Velocity %/sec"],
                velocity_3,
                rel_tol=1e-6,
            )
        )
        self.assertTrue(
            math.isclose(
                result["Latest Acceleration %/sec2"],
                expected_acceleration,
                rel_tol=1e-6,
            )
        )

    def test_acceleration_outputs_are_finite_for_valid_input(self):
        result = analyze_intraday_movement(
            make_observations([100.0, 101.0, 103.0, 106.0])
        )
        for key in (
            "Recent Movement %",
            "Latest Velocity %/sec",
            "Latest Acceleration %/sec2",
        ):
            self.assertTrue(math.isfinite(result[key]), key)


if __name__ == "__main__":
    unittest.main()
