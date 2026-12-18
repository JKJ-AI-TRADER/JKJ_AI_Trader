"""Offline regression tests for the B.1 selected-candidate adapter."""

import unittest
from copy import deepcopy

from modules.nifty_option_v21_2_22_b1_to_v21_2_16_adapter import (
    LIVE_ORDER,
    PAPER_TRADE,
    build_selected_qualification_result,
)


def make_candidate(
    symbol="NIFTY26DEC25000CE",
    underlying="NIFTY",
    exchange="NFO",
    token=123456,
    expiry="2026-12-24",
    strike=25000,
    option_type="CE",
):
    return {
        "Trading Symbol": symbol,
        "Underlying": underlying,
        "Exchange": exchange,
        "Instrument Token": token,
        "Expiry": expiry,
        "Strike": strike,
        "Option Type": option_type,
    }


def make_progressive_candidate(**overrides):
    candidate = make_candidate(
        symbol="BANKNIFTY26DEC50000CE",
        underlying="BANKNIFTY",
        exchange="NFO",
        token=654321,
        strike=50000,
    )
    candidate.update({
        "Category": "CURRENT_DEVELOPING",
        "Lifecycle State": "DEVELOPING",
        "Recent Movement %": 1.2,
        "Velocity %/sec": 0.08,
        "Acceleration %/sec2": 0.01,
    })
    candidate.update(overrides)
    return candidate


def make_inputs(selected, qualified):
    return (
        {
            "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
            "Qualified Candidates": qualified,
            "Candidates": {},
        },
        {
            "Status": "CANDIDATE_SELECTION_COMPLETE",
            "Selected Candidates": selected,
        },
    )


class TestB1SelectedCandidateAdapter(unittest.TestCase):

    def run_adapter(self, selected, qualified):
        qualification, selection = make_inputs(selected, qualified)
        return build_selected_qualification_result(
            qualification, selection
        )

    def test_all_approved_underlying_exchange_pairs_are_accepted(self):
        pairs = (
            ("NIFTY", "NFO"),
            ("BANKNIFTY", "NFO"),
            ("FINNIFTY", "NFO"),
            ("SENSEX", "BFO"),
        )

        for underlying, exchange in pairs:
            with self.subTest(underlying=underlying):
                candidate = make_candidate(
                    symbol=f"{underlying}26DEC25000CE",
                    underlying=underlying,
                    exchange=exchange,
                )
                result = self.run_adapter(
                    [deepcopy(candidate)],
                    [deepcopy(candidate)],
                )
                self.assertEqual(result["Status"],
                                 "CANDIDATE_QUALIFICATION_COMPLETE")
                self.assertEqual(result["Qualified Candidate Count"], 1)

    def test_wrong_exchange_is_rejected(self):
        candidate = make_candidate(exchange="BFO")
        result = self.run_adapter(
            [candidate], [deepcopy(candidate)]
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_unsupported_underlying_is_rejected(self):
        candidate = make_candidate(
            underlying="UNKNOWN",
            exchange="NFO",
        )
        result = self.run_adapter(
            [candidate], [deepcopy(candidate)]
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_duplicate_selected_symbol_is_rejected(self):
        candidate = make_candidate()
        result = self.run_adapter(
            [deepcopy(candidate), deepcopy(candidate)],
            [deepcopy(candidate)],
        )
        self.assertEqual(result["Status"], "REJECTED")
        self.assertIn("Duplicate selected", result["Reason"])

    def test_duplicate_qualified_symbol_is_rejected(self):
        candidate = make_candidate()
        result = self.run_adapter(
            [deepcopy(candidate)],
            [deepcopy(candidate), deepcopy(candidate)],
        )
        self.assertEqual(result["Status"], "REJECTED")
        self.assertIn("Duplicate qualified", result["Reason"])

    def test_selected_qualified_identity_mismatches_are_rejected(self):
        original = make_candidate()

        mismatches = {
            "Underlying": "BANKNIFTY",
            "Instrument Token": 999999,
            "Expiry": "2027-01-07",
            "Strike": 25100,
            "Option Type": "PE",
        }

        for field, wrong_value in mismatches.items():
            with self.subTest(field=field):
                selected = deepcopy(original)
                selected[field] = wrong_value

                result = self.run_adapter(
                    [selected],
                    [deepcopy(original)],
                )
                self.assertEqual(result["Status"], "REJECTED")
                self.assertIn("identity does not match",
                              result["Reason"])

    def test_progressive_candidate_with_valid_identity_is_accepted(self):
        candidate = make_progressive_candidate()
        result = self.run_adapter(
            [candidate],
            [],
        )

        self.assertEqual(result["Status"],
                         "CANDIDATE_QUALIFICATION_COMPLETE")
        self.assertEqual(result["Progressively Qualified Candidate Count"], 1)
        self.assertTrue(
            result["Qualified Candidates"][0]["Progressive Qualification"]
        )

    def test_progressive_candidate_with_invalid_identity_is_rejected(self):
        candidate = make_progressive_candidate(
            Underlying="SENSEX",
            Exchange="NFO",
        )
        result = self.run_adapter([candidate], [])
        self.assertEqual(result["Status"], "REJECTED")

    def test_progressive_candidate_requires_positive_momentum_evidence(self):
        candidate = make_progressive_candidate(
            **{"Velocity %/sec": 0}
        )
        result = self.run_adapter([candidate], [])
        self.assertEqual(result["Status"],
                         "CANDIDATE_QUALIFICATION_COMPLETE")
        self.assertEqual(result["Progressively Qualified Candidate Count"], 0)
        self.assertEqual(result["Rejected Selected Candidate Count"], 1)

    def test_selected_identity_mismatch_cannot_use_progressive_bypass(self):
        qualified = make_candidate()
        selected = deepcopy(qualified)
        selected["Instrument Token"] = 777777
        selected.update({
            "Category": "CURRENT_DEVELOPING",
            "Lifecycle State": "DEVELOPING",
            "Recent Movement %": 1.2,
            "Velocity %/sec": 0.08,
            "Acceleration %/sec2": 0.01,
        })

        result = self.run_adapter([selected], [qualified])
        self.assertEqual(result["Status"], "REJECTED")

    def test_safety_flags_remain_false(self):
        self.assertFalse(LIVE_ORDER)
        self.assertFalse(PAPER_TRADE)

        candidate = make_candidate()
        result = self.run_adapter(
            [deepcopy(candidate)],
            [deepcopy(candidate)],
        )
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main()
