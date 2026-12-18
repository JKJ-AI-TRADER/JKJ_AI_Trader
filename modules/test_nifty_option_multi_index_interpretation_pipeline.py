import unittest

from modules.jkj_multi_index_config import expected_exchange
from modules.nifty_option_multi_index_interpretation import (
    interpret_multi_index_movement_direction,
    interpret_multi_index_volume_oi_behavior,
    interpret_multi_index_movement_relationship,
    combine_multi_index_movement_interpretation,
    evaluate_multi_index_momentum_evidence,
    evaluate_multi_index_momentum_confirmation,
)


class MultiIndexInterpretationPipelineTests(unittest.TestCase):

    def record(self, underlying="BANKNIFTY"):
        return {
            "Trading Symbol": f"{underlying}26DEC55000PE",
            "Underlying": underlying,
            "Exchange": expected_exchange(underlying),
            "Instrument Token": 654321,
            "Expiry": "2026-12-31",
            "Strike": 55000,
            "Option Type": "PE",
        }

    def movement(self, underlying="BANKNIFTY"):
        return {
            "Status": "ANALYZED",
            **self.record(underlying),
            "Option Price Change": 5.0,
            "Underlying Spot Change": -20.0,
            "Volume Change": 100,
            "Open Interest Change": 50,
        }

    def test_volume_oi_interpretation(self):
        result = interpret_multi_index_volume_oi_behavior(self.movement())
        self.assertEqual(result["Status"], "INTERPRETED")
        self.assertEqual(result["Volume Behaviour"], "INCREASING")
        self.assertEqual(result["Open Interest Behaviour"], "INCREASING")

    def test_direction_and_relationship_pipeline(self):
        movement = self.movement()
        direction = interpret_multi_index_movement_direction(movement)
        relationship = interpret_multi_index_movement_relationship(direction)

        self.assertEqual(direction["Status"], "INTERPRETED")
        self.assertEqual(direction["Underlying Direction"], "DOWN")
        self.assertEqual(relationship["Status"], "INTERPRETED")
        self.assertEqual(relationship["Movement Relationship"], "DIVERGING")

    def test_identity_mismatch_rejected(self):
        direction = interpret_multi_index_movement_direction(self.movement())
        volume = interpret_multi_index_volume_oi_behavior(self.movement())

        other = self.movement()
        other["Instrument Token"] = 999999
        other_direction = interpret_multi_index_movement_direction(other)
        relationship = interpret_multi_index_movement_relationship(other_direction)

        result = combine_multi_index_movement_interpretation(
            direction, volume, relationship
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_combined_interpretation_and_momentum_evidence(self):
        movement = self.movement()
        direction = interpret_multi_index_movement_direction(movement)
        volume = interpret_multi_index_volume_oi_behavior(movement)
        relationship = interpret_multi_index_movement_relationship(direction)

        combined = combine_multi_index_movement_interpretation(
            direction, volume, relationship
        )
        self.assertEqual(combined["Status"], "INTERPRETED")

        evidence = evaluate_multi_index_momentum_evidence(combined)
        self.assertEqual(evidence["Status"], "EVALUATED")
        self.assertTrue(evidence["Price Movement Evidence"])
        self.assertTrue(evidence["Underlying Movement Evidence"])
        self.assertTrue(evidence["Volume Evidence"])

    def test_confirmation_requires_persistent_sequence(self):
        movement = self.movement()
        direction = interpret_multi_index_movement_direction(movement)
        volume = interpret_multi_index_volume_oi_behavior(movement)
        relationship = interpret_multi_index_movement_relationship(direction)
        combined = combine_multi_index_movement_interpretation(
            direction, volume, relationship
        )
        evidence = evaluate_multi_index_momentum_evidence(combined)

        sequence = {
            "Status": "PERSISTENT",
            "Persistence Status": "PERSISTENT",
        }
        result = evaluate_multi_index_momentum_confirmation(evidence, sequence)
        self.assertEqual(result["Status"], "EVALUATED")
        self.assertEqual(result["Momentum Confirmation"], "CONFIRMED")

        sequence["Persistence Status"] = "NOT_PERSISTENT"
        sequence["Status"] = "NOT_PERSISTENT"
        result = evaluate_multi_index_momentum_confirmation(evidence, sequence)
        self.assertEqual(result["Momentum Confirmation"], "NOT_CONFIRMED")

    def evidence_fixture(self):
        movement = self.movement()
        direction = interpret_multi_index_movement_direction(movement)
        volume = interpret_multi_index_volume_oi_behavior(movement)
        relationship = interpret_multi_index_movement_relationship(direction)
        combined = combine_multi_index_movement_interpretation(
            direction, volume, relationship
        )
        return evaluate_multi_index_momentum_evidence(combined)

    def test_missing_confirmation_field_rejected(self):
        evidence = self.evidence_fixture()
        evidence.pop("Option Direction")
        sequence = {
            "Status": "PERSISTENT",
            "Persistence Status": "PERSISTENT",
        }
        result = evaluate_multi_index_momentum_confirmation(evidence, sequence)
        self.assertEqual(result["Status"], "REJECTED")

    def test_invalid_confirmation_relationship_rejected(self):
        evidence = self.evidence_fixture()
        evidence["Movement Relationship"] = "UNKNOWN"
        sequence = {
            "Status": "PERSISTENT",
            "Persistence Status": "PERSISTENT",
        }
        result = evaluate_multi_index_momentum_confirmation(evidence, sequence)
        self.assertEqual(result["Status"], "REJECTED")

    def test_conflicting_sequence_status_rejected(self):
        evidence = self.evidence_fixture()
        sequence = {
            "Status": "PERSISTENT",
            "Persistence Status": "NOT_PERSISTENT",
        }
        result = evaluate_multi_index_momentum_confirmation(evidence, sequence)
        self.assertEqual(result["Status"], "REJECTED")
