"""Offline tests for NIFTY candidate preparation session reuse."""

import unittest
from datetime import date
from unittest.mock import patch

from modules import nifty_option_v21_2_candidate_preparation as prep


EXPIRY = date(2026, 10, 29)


def fake_instruments():
    return [
        {
            "tradingsymbol": "NIFTY26OCT23000CE",
            "instrument_token": 101,
            "name": "NIFTY",
            "expiry": EXPIRY,
            "strike": 23000,
            "instrument_type": "CE",
        },
        {
            "tradingsymbol": "NIFTY26OCT23000PE",
            "instrument_token": 102,
            "name": "NIFTY",
            "expiry": EXPIRY,
            "strike": 23000,
            "instrument_type": "PE",
        },
    ]


def fake_selection(instruments, nifty_spot, expiry, contracts_per_side):
    return {
        "Status": "SELECTED",
        "Contracts": list(instruments),
    }


class FakeKite:
    def instruments(self, exchange):
        assert exchange == "NFO"
        return fake_instruments()

    def ltp(self, symbol):
        assert symbol == "NSE:NIFTY 50"
        return {"NSE:NIFTY 50": {"last_price": 23000.0}}


class CandidatePreparationOfflineTests(unittest.TestCase):
    def setUp(self):
        self.kite = FakeKite()
        self.patches = [
            patch.object(prep, "select_nearby_contracts", side_effect=fake_selection),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_injected_kite_skips_session_manager(self):
        with patch.object(prep, "get_kite_session") as get_session:
            result = prep.prepare_nifty_candidates(
                contracts_per_side=1,
                kite=self.kite,
            )

        get_session.assert_not_called()
        self.assertEqual(result["Status"], "CANDIDATES_READY")
        self.assertEqual(result["Session Status"], "SESSION_REUSED")
        self.assertEqual(len(result["CE Candidates"]), 1)
        self.assertEqual(len(result["PE Candidates"]), 1)
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])

    def test_existing_session_manager_fallback_is_preserved(self):
        with patch.object(
            prep,
            "get_kite_session",
            return_value={"Status": "SESSION_REUSED", "Kite": self.kite},
        ) as get_session:
            result = prep.prepare_nifty_candidates(contracts_per_side=1)

        get_session.assert_called_once_with()
        self.assertEqual(result["Status"], "CANDIDATES_READY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
