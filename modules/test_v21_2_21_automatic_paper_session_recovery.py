import unittest
from unittest.mock import patch

from modules.paper_trade_journal import PaperTradeJournalError
from modules.run_v21_2_21_automatic_paper_session import (
    recover_active_trade_id,
)


class AutomaticPaperSessionRecoveryTests(unittest.TestCase):

    @patch(
        "modules.run_v21_2_21_automatic_paper_session.recover_open_trades"
    )
    def test_no_open_trade_allows_new_scan(self, mock_recover):
        mock_recover.return_value = []

        self.assertEqual(recover_active_trade_id(), (None, True))

    @patch(
        "modules.run_v21_2_21_automatic_paper_session.recover_open_trades"
    )
    def test_exactly_one_open_trade_is_recovered(self, mock_recover):
        mock_recover.return_value = [{
            "Trade ID": "RECOVERY-TEST-001",
            "Symbol": "NIFTY-TEST",
            "Current Quantity": 10,
            "Status": "OPEN",
        }]

        self.assertEqual(
            recover_active_trade_id(),
            ("RECOVERY-TEST-001", True),
        )

    @patch(
        "modules.run_v21_2_21_automatic_paper_session.recover_open_trades"
    )
    def test_multiple_open_trades_stop_session(self, mock_recover):
        mock_recover.return_value = [
            {"Trade ID": "RECOVERY-TEST-001"},
            {"Trade ID": "RECOVERY-TEST-002"},
        ]

        self.assertEqual(recover_active_trade_id(), (None, False))

    @patch(
        "modules.run_v21_2_21_automatic_paper_session.recover_open_trades"
    )
    def test_journal_error_stops_session(self, mock_recover):
        mock_recover.side_effect = PaperTradeJournalError(
            "simulated recovery failure"
        )

        self.assertEqual(recover_active_trade_id(), (None, False))

    @patch(
        "modules.run_v21_2_21_automatic_paper_session.recover_open_trades"
    )
    def test_invalid_recovered_trade_id_stops_session(self, mock_recover):
        mock_recover.return_value = [{
            "Trade ID": "",
            "Symbol": "NIFTY-TEST",
            "Current Quantity": 10,
            "Status": "OPEN",
        }]

        self.assertEqual(recover_active_trade_id(), (None, False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
