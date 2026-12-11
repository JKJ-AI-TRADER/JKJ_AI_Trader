"""Offline tests for rank-preserving automatic paper candidate selection."""

import unittest

from modules.nifty_option_v21_2_21_automatic_paper_selector import (
    select_automatic_paper_candidate,
)


def candidate(symbol, rank, strike=24000, exchange="NFO", token=123456):
    return {
        "Trading Symbol": symbol,
        "Underlying": "NIFTY",
        "Exchange": exchange,
        "Instrument Token": token,
        "Expiry": "2026-11-10",
        "Strike": strike,
        "Option Type": "CE",
        "Selection Rank": rank,
    }


def risk_record(symbol, strike=24000, entry=100.0, stop=90.0, target=120.0, exchange="NFO", token=123456):
    return {
        "Status": "RISK_STOP_TARGETS_COMPLETE",
        "Trading Symbol": symbol,
        "Underlying": "NIFTY",
        "Exchange": exchange,
        "Instrument Token": token,
        "Expiry": "2026-11-10",
        "Strike": strike,
        "Option Type": "CE",
        "Entry Price": entry,
        "Stop Price": stop,
        "Target 1": target,
    }


def inputs(candidates, risks):
    return (
        {
            "Status": "D1_AUTHORIZED_B1_COMPLETE",
            "Qualified Candidates": candidates,
        },
        {
            "Status": "RISK_STOP_TARGETS_COMPLETE",
            "Results": risks,
        },
    )


class AutomaticPaperSelectorTests(unittest.TestCase):

    def test_selects_highest_b1_rank_even_if_risk_results_are_reversed(self):
        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 2, strike=24100)
        first_risk = risk_record("NIFTY10NOV26CE24000")
        second_risk = risk_record("NIFTY10NOV26CE24100", strike=24100)

        d1, risk = inputs([second, first], [second_risk, first_risk])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_SELECTION_COMPLETE")
        self.assertEqual(result["Selected B1 Rank"], 1)
        self.assertEqual(
            result["Selected Candidate"]["Trading Symbol"],
            "NIFTY10NOV26CE24000",
        )
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    def test_skips_higher_ranked_candidate_with_invalid_risk(self):
        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 2, strike=24100)
        invalid_first_risk = risk_record(
            "NIFTY10NOV26CE24000", stop=105.0
        )
        valid_second_risk = risk_record(
            "NIFTY10NOV26CE24100", strike=24100
        )

        d1, risk = inputs(
            [first, second], [invalid_first_risk, valid_second_risk]
        )
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_SELECTION_COMPLETE")
        self.assertEqual(result["Selected B1 Rank"], 2)
        self.assertEqual(
            result["Selected Candidate"]["Trading Symbol"],
            "NIFTY10NOV26CE24100",
        )
        self.assertEqual(len(result["Rejected Candidates"]), 1)

    def test_rejects_wrong_full_contract_identity(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        wrong_strike = risk_record(
            "NIFTY10NOV26CE24000", strike=24100
        )

        d1, risk = inputs([selected], [wrong_strike])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATE")
        self.assertIsNone(result["Selected Candidate"])

    def test_rejects_exchange_mismatch(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        wrong_exchange = risk_record(
            "NIFTY10NOV26CE24000", exchange="BFO"
        )

        d1, risk = inputs([selected], [wrong_exchange])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATE")

    def test_rejects_instrument_token_mismatch(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        wrong_token = risk_record(
            "NIFTY10NOV26CE24000", token=999999
        )

        d1, risk = inputs([selected], [wrong_token])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATE")

    def test_rejects_duplicate_risk_matches_as_ambiguous(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        first_risk = risk_record("NIFTY10NOV26CE24000")
        second_risk = risk_record("NIFTY10NOV26CE24000", entry=101.0)

        d1, risk = inputs([selected], [first_risk, second_risk])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATE")
        self.assertIn(
            "Ambiguous",
            result["Rejected Candidates"][0]["Reason"],
        )

    def test_rejects_duplicate_b1_ranks(self):
        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 1, strike=24100)

        d1, risk = inputs(
            [first, second],
            [
                risk_record("NIFTY10NOV26CE24000"),
                risk_record("NIFTY10NOV26CE24100", strike=24100),
            ],
        )
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_SELECTION_REJECTED")
        self.assertIn("Duplicate", result["Reason"])

    def test_rejects_non_finite_risk_prices(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        invalid_risk = risk_record(
            "NIFTY10NOV26CE24000", entry=float("nan")
        )

        d1, risk = inputs([selected], [invalid_risk])
        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATE")

    def test_rejects_incomplete_overall_risk_result(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        d1, risk = inputs(
            [selected], [risk_record("NIFTY10NOV26CE24000")]
        )
        risk["Status"] = "RISK_STOP_TARGETS_INCOMPLETE"

        result = select_automatic_paper_candidate(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_SELECTION_REJECTED")

    def test_does_not_modify_input_records(self):
        selected = candidate("NIFTY10NOV26CE24000", 1)
        valid_risk = risk_record("NIFTY10NOV26CE24000")
        d1, risk = inputs([selected], [valid_risk])
        original_candidate = dict(selected)
        original_risk = dict(valid_risk)

        select_automatic_paper_candidate(d1, risk)

        self.assertEqual(selected, original_candidate)
        self.assertEqual(valid_risk, original_risk)


if __name__ == "__main__":
    unittest.main()


class WholeLotSizingTests(unittest.TestCase):

    def test_default_allocation_sizes_whole_lots(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            calculate_whole_lot_quantity,
            DEFAULT_CAPITAL_ALLOCATION,
        )

        result = calculate_whole_lot_quantity(100.0, 50)

        self.assertEqual(DEFAULT_CAPITAL_ALLOCATION, 35000.0)
        self.assertEqual(result["Status"], "SIZING_COMPLETE")
        self.assertEqual(result["Quantity"], 350)
        self.assertEqual(result["Whole Lots"], 7)
        self.assertEqual(result["Estimated Notional"], 35000.0)

    def test_allocation_can_be_increased_at_runtime(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            calculate_whole_lot_quantity,
        )

        result = calculate_whole_lot_quantity(
            fresh_entry_price=100.0,
            lot_size=50,
            capital_allocation=40000.0,
        )

        self.assertEqual(result["Status"], "SIZING_COMPLETE")
        self.assertEqual(result["Quantity"], 400)
        self.assertEqual(result["Whole Lots"], 8)

    def test_rejects_when_one_lot_exceeds_allocation(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            calculate_whole_lot_quantity,
        )

        result = calculate_whole_lot_quantity(600.0, 50, 25000.0)

        self.assertEqual(result["Status"], "ALLOCATION_INSUFFICIENT")
        self.assertEqual(result["Quantity"], 0)

    def test_rejects_invalid_price_lot_size_and_allocation(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            calculate_whole_lot_quantity,
        )

        self.assertEqual(
            calculate_whole_lot_quantity(float("nan"), 50)["Status"],
            "SIZING_REJECTED",
        )
        self.assertEqual(
            calculate_whole_lot_quantity(100.0, True)["Status"],
            "SIZING_REJECTED",
        )
        self.assertEqual(
            calculate_whole_lot_quantity(100.0, 50, 0)["Status"],
            "SIZING_REJECTED",
        )


if __name__ == "__main__":
    unittest.main()


class FreshEntryQuoteTests(unittest.TestCase):

    def setUp(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        self.now = datetime(2026, 11, 4, 10, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
        self.symbol = "NIFTY10NOV26CE24000"
        self.token = 123456
        self.risk = {
            "Status": "RISK_STOP_TARGETS_COMPLETE",
            "Trading Symbol": self.symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": self.token,
            "Expiry": "2026-11-10",
            "Strike": 24000,
            "Option Type": "CE",
            "Entry Price": 100.0,
            "Stop Price": 90.0,
            "Target 1": 120.0,
        }
        self.quote = {
            f"NFO:{self.symbol}": {
                "instrument_token": self.token,
                "last_price": 105.0,
                "volume": 1000,
                "last_trade_time": "2026-11-04T09:59:45+05:30",
            }
        }

    def validate(self, **overrides):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            validate_fresh_entry_quote,
        )

        arguments = {
            "quote_response": self.quote,
            "trading_symbol": self.symbol,
            "instrument_token": self.token,
            "risk_contract": self.risk,
            "lot_size": 50,
            "capital_allocation": 25000.0,
            "now": self.now,
        }
        arguments.update(overrides)
        return validate_fresh_entry_quote(**arguments)

    def test_accepts_fresh_quote_and_uses_fresh_entry_price(self):
        result = self.validate()

        self.assertEqual(result["Status"], "FRESH_ENTRY_QUOTE_VALIDATED")
        self.assertEqual(result["Fresh Entry Price"], 105.0)
        self.assertEqual(result["Risk Contract"]["Entry Price"], 105.0)
        self.assertEqual(result["Quantity"], 200)
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    def test_rejects_stale_quote(self):
        self.quote[f"NFO:{self.symbol}"]["last_trade_time"] = (
            "2026-11-04T09:59:00+05:30"
        )
        result = self.validate()

        self.assertEqual(result["Status"], "ENTRY_QUOTE_STALE")
        self.assertEqual(result["Quantity"], 0)

    def test_rejects_missing_broker_timestamp(self):
        del self.quote[f"NFO:{self.symbol}"]["last_trade_time"]
        result = self.validate()

        self.assertEqual(result["Status"], "ENTRY_QUOTE_REJECTED")
        self.assertIn("timestamp", result["Reason"].lower())

    def test_rejects_instrument_token_mismatch(self):
        self.quote[f"NFO:{self.symbol}"]["instrument_token"] = 999999
        result = self.validate()

        self.assertEqual(result["Status"], "ENTRY_QUOTE_REJECTED")
        self.assertIn("token", result["Reason"].lower())

    def test_rejects_fresh_price_outside_existing_stop_and_target(self):
        self.quote[f"NFO:{self.symbol}"]["last_price"] = 125.0
        result = self.validate()

        self.assertEqual(result["Status"], "ENTRY_QUOTE_RISK_LEVELS_INVALID")
        self.assertEqual(result["Quantity"], 0)

    def test_rejects_when_one_lot_exceeds_adjustable_allocation(self):
        result = self.validate(
            capital_allocation=5000.0,
        )

        self.assertEqual(result["Status"], "ALLOCATION_INSUFFICIENT")
        self.assertEqual(result["Quantity"], 0)

    def test_does_not_modify_original_risk_contract(self):
        original = dict(self.risk)
        self.validate()

        self.assertEqual(self.risk, original)


class MultiIndexFreshEntryQuoteTests(unittest.TestCase):

    def test_routes_quotes_to_approved_exchange_for_all_indexes(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            validate_fresh_entry_quote,
        )

        cases = [
            ("NIFTY", "NFO", "NIFTY10NOV26CE24000"),
            ("BANKNIFTY", "NFO", "BANKNIFTY10NOV26CE52000"),
            ("FINNIFTY", "NFO", "FINNIFTY10NOV26CE25000"),
            ("SENSEX", "BFO", "SENSEX10NOV26CE84000"),
        ]

        now = datetime(
            2026, 11, 4, 10, 0, 0,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )

        for underlying, exchange, symbol in cases:
            with self.subTest(
                underlying=underlying,
                exchange=exchange,
            ):
                token = 123456

                risk = {
                    "Status": "RISK_STOP_TARGETS_COMPLETE",
                    "Trading Symbol": symbol,
                    "Underlying": underlying,
                    "Exchange": exchange,
                    "Instrument Token": token,
                    "Expiry": "2026-11-10",
                    "Strike": 24000,
                    "Option Type": "CE",
                    "Entry Price": 100.0,
                    "Stop Price": 90.0,
                    "Target 1": 120.0,
                }

                quote = {
                    f"{exchange}:{symbol}": {
                        "instrument_token": token,
                        "last_price": 105.0,
                        "volume": 1000,
                        "last_trade_time": (
                            "2026-11-04T09:59:45+05:30"
                        ),
                    }
                }

                result = validate_fresh_entry_quote(
                    quote_response=quote,
                    trading_symbol=symbol,
                    instrument_token=token,
                    risk_contract=risk,
                    lot_size=50,
                    capital_allocation=25000.0,
                    now=now,
                )

                self.assertEqual(
                    result["Status"],
                    "FRESH_ENTRY_QUOTE_VALIDATED",
                )
                self.assertEqual(result["Fresh Entry Price"], 105.0)
                self.assertEqual(result["Quantity"], 200)
                self.assertFalse(result["Trade Executed"])
                self.assertFalse(result["Paper Trade Created"])
                self.assertFalse(result["Live Order"])



if __name__ == "__main__":
    unittest.main()


class AutomaticPaperCandidateListTests(unittest.TestCase):

    def test_returns_candidates_in_b1_rank_order(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 2, strike=24100)
        d1, risk = inputs(
            [second, first],
            [
                risk_record("NIFTY10NOV26CE24100", strike=24100),
                risk_record("NIFTY10NOV26CE24000"),
            ],
        )

        result = list_automatic_paper_candidates(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_CANDIDATE_LIST_COMPLETE")
        self.assertEqual(
            [item["Selection Rank"] for item in result["Candidates"]],
            [1, 2],
        )
        self.assertEqual(
            result["Candidates"][0]["Candidate"]["Trading Symbol"],
            "NIFTY10NOV26CE24000",
        )
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

    def test_candidate_list_rejects_exchange_mismatch(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        selected = candidate("NIFTY10NOV26CE24000", 1)
        wrong_exchange = risk_record(
            "NIFTY10NOV26CE24000", exchange="BFO"
        )
        d1, risk = inputs([selected], [wrong_exchange])

        result = list_automatic_paper_candidates(d1, risk)

        self.assertEqual(result["Candidates"], [])

    def test_candidate_list_rejects_instrument_token_mismatch(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        selected = candidate("NIFTY10NOV26CE24000", 1)
        wrong_token = risk_record(
            "NIFTY10NOV26CE24000", token=999999
        )
        d1, risk = inputs([selected], [wrong_token])

        result = list_automatic_paper_candidates(d1, risk)

        self.assertEqual(result["Candidates"], [])

    def test_excludes_invalid_risk_and_preserves_lower_ranked_candidate(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 2, strike=24100)
        d1, risk = inputs(
            [first, second],
            [
                risk_record("NIFTY10NOV26CE24000", stop=105.0),
                risk_record("NIFTY10NOV26CE24100", strike=24100),
            ],
        )

        result = list_automatic_paper_candidates(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_CANDIDATE_LIST_COMPLETE")
        self.assertEqual(len(result["Candidates"]), 1)
        self.assertEqual(result["Candidates"][0]["Selection Rank"], 2)
        self.assertEqual(len(result["Rejected Candidates"]), 1)

    def test_rejects_duplicate_b1_ranks(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        first = candidate("NIFTY10NOV26CE24000", 1)
        second = candidate("NIFTY10NOV26CE24100", 1, strike=24100)
        d1, risk = inputs(
            [first, second],
            [
                risk_record("NIFTY10NOV26CE24000"),
                risk_record("NIFTY10NOV26CE24100", strike=24100),
            ],
        )

        result = list_automatic_paper_candidates(d1, risk)

        self.assertEqual(result["Status"], "AUTOMATIC_SELECTION_REJECTED")
        self.assertEqual(result["Candidates"], [])
        self.assertIn("Duplicate", result["Reason"])

    def test_does_not_modify_input_records(self):
        from modules.nifty_option_v21_2_21_automatic_paper_selector import (
            list_automatic_paper_candidates,
        )

        selected = candidate("NIFTY10NOV26CE24000", 1)
        valid_risk = risk_record("NIFTY10NOV26CE24000")
        d1, risk = inputs([selected], [valid_risk])
        original_candidate = dict(selected)
        original_risk = dict(valid_risk)

        list_automatic_paper_candidates(d1, risk)

        self.assertEqual(selected, original_candidate)
        self.assertEqual(valid_risk, original_risk)
