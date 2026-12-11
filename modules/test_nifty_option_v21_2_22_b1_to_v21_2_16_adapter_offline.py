import unittest

from modules.nifty_option_v21_2_22_b1_to_v21_2_16_adapter import (
    build_selected_qualification_result,
)


IDENTITY = {
    "Trading Symbol": "NIFTY26DEC25500CE",
    "Underlying": "NIFTY",
    "Exchange": "NFO",
    "Instrument Token": 123456,
    "Expiry": "2026-12-08",
    "Strike": 25500.0,
    "Option Type": "CE",
}


def make_candidate(**overrides):
    candidate = {
        **IDENTITY,
        "Category": "CURRENT_DEVELOPING",
        "Lifecycle State": "STRENGTHENING",
        "Recent Movement %": 1.20,
        "Velocity %/sec": 0.10,
        "Acceleration %/sec2": 0.01,
        "Movement Quality Status": "DEVELOPING_UP",
        "Movement Quality Developing Move": True,
        "Movement Quality Potential Reversal": False,
        "Movement Quality Latest Change %": 0.50,
        "Movement Quality Previous Change %": 0.70,
        "Movement Quality Pullback Ratio": 0.10,
    }
    candidate.update(overrides)
    return candidate


def make_inputs(candidate):
    qualification_result = {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Candidates": {},
        "Qualified Candidates": [],
    }

    selection_result = {
        "Status": "CANDIDATE_SELECTION_COMPLETE",
        "Selected Candidates": [candidate],
        "Selected Count": 1,
    }

    return qualification_result, selection_result


class TestB1MovementQualityBridge(unittest.TestCase):

    def test_developing_up_gets_early_confirmation(self):
        candidate = make_candidate(
            **{
                "Movement Quality Status": "DEVELOPING_UP",
                "Movement Quality Developing Move": True,
                "Movement Quality Potential Reversal": False,
            }
        )

        qualification_result, selection_result = make_inputs(candidate)

        result = build_selected_qualification_result(
            qualification_result,
            selection_result,
        )

        accepted = result["Qualified Candidates"][0]

        self.assertTrue(
            accepted["Movement Quality Early Confirmation"]
        )
        self.assertIn(
            "Movement Quality evidence",
            accepted["Reason"],
        )

    def test_pullback_after_up_gets_early_confirmation(self):
        candidate = make_candidate(
            **{
                "Movement Quality Status": "PULLBACK_AFTER_UP",
                "Movement Quality Developing Move": True,
                "Movement Quality Potential Reversal": False,
            }
        )

        qualification_result, selection_result = make_inputs(candidate)

        result = build_selected_qualification_result(
            qualification_result,
            selection_result,
        )

        accepted = result["Qualified Candidates"][0]

        self.assertTrue(
            accepted["Movement Quality Early Confirmation"]
        )

    def test_potential_reversal_does_not_get_early_confirmation(self):
        candidate = make_candidate(
            **{
                "Movement Quality Status": "PULLBACK_AFTER_UP",
                "Movement Quality Developing Move": True,
                "Movement Quality Potential Reversal": True,
            }
        )

        qualification_result, selection_result = make_inputs(candidate)

        result = build_selected_qualification_result(
            qualification_result,
            selection_result,
        )

        accepted = result["Qualified Candidates"][0]

        self.assertFalse(
            accepted["Movement Quality Early Confirmation"]
        )

    def test_existing_positive_evidence_gates_remain_required(self):
        candidate = make_candidate(
            **{
                "Recent Movement %": -0.10,
                "Movement Quality Status": "DEVELOPING_UP",
                "Movement Quality Developing Move": True,
                "Movement Quality Potential Reversal": False,
            }
        )

        qualification_result, selection_result = make_inputs(candidate)

        result = build_selected_qualification_result(
            qualification_result,
            selection_result,
        )

        self.assertEqual(
            result["Accepted Selected Candidate Count"],
            0,
        )


if __name__ == "__main__":
    unittest.main()
