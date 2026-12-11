"""Offline safety tests for V21.2.22-C evidence reconciliation."""

import copy
import unittest

from modules.nifty_option_v21_2_22_c_evidence_reconciliation import (
    reconcile_candidates,
)


def make_fixture():
    symbols = [
        "TEST_PERSISTENT",
        "TEST_DEVELOPING",
        "TEST_CONFLICT",
        "TEST_INSUFFICIENT",
    ]

    prices = {
        "TEST_PERSISTENT": [100, 102, 104, 106],
        "TEST_DEVELOPING": [100, 98, 103, 108],
        "TEST_CONFLICT": [100, 102, 105, 103],
        "TEST_INSUFFICIENT": [100, 102, 104],
    }

    qualifications = []
    observations = {}
    momentum_results = []

    for candidate_index, symbol in enumerate(symbols, start=1):
        identity = {
            "Trading Symbol": symbol,
            "Underlying": "NIFTY",
            "Exchange": "NFO",
            "Instrument Token": 10000 + candidate_index,
            "Expiry": "2026-11-27",
            "Strike": 25000.0,
            "Option Type": "CE",
        }

        qualifications.append({
            "Status": "CANDIDATE_QUALIFIED",
            **identity,
            "Qualification": "DEVELOPING_CANDIDATE",
            "Lifecycle State": "PERSISTING",
            "Recent Movement %": 5.0,
            "Latest Velocity %/sec": 0.1,
            "Latest Acceleration %/sec2": 0.01,
            "Peak Movement %": 6.0,
            "Giveback From Peak %": 0.0,
            "Current Recovery %": 0.0,
            "Maximum Recovery %": 0.0,
            "Live Order": False,
            "Paper Trade": False,
        })

        observations[symbol] = [
            {
                "Status": "RECORDED",
                **identity,
                "Current Price": price,
                "Timestamp": (
                    f"2026-11-04T10:00:{index:02d}+05:30"
                ),
            }
            for index, price in enumerate(prices[symbol])
        ]

        persistence = (
            "NOT_PERSISTENT"
            if symbol in {"TEST_DEVELOPING", "TEST_CONFLICT"}
            else "PERSISTENT"
        )
        confirmation = (
            "NOT_CONFIRMED"
            if persistence == "NOT_PERSISTENT"
            else "CONFIRMED"
        )

        momentum_results.append({
            **identity,
            "Status": "MOMENTUM_EVALUATED",
            "Momentum Sequence": {
                "Persistence Status": persistence,
                "Direction": "UP",
            },
            "Momentum Confirmation": {
                "Momentum Confirmation": confirmation,
            },
        })

    return {
        "qualification": {
            "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
            "Qualified Candidates": qualifications,
        },
        "detailed": {
            "Status": "DETAILED_EVIDENCE_COMPLETE",
            "Observations": observations,
        },
        "momentum": {
            "Status": "UNIFIED_MOMENTUM_COMPLETE",
            "Results": momentum_results,
        },
    }


class EvidenceReconciliationOfflineTests(unittest.TestCase):

    def setUp(self):
        self.fixture = make_fixture()

    def run_reconciliation(self):
        return reconcile_candidates(
            self.fixture["qualification"],
            self.fixture["detailed"],
            self.fixture["momentum"],
        )

    def test_existing_four_classifications_are_preserved(self):
        result = self.run_reconciliation()
        actual = {
            item["Trading Symbol"]: item["Reconciliation"]
            for item in result["Candidates"]
        }

        self.assertEqual(
            actual["TEST_PERSISTENT"],
            "PERSISTENCE_SUPPORTED",
        )
        self.assertEqual(
            actual["TEST_DEVELOPING"],
            "DEVELOPING_BUT_NOT_PERSISTENT",
        )
        self.assertEqual(
            actual["TEST_CONFLICT"],
            "EVIDENCE_CONFLICT",
        )
        self.assertEqual(
            actual["TEST_INSUFFICIENT"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_incomplete_detailed_evidence_status_is_rejected(self):
        self.fixture["detailed"]["Status"] = "INCOMPLETE"
        result = self.run_reconciliation()
        self.assertNotEqual(
            result["Candidates"][0]["Reconciliation"],
            "PERSISTENCE_SUPPORTED",
        )

    def test_boolean_price_is_rejected(self):
        self.fixture["detailed"]["Observations"][
            "TEST_PERSISTENT"
        ][0]["Current Price"] = True
        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_non_finite_prices_are_rejected(self):
        for invalid_price in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(price=invalid_price):
                fixture = copy.deepcopy(self.fixture)
                fixture["detailed"]["Observations"][
                    "TEST_PERSISTENT"
                ][0]["Current Price"] = invalid_price

                result = reconcile_candidates(
                    fixture["qualification"],
                    fixture["detailed"],
                    fixture["momentum"],
                )
                self.assertEqual(
                    result["Candidates"][0]["Reconciliation"],
                    "INSUFFICIENT_EVIDENCE",
                )

    def test_malformed_observation_record_is_not_silently_ignored(self):
        self.fixture["detailed"]["Observations"][
            "TEST_PERSISTENT"
        ].append("malformed")
        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_duplicate_v12_result_for_symbol_is_rejected(self):
        duplicate = copy.deepcopy(
            self.fixture["momentum"]["Results"][0]
        )
        self.fixture["momentum"]["Results"].append(duplicate)
        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_invalid_v12_top_level_status_is_rejected(self):
        self.fixture["momentum"]["Status"] = "REJECTED"
        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_non_finite_lifecycle_metric_is_rejected(self):
        self.fixture["qualification"]["Qualified Candidates"][
            0
        ]["Latest Velocity %/sec"] = float("nan")
        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_malformed_qualified_candidates_container_is_rejected(self):
        self.fixture["qualification"]["Qualified Candidates"] = "invalid"
        result = self.run_reconciliation()
        self.assertNotEqual(
            result["Status"],
            "EVIDENCE_RECONCILIATION_COMPLETE",
        )

    def test_reconciled_candidate_preserves_full_contract_identity(self):
        result = self.run_reconciliation()
        candidate = result["Candidates"][0]

        self.assertEqual(candidate["Status"], "EVIDENCE_RECONCILIATION_COMPLETE")
        self.assertEqual(candidate["Trading Symbol"], "TEST_PERSISTENT")
        self.assertEqual(candidate["Underlying"], "NIFTY")
        self.assertEqual(candidate["Exchange"], "NFO")
        self.assertEqual(candidate["Instrument Token"], 10001)
        self.assertEqual(candidate["Expiry"], "2026-11-27")
        self.assertEqual(candidate["Strike"], 25000.0)
        self.assertEqual(candidate["Option Type"], "CE")

    def test_rejects_b2_observation_token_mismatch(self):
        self.fixture["detailed"]["Observations"][
            "TEST_PERSISTENT"
        ][1]["Instrument Token"] = 99999

        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_rejects_qualification_token_mismatch(self):
        self.fixture["qualification"]["Qualified Candidates"][0][
            "Instrument Token"
        ] = 99999

        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_rejects_v12_6_momentum_identity_mismatch(self):
        for field, value in (
            ("Instrument Token", 999999),
            ("Exchange", "BFO"),
        ):
            with self.subTest(field=field):
                fixture = copy.deepcopy(self.fixture)
                fixture["momentum"]["Results"][0][field] = value

                result = reconcile_candidates(
                    fixture["qualification"],
                    fixture["detailed"],
                    fixture["momentum"],
                )

                self.assertEqual(
                    result["Candidates"][0]["Reconciliation"],
                    "INSUFFICIENT_EVIDENCE",
                )
                self.assertIs(result["Live Order"], False)
                self.assertIs(result["Paper Trade"], False)


    def test_rejects_missing_b2_exchange(self):
        del self.fixture["detailed"]["Observations"][
            "TEST_PERSISTENT"
        ][0]["Exchange"]

        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_rejects_non_nfo_qualification_identity(self):
        self.fixture["qualification"]["Qualified Candidates"][0][
            "Exchange"
        ] = "BFO"

        result = self.run_reconciliation()
        self.assertEqual(
            result["Candidates"][0]["Reconciliation"],
            "INSUFFICIENT_EVIDENCE",
        )

    def test_safety_flags_remain_false(self):
        result = self.run_reconciliation()
        self.assertIs(result["Live Order"], False)
        self.assertIs(result["Paper Trade"], False)
        for candidate in result["Candidates"]:
            self.assertIs(candidate["Live Order"], False)
            self.assertIs(candidate["Paper Trade"], False)


if __name__ == "__main__":
    unittest.main()
