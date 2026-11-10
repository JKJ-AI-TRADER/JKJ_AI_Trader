import unittest

from modules.intraday_option_position_context import (
    evaluate_position_context,
)


def make_movement(
    option_type="CE",
    option_price_change=25.0,
    underlying_change=40.0,
    volume_change=50000.0,
    oi_change=1000.0,
    underlying="NIFTY",
    trading_symbol=None,
    expiry="2026-11-03",
    strike=25000.0,
):
    option_direction = (
        "UP" if option_price_change > 0
        else "DOWN" if option_price_change < 0
        else "FLAT"
    )

    underlying_direction = (
        "UP" if underlying_change > 0
        else "DOWN" if underlying_change < 0
        else "FLAT"
    )

    if option_direction == "FLAT" and underlying_direction == "FLAT":
        relationship = "BOTH_FLAT"
    elif option_direction == underlying_direction:
        relationship = "MOVING_TOGETHER"
    elif (
        option_direction != "FLAT"
        and underlying_direction != "FLAT"
    ):
        relationship = "DIVERGING"
    elif (
        option_direction != "FLAT"
        and underlying_direction == "FLAT"
    ):
        relationship = "OPTION_MOVING_UNDERLYING_FLAT"
    else:
        relationship = "OPTION_FLAT_UNDERLYING_MOVING"

    volume_behaviour = (
        "INCREASING" if volume_change > 0
        else "DECREASING" if volume_change < 0
        else "UNCHANGED"
    )

    oi_behaviour = (
        "INCREASING" if oi_change > 0
        else "DECREASING" if oi_change < 0
        else "UNCHANGED"
    )

    if trading_symbol is None:
        trading_symbol = (
            f"{underlying}2691525000{option_type}"
        )

    return {
        "Status": "ANALYZED",
        "Trading Symbol": trading_symbol,
        "Underlying": underlying,
        "Expiry": expiry,
        "Strike": strike,
        "Option Type": option_type,
        "Previous Option Price": 1500.0,
        "Current Option Price": 1500.0 + option_price_change,
        "Option Price Change": option_price_change,
        "Previous Underlying Spot": 24300.0,
        "Current Underlying Spot": 24300.0 + underlying_change,
        "Underlying Spot Change": underlying_change,
        "Previous Volume": 100000.0,
        "Current Volume": 100000.0 + volume_change,
        "Volume Change": volume_change,
        "Previous Open Interest": 10000.0,
        "Current Open Interest": 10000.0 + oi_change,
        "Open Interest Change": oi_change,
        "Option Direction": option_direction,
        "Underlying Direction": underlying_direction,
        "Movement Relationship": relationship,
        "Volume Behaviour": volume_behaviour,
        "Open Interest Behaviour": oi_behaviour,
    }



class TestIntradayOptionPositionContext(unittest.TestCase):

    def test_ce_supportive_strong_context(self):
        result = evaluate_position_context(make_movement("CE"))

        self.assertEqual(result["Status"], "CONTEXT_EVALUATED")
        self.assertEqual(result["Option Direction"], "UP")
        self.assertEqual(result["Underlying Direction"], "UP")
        self.assertEqual(
            result["Movement Relationship"],
            "MOVING_TOGETHER",
        )
        self.assertEqual(
            result["Volume Behaviour"],
            "INCREASING",
        )
        self.assertEqual(
            result["Momentum Status"],
            "STRONG",
        )
        self.assertEqual(
            result["Volume Status"],
            "SUPPORTIVE",
        )
        self.assertEqual(
            result["Underlying Status"],
            "SUPPORTIVE",
        )
        self.assertEqual(
            result["Structure Status"],
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertIsNone(result["Decision"])
        self.assertFalse(result["Journal Mutation"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_pe_supportive_strong_context(self):
        result = evaluate_position_context(
            make_movement(
                option_type="PE",
                underlying_change=-40.0,
            )
        )

        self.assertEqual(result["Option Direction"], "UP")
        self.assertEqual(result["Underlying Direction"], "DOWN")
        self.assertEqual(
            result["Underlying Status"],
            "SUPPORTIVE",
        )
        self.assertEqual(
            result["Momentum Status"],
            "STRONG",
        )

    def test_multi_index_identity_preserved(self):
        cases = [
            (
                "NIFTY",
                "NIFTY2691525000CE",
                "2026-11-03",
                25000.0,
            ),
            (
                "BANKNIFTY",
                "BANKNIFTY2691525000CE",
                "2026-11-03",
                25000.0,
            ),
            (
                "SENSEX",
                "SENSEX2691525000CE",
                "2026-11-03",
                25000.0,
            ),
        ]

        for (
            underlying,
            trading_symbol,
            expiry,
            strike,
        ) in cases:
            with self.subTest(underlying=underlying):
                result = evaluate_position_context(
                    make_movement(
                        underlying=underlying,
                        trading_symbol=trading_symbol,
                        expiry=expiry,
                        strike=strike,
                    )
                )

                self.assertEqual(
                    result["Status"],
                    "CONTEXT_EVALUATED",
                )
                self.assertEqual(
                    result["Underlying"],
                    underlying,
                )
                self.assertEqual(
                    result["Trading Symbol"],
                    trading_symbol,
                )
                self.assertEqual(
                    result["Expiry"],
                    expiry,
                )
                self.assertEqual(
                    result["Strike"],
                    strike,
                )

    def test_missing_evidence_fails_closed(self):
        movement = make_movement("CE")
        del movement["Volume Change"]

        result = evaluate_position_context(movement)

        self.assertEqual(result["Status"], "REJECTED")
        self.assertEqual(
            result["Momentum Status"],
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertEqual(
            result["Volume Status"],
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertEqual(
            result["Underlying Status"],
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertEqual(
            result["Structure Status"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_structure_never_fabricated(self):
        result = evaluate_position_context(make_movement("CE"))

        self.assertEqual(
            result["Structure Status"],
            "INSUFFICIENT_EVIDENCE",
        )
        self.assertIn(
            "OHLC",
            " ".join(result["Reasons"]),
        )


if __name__ == "__main__":
    unittest.main()
