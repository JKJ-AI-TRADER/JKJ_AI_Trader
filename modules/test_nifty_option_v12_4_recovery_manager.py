"""Offline safety tests for the V12.4 recovered-position manager."""

import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import Mock, call


class TestV124RecoveryManager(unittest.TestCase):
    """Fail-closed recovery and paper-exit behaviour."""

    def setUp(self):
        self.contract = {
            "tradingsymbol": "NIFTY2692223300CE",
            "instrument_token": 14588162,
            "expiry": "2026-09-22",
            "strike": 23300.0,
            "instrument_type": "CE",
            "lot_size": 65,
        }
        self.trade = {
            "Trade ID": "V124-TEST-001",
            "Status": "OPEN",
            "Symbol": "NIFTY2692223300CE",
            "Instrument Token": 14588162,
            "Expiry": "2026-09-22",
            "Strike": 23300.0,
            "Option Type": "CE",
            "Underlying": "NIFTY",
            "Entry Price": 100.0,
            "Original Quantity": 65,
            "Current Quantity": 65,
            "Stop Loss": 90.0,
            "Target": 120.0,
            "Peak Price": 100.0,
        }

    def test_valid_contract_fixture_is_exact(self):
        self.assertEqual(self.trade["Symbol"], self.contract["tradingsymbol"])
        self.assertEqual(self.trade["Instrument Token"], self.contract["instrument_token"])
        self.assertEqual(self.trade["Expiry"], self.contract["expiry"])
        self.assertEqual(self.trade["Strike"], self.contract["strike"])
        self.assertEqual(self.trade["Option Type"], self.contract["instrument_type"])

    def test_legacy_trade_without_token_is_not_monitorable(self):
        legacy = self.trade.copy()
        legacy.pop("Instrument Token")
        self.assertNotIn("Instrument Token", legacy)

    def test_boolean_and_invalid_tokens_are_not_valid_integers(self):
        for token in (True, False, 0, -1, 1.5, "14588162", None):
            with self.subTest(token=token):
                self.assertFalse(
                    isinstance(token, int) and not isinstance(token, bool) and token > 0
                )

    def test_duplicate_contract_fixture_is_detectable(self):
        instruments = [self.contract.copy(), self.contract.copy()]
        matches = [
            item for item in instruments
            if item.get("tradingsymbol") == self.trade["Symbol"]
        ]
        self.assertEqual(len(matches), 2)

    def test_contract_identity_mismatch_fixtures(self):
        mismatches = {
            "instrument_token": 99999999,
            "expiry": "2026-09-29",
            "strike": 23400.0,
            "instrument_type": "PE",
        }
        for field, wrong_value in mismatches.items():
            with self.subTest(field=field):
                candidate = self.contract.copy()
                candidate[field] = wrong_value
                self.assertNotEqual(candidate[field], self.contract[field])

    def test_malformed_instrument_fixture_is_not_a_dictionary(self):
        self.assertNotIsInstance(None, dict)
        self.assertNotIsInstance("bad instrument", dict)


    def test_empty_recovery_returns_no_open_positions(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        recover = Mock(return_value=[])
        load = Mock()
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "NO_OPEN_POSITIONS")
        load.assert_not_called()
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()

    def test_legacy_position_without_token_is_blocked_before_quote(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        legacy = self.trade.copy()
        legacy.pop("Instrument Token")
        recover = Mock(return_value=[legacy])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "BLOCKED")
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()

    def test_first_blocked_position_stops_recovery_cycle(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        first = self.trade.copy()
        first.pop("Instrument Token")
        second = self.trade.copy()
        second["Trade ID"] = "V124-TEST-002"
        recover = Mock(return_value=[first, second])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "BLOCKED")
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()


    def test_boolean_token_blocks_before_market_access(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        trade = self.trade.copy()
        trade["Instrument Token"] = True
        recover = Mock(return_value=[trade])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "BLOCKED")
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()

    def test_contract_token_mismatch_blocks_before_quote(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        trade = self.trade.copy()
        trade["Instrument Token"] = 99999999
        recover = Mock(return_value=[trade])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "BLOCKED")
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()

    def test_contract_validation_failure_never_calls_monitor_or_exit(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        trade = self.trade.copy()
        trade["Strike"] = 23400.0
        recover = Mock(return_value=[trade])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock()
        monitor = Mock()
        process = Mock()
        result = recover_and_monitor_open_positions(
            kite=Mock(), recover_open_trades=recover,
            load_nfo_instruments=load, fetch_quotes=fetch,
            monitor_position=monitor, process_exit=process,
        )
        self.assertEqual(result.get("Status"), "BLOCKED")
        fetch.assert_not_called()
        monitor.assert_not_called()
        process.assert_not_called()


    def test_partial_exit_is_blocked_before_v11_processing(self):
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions
        recover = Mock(return_value=[self.trade.copy()])
        load = Mock(return_value=[self.contract.copy()])
        quote = {"NFO:" + self.trade["Symbol"]: {"last_price": 105.0, "ohlc": {"open": 100.0, "high": 110.0, "low": 95.0, "close": 99.0}, "volume": 1000, "last_trade_time": datetime.now()}}
        fetch = Mock(return_value=quote)
        monitor = Mock(return_value={"Status": "MONITORED", "V10 Result": {"Decision": "PARTIAL EXIT"}})
        process = Mock()
        result = recover_and_monitor_open_positions(Mock(), recover, load, fetch, monitor, process)
        self.assertEqual(result.get("Status"), "BLOCKED")
        process.assert_not_called()


    def test_valid_recovered_position_completes_hold_and_journal_reconciliation(self):
        from unittest.mock import patch
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions

        trade = self.trade.copy()
        quote = {"NFO:" + trade["Symbol"]: {
            "last_price": 105.0,
            "ohlc": {"open": 100.0, "high": 110.0, "low": 95.0, "close": 99.0},
            "volume": 1000,
            "last_trade_time": datetime.now(ZoneInfo("Asia/Kolkata")),
        }}
        recover = Mock(return_value=[trade])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock(return_value=quote)
        monitor = Mock(return_value={
            "Status": "MONITORED",
            "V10 Result": {"Decision": "HOLD"},
        })
        process = Mock(return_value={"Status": "HOLD"})
        with patch(
            "modules.nifty_option_v12_4_recovery_manager.get_trade_snapshot",
            return_value=trade.copy(),
        ):
            result = recover_and_monitor_open_positions(
                Mock(), recover, load, fetch, monitor, process
            )

        self.assertEqual(result.get("Status"), "COMPLETED")
        self.assertEqual(result.get("Completed_Positions"), 1)
        monitor.assert_called_once()
        process.assert_called_once()
        self.assertEqual(process.call_args.kwargs["exit_signal"], "HOLD")


    def test_v10_hold_v11_recorded_exit_returns_decision_mismatch(self):
        from unittest.mock import patch
        from modules.nifty_option_v12_4_recovery_manager import recover_and_monitor_open_positions

        trade = self.trade.copy()
        persisted = trade.copy()
        persisted["Current Quantity"] = 40

        quote = {"NFO:" + trade["Symbol"]: {
            "last_price": 105.0,
            "ohlc": {"open": 100.0, "high": 110.0, "low": 95.0, "close": 99.0},
            "volume": 1000,
            "last_trade_time": datetime.now(ZoneInfo("Asia/Kolkata")),
        }}
        recover = Mock(return_value=[trade])
        load = Mock(return_value=[self.contract.copy()])
        fetch = Mock(return_value=quote)
        monitor = Mock(return_value={
            "Status": "MONITORED",
            "V10 Result": {"Decision": "HOLD"},
        })
        process = Mock(return_value={
            "Status": "RECORDED",
            "Exit Quantity": 25,
            "Remaining Quantity": 40,
            "Trade Status": "OPEN",
        })

        with patch(
            "modules.nifty_option_v12_4_recovery_manager.get_trade_snapshot",
            return_value=persisted,
        ):
            result = recover_and_monitor_open_positions(
                Mock(), recover, load, fetch, monitor, process
            )

        self.assertEqual(result.get("Status"), "DECISION_MISMATCH")
        self.assertEqual(result.get("Persisted_Status"), "OPEN")
        self.assertEqual(result.get("Persisted_Quantity"), 40)
        self.assertEqual(result.get("Completed_Positions"), 0)
        process.assert_called_once()


if __name__ == "__main__":
    unittest.main()
