"""Offline tests for the actual V21.2.21 optional paper-handoff helper."""

import unittest
from unittest.mock import patch

from modules import nifty_option_v21_2_21_automated_engine as engine


def valid_risk_result(symbol="NIFTYTEST"):
    contract = {
        "Status": "RISK_STOP_TARGETS_COMPLETE",
        "Trading Symbol": symbol,
        "Underlying": "NIFTY",
        "Exchange": "NFO",
        "Instrument Token": 123456,
        "Expiry": "2026-10-29",
        "Strike": 23000,
        "Option Type": "CE",
        "Option Direction": "LONG",
        "Entry Qualification": "ENTRY_QUALIFIED",
        "Entry Risk Context": "CONTROLLED_RISK_CONTEXT",
        "Stop-Loss Context": "STOP_SUPPORTED",
        "Entry Price": 100.0,
        "Stop Price": 95.0,
        "Stop Distance": 5.0,
        "Target 1": 110.0,
        "Target 2": 115.0,
        "Target 3": 120.0,
    }
    return {
        "Status": "RISK_STOP_TARGETS_COMPLETE",
        "Results": [contract],
        "Live Order": False,
        "Paper Trade": False,
    }


def valid_instrument():
    return {
        "exchange": "NFO",
        "name": "NIFTY",
        "tradingsymbol": "NIFTYTEST",
        "instrument_token": 123456,
        "expiry": "2026-10-29",
        "strike": 23000,
        "instrument_type": "CE",
        "lot_size": 65,
    }


def valid_evidence():
    return {
        "Status": "DETAILED_EVIDENCE_COMPLETE",
        "Observations": {
            "NIFTYTEST": [{
                "Trading Symbol": "NIFTYTEST",
                "Exchange": "NFO",
                "Instrument Token": 123456,
                "Underlying": "NIFTY",
                "Expiry": "2026-10-29",
                "Strike": 23000,
                "Option Type": "CE",
            }]
        },
    }


class FakeKite:
    def instruments(self, exchange):
        if exchange != "NFO":
            raise AssertionError("Unexpected exchange requested")
        return [valid_instrument()]


def attempt(risk=None, **overrides):
    # Enable the module gate only within tests that exercise downstream
    # handoff validation. Tests for the safety gate can explicitly set False.
    module_paper_trade_flag = overrides.pop("module_paper_trade_flag", True)
    args = {
        "risk_result": risk if risk is not None else valid_risk_result(),
        "paper_trade_enabled": True,
        "paper_trade_symbol": "NIFTYTEST",
        "paper_trade_quantity": 65,
        "paper_trade_id": "OFFLINE-TEST-001",
        "kite": FakeKite(),
        "detailed_evidence": valid_evidence(),
    }
    args.update(overrides)
    with patch.object(engine, "PAPER_TRADE", module_paper_trade_flag):
        return engine._attempt_optional_paper_handoff(**args)


class V2121PaperHandoffIntegrationTests(unittest.TestCase):
    def test_non_boolean_flag_rejected_before_broker_access(self):
        with patch.object(engine, "get_kite_session") as broker:
            result = engine.run_v21_2_21_automated_engine(
                paper_trade_enabled="False"
            )

        self.assertEqual(result["Status"], "PAPER_TRADE_FLAG_INVALID")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper_Execution_Performed"])
        broker.assert_not_called()

    def test_disabled_paper_trade_does_not_call_handoff(self):
        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(paper_trade_enabled=False)

        self.assertEqual(result["Status"], "PAPER_HANDOFF_NOT_REQUESTED")
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])
        handoff.assert_not_called()

    def test_module_paper_trade_flag_blocks_handoff(self):
        with patch.object(
            engine, "create_v21_2_v14_5_paper_handoff"
        ) as handoff:
            result = attempt(
                paper_trade_enabled=True,
                module_paper_trade_flag=False,
            )

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_BLOCKED_MODULE_PAPER_TRADE_FLAG",
        )
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])
        self.assertFalse(result["Live Order Execution Performed"])
        handoff.assert_not_called()

    def test_missing_matching_contract_rejected(self):
        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(risk=valid_risk_result("OTHER_SYMBOL"))

        self.assertEqual(result["Status"], "PAPER_HANDOFF_CONTRACT_NOT_UNIQUE")
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_duplicate_matching_contracts_rejected(self):
        risk = valid_risk_result()
        risk["Results"].append(dict(risk["Results"][0]))

        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(risk=risk)

        self.assertEqual(result["Status"], "PAPER_HANDOFF_CONTRACT_NOT_UNIQUE")
        self.assertFalse(result["Paper Trade Opened"])
        self.assertEqual(result["Match_Count"], 2)
        handoff.assert_not_called()

    def test_invalid_quantity_rejected(self):
        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(paper_trade_quantity=True)

        self.assertEqual(result["Status"], "PAPER_HANDOFF_QUANTITY_INVALID")
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_incomplete_risk_result_rejected(self):
        risk = valid_risk_result()
        risk["Status"] = "RISK_STOP_TARGETS_INCOMPLETE"

        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(risk=risk)

        self.assertEqual(result["Status"], "PAPER_HANDOFF_RISK_RESULT_INVALID")
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_rejected_downstream_handoff_is_not_opened(self):
        rejected = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_REJECTED",
            "Broker Communication": False,
            "Order Placement Permitted": False,
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
            return_value=rejected,
        ) as handoff:
            result = attempt()

        self.assertEqual(result["Status"], "PAPER_HANDOFF_REJECTED")
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])
        self.assertFalse(result["Live Order Execution Performed"])
        self.assertFalse(result["BUY/SELL Executed"])
        handoff.assert_called_once()

    def test_mismatched_evidence_token_rejected(self):
        evidence = valid_evidence()
        evidence["Observations"]["NIFTYTEST"][0]["Instrument Token"] = 999999

        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(detailed_evidence=evidence)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_EVIDENCE_RISK_IDENTITY_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_oversized_evidence_strike_is_rejected_safely(self):
        evidence = valid_evidence()
        evidence["Observations"]["NIFTYTEST"][0]["Strike"] = 10**10000

        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(detailed_evidence=evidence)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_CONTRACT_EVIDENCE_INVALID",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_oversized_current_instrument_strike_is_rejected_safely(self):
        instrument = valid_instrument()
        instrument["strike"] = 10**10000

        class OversizedStrikeKite:
            def instruments(self, exchange):
                if exchange != "NFO":
                    raise AssertionError("Unexpected exchange requested")
                return [instrument]

        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(kite=OversizedStrikeKite())

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_CURRENT_CONTRACT_IDENTITY_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_quantity_not_multiple_of_verified_lot_size_rejected(self):
        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(paper_trade_quantity=64)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_QUANTITY_NOT_LOT_MULTIPLE",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_completed_handoff_with_mismatched_trade_record_rejected(self):
        completed = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_COMPLETE",
            "V17.8.7 Handoff": {
                "Status": "V17_8_7_PAPER_HANDOFF_COMPLETE",
                "Trade": {
                    "Status": "OPEN",
                    "Trade ID": "WRONG-TRADE-ID",
                    "Symbol": "NIFTYTEST",
                    "Original Quantity": 65,
                },
            },
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
            return_value=completed,
        ):
            result = attempt()

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_TRADE_RECORD_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])
        self.assertFalse(result["Live Order Execution Performed"])

    def test_successful_handoff_reports_paper_not_live_execution(self):
        completed = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_COMPLETE",
            "V17.8.7 Handoff": {
                "Status": "V17_8_7_PAPER_HANDOFF_COMPLETE",
                "Trade": {
                    "Status": "OPEN",
                    "Trade ID": "OFFLINE-TEST-001",
                    "Symbol": "NIFTYTEST",
                    "Original Quantity": 65,
                    "Instrument Token": 123456,
                },
            },
        }

        with patch.object(engine, "PAPER_TRADE", True):
            with patch.object(
                engine,
                "create_v21_2_v14_5_paper_handoff",
                return_value=completed,
            ) as handoff:
                result = attempt()

        self.assertEqual(result["Status"], "PAPER_HANDOFF_OPENED")
        self.assertTrue(result["Paper Trade Opened"])
        self.assertTrue(result["Paper Trade"])
        self.assertTrue(result["Paper Execution Performed"])
        self.assertFalse(result["Execution Performed"])
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Live Order Execution Performed"])
        self.assertFalse(result["BUY/SELL Executed"])
        handoff.assert_called_once_with(
            risk_stop_targets_contract=valid_risk_result()["Results"][0],
            trade_id="OFFLINE-TEST-001",
            quantity=65,
            instrument_token=123456,
        )

    def test_missing_downstream_instrument_token_rejected(self):
        completed = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_COMPLETE",
            "V17.8.7 Handoff": {
                "Status": "V17_8_7_PAPER_HANDOFF_COMPLETE",
                "Trade": {
                    "Status": "OPEN",
                    "Trade ID": "OFFLINE-TEST-001",
                    "Symbol": "NIFTYTEST",
                    "Original Quantity": 65,
                },
            },
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
            return_value=completed,
        ):
            result = attempt()

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_TRADE_RECORD_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])

    def test_mismatched_downstream_instrument_token_rejected(self):
        completed = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_COMPLETE",
            "V17.8.7 Handoff": {
                "Status": "V17_8_7_PAPER_HANDOFF_COMPLETE",
                "Trade": {
                    "Status": "OPEN",
                    "Trade ID": "OFFLINE-TEST-001",
                    "Symbol": "NIFTYTEST",
                    "Original Quantity": 65,
                    "Instrument Token": 999999,
                },
            },
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
            return_value=completed,
        ):
            result = attempt()

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_TRADE_RECORD_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])

    def test_missing_risk_exchange_or_token_rejected(self):
        for field in ("Exchange", "Instrument Token"):
            with self.subTest(field=field):
                risk = valid_risk_result()
                risk["Results"][0].pop(field)

                with patch.object(
                    engine,
                    "create_v21_2_v14_5_paper_handoff",
                ) as handoff:
                    result = attempt(risk=risk)

                self.assertEqual(
                    result["Status"],
                    "PAPER_HANDOFF_RISK_CONTRACT_IDENTITY_INVALID",
                )
                self.assertFalse(result["Paper Trade Opened"])
                handoff.assert_not_called()

    def test_mismatched_risk_token_rejected_against_evidence(self):
        risk = valid_risk_result()
        risk["Results"][0]["Instrument Token"] = 999999

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(risk=risk)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_EVIDENCE_RISK_IDENTITY_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_mismatched_evidence_exchange_rejected(self):
        evidence = valid_evidence()
        evidence["Observations"]["NIFTYTEST"][0]["Exchange"] = "BFO"

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(detailed_evidence=evidence)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_EVIDENCE_RISK_IDENTITY_MISMATCH",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_missing_evidence_exchange_rejected(self):
        evidence = valid_evidence()
        evidence["Observations"]["NIFTYTEST"][0].pop("Exchange")

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(detailed_evidence=evidence)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_CONTRACT_EVIDENCE_INVALID",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_current_instrument_exchange_and_token_must_match(self):
        for field, value in (
            ("exchange", "BFO"),
            ("instrument_token", 999999),
        ):
            with self.subTest(field=field):
                class AlteredInstrumentKite:
                    def instruments(self, exchange):
                        if exchange != "NFO":
                            raise AssertionError(
                                "Unexpected exchange requested"
                            )
                        instrument = valid_instrument()
                        instrument[field] = value
                        return [instrument]

                with patch.object(
                    engine,
                    "create_v21_2_v14_5_paper_handoff",
                ) as handoff:
                    result = attempt(kite=AlteredInstrumentKite())

                self.assertEqual(
                    result["Status"],
                    "PAPER_HANDOFF_CURRENT_CONTRACT_IDENTITY_MISMATCH",
                )
                self.assertFalse(result["Paper Trade Opened"])
                handoff.assert_not_called()

    def test_missing_trade_id_rejected(self):
        with patch.object(engine, "create_v21_2_v14_5_paper_handoff") as handoff:
            result = attempt(paper_trade_id="")

        self.assertEqual(result["Status"], "PAPER_HANDOFF_TRADE_ID_REQUIRED")
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
