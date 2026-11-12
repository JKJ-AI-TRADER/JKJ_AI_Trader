import unittest
from unittest.mock import patch

import pandas as pd

from modules.jkj_equity_intraday_runner import (
    _candidate_is_intraday_eligible,
    _fetch_equity_quote_evidence,
    _is_valid_candidate,
    _normalise_symbol,
    process_equity_candidates,
)


class TestJKJEquityIntradayRunner(unittest.TestCase):

    def test_normalise_symbol(self):
        self.assertEqual(_normalise_symbol("RELIANCE"), "RELIANCE")
        self.assertEqual(_normalise_symbol("reliance.ns"), "RELIANCE")
        self.assertEqual(_normalise_symbol("  INFY  "), "INFY")

    def test_candidate_validation(self):
        self.assertTrue(
            _is_valid_candidate(
                {
                    "Symbol": "RELIANCE",
                    "Final Action": "BUY NOW",
                }
            )
        )

        self.assertFalse(_is_valid_candidate({}))
        self.assertFalse(_is_valid_candidate(None))

    def test_candidate_eligibility(self):
        self.assertTrue(
            _candidate_is_intraday_eligible(
                {
                    "Symbol": "RELIANCE",
                    "Final Action": "BUY NOW",
                }
            )
        )

        self.assertTrue(
            _candidate_is_intraday_eligible(
                {
                    "Symbol": "INFY",
                    "Final Action": "WATCH FOR BUY",
                }
            )
        )

        self.assertFalse(
            _candidate_is_intraday_eligible(
                {
                    "Symbol": "TCS",
                    "Final Action": "WAIT",
                }
            )
        )

    def test_invalid_candidates_are_rejected_without_exception(self):
        result = process_equity_candidates(
            candidates=[
                {},
                None,
                {
                    "Symbol": "TCS",
                    "Final Action": "WAIT",
                },
            ],
            history_by_symbol={},
        )

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATES")
        self.assertEqual(result["Qualified Count"], 0)
        self.assertEqual(result["Rejected Count"], 3)

    def test_missing_history_is_rejected(self):
        result = process_equity_candidates(
            candidates=[
                {
                    "Symbol": "RELIANCE",
                    "Final Action": "BUY NOW",
                }
            ],
            history_by_symbol={},
        )

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATES")
        self.assertEqual(result["Qualified Count"], 0)
        self.assertEqual(result["Rejected Count"], 1)
        self.assertEqual(
            result["Rejected Candidates"][0]["Stage"],
            "INTRADAY_DATA",
        )

    def test_underlying_history_is_forwarded_to_qualification(self):
        equity_history = pd.DataFrame(
            {
                "Open": [100.0] * 20,
                "High": [101.0] * 20,
                "Low": [99.0] * 20,
                "Close": [100.0] * 20,
                "Volume": [100000] * 20,
            }
        )

        nifty_history = pd.DataFrame(
            {
                "Open": [25000.0] * 20,
                "High": [25010.0] * 20,
                "Low": [24990.0] * 20,
                "Close": [25005.0] * 20,
                "Volume": [500000] * 20,
            }
        )

        captured = {}

        def fake_qualification(
            candidate,
            history,
            *,
            underlying_history=None,
            quote_evidence=None,
            peak_price=None,
        ):
            captured["candidate"] = candidate
            captured["history"] = history
            captured["underlying_history"] = underlying_history

            return {
                "Status": "QUALIFIED_FOR_ENTRY_BRIDGE",
                "Symbol": candidate["Symbol"],
                "Entry Price": 100.0,
                "Stop Loss": 99.0,
                "Target Price": 102.0,
                "Quantity": None,
                "Peak Price": peak_price,
            }

        with patch(
            "modules.jkj_equity_intraday_runner.qualify_equity_candidate",
            side_effect=fake_qualification,
        ):
            result = process_equity_candidates(
                candidates=[
                    {
                        "Symbol": "RELIANCE",
                        "Final Action": "BUY NOW",
                    }
                ],
                history_by_symbol={"RELIANCE": equity_history},
                underlying_history=nifty_history,
            )

        self.assertEqual(result["Status"], "READY")
        self.assertEqual(result["Qualified Count"], 1)
        self.assertIs(captured["history"], equity_history)
        self.assertIs(captured["underlying_history"], nifty_history)

    def test_process_fetches_quote_evidence_when_not_supplied(self):
        equity_history = pd.DataFrame(
            {
                "Open": [100.0] * 20,
                "High": [101.0] * 20,
                "Low": [99.0] * 20,
                "Close": [100.0] * 20,
                "Volume": [100000] * 20,
            }
        )

        quote_evidence = {
            "Status": "QUOTE_READY",
            "Symbol": "RELIANCE",
            "Spread Percentage": 0.01,
        }

        captured = {}

        def fake_fetch(symbol):
            captured["fetched_symbol"] = symbol
            return quote_evidence

        def fake_qualification(
            candidate,
            history,
            *,
            underlying_history=None,
            quote_evidence=None,
            peak_price=None,
        ):
            captured["quote_evidence"] = quote_evidence

            return {
                "Status": "QUALIFIED_FOR_ENTRY_BRIDGE",
                "Symbol": candidate["Symbol"],
                "Entry Price": 100.0,
                "Stop Loss": 99.0,
                "Target Price": 102.0,
                "Quantity": None,
                "Peak Price": peak_price,
            }

        with patch(
            "modules.jkj_equity_intraday_runner._fetch_equity_quote_evidence",
            side_effect=fake_fetch,
        ), patch(
            "modules.jkj_equity_intraday_runner.qualify_equity_candidate",
            side_effect=fake_qualification,
        ):
            result = process_equity_candidates(
                candidates=[
                    {
                        "Symbol": "RELIANCE",
                        "Final Action": "BUY NOW",
                    }
                ],
                history_by_symbol={"RELIANCE": equity_history},
            )

        self.assertEqual(result["Status"], "READY")
        self.assertEqual(result["Qualified Count"], 1)
        self.assertEqual(captured["fetched_symbol"], "RELIANCE")
        self.assertIs(captured["quote_evidence"], quote_evidence)

    def test_quote_spread_evidence_is_forwarded_to_momentum(self):
        equity_history = pd.DataFrame(
            {
                "Open": [100.0] * 20,
                "High": [101.0] * 20,
                "Low": [99.0] * 20,
                "Close": [100.0] * 20,
                "Volume": [100000] * 20,
            }
        )

        captured = {}

        def fake_indicators(history):
            return {
                "Status": "OK",
                "Current Price": 100.0,
                "MA20": 99.0,
                "MA50": 98.0,
                "RSI": 60.0,
                "Short-Term Trend": "IMPROVING",
                "Volume Trend": "Increasing",
            }

        def fake_momentum(
            history,
            *,
            underlying_history=None,
            spread_percentage=None,
            remaining_profit_percentage=None,
            risk_reward_ratio=None,
        ):
            captured["spread_percentage"] = spread_percentage

            return {
                "Momentum Status": "STRONG",
                "Momentum Strength": "STRONG",
                "Momentum Score": 90,
                "Trade Candidate": True,
            }

        def fake_market(market_data):
            return {
                "Trading Allowed": True,
            }

        def fake_setup(stock_data):
            return {
                "Setup Status": "STRONG SETUP",
            }

        with patch(
            "modules.intraday_indicator_engine.analyse_intraday_indicators",
            side_effect=fake_indicators,
        ), patch(
            "modules.intraday_momentum_engine.analyse_intraday_momentum",
            side_effect=fake_momentum,
        ), patch(
            "modules.intraday_market_engine.analyse_intraday_market",
            side_effect=fake_market,
        ), patch(
            "modules.intraday_setup_engine.analyse_intraday_setup",
            side_effect=fake_setup,
        ), patch(
            "modules.intraday_equity_stop_loss_price.evaluate_equity_stop_loss_price",
            return_value={
                "Status": "STOP_VALIDATED",
                "Stop Price": 99.0,
            },
        ), patch(
            "modules.intraday_equity_targets.evaluate_equity_targets",
            return_value={
                "Status": "TARGETS_VALIDATED",
                "Target 2 (2R)": 102.0,
            },
        ):
            from modules.jkj_equity_intraday_runner import qualify_equity_candidate

            result = qualify_equity_candidate(
                {
                    "Symbol": "RELIANCE",
                    "Final Action": "BUY NOW",
                },
                equity_history,
                quote_evidence={
                    "Status": "QUOTE_READY",
                    "Spread Percentage": 0.0075,
                },
            )

        self.assertEqual(result["Status"], "QUALIFIED_FOR_ENTRY_BRIDGE")
        self.assertAlmostEqual(
            captured["spread_percentage"],
            0.0075,
        )

    def test_fetch_equity_quote_evidence_success(self):
        fake_kite = unittest.mock.Mock()
        fake_kite.quote.return_value = {
            "NSE:RELIANCE": {
                "last_price": 1337.0,
                "volume": 8000000,
                "timestamp": "2026-11-12 13:40:27",
                "depth": {
                    "buy": [{"price": 1336.9, "quantity": 100}],
                    "sell": [{"price": 1337.0, "quantity": 100}],
                },
            }
        }

        adapted_quote = {
            "Status": "QUOTE_READY",
            "Trading Symbol": "RELIANCE",
            "Current Price": 1337.0,
            "Best Bid": 1336.9,
            "Best Ask": 1337.0,
            "Spread": 0.1,
            "Spread Percentage": 0.0075,
        }

        with patch(
            "modules.intraday_zerodha_session_manager.get_kite_session",
            return_value={
                "Status": "SESSION_REUSED",
                "Kite": fake_kite,
            },
        ), patch(
            "modules.intraday_zerodha_equity_quote_adapter.adapt_zerodha_equity_quote",
            return_value=adapted_quote,
        ):
            result = _fetch_equity_quote_evidence("reliance.ns")

        self.assertEqual(result["Status"], "QUOTE_READY")
        self.assertEqual(result["Trading Symbol"], "RELIANCE")
        self.assertAlmostEqual(result["Spread Percentage"], 0.0075)
        fake_kite.quote.assert_called_once_with(["NSE:RELIANCE"])

    def test_fetch_equity_quote_evidence_rejects_invalid_session(self):
        with patch(
            "modules.intraday_zerodha_session_manager.get_kite_session",
            return_value={
                "Status": "SESSION_EXPIRED",
            },
        ):
            result = _fetch_equity_quote_evidence("RELIANCE")

        self.assertEqual(result["Status"], "QUOTE_ACQUISITION_FAILED")

    def test_fetch_equity_quote_evidence_handles_quote_exception(self):
        fake_kite = unittest.mock.Mock()
        fake_kite.quote.side_effect = RuntimeError("quote unavailable")

        with patch(
            "modules.intraday_zerodha_session_manager.get_kite_session",
            return_value={
                "Status": "SESSION_REUSED",
                "Kite": fake_kite,
            },
        ):
            result = _fetch_equity_quote_evidence("RELIANCE")

        self.assertEqual(result["Status"], "QUOTE_ACQUISITION_FAILED")
        self.assertIn("quote unavailable", result["Reason"])

    def test_wait_candidate_does_not_enter_intraday_pipeline(self):
        history = pd.DataFrame(
            {
                "Open": [100.0] * 20,
                "High": [101.0] * 20,
                "Low": [99.0] * 20,
                "Close": [100.0] * 20,
                "Volume": [100000] * 20,
            }
        )

        result = process_equity_candidates(
            candidates=[
                {
                    "Symbol": "RELIANCE",
                    "Final Action": "WAIT",
                }
            ],
            history_by_symbol={"RELIANCE": history},
        )

        self.assertEqual(result["Status"], "NO_QUALIFIED_CANDIDATES")
        self.assertEqual(result["Qualified Count"], 0)
        self.assertEqual(result["Rejected Count"], 1)
        self.assertEqual(
            result["Rejected Candidates"][0]["Stage"],
            "SCANNER_ELIGIBILITY",
        )


if __name__ == "__main__":
    unittest.main()
