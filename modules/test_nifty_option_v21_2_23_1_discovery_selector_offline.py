import unittest

from modules.nifty_option_v21_2_23_1_discovery_selector import (
    select_discovery_candidates,
)


class TestV212231DiscoverySelector(unittest.TestCase):

    def test_bounded_competition_allows_progressive_move_to_compete(self):
        discovery_result = {
            "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
            "Developing Candidates": [
                {
                    "Trading Symbol": "BURST_ACCELERATION",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": 12.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "PROGRESSIVE_MOVE",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "PE",
                    "Expiry": "2026-12-08",
                    "Movement %": 9.0,
                    "Acceleration": 6.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "STRONG_PROGRESSIVE",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "PE",
                    "Expiry": "2026-12-15",
                    "Movement %": 11.0,
                    "Acceleration": 5.0,
                    "Discovery State": "DEVELOPING",
                },
            ],
        }

        result = select_discovery_candidates(
            discovery_result,
            max_selected=3,
        )

        selected = result["Selected Candidates"]

        self.assertEqual(len(selected), 3)
        self.assertEqual(
            selected[0]["Trading Symbol"],
            "BURST_ACCELERATION",
        )
        self.assertEqual(
            selected[1]["Trading Symbol"],
            "PROGRESSIVE_MOVE",
        )
        self.assertEqual(
            selected[2]["Trading Symbol"],
            "STRONG_PROGRESSIVE",
        )

        self.assertAlmostEqual(
            selected[0]["Discovery Competition Score"],
            7.2,
            places=6,
        )
        self.assertAlmostEqual(
            selected[1]["Discovery Competition Score"],
            7.2,
            places=6,
        )
        self.assertAlmostEqual(
            selected[2]["Discovery Competition Score"],
            7.0,
            places=6,
        )

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_bounded_inputs_prevent_extreme_acceleration_from_dominating(self):
        discovery_result = {
            "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
            "Developing Candidates": [
                {
                    "Trading Symbol": "EXTREME_ACCELERATION",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": 100.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "STRONG_MOVEMENT",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 10.0,
                    "Acceleration": 7.0,
                    "Discovery State": "DEVELOPING",
                },
            ],
        }

        result = select_discovery_candidates(
            discovery_result,
            max_selected=2,
        )

        selected = result["Selected Candidates"]

        self.assertEqual(
            selected[0]["Trading Symbol"],
            "STRONG_MOVEMENT",
        )
        self.assertEqual(
            selected[1]["Trading Symbol"],
            "EXTREME_ACCELERATION",
        )

        self.assertAlmostEqual(
            selected[0]["Discovery Competition Score"],
            8.2,
            places=6,
        )
        self.assertAlmostEqual(
            selected[1]["Discovery Competition Score"],
            7.2,
            places=6,
        )

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_invalid_developing_candidates_are_rejected(self):
        discovery_result = {
            "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
            "Developing Candidates": [
                {
                    "Trading Symbol": "VALID",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": 2.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "MOVING_ONLY",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 5.0,
                    "Acceleration": 0.0,
                    "Discovery State": "MOVING",
                },
                {
                    "Trading Symbol": "NEGATIVE_MOVEMENT",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": -2.0,
                    "Acceleration": 3.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "NEGATIVE_ACCELERATION",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": -1.0,
                    "Discovery State": "DEVELOPING",
                },
            ],
        }

        result = select_discovery_candidates(
            discovery_result,
            max_selected=10,
        )

        selected_symbols = [
            item["Trading Symbol"]
            for item in result["Selected Candidates"]
        ]

        self.assertEqual(selected_symbols, ["VALID"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


    def test_non_finite_movement_and_acceleration_are_rejected(self):
        invalid_candidates = []
        for symbol, movement, acceleration in [
            ("NAN_MOVEMENT", float("nan"), 3.0),
            ("INF_MOVEMENT", float("inf"), 3.0),
            ("NEG_INF_MOVEMENT", float("-inf"), 3.0),
            ("NAN_ACCELERATION", 3.0, float("nan")),
            ("INF_ACCELERATION", 3.0, float("inf")),
            ("NEG_INF_ACCELERATION", 3.0, float("-inf")),
        ]:
            invalid_candidates.append({
                "Trading Symbol": symbol,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Instrument Token": 123456,
                "Strike": 23000,
                "Option Type": "CE",
                "Expiry": "2026-12-08",
                "Movement %": movement,
                "Acceleration": acceleration,
                "Discovery State": "DEVELOPING",
            })

        invalid_candidates.append({
            "Trading Symbol": "VALID",
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 123456,
            "Strike": 23000,
            "Option Type": "CE",
            "Expiry": "2026-12-08",
            "Movement %": 3.0,
            "Acceleration": 2.0,
            "Discovery State": "DEVELOPING",
        })

        result = select_discovery_candidates({
            "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
            "Developing Candidates": invalid_candidates,
        })

        symbols = [
            item["Trading Symbol"]
            for item in result["Selected Candidates"]
        ]

        self.assertEqual(symbols, ["VALID"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_bounded_values_are_used_for_tie_breaking(self):
        discovery_result = {
            "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
            "Developing Candidates": [
                {
                    "Trading Symbol": "Z_RAW_HIGH",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": 100.0,
                    "Discovery State": "DEVELOPING",
                },
                {
                    "Trading Symbol": "A_BOUNDED",
                    "Underlying": "NIFTY",
                    "Exchange": "NFO",
                    "Instrument Token": 123456,
                    "Strike": 23000,
                    "Option Type": "CE",
                    "Expiry": "2026-12-08",
                    "Movement %": 3.0,
                    "Acceleration": 10.0,
                    "Discovery State": "DEVELOPING",
                },
            ],
        }

        result = select_discovery_candidates(
            discovery_result,
            max_selected=2,
        )

        selected = result["Selected Candidates"]

        self.assertEqual(
            [item["Trading Symbol"] for item in selected],
            ["A_BOUNDED", "Z_RAW_HIGH"],
        )
        self.assertAlmostEqual(
            selected[0]["Discovery Competition Score"],
            selected[1]["Discovery Competition Score"],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


    def test_invalid_contract_identity_cannot_consume_selection_slot(self):
        valid_candidate = {
            "Trading Symbol": "VALID_FALLBACK",
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 654321,
            "Expiry": "2026-12-08",
            "Strike": 23000,
            "Option Type": "CE",
            "Movement %": 2.0,
            "Acceleration": 2.0,
            "Discovery State": "DEVELOPING",
        }

        invalid_cases = [
            ("missing underlying", "Underlying", None, True),
            ("wrong underlying", "Underlying", "BANKNIFTY", False),
            ("missing exchange", "Exchange", None, True),
            ("wrong exchange", "Exchange", "BFO", False),
            ("missing token", "Instrument Token", None, True),
            ("boolean token", "Instrument Token", True, False),
            ("zero token", "Instrument Token", 0, False),
            ("negative token", "Instrument Token", -1, False),
            ("float token", "Instrument Token", 123456.0, False),
            ("string token", "Instrument Token", "123456", False),
            ("missing symbol", "Trading Symbol", None, True),
            ("empty symbol", "Trading Symbol", "", False),
            ("whitespace symbol", "Trading Symbol", "   ", False),
            ("padded symbol", "Trading Symbol", " NIFTY26DEC23000CE", False),
            ("missing expiry", "Expiry", None, True),
            ("empty expiry", "Expiry", "", False),
            ("malformed expiry", "Expiry", "08-12-2026", False),
            ("impossible expiry", "Expiry", "2026-02-30", False),
            ("missing option type", "Option Type", None, True),
            ("invalid option type", "Option Type", "CALL", False),
            ("missing strike", "Strike", None, True),
            ("boolean strike", "Strike", True, False),
            ("zero strike", "Strike", 0, False),
            ("negative strike", "Strike", -23000, False),
            ("invalid strike", "Strike", "not-a-strike", False),
            ("non-finite strike", "Strike", float("nan"), False),
        ]

        for label, field, value, remove_field in invalid_cases:
            with self.subTest(identity_error=label):
                invalid_candidate = dict(valid_candidate)
                invalid_candidate["Trading Symbol"] = "INVALID_HIGH_SCORE"
                invalid_candidate["Movement %"] = 99.0
                invalid_candidate["Acceleration"] = 99.0

                if remove_field:
                    invalid_candidate.pop(field, None)
                else:
                    invalid_candidate[field] = value

                result = select_discovery_candidates(
                    {
                        "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
                        "Developing Candidates": [
                            invalid_candidate,
                            dict(valid_candidate),
                        ],
                    },
                    max_selected=1,
                )

                selected_symbols = [
                    item["Trading Symbol"]
                    for item in result["Selected Candidates"]
                ]

                self.assertEqual(selected_symbols, ["VALID_FALLBACK"])
                self.assertFalse(result["Live Order"])
                self.assertFalse(result["Paper Trade"])

    def test_valid_contract_identity_is_preserved_after_selection(self):
        candidate = {
            "Trading Symbol": "NIFTY26DEC23000CE",
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 654321,
            "Expiry": "2026-12-08",
            "Strike": 23000,
            "Option Type": "CE",
            "Movement %": 3.0,
            "Acceleration": 2.0,
            "Discovery State": "DEVELOPING",
        }

        result = select_discovery_candidates(
            {
                "Status": "MULTI_EXPIRY_DISCOVERY_COMPLETE",
                "Developing Candidates": [candidate],
            }
        )

        self.assertEqual(len(result["Selected Candidates"]), 1)
        selected = result["Selected Candidates"][0]

        for field in (
            "Trading Symbol",
            "Underlying",
            "Exchange",
            "Instrument Token",
            "Expiry",
            "Strike",
            "Option Type",
        ):
            with self.subTest(identity_field=field):
                self.assertEqual(selected[field], candidate[field])

        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
