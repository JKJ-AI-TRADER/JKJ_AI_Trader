"""Offline safety tests for the V21.2.22-D final evidence gate."""

import math
import unittest

from modules.nifty_option_v21_2_22_d_final_evidence_gate import (
    evaluate_final_evidence,
    evaluate_final_evidence_gate,
)


def make_candidate(**overrides):
    candidate = {
        "Trading Symbol": "NIFTY_TEST_22500CE",
        "Underlying": "NIFTY",
        "Exchange": "NFO",
        "Instrument Token": 567890,
        "Expiry": "2026-11-27",
        "Strike": 22500.0,
        "Option Type": "CE",
        "Status": "EVIDENCE_RECONCILIATION_COMPLETE",
        "Reconciliation": "PERSISTENCE_SUPPORTED",
        "Lifecycle State": "PERSISTING",
        "Qualification": "DEVELOPING_CANDIDATE",
        "V12.6 Persistence": "PERSISTENT",
        "V12.6 Direction": "UP",
        "V12.6 Confirmation": "CONFIRMED",
        "Overall Movement %": 5.50,
        "Latest Movement %": 1.80,
        "Observation Count": 4,
        "Live Order": False,
        "Paper Trade": False,
    }
    candidate.update(overrides)
    return candidate


_DEFAULT_CANDIDATES = object()


def make_reconciliation(candidates=_DEFAULT_CANDIDATES, **overrides):
    if candidates is _DEFAULT_CANDIDATES:
        candidates = [make_candidate()]
    result = {
        "Status": "EVIDENCE_RECONCILIATION_COMPLETE",
        "Candidate Count": len(candidates) if isinstance(candidates, list) else 0,
        "Candidates": candidates,
        "Live Order": False,
        "Paper Trade": False,
    }
    result.update(overrides)
    return result


class FinalEvidenceGateOfflineTests(unittest.TestCase):

    def test_valid_reconciled_candidate_is_accepted(self):
        result = evaluate_final_evidence_gate(make_reconciliation())
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_GATE_COMPLETE")
        self.assertEqual(result["Accepted Candidate Count"], 1)
        self.assertEqual(result["Rejected Candidate Count"], 0)

    def test_accepted_candidate_preserves_seven_identity_fields(self):
        result = evaluate_final_evidence_gate(make_reconciliation())
        self.assertEqual(result["Accepted Candidate Count"], 1)

        accepted = result["Accepted Candidates"][0]
        self.assertEqual(accepted["Trading Symbol"], "NIFTY_TEST_22500CE")
        self.assertEqual(accepted["Underlying"], "NIFTY")
        self.assertEqual(accepted["Exchange"], "NFO")
        self.assertEqual(accepted["Instrument Token"], 567890)
        self.assertEqual(accepted["Expiry"], "2026-11-27")
        self.assertEqual(accepted["Strike"], 22500.0)
        self.assertEqual(accepted["Option Type"], "CE")

    def test_rejects_incomplete_or_invalid_contract_identity(self):
        invalid_changes = (
            {"Exchange": None},
            {"Exchange": "BFO"},
            {"Instrument Token": True},
            {"Instrument Token": 0},
            {"Expiry": "20261127"},
            {"Strike": float("nan")},
            {"Option Type": "FUT"},
        )

        for change in invalid_changes:
            with self.subTest(change=change):
                result = evaluate_final_evidence(
                    make_candidate(**change)
                )
                self.assertEqual(
                    result["Status"],
                    "FINAL_EVIDENCE_REJECTED",
                )
                self.assertIn(
                    "Complete Contract Identity",
                    result["Failed Checks"],
                )

    def test_rejects_incorrect_candidate_processing_status(self):
        candidate = make_candidate(Status="PERSISTENCE_SUPPORTED")
        result = evaluate_final_evidence(candidate)

        self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")
        self.assertIn(
            "C Candidate Processing Status",
            result["Failed Checks"],
        )

    def test_evidence_conflict_is_rejected(self):
        candidate = make_candidate(
            Status="EVIDENCE_CONFLICT",
            Reconciliation="EVIDENCE_CONFLICT",
        )
        result = evaluate_final_evidence(candidate)
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_insufficient_evidence_is_rejected(self):
        candidate = make_candidate(
            Status="INSUFFICIENT_EVIDENCE",
            Reconciliation="INSUFFICIENT_EVIDENCE",
        )
        result = evaluate_final_evidence(candidate)
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_fewer_than_four_observations_are_rejected(self):
        candidate = make_candidate(**{"Observation Count": 3})
        result = evaluate_final_evidence(candidate)
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_boolean_and_non_finite_movements_are_rejected(self):
        for value in (True, False, math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                candidate = make_candidate(**{"Overall Movement %": value})
                result = evaluate_final_evidence(candidate)
                self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_non_finite_latest_movement_is_rejected(self):
        for value in (True, math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                candidate = make_candidate(**{"Latest Movement %": value})
                result = evaluate_final_evidence(candidate)
                self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_malformed_candidate_is_rejected_without_exception(self):
        for candidate in (None, [], "candidate", 42):
            with self.subTest(candidate=candidate):
                result = evaluate_final_evidence(candidate)
                self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_malformed_candidate_container_is_rejected(self):
        for candidates in (None, "candidate", 42):
            with self.subTest(candidates=candidates):
                result = evaluate_final_evidence_gate(
                    make_reconciliation(candidates=candidates)
                )
                self.assertEqual(
                    result["Status"], "FINAL_EVIDENCE_GATE_REJECTED"
                )

    def test_candidate_count_mismatch_is_rejected(self):
        result = evaluate_final_evidence_gate(
            make_reconciliation(**{"Candidate Count": 2})
        )
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_GATE_REJECTED")

    def test_invalid_upstream_status_is_rejected(self):
        result = evaluate_final_evidence_gate(
            make_reconciliation(Status="INVALID_INPUT")
        )
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_GATE_REJECTED")

    def test_unsafe_flags_are_rejected(self):
        candidate = make_candidate(**{"Paper Trade": True})
        result = evaluate_final_evidence(candidate)
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

        reconciliation = make_reconciliation(**{"Live Order": True})
        result = evaluate_final_evidence_gate(reconciliation)
        self.assertEqual(result["Status"], "FINAL_EVIDENCE_GATE_REJECTED")

    def test_existing_evidence_conditions_remain_required(self):
        changes = (
            {"Lifecycle State": "RETREAT"},
            {"Qualification": "UNQUALIFIED"},
            {"Overall Movement %": -1.0},
            {"Latest Movement %": 0.0},
            {"V12.6 Direction": "DOWN"},
            {"V12.6 Persistence": "NOT_PERSISTENT"},
            {"V12.6 Confirmation": "NOT_CONFIRMED"},
        )
        for change in changes:
            with self.subTest(change=change):
                result = evaluate_final_evidence(make_candidate(**change))
                self.assertEqual(result["Status"], "FINAL_EVIDENCE_REJECTED")

    def test_safety_flags_remain_false_on_gate_output(self):
        result = evaluate_final_evidence_gate(make_reconciliation())
        self.assertIs(result["Live Order"], False)
        self.assertIs(result["Paper Trade"], False)


if __name__ == "__main__":
    unittest.main()
