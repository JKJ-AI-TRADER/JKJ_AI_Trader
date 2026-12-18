import unittest

from modules.jkj_multi_index_config import expected_exchange
from modules.nifty_option_multi_index_interpretation import (
    classify_multi_index_direction,
    interpret_multi_index_movement_direction,
    classify_multi_index_movement_relationship,
)


class MultiIndexInterpretationTests(unittest.TestCase):

    def record(self, underlying="NIFTY"):
        return {
            "Trading Symbol": f"{underlying}26DEC25000CE",
            "Underlying": underlying,
            "Exchange": expected_exchange(underlying),
            "Instrument Token": 123456,
            "Expiry": "2026-12-31",
            "Strike": 25000,
            "Option Type": "CE",
        }

    def movement(self, underlying="NIFTY"):
        return {
            "Status": "ANALYZED",
            **self.record(underlying),
            "Option Price Change": 5.0,
            "Underlying Spot Change": 10.0,
            "Volume Change": 100,
            "Open Interest Change": 50,
        }

    def test_direction_classification(self):
        self.assertEqual(classify_multi_index_direction(1), "UP")
        self.assertEqual(classify_multi_index_direction(-1), "DOWN")
        self.assertEqual(classify_multi_index_direction(0), "FLAT")
        self.assertEqual(classify_multi_index_direction(float("nan")), "INVALID")
        self.assertEqual(classify_multi_index_direction(True), "INVALID")

    def test_direction_interpretation_all_indices(self):
        for underlying in ("NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"):
            with self.subTest(underlying=underlying):
                result = interpret_multi_index_movement_direction(
                    self.movement(underlying)
                )
                self.assertEqual(result["Status"], "INTERPRETED")
                self.assertEqual(result["Underlying"], underlying)
                self.assertEqual(result["Option Direction"], "UP")
                self.assertEqual(result["Underlying Direction"], "UP")

    def test_invalid_direction_input_rejected(self):
        movement = self.movement()
        movement["Option Price Change"] = float("inf")
        result = interpret_multi_index_movement_direction(movement)
        self.assertEqual(result["Status"], "REJECTED")

    def test_relationship_classification(self):
        cases = (
            ("UP", "UP", "MOVING_TOGETHER"),
            ("UP", "DOWN", "DIVERGING"),
            ("DOWN", "UP", "DIVERGING"),
            ("UP", "FLAT", "OPTION_MOVING_UNDERLYING_FLAT"),
            ("FLAT", "DOWN", "OPTION_FLAT_UNDERLYING_MOVING"),
            ("FLAT", "FLAT", "BOTH_FLAT"),
        )
        for option, underlying, expected in cases:
            with self.subTest(option=option, underlying=underlying):
                self.assertEqual(
                    classify_multi_index_movement_relationship(option, underlying),
                    expected,
                )

    def test_lowercase_option_type_is_normalised(self):
        movement = self.movement()
        movement["Option Type"] = "ce"
        result = interpret_multi_index_movement_direction(movement)
        self.assertEqual(result["Status"], "INTERPRETED")
        self.assertEqual(result["Option Type"], "CE")


if __name__ == "__main__":
    unittest.main()
