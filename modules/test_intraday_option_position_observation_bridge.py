import unittest
from datetime import datetime

from modules.intraday_option_position_observation_bridge import (
    PositionObservationHistory,
    evaluate_position_observation,
)


def make_validated_option_data(
    underlying="NIFTY",
    symbol=None,
    option_type="CE",
    price=1500.0,
    volume=100000.0,
):
    if symbol is None:
        symbol = f"{underlying}2691525000{option_type}"

    return {
        "Status": "READY",
        "Data Status": "VALID",
        "Trading Symbol": symbol,
        "Instrument Token": 123456,
        "Underlying": underlying,
        "Current Price": price,
        "Open": price,
        "High": price + 10.0,
        "Low": price - 10.0,
        "Previous Close": price - 5.0,
        "Volume": volume,
        "Open Interest": 10000.0,
        "Last Trade Time": "2026-11-10T09:15:00+05:30",
        "Observation Timestamp": "2026-11-10T09:15:00+05:30",
    }


def make_paper_trade(
    trade_id="T001",
    underlying="NIFTY",
    symbol=None,
    option_type="CE",
):
    if symbol is None:
        symbol = f"{underlying}2691525000{option_type}"

    return {
        "Status": "OPEN",
        "Trade ID": trade_id,
        "Symbol": symbol,
        "Instrument Token": 123456,
        "Underlying": underlying,
        "Expiry": "2026-11-12",
        "Strike": 25000.0,
        "Option Type": option_type,
    }


def make_time(second):
    return datetime.fromisoformat(
        f"2026-11-10T09:15:{second:02d}+05:30"
    )


class TestIntradayOptionPositionObservationBridge(unittest.TestCase):

    def test_first_observation_fails_closed(self):
        history = PositionObservationHistory()
        paper_trade = make_paper_trade()
        validated = make_validated_option_data()

        result = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=validated,
            underlying_spot=24300.0,
            current_time=make_time(0),
        )

        self.assertEqual(result["Status"], "INSUFFICIENT_HISTORY")
        self.assertFalse(result["Previous Observation Available"])
        self.assertIsNone(result["Decision"])
        self.assertFalse(result["Journal Mutation"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_second_observation_uses_generic_movement_and_context(self):
        history = PositionObservationHistory()
        paper_trade = make_paper_trade()

        first = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                price=1500.0,
                volume=100000.0,
            ),
            underlying_spot=24300.0,
            current_time=make_time(0),
        )

        self.assertEqual(first["Status"], "INSUFFICIENT_HISTORY")

        second = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                price=1525.0,
                volume=150000.0,
            ),
            underlying_spot=24340.0,
            current_time=make_time(15),
        )

        self.assertEqual(second["Status"], "POSITION_CONTEXT_READY")

        movement = second["Movement Result"]
        context = second["Context Result"]

        self.assertEqual(movement["Status"], "ANALYZED")
        self.assertEqual(movement["Underlying"], "NIFTY")
        self.assertEqual(
            movement["Option Direction"],
            "UP",
        )
        self.assertEqual(
            movement["Underlying Direction"],
            "UP",
        )
        self.assertEqual(
            movement["Movement Relationship"],
            "MOVING_TOGETHER",
        )

        self.assertEqual(context["Status"], "CONTEXT_EVALUATED")
        self.assertEqual(context["Underlying"], "NIFTY")
        self.assertEqual(context["Momentum Status"], "STRONG")

        self.assertIsNone(second["Decision"])
        self.assertFalse(second["Journal Mutation"])
        self.assertFalse(second["Live Order"])
        self.assertFalse(second["Paper Trade"])

    def test_multi_index_identity_preserved(self):
        cases = [
            (
                "NIFTY",
                "NIFTY2691525000CE",
                24300.0,
            ),
            (
                "BANKNIFTY",
                "BANKNIFTY2691255000CE",
                55500.0,
            ),
            (
                "SENSEX",
                "SENSEX2691281000PE",
                81000.0,
            ),
        ]

        for underlying, symbol, spot in cases:
            with self.subTest(underlying=underlying):
                history = PositionObservationHistory()
                paper_trade = make_paper_trade(
                    trade_id=f"{underlying}-T001",
                    underlying=underlying,
                    symbol=symbol,
                )

                first = evaluate_position_observation(
                    history=history,
                    paper_trade=paper_trade,
                    validated_option_data=make_validated_option_data(
                        underlying=underlying,
                        symbol=symbol,
                        option_type="PE" if underlying == "SENSEX" else "CE",
                        price=900.0,
                        volume=100000.0,
                    ),
                    underlying_spot=spot,
                    current_time=make_time(0),
                )

                self.assertEqual(
                    first["Status"],
                    "INSUFFICIENT_HISTORY",
                )

                second = evaluate_position_observation(
                    history=history,
                    paper_trade=paper_trade,
                    validated_option_data=make_validated_option_data(
                        underlying=underlying,
                        symbol=symbol,
                        option_type="PE" if underlying == "SENSEX" else "CE",
                        price=940.0,
                        volume=130000.0,
                    ),
                    underlying_spot=(
                        spot - 80.0
                        if underlying == "SENSEX"
                        else spot + 40.0
                    ),
                    current_time=make_time(15),
                )

                self.assertEqual(
                    second["Status"],
                    "POSITION_CONTEXT_READY",
                )
                self.assertEqual(
                    second["Movement Result"]["Underlying"],
                    underlying,
                )
                self.assertEqual(
                    second["Context Result"]["Underlying"],
                    underlying,
                )
                self.assertEqual(
                    second["Movement Result"]["Trading Symbol"],
                    symbol,
                )
                self.assertEqual(
                    second["Context Result"]["Trading Symbol"],
                    symbol,
                )

    def test_market_data_identity_mismatch_cannot_be_overwritten(self):
        history = PositionObservationHistory()
        paper_trade = make_paper_trade(
            underlying="NIFTY",
            symbol="NIFTY2691525000CE",
        )

        result = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                underlying="BANKNIFTY",
                symbol="BANKNIFTY2691255000CE",
            ),
            underlying_spot=55500.0,
            current_time=make_time(0),
        )

        self.assertEqual(
            result["Status"],
            "POSITION_IDENTITY_BLOCKED",
        )
        self.assertIn(
            "Market-data identity mismatch",
            result["Reason"],
        )
        self.assertIsNone(history.get_previous("T001"))
        self.assertIsNone(result["Decision"])
        self.assertFalse(result["Journal Mutation"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_identity_mismatch_is_blocked(self):
        history = PositionObservationHistory()
        paper_trade = make_paper_trade()

        first = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                price=1500.0,
            ),
            underlying_spot=24300.0,
            current_time=make_time(0),
        )

        self.assertEqual(first["Status"], "INSUFFICIENT_HISTORY")

        mismatched_trade = make_paper_trade(
            symbol="NIFTY2691525000PE",
            option_type="PE",
        )

        result = evaluate_position_observation(
            history=history,
            paper_trade=mismatched_trade,
            validated_option_data=make_validated_option_data(
                symbol="NIFTY2691525000PE",
                option_type="PE",
                price=1525.0,
            ),
            underlying_spot=24340.0,
            current_time=make_time(15),
        )

        self.assertEqual(
            result["Status"],
            "POSITION_MOVEMENT_BLOCKED",
        )
        self.assertIsNone(result["Decision"])
        self.assertFalse(result["Journal Mutation"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_unsupported_underlying_is_blocked(self):
        history = PositionObservationHistory()

        paper_trade = make_paper_trade(
            underlying="FINNIFTY",
            symbol="FINNIFTY2691525000CE",
        )

        result = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                underlying="FINNIFTY",
                symbol="FINNIFTY2691525000CE",
            ),
            underlying_spot=25000.0,
            current_time=make_time(0),
        )

        self.assertEqual(
            result["Status"],
            "INSUFFICIENT_HISTORY",
        )

        result = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(
                underlying="FINNIFTY",
                symbol="FINNIFTY2691525000CE",
                price=1520.0,
            ),
            underlying_spot=25020.0,
            current_time=make_time(15),
        )

        self.assertEqual(
            result["Status"],
            "POSITION_MOVEMENT_BLOCKED",
        )
        self.assertIn(
            "Unsupported Underlying",
            result["Reason"],
        )

    def test_non_open_position_is_rejected(self):
        history = PositionObservationHistory()
        paper_trade = make_paper_trade()
        paper_trade["Status"] = "CLOSED"

        result = evaluate_position_observation(
            history=history,
            paper_trade=paper_trade,
            validated_option_data=make_validated_option_data(),
            underlying_spot=24300.0,
            current_time=make_time(0),
        )

        self.assertEqual(result["Status"], "REJECTED")
        self.assertIn("OPEN", result["Reason"])


if __name__ == "__main__":
    unittest.main()
