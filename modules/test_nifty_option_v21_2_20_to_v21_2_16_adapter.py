"""Offline regression tests for the V21.2.20 to V21.2.16 adapter."""

import unittest

from modules.nifty_option_v21_2_20_to_v21_2_16_adapter import (
    LIVE_ORDER,
    PAPER_TRADE,
    build_unified_observation_from_qualified_candidates,
)


def make_history(
    symbol="NIFTY26OCT25000CE",
    underlying="NIFTY",
    expiry="2026-10-29",
    strike=25000,
    option_type="CE",
    exchange="NFO",
    instrument_token=123456,
    count=4,
):
    """Create synthetic observations without contacting a broker."""
    return [
        {
            "Trading Symbol": symbol,
            "Underlying": underlying,
            "Expiry": expiry,
            "Strike": strike,
            "Option Type": option_type,
            "Exchange": exchange,
            "Instrument Token": instrument_token,
            "Observation Number": number,
            "Last Price": 100 + number,
        }
        for number in range(count)
    ]


def make_qualification(*symbols):
    return {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Qualified Candidates": [
            {
                "Trading Symbol": symbol,
                "Underlying": "NIFTY",
                "Exchange": "NFO",
                "Instrument Token": 123456,
                "Expiry": "2026-10-29",
                "Strike": 25000,
                "Option Type": "CE",
            }
            for symbol in symbols
        ],
    }


class TestV2120ToV2116Adapter(unittest.TestCase):

    def test_valid_four_observation_history_is_accepted(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)

        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol),
        )

        self.assertEqual(
            result["Status"],
            "UNIFIED_OBSERVATION_COMPLETE",
        )
        self.assertEqual(result["Observation Count"], 4)
        self.assertEqual(result["Contract Count"], 1)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

        contract_history = next(
            iter(result["Observations By Contract"].values())
        )
        self.assertEqual(contract_history, history)

    def test_mixed_strike_within_history_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)
        history[2]["Strike"] = 25100

        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol),
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
            "A history with inconsistent strike identity must be rejected.",
        )

    def test_mixed_expiry_within_history_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)
        history[3]["Expiry"] = "2026-11-05"

        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol),
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
            "A history with inconsistent expiry identity must be rejected.",
        )

    def test_mixed_option_type_within_history_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)
        history[1]["Option Type"] = "PE"

        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol),
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
            "A history with inconsistent option type must be rejected.",
        )

    def test_duplicate_contract_identity_is_not_silently_overwritten(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)

        # The same complete contract identity must not be inserted twice.
        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol, symbol),
        )

        self.assertEqual(
            result["Status"],
            "REJECTED",
            "Distinct candidate entries must not overwrite the same contract identity.",
        )

    def test_candidate_identity_must_match_observation_history(self):
        symbol = "NIFTY26OCT25000CE"

        mismatches = {
            "Underlying": "SENSEX",
            "Exchange": "BFO",
            "Instrument Token": 999999,
            "Expiry": "2026-11-05",
            "Strike": 25100,
            "Option Type": "PE",
        }

        for field, wrong_value in mismatches.items():
            with self.subTest(field=field):
                qualification = make_qualification(symbol)
                qualification["Qualified Candidates"][0][field] = wrong_value

                result = build_unified_observation_from_qualified_candidates(
                    {symbol: make_history(symbol=symbol)},
                    qualification,
                )

                self.assertEqual(
                    result["Status"],
                    "REJECTED",
                    f"Candidate/history mismatch in {field} must be rejected.",
                )

    def test_missing_candidate_identity_field_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"

        for field in (
            "Trading Symbol",
            "Underlying",
            "Exchange",
            "Instrument Token",
            "Expiry",
            "Strike",
            "Option Type",
        ):
            with self.subTest(field=field):
                qualification = make_qualification(symbol)
                qualification["Qualified Candidates"][0].pop(field)

                result = build_unified_observation_from_qualified_candidates(
                    {symbol: make_history(symbol=symbol)},
                    qualification,
                )

                self.assertEqual(result["Status"], "REJECTED")

    def test_invalid_candidate_instrument_token_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"

        for token in (None, 0, -1, True, "123456"):
            with self.subTest(token=token):
                qualification = make_qualification(symbol)
                qualification["Qualified Candidates"][0][
                    "Instrument Token"
                ] = token

                result = build_unified_observation_from_qualified_candidates(
                    {symbol: make_history(symbol=symbol)},
                    qualification,
                )

                self.assertEqual(result["Status"], "REJECTED")

    def test_missing_instrument_token_in_observation_is_rejected(self):
        symbol = "NIFTY26OCT25000CE"
        history = make_history(symbol=symbol)

        for observation in history:
            observation.pop("Instrument Token")

        result = build_unified_observation_from_qualified_candidates(
            {symbol: history},
            make_qualification(symbol),
        )

        self.assertEqual(result["Status"], "REJECTED")

    def test_safety_flags_are_false(self):
        self.assertFalse(LIVE_ORDER)
        self.assertFalse(PAPER_TRADE)


if __name__ == "__main__":
    unittest.main()
