"""Offline tests for the actual V21.2.21 optional paper-handoff helper."""

import unittest
from unittest.mock import Mock, patch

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

    def quote(self, instruments):
        if instruments != ["NFO:NIFTYTEST"]:
            raise AssertionError("Unexpected quote request")
        return {"NFO:NIFTYTEST": {}}


def attempt(risk=None, **overrides):
    # All external boundaries are mocked: these tests never contact a broker
    # or write to the persistent Trade ID registry.
    module_paper_trade_flag = overrides.pop("module_paper_trade_flag", False)
    fresh_quote_override = overrides.pop("_fresh_quote_validation", None)
    gate_override = overrides.pop("_net_profit_gate_result", None)
    registry_override = overrides.pop("_registry_result", True)
    registry_side_effect = overrides.pop("_registry_side_effect", None)
    registry_mock = overrides.pop("_registry_mock", None)

    args = {
        "risk_result": risk if risk is not None else valid_risk_result(),
        "paper_trade_enabled": True,
        "paper_trade_symbol": "NIFTYTEST",
        "paper_trade_quantity": 65,
        "paper_trade_id": "OFFLINE-TEST-001",
        "d1_authorized_b1_result": {
            "Status": "D1_AUTHORIZED_B1_RESULT_COMPLETE",
            "Qualified Candidates": [
                valid_risk_result()["Results"][0]
            ],
            "Authorized Candidate Count": 1,
        },
        "kite": FakeKite(),
        "detailed_evidence": valid_evidence(),
    }
    args.update(overrides)

    risk_for_quote = args["risk_result"]
    contract_for_quote = (
        risk_for_quote.get("Results", [None])[0]
        if isinstance(risk_for_quote, dict)
        else None
    )
    if not isinstance(contract_for_quote, dict):
        contract_for_quote = valid_risk_result()["Results"][0]

    fresh_validation = fresh_quote_override or {
        "Status": "FRESH_ENTRY_QUOTE_VALIDATED",
        "Risk Contract": dict(contract_for_quote),
        "Fresh Entry Price": 100.0,
        "Quantity": args["paper_trade_quantity"],
    }

    def mocked_gate(**kwargs):
        if gate_override is not None:
            return gate_override
        return {
            "Status": "GATE_PASSED",
            "Quantity": kwargs["max_quantity"],
        }

    with (
        patch.object(engine, "PAPER_TRADE", module_paper_trade_flag),
        patch.object(
            engine,
            "validate_fresh_entry_quote",
            return_value=fresh_validation,
        ),
        patch.object(
            engine,
            "evaluate_net_profit_risk_gate",
            side_effect=mocked_gate,
        ),
    ):
        if registry_mock is not None:
            with patch.object(
                engine,
                "register_trade_id",
                new=registry_mock,
            ):
                return engine._attempt_optional_paper_handoff(**args)

        with patch.object(
            engine,
            "register_trade_id",
            return_value=registry_override,
            side_effect=registry_side_effect,
        ):
            return engine._attempt_optional_paper_handoff(**args)


class V2121PaperHandoffIntegrationTests(unittest.TestCase):
    def test_fresh_quote_rejection_blocks_registration_and_handoff(self):
        registry = Mock()

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(
                _fresh_quote_validation={
                    "Status": "FRESH_ENTRY_QUOTE_REJECTED",
                    "Reason": "Offline stale-quote test",
                },
                _registry_mock=registry,
            )

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_FRESH_QUOTE_REJECTED",
        )
        self.assertFalse(result["Paper Trade Opened"])
        registry.assert_not_called()
        handoff.assert_not_called()

    def test_net_profit_gate_rejection_blocks_registration_and_handoff(self):
        registry = Mock()

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(
                _net_profit_gate_result={
                    "Status": "GATE_REJECTED",
                    "Reason": "Offline financial-gate rejection test",
                },
                _registry_mock=registry,
            )

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_NET_PROFIT_RISK_GATE_REJECTED",
        )
        self.assertFalse(result["Paper Trade Opened"])
        registry.assert_not_called()
        handoff.assert_not_called()

    def test_trade_id_registry_failure_blocks_downstream_handoff(self):
        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(
                _registry_side_effect=engine.TradeIDRegistryError(
                    "Offline registry failure test"
                ),
            )

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_TRADE_ID_REGISTRY_FAILED",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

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

    def test_explicit_authorization_passes_with_global_paper_flag_false(self):
        downstream_rejected = {
            "Status": "V21_2_V14_5_PAPER_HANDOFF_REJECTED",
            "Broker Communication": False,
            "Order Placement Permitted": False,
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
            return_value=downstream_rejected,
        ) as handoff:
            result = attempt(
                paper_trade_enabled=True,
                module_paper_trade_flag=False,
            )

        self.assertEqual(result["Status"], "PAPER_HANDOFF_REJECTED")
        self.assertFalse(result["Paper Trade Opened"])
        self.assertFalse(result["Paper Execution Performed"])
        self.assertFalse(result["Live Order Execution Performed"])
        handoff.assert_called_once()

    def test_missing_d1_authorization_blocks_handoff(self):
        with patch.object(
            engine, "create_v21_2_v14_5_paper_handoff"
        ) as handoff:
            result = attempt(d1_authorized_b1_result=None)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_D1_AUTHORIZATION_INVALID",
        )
        self.assertFalse(result["Paper Trade Opened"])
        handoff.assert_not_called()

    def test_mismatched_d1_identity_blocks_handoff(self):
        unauthorized = valid_risk_result()["Results"][0]
        unauthorized["Instrument Token"] = 999999

        d1_result = {
            "Status": "D1_AUTHORIZED_B1_RESULT_COMPLETE",
            "Qualified Candidates": [unauthorized],
            "Authorized Candidate Count": 1,
        }

        with patch.object(
            engine, "create_v21_2_v14_5_paper_handoff"
        ) as handoff:
            result = attempt(d1_authorized_b1_result=d1_result)

        self.assertEqual(
            result["Status"],
            "PAPER_HANDOFF_D1_AUTHORIZATION_NOT_UNIQUE",
        )
        self.assertFalse(result["Paper Trade Opened"])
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
                    "Lot Size": 65,
                    "Instrument Token": 123456,
                },
            },
        }

        with patch.object(engine, "PAPER_TRADE", False):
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
            lot_size=65,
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

        d1_result = {
            "Status": "D1_AUTHORIZED_B1_RESULT_COMPLETE",
            "Qualified Candidates": [risk["Results"][0]],
            "Authorized Candidate Count": 1,
        }

        with patch.object(
            engine,
            "create_v21_2_v14_5_paper_handoff",
        ) as handoff:
            result = attempt(
                risk=risk,
                d1_authorized_b1_result=d1_result,
            )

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
