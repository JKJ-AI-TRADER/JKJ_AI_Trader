import unittest

from modules.intraday_option_movement_adapter import (
    analyze_option_movement,
)


def make_observation(
    underlying="NIFTY",
    symbol="NIFTY2691525000CE",
    option_type="CE",
    option_price=1500.0,
    spot=24300.0,
    volume=100000.0,
    oi=10000.0,
    timestamp="2026-11-10T09:15:00+05:30",
):
    return {
        "Status": "RECORDED",
        "Trading Symbol": symbol,
        "Underlying": underlying,
        "Expiry": "2026-11-12",
        "Strike": 25000.0,
        "Option Type": option_type,
        "Current Price": option_price,
        "Underlying Spot Price": spot,
        "Volume": volume,
        "Open Interest": oi,
        "Timestamp": timestamp,
    }


class TestIntradayOptionMovementAdapter(unittest.TestCase):

    def test_nifty_movement(self):
        previous = make_observation(
            underlying="NIFTY",
            symbol="NIFTY2691525000CE",
            option_price=1500.0,
            spot=24300.0,
            volume=100000.0,
            oi=10000.0,
        )

        current = make_observation(
            underlying="NIFTY",
            symbol="NIFTY2691525000CE",
            option_price=1525.0,
            spot=24340.0,
            volume=150000.0,
            oi=11000.0,
            timestamp="2026-11-10T09:15:15+05:30",
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "ANALYZED",
        )
        self.assertEqual(
            result["Underlying"],
            "NIFTY",
        )
        self.assertEqual(
            result["Option Direction"],
            "UP",
        )
        self.assertEqual(
            result["Underlying Direction"],
            "UP",
        )
        self.assertEqual(
            result["Movement Relationship"],
            "MOVING_TOGETHER",
        )
        self.assertEqual(
            result["Volume Behaviour"],
            "INCREASING",
        )
        self.assertEqual(
            result["Open Interest Behaviour"],
            "INCREASING",
        )

    def test_banknifty_movement(self):
        previous = make_observation(
            underlying="BANKNIFTY",
            symbol="BANKNIFTY2691255000CE",
            option_price=1000.0,
            spot=55500.0,
        )

        current = make_observation(
            underlying="BANKNIFTY",
            symbol="BANKNIFTY2691255000CE",
            option_price=1040.0,
            spot=55580.0,
            volume=120000.0,
            oi=10500.0,
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "ANALYZED",
        )
        self.assertEqual(
            result["Underlying"],
            "BANKNIFTY",
        )
        self.assertEqual(
            result["Option Direction"],
            "UP",
        )
        self.assertEqual(
            result["Underlying Direction"],
            "UP",
        )
        self.assertEqual(
            result["Movement Relationship"],
            "MOVING_TOGETHER",
        )

    def test_sensex_movement(self):
        previous = make_observation(
            underlying="SENSEX",
            symbol="SENSEX2691281000PE",
            option_type="PE",
            option_price=900.0,
            spot=81000.0,
        )

        current = make_observation(
            underlying="SENSEX",
            symbol="SENSEX2691281000PE",
            option_type="PE",
            option_price=940.0,
            spot=80920.0,
            volume=130000.0,
            oi=11500.0,
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "ANALYZED",
        )
        self.assertEqual(
            result["Underlying"],
            "SENSEX",
        )
        self.assertEqual(
            result["Option Direction"],
            "UP",
        )
        self.assertEqual(
            result["Underlying Direction"],
            "DOWN",
        )
        self.assertEqual(
            result["Movement Relationship"],
            "DIVERGING",
        )

    def test_identity_mismatch_blocked(self):
        previous = make_observation(
            symbol="NIFTY2691525000CE",
        )

        current = make_observation(
            symbol="NIFTY2691525000CE",
            option_type="PE",
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
        )
        self.assertIn(
            "Option Type",
            result["Reason"],
        )

    def test_underlying_mismatch_blocked(self):
        previous = make_observation(
            underlying="NIFTY",
        )

        current = make_observation(
            underlying="BANKNIFTY",
            symbol="NIFTY2691525000CE",
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
        )
        self.assertIn(
            "Underlying",
            result["Reason"],
        )

    def test_unsupported_underlying_blocked(self):
        previous = make_observation(
            underlying="FINNIFTY",
            symbol="FINNIFTY2691525000CE",
        )

        current = make_observation(
            underlying="FINNIFTY",
            symbol="FINNIFTY2691525000CE",
            option_price=1510.0,
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
        )
        self.assertIn(
            "Unsupported Underlying",
            result["Reason"],
        )

    def test_missing_underlying_spot_blocked(self):
        previous = make_observation()
        current = make_observation(
            option_price=1520.0,
        )

        del current["Underlying Spot Price"]

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
        )
        self.assertIn(
            "Underlying Spot Price",
            result["Reason"],
        )

    def test_volume_oi_changes_preserved(self):
        previous = make_observation(
            volume=100000.0,
            oi=10000.0,
        )

        current = make_observation(
            option_price=1510.0,
            spot=24310.0,
            volume=125000.0,
            oi=9500.0,
        )

        result = analyze_option_movement(
            previous,
            current,
        )

        self.assertEqual(
            result["Volume Change"],
            25000.0,
        )
        self.assertEqual(
            result["Open Interest Change"],
            -500.0,
        )
        self.assertEqual(
            result["Volume Behaviour"],
            "INCREASING",
        )
        self.assertEqual(
            result["Open Interest Behaviour"],
            "DECREASING",
        )


if __name__ == "__main__":
    unittest.main()
