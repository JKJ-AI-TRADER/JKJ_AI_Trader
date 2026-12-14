"""
JKJ AI Trader
V21.2.21 — Automated Intraday Engine

Purpose:
    Connect the existing V21.2 observation, qualification,
    candidate-selection, evidence, decision, and risk layers
    into one controlled workflow.

Flow:

    Kite Session
        ↓
    Market Session Check
        ↓
    V21.2.19 Persistent Observer
        ↓
    V21.2.20 Candidate Qualification
        ↓
    V21.2.22-B Candidate Refresh
        ↓
    V21.2.22-B.1 Candidate Selection
        ↓
    B.1 → V21.2.16 Selection Restriction
        ↓
    V21.2.22-B.2 Detailed Evidence
        ↓
    V12.6 Momentum
        ↓
    V21.2.22-C Evidence Reconciliation
        ↓
    V21.2.22-D Final Evidence Gate
        ↓
    V21.2.22-D.1 Evidence-Gated Entry Bridge
        ↓
    D.1 → B.1 Authorization
        ↓
    Authorized Qualification Handoff
        ↓
    Existing V21.2.20 → V21.2.16 Adapter
        ↓
    V21.2.16 Decision + Entry Qualification
        ↓
    V21.2.17 Risk + Stop + Targets

Safety:
    - No live orders
    - No paper trades
    - No position sizing
    - No automatic BUY
    - No automatic SELL

D.1 is an authorization boundary:
    A candidate rejected by D.1 must not reach V21.2.16.
"""

from typing import Any, Dict

from modules.nifty_option_v21_2_22_b3_candidate_discovery_diagnostic import (
    build_discovery_diagnostic,
    build_b1_selection_audit,
    print_b1_selection_audit,
    analyze_discovery_bottleneck,
)
from modules.nifty_option_v21_2_22_b2_developing_momentum import (
    analyze_completed_b2_result,
)

from modules.nifty_option_contract_identity import (
    normalise_contract_identity,
)
from uuid import uuid4

from modules.nifty_option_v21_2_21_automatic_paper_selector import (
    DEFAULT_CAPITAL_ALLOCATION,
    list_automatic_paper_candidates,
    validate_fresh_entry_quote,
    _valid_risk_contract,
)

from modules.nifty_option_v21_2_27_net_profit_risk_gate import evaluate_net_profit_risk_gate

from modules.jkj_v21_2_21_buyability_scan import scan_buyability

from modules.paper_trade_id_registry import (
    register_trade_id,
    DuplicateTradeIDError,
    TradeIDRegistryError,
)

from modules.intraday_zerodha_session_manager import (
    get_kite_session,
)

from modules.nifty_option_v21_2_market_session import (
    get_market_session_state,
)

from modules.nifty_option_v21_2_19_persistent_observer import (
    run_persistent_observer,
)

from modules.nifty_option_v21_2_20_candidate_qualification import (
    qualify_candidates,
)

from modules.nifty_option_v21_2_24_progressive_candidate_watch import (
    create_progressive_watch_store,
    preserve_progressive_candidates,
)
from modules.nifty_option_v21_2_24_progressive_reevaluation import (
    find_candidates_for_reevaluation,
)
from modules.nifty_option_v21_2_26_real_market_quality import (
    evaluate_b2_market_quality,
)

from modules.nifty_option_v21_2_24_progressive_b2_bridge import (
    build_progressive_re_evaluation_selection,
    build_progressive_re_evaluation_report,
)
from modules.nifty_option_v21_2_25_opportunity_timing_bridge import (
    evaluate_opportunity_timing,
)

from modules.nifty_option_v21_2_22_b_candidate_refresh_v2 import (
    refresh_developing_candidates_v2,
)

from modules.nifty_option_v21_2_22_b_nifty_entry_filter import (
    filter_nifty_entry_candidates,
)

from modules.nifty_option_v21_2_22_b1_candidate_selection import (
    select_candidates,
)

from modules.nifty_option_v21_2_22_b1_to_v21_2_16_adapter import (
    build_selected_qualification_result,
)

from modules.nifty_option_v21_2_22_b2_detailed_evidence import (
    collect_detailed_evidence,
)

from modules.nifty_option_v21_2_22_b2_momentum_adapter import (
    build_unified_observation_from_detailed_evidence,
)

from modules.nifty_option_v21_2_15_momentum_bridge import (
    evaluate_unified_observation_momentum,
)

from modules.nifty_option_v21_2_22_c_evidence_reconciliation import (
    reconcile_candidates,
)

from modules.nifty_option_v21_2_22_d_final_evidence_gate import (
    evaluate_final_evidence_gate,
)

from modules.nifty_option_v21_2_22_d1_entry_bridge import (
    build_entry_bridge,
)

from modules.nifty_option_v21_2_22_d1_to_b1_authorization import (
    build_d1_authorized_b1_result,
)

from modules.nifty_option_v21_2_20_to_v21_2_16_adapter import (
    build_unified_observation_from_qualified_candidates,
)

from modules.nifty_option_v21_2_16_decision_entry import (
    evaluate_unified_decision_entry,
)

from modules.nifty_option_v21_2_17_risk_stop_targets import (
    evaluate_real_market_risk_stop_targets,
)

from modules.nifty_option_v21_2_v14_5_paper_handoff import (
    create_v21_2_v14_5_paper_handoff,
)

from modules.nifty_option_v17_5_zerodha_contract_validation import (
    validate_zerodha_contract,
)


LIVE_ORDER = False
PAPER_TRADE = False


def _safety_result(status: str, **extra) -> Dict[str, Any]:
    """Build a consistent safety-preserving result."""
    result = {
        "Status": status,
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }
    result.update(extra)
    return result


def _d1_authorization_count_status(
    authorized_count: int,
    d1_accepted_count: int,
) -> str:
    """Return the safe decision for D.1 authorization counts."""
    if authorized_count == 0:
        return "NO_D1_AUTHORIZED_CANDIDATES"

    if authorized_count != d1_accepted_count:
        return "D1_AUTHORIZATION_COUNT_MISMATCH"

    return "D1_AUTHORIZATION_COUNTS_MATCH"


def _build_authorized_qualification_result(
    d1_authorized_b1_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Convert the D.1-authorized B.1 result into the exact
    qualification-shaped contract required by the existing
    V21.2.20 → V21.2.16 observation adapter.

    This is only a data handoff.
    It does not alter the existing adapter.
    It does not make a trading decision.
    """
    if not isinstance(d1_authorized_b1_result, dict):
        return _safety_result(
            "AUTHORIZED_QUALIFICATION_HANDOFF_REJECTED",
            Reason="D.1 authorization result must be a dictionary.",
        )

    if d1_authorized_b1_result.get("Status") != (
        "D1_AUTHORIZED_B1_RESULT_COMPLETE"
    ):
        return _safety_result(
            "AUTHORIZED_QUALIFICATION_HANDOFF_REJECTED",
            Reason=(
                "D.1 authorization must be complete before "
                "creating the authorized qualification handoff."
            ),
        )

    authorized_candidates = d1_authorized_b1_result.get(
        "Qualified Candidates",
        [],
    )

    if not isinstance(authorized_candidates, list):
        return _safety_result(
            "AUTHORIZED_QUALIFICATION_HANDOFF_REJECTED",
            Reason="Authorized Qualified Candidates must be a list.",
        )

    return {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Candidates": d1_authorized_b1_result.get(
            "Candidates",
            {},
        ),
        "Qualified Candidates": authorized_candidates,
        "Selection Applied": True,
        "D1 Authorization Applied": True,
        "Qualified Candidate Count": len(
            authorized_candidates
        ),
        "Authorization Source": (
            "V21.2.22-D.1 Evidence-Gated Entry Bridge"
        ),
        "Original Qualification Source": (
            d1_authorized_b1_result.get(
                "Original Qualification Source",
                "V21.2.20 Candidate Qualification",
            )
        ),
        "Selection Source": d1_authorized_b1_result.get(
            "Selection Source",
            "V21.2.22-B.1 Candidate Selection",
        ),
        "Live Order": LIVE_ORDER,
        "Paper Trade": PAPER_TRADE,
    }


def _prepare_automatic_paper_trade(
    d1_authorized_b1_result: Dict[str, Any],
    risk_result: Dict[str, Any],
    kite,
    paper_trade_enabled: bool = False,
) -> Dict[str, Any]:
    """
    Prepare one automatic paper-trade handoff without executing it.

    Selection is rank-preserving and fail-closed. The selected contract must
    receive a fresh exact-contract quote, pass fresh-entry validation, and
    produce a whole-lot quantity before it reaches the final handoff boundary.

    The existing _attempt_optional_paper_handoff() remains the final safety
    boundary for fresh validation, financial approval and ID registration.
    """
    def rejected(status: str, **extra) -> Dict[str, Any]:
        result = {
            "Status": status,
            "Paper Trade Prepared": False,
            "Trade Executed": False,
            "Paper Trade Created": False,
            "Live Order": False,
        }
        result.update(extra)
        return result

    if not isinstance(paper_trade_enabled, bool):
        return rejected("AUTOMATIC_PAPER_PREPARATION_FLAG_INVALID")

    if paper_trade_enabled is not True:
        return rejected("AUTOMATIC_PAPER_PREPARATION_NOT_AUTHORIZED")

    if LIVE_ORDER is not False:
        return rejected("AUTOMATIC_PAPER_PREPARATION_BLOCKED_LIVE_ORDER_FLAG")

    if kite is None:
        return rejected(
            "AUTOMATIC_PAPER_PREPARATION_KITE_REQUIRED",
        )

    candidate_list = list_automatic_paper_candidates(
        d1_authorized_b1_result,
        risk_result,
    )

    if not isinstance(candidate_list, dict):
        return rejected(
            "AUTOMATIC_PAPER_CANDIDATE_LIST_INVALID",
            Candidate_List=candidate_list,
        )

    if candidate_list.get("Status") != (
        "AUTOMATIC_CANDIDATE_LIST_COMPLETE"
    ):
        return rejected(
            candidate_list.get(
                "Status",
                "AUTOMATIC_SELECTION_REJECTED",
            ),
            Candidate_List=candidate_list,
        )

    authorized_candidates = (
        d1_authorized_b1_result.get("Qualified Candidates")
        if isinstance(d1_authorized_b1_result, dict)
        else None
    )

    candidates = candidate_list.get("Candidates")
    rejected_candidates = candidate_list.get("Rejected Candidates")
    candidates_considered = candidate_list.get("Candidates Considered")

    reconciliation_valid = (
        isinstance(authorized_candidates, list)
        and len(authorized_candidates) > 0
        and isinstance(candidates, list)
        and isinstance(rejected_candidates, list)
        and not rejected_candidates
        and isinstance(candidates_considered, int)
        and not isinstance(candidates_considered, bool)
        and candidates_considered == len(authorized_candidates)
        and len(candidates) == len(authorized_candidates)
    )

    if not reconciliation_valid:
        return rejected(
            "AUTOMATIC_PAPER_RISK_RECONCILIATION_FAILED",
            Authorized_Count=(
                len(authorized_candidates)
                if isinstance(authorized_candidates, list)
                else None
            ),
            Candidates_Considered=candidates_considered,
            Eligible_Count=(
                len(candidates) if isinstance(candidates, list) else None
            ),
            Rejected_Candidates=rejected_candidates,
            Candidate_List=candidate_list,
        )

    if not isinstance(candidates, list) or not candidates:
        return rejected(
            "AUTOMATIC_PAPER_NO_ELIGIBLE_CANDIDATE",
            Candidate_List=candidate_list,
        )

    selected = candidates[0]
    if not isinstance(selected, dict):
        return rejected(
            "AUTOMATIC_PAPER_SELECTED_CANDIDATE_INVALID",
            Selected_Candidate=selected,
        )

    candidate = selected.get("Candidate")
    risk_contract = selected.get("Risk Contract")

    if (
        not isinstance(candidate, dict)
        or not isinstance(risk_contract, dict)
    ):
        return rejected(
            "AUTOMATIC_PAPER_SELECTED_CONTRACT_INVALID",
            Selected_Candidate=selected,
        )

    trading_symbol = candidate.get("Trading Symbol")
    instrument_token = risk_contract.get("Instrument Token")

    if (
        not isinstance(trading_symbol, str)
        or not trading_symbol.strip()
    ):
        return rejected(
            "AUTOMATIC_PAPER_TRADING_SYMBOL_INVALID",
            Candidate=candidate,
            Risk_Contract=risk_contract,
        )

    if (
        isinstance(instrument_token, bool)
        or not isinstance(instrument_token, int)
        or instrument_token <= 0
    ):
        return rejected(
            "AUTOMATIC_PAPER_INSTRUMENT_TOKEN_INVALID",
            Candidate=candidate,
            Risk_Contract=risk_contract,
        )

    try:
        instruments = kite.instruments("NFO")
    except Exception as exc:
        return rejected(
            "AUTOMATIC_PAPER_NFO_MASTER_FETCH_FAILED",
            Trading_Symbol=trading_symbol,
            Error=f"{type(exc).__name__}: {exc}",
        )

    if not isinstance(instruments, list):
        return rejected(
            "AUTOMATIC_PAPER_NFO_MASTER_INVALID",
            Trading_Symbol=trading_symbol,
        )

    instrument_matches = [
        item
        for item in instruments
        if (
            isinstance(item, dict)
            and item.get("tradingsymbol") == trading_symbol
        )
    ]

    if len(instrument_matches) != 1:
        return rejected(
            "AUTOMATIC_PAPER_CURRENT_CONTRACT_NOT_UNIQUE",
            Trading_Symbol=trading_symbol,
            Match_Count=len(instrument_matches),
        )

    current_instrument = instrument_matches[0]
    lot_size = current_instrument.get("lot_size")

    try:
        instrument_strike = float(current_instrument.get("strike"))
    except (TypeError, ValueError, OverflowError):
        return rejected(
            "AUTOMATIC_PAPER_CURRENT_CONTRACT_IDENTITY_INVALID",
            Trading_Symbol=trading_symbol,
            Current_Instrument=current_instrument,
        )

    risk_expiry = risk_contract.get("Expiry")
    current_expiry = current_instrument.get("expiry")

    if hasattr(risk_expiry, "isoformat"):
        risk_expiry = risk_expiry.isoformat()
    if hasattr(current_expiry, "isoformat"):
        current_expiry = current_expiry.isoformat()

    if (
        current_instrument.get("name") != "NIFTY"
        or current_instrument.get("instrument_type")
        != risk_contract.get("Option Type")
        or str(current_expiry).strip() != str(risk_expiry).strip()
        or instrument_strike != float(risk_contract.get("Strike"))
        or current_instrument.get("instrument_token")
        != instrument_token
        or isinstance(lot_size, bool)
        or not isinstance(lot_size, int)
        or lot_size <= 0
    ):
        return rejected(
            "AUTOMATIC_PAPER_CURRENT_CONTRACT_IDENTITY_MISMATCH",
            Trading_Symbol=trading_symbol,
            Current_Instrument=current_instrument,
            Risk_Contract=risk_contract,
        )

    expected_contract = {
        "tradingsymbol": trading_symbol,
        "instrument_token": instrument_token,
        "expiry": current_instrument.get("expiry"),
        "strike": float(risk_contract.get("Strike")),
        "instrument_type": risk_contract.get("Option Type"),
        "lot_size": lot_size,
    }

    try:
        contract_validation = validate_zerodha_contract(
            instruments,
            expected_contract,
        )
    except Exception as exc:
        return rejected(
            "AUTOMATIC_PAPER_CONTRACT_VALIDATOR_ERROR",
            Trading_Symbol=trading_symbol,
            Error=f"{type(exc).__name__}: {exc}",
        )

    if (
        not isinstance(contract_validation, dict)
        or contract_validation.get("Status") != "CONTRACT_VALIDATED"
        or contract_validation.get("Order Placement Permitted") is not False
    ):
        return rejected(
            "AUTOMATIC_PAPER_CONTRACT_VALIDATION_FAILED",
            Trading_Symbol=trading_symbol,
            Contract_Validation=contract_validation,
        )

    try:
        quote_result = kite.quote(
            [f"NFO:{trading_symbol}"]
        )
    except Exception as exc:
        return rejected(
            "AUTOMATIC_PAPER_FRESH_QUOTE_FAILED",
            Trading_Symbol=trading_symbol,
            Error=f"{type(exc).__name__}: {exc}",
        )

    if not isinstance(quote_result, dict):
        return rejected(
            "AUTOMATIC_PAPER_FRESH_QUOTE_INVALID",
            Trading_Symbol=trading_symbol,
            Quote_Result=quote_result,
        )

    validated_quote = validate_fresh_entry_quote(
        quote_response=quote_result,
        trading_symbol=trading_symbol,
        instrument_token=instrument_token,
        risk_contract=risk_contract,
        lot_size=lot_size,
        max_age_seconds=15,
        capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
    )

    if not isinstance(validated_quote, dict):
        return rejected(
            "AUTOMATIC_PAPER_FRESH_QUOTE_VALIDATION_INVALID",
            Trading_Symbol=trading_symbol,
            Validation_Result=validated_quote,
        )

    if validated_quote.get("Status") != (
        "FRESH_ENTRY_QUOTE_VALIDATED"
    ):
        return rejected(
            "AUTOMATIC_PAPER_FRESH_QUOTE_REJECTED",
            Trading_Symbol=trading_symbol,
            Validation_Result=validated_quote,
        )

    sizing = validated_quote.get("Sizing Result")
    quantity = validated_quote.get("Quantity")

    if (
        not isinstance(sizing, dict)
        or isinstance(quantity, bool)
        or not isinstance(quantity, int)
        or quantity <= 0
    ):
        return rejected(
            "AUTOMATIC_PAPER_SIZING_INVALID",
            Trading_Symbol=trading_symbol,
            Validation_Result=validated_quote,
        )

    fresh_risk_contract = validated_quote.get("Risk Contract")
    if (
        not isinstance(fresh_risk_contract, dict)
        or fresh_risk_contract.get("Status") != "RISK_STOP_TARGETS_COMPLETE"
    ):
        return rejected(
            "AUTOMATIC_PAPER_FRESH_RISK_CONTRACT_INVALID",
            Trading_Symbol=trading_symbol,
            Fresh_Risk_Contract=fresh_risk_contract,
        )

    try:
        net_profit_gate = evaluate_net_profit_risk_gate(
            entry_price=validated_quote.get("Fresh Entry Price"),
            stop_loss_price=fresh_risk_contract.get("Stop Price"),
            target_price=fresh_risk_contract.get("Target 1"),
            lot_size=lot_size,
            exchange="NFO",
            capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
            max_net_loss=1000.0,
            minimum_net_profit=100.0,
            minimum_risk_reward=1.5,
            max_quantity=quantity,
        )
    except Exception as exc:
        return rejected(
            "AUTOMATIC_PAPER_NET_PROFIT_RISK_GATE_ERROR",
            Trading_Symbol=trading_symbol,
            Error=f"{type(exc).__name__}: {exc}",
        )

    if (
        not isinstance(net_profit_gate, dict)
        or net_profit_gate.get("Status") != "GATE_PASSED"
    ):
        return rejected(
            "AUTOMATIC_PAPER_NET_PROFIT_RISK_GATE_REJECTED",
            Trading_Symbol=trading_symbol,
            Net_Profit_Risk_Gate=net_profit_gate,
        )

    approved_quantity = net_profit_gate.get("Quantity")
    if (
        isinstance(approved_quantity, bool)
        or not isinstance(approved_quantity, int)
        or approved_quantity <= 0
        or approved_quantity % lot_size != 0
        or approved_quantity > quantity
    ):
        return rejected(
            "AUTOMATIC_PAPER_NET_PROFIT_GATE_QUANTITY_INVALID",
            Trading_Symbol=trading_symbol,
            Net_Profit_Risk_Gate=net_profit_gate,
        )

    cost_aware_sizing = dict(sizing)
    cost_aware_sizing.update({
        "Quantity": approved_quantity,
        "Whole Lots": net_profit_gate.get("Whole Lots"),
        "Sizing Basis": "V21.2.27 COST-AWARE NET PROFIT AND RISK GATE",
    })

    quantity = approved_quantity

    trade_id = f"JKJ-PAPER-{uuid4().hex.upper()}"

    return {
        "Status": "AUTOMATIC_PAPER_PREPARATION_COMPLETE",
        "Paper Trade Prepared": True,
        "Selected Candidate": candidate,
        "Risk Contract": risk_contract,
        "Fresh Quote Validation": validated_quote,
        "Fresh Risk Contract": validated_quote.get(
            "Risk Contract"
        ),
        "Fresh Entry Price": validated_quote.get(
            "Fresh Entry Price"
        ),
        "Sizing Result": cost_aware_sizing,
        "Original Notional Sizing Result": sizing,
        "Net Profit Risk Gate": net_profit_gate,
        "Quantity": quantity,
        "Trading Symbol": trading_symbol,
        "Trade ID": trade_id,
        "Trade ID Registered": False,
        "Trade ID Registration Pending": True,
        "Trade Executed": False,
        "Paper Trade Created": False,
        "Live Order": False,
    }


def _attempt_optional_paper_handoff(
    risk_result: Dict[str, Any],
    paper_trade_enabled: bool,
    paper_trade_symbol: str = None,
    paper_trade_quantity: int = None,
    paper_trade_id: str = None,
    d1_authorized_b1_result: Dict[str, Any] = None,
    kite=None,
    detailed_evidence: Dict[str, Any] = None,
) -> Dict[str, Any]:
    """Validate and perform only the explicitly requested paper handoff."""

    def blocked(status: str, **extra) -> Dict[str, Any]:
        result = _safety_result(status, **extra)
        result.update({
            "Paper Trade Opened": False,
            "Paper Handoff Result": extra.get("Paper_Handoff_Result"),
            "Execution Performed": False,
            "Paper Execution Performed": False,
            "Live Order Execution Performed": False,
            "BUY/SELL Executed": False,
        })
        return result

    if not isinstance(paper_trade_enabled, bool):
        return blocked("PAPER_TRADE_FLAG_INVALID")

    if not paper_trade_enabled:
        return {
            "Status": "PAPER_HANDOFF_NOT_REQUESTED",
            "Paper Trade Opened": False,
            "Paper Handoff Result": None,
            "Live Order": LIVE_ORDER,
            "Paper Trade": False,
            "Execution Performed": False,
            "Paper Execution Performed": False,
            "Live Order Execution Performed": False,
            "BUY/SELL Executed": False,
        }

    if LIVE_ORDER is not False:
        return blocked(
            "PAPER_HANDOFF_BLOCKED_LIVE_ORDER_FLAG",
            Risk_Result=risk_result,
        )

    if not isinstance(paper_trade_symbol, str) or not paper_trade_symbol.strip():
        return blocked("PAPER_HANDOFF_SYMBOL_REQUIRED", Risk_Result=risk_result)

    if (
        isinstance(paper_trade_quantity, bool)
        or not isinstance(paper_trade_quantity, int)
        or paper_trade_quantity <= 0
    ):
        return blocked("PAPER_HANDOFF_QUANTITY_INVALID", Risk_Result=risk_result)

    if not isinstance(paper_trade_id, str) or not paper_trade_id.strip():
        return blocked("PAPER_HANDOFF_TRADE_ID_REQUIRED", Risk_Result=risk_result)

    if (
        not isinstance(risk_result, dict)
        or risk_result.get("Status") != "RISK_STOP_TARGETS_COMPLETE"
    ):
        return blocked("PAPER_HANDOFF_RISK_RESULT_INVALID", Risk_Result=risk_result)

    contract_results = risk_result.get("Results")
    if not isinstance(contract_results, list):
        return blocked("PAPER_HANDOFF_RISK_RESULTS_INVALID", Risk_Result=risk_result)

    matches = [
        item for item in contract_results
        if (
            isinstance(item, dict)
            and item.get("Status") == "RISK_STOP_TARGETS_COMPLETE"
            and item.get("Trading Symbol") == paper_trade_symbol
        )
    ]

    if len(matches) != 1:
        return blocked(
            "PAPER_HANDOFF_CONTRACT_NOT_UNIQUE",
            Risk_Result=risk_result,
            Requested_Trading_Symbol=paper_trade_symbol,
            Match_Count=len(matches),
        )

    # Verify the selected contract against the evidence already collected.
    if kite is None:
        return blocked("PAPER_HANDOFF_KITE_SESSION_REQUIRED")

    if (
        not isinstance(detailed_evidence, dict)
        or detailed_evidence.get("Status")
        not in {"COMPLETE", "DETAILED_EVIDENCE_COMPLETE"}
    ):
        return blocked(
            "PAPER_HANDOFF_DETAILED_EVIDENCE_INVALID",
            Detailed_Evidence=detailed_evidence,
        )

    observations = detailed_evidence.get("Observations")
    history = (
        observations.get(paper_trade_symbol)
        if isinstance(observations, dict)
        else None
    )
    if not isinstance(history, list) or not history:
        return blocked(
            "PAPER_HANDOFF_CONTRACT_EVIDENCE_MISSING",
            Requested_Trading_Symbol=paper_trade_symbol,
        )

    def expiry_key(value):
        if value is None:
            return None
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        return str(value).strip()

    contract = matches[0]

    risk_identity, risk_identity_error = (
        normalise_contract_identity(contract)
    )

    if risk_identity_error or risk_identity[2] != "NFO":
        return blocked(
            "PAPER_HANDOFF_RISK_CONTRACT_IDENTITY_INVALID",
            Reason=(
                risk_identity_error
                or "Risk contract Exchange must be NFO."
            ),
            Risk_Contract=contract,
        )

    # Independent final D.1 authorization boundary.
    if (
        not isinstance(d1_authorized_b1_result, dict)
        or d1_authorized_b1_result.get("Status")
        != "D1_AUTHORIZED_B1_RESULT_COMPLETE"
    ):
        return blocked(
            "PAPER_HANDOFF_D1_AUTHORIZATION_INVALID",
            D1_Authorization_Result=d1_authorized_b1_result,
        )

    authorized_candidates = d1_authorized_b1_result.get(
        "Qualified Candidates"
    )
    if not isinstance(authorized_candidates, list):
        return blocked(
            "PAPER_HANDOFF_D1_AUTHORIZED_CANDIDATES_INVALID",
        )

    authorized_matches = []
    for candidate in authorized_candidates:
        if not isinstance(candidate, dict):
            continue

        candidate_identity, candidate_error = (
            normalise_contract_identity(candidate)
        )
        if (
            candidate_error is None
            and candidate.get("Trading Symbol") == paper_trade_symbol
            and candidate_identity == risk_identity
        ):
            authorized_matches.append(candidate)

    if len(authorized_matches) != 1:
        return blocked(
            "PAPER_HANDOFF_D1_AUTHORIZATION_NOT_UNIQUE",
            Requested_Trading_Symbol=paper_trade_symbol,
            D1_Matching_Candidate_Count=len(authorized_matches),
        )

    risk_expiry = expiry_key(contract.get("Expiry"))
    risk_strike = contract.get("Strike")
    risk_option_type = contract.get("Option Type")

    if (
        contract.get("Underlying") != "NIFTY"
        or risk_expiry is None
        or isinstance(risk_strike, bool)
        or not isinstance(risk_strike, (int, float))
        or risk_option_type not in {"CE", "PE"}
    ):
        return blocked(
            "PAPER_HANDOFF_RISK_CONTRACT_IDENTITY_INVALID",
            Risk_Contract=contract,
        )

    try:
        import math
        risk_strike = float(risk_strike)
        if not math.isfinite(risk_strike):
            raise ValueError("Risk strike is not finite")
    except (TypeError, ValueError, OverflowError):
        return blocked(
            "PAPER_HANDOFF_RISK_CONTRACT_IDENTITY_INVALID",
            Risk_Contract=contract,
        )

    evidence_token = risk_identity[3]

    for record in history:
        if not isinstance(record, dict):
            return blocked(
                "PAPER_HANDOFF_CONTRACT_EVIDENCE_INVALID",
                Evidence_Record=record,
            )

        evidence_identity, evidence_error = (
            normalise_contract_identity(record)
        )

        if evidence_error:
            return blocked(
                "PAPER_HANDOFF_CONTRACT_EVIDENCE_INVALID",
                Evidence_Record=record,
                Reason=evidence_error,
            )

        if evidence_identity != risk_identity:
            return blocked(
                "PAPER_HANDOFF_EVIDENCE_RISK_IDENTITY_MISMATCH",
                Evidence_Record=record,
                Risk_Contract=contract,
            )

    try:
        instruments = kite.instruments("NFO")
    except Exception as exc:
        return blocked(
            "PAPER_HANDOFF_NFO_MASTER_FETCH_FAILED",
            Error_Type=type(exc).__name__,
            Error=str(exc),
        )

    if not isinstance(instruments, list):
        return blocked("PAPER_HANDOFF_NFO_MASTER_INVALID")

    instrument_matches = [
        item for item in instruments
        if (
            isinstance(item, dict)
            and item.get("tradingsymbol") == paper_trade_symbol
        )
    ]

    if len(instrument_matches) != 1:
        return blocked(
            "PAPER_HANDOFF_CURRENT_CONTRACT_NOT_UNIQUE",
            Match_Count=len(instrument_matches),
        )

    instrument = instrument_matches[0]
    lot_size = instrument.get("lot_size")

    try:
        instrument_strike = float(instrument.get("strike"))
    except (TypeError, ValueError, OverflowError):
        return blocked(
            "PAPER_HANDOFF_CURRENT_CONTRACT_IDENTITY_MISMATCH",
            Current_Instrument=instrument,
            Risk_Contract=contract,
        )

    if (
        not math.isfinite(instrument_strike)
        or instrument.get("name") != "NIFTY"
        or instrument.get("exchange") != risk_identity[2]
        or instrument.get("instrument_type") != risk_option_type
        or expiry_key(instrument.get("expiry")) != risk_expiry
        or isinstance(instrument.get("strike"), bool)
        or not isinstance(instrument.get("strike"), (int, float))
        or instrument_strike != risk_strike
        or isinstance(instrument.get("instrument_token"), bool)
        or not isinstance(instrument.get("instrument_token"), int)
        or instrument.get("instrument_token") <= 0
        or instrument.get("instrument_token") != evidence_token
        or isinstance(lot_size, bool)
        or not isinstance(lot_size, int)
        or lot_size <= 0
    ):
        return blocked(
            "PAPER_HANDOFF_CURRENT_CONTRACT_IDENTITY_MISMATCH",
            Current_Instrument=instrument,
            Risk_Contract=contract,
        )

    expected_contract = {
        "tradingsymbol": paper_trade_symbol,
        "instrument_token": evidence_token,
        "expiry": instrument.get("expiry"),
        "strike": risk_strike,
        "instrument_type": risk_option_type,
        "lot_size": lot_size,
    }

    try:
        contract_validation = validate_zerodha_contract(
            instruments,
            expected_contract,
        )
    except Exception as exc:
        return blocked(
            "PAPER_HANDOFF_CONTRACT_VALIDATOR_ERROR",
            Error_Type=type(exc).__name__,
        )

    if (
        not isinstance(contract_validation, dict)
        or contract_validation.get("Status") != "CONTRACT_VALIDATED"
        or contract_validation.get("Order Placement Permitted") is not False
    ):
        return blocked(
            "PAPER_HANDOFF_CONTRACT_VALIDATION_FAILED",
            Contract_Validation=contract_validation,
        )

    if paper_trade_quantity % lot_size != 0:
        return blocked(
            "PAPER_HANDOFF_QUANTITY_NOT_LOT_MULTIPLE",
            Requested_Quantity=paper_trade_quantity,
            Verified_Lot_Size=lot_size,
            Contract_Validation=contract_validation,
        )

    # Final exact-contract quote check. This boundary is shared by explicit
    # and automatic paper handoffs; never rely only on an earlier quote.
    try:
        quote_result = kite.quote([f"NFO:{paper_trade_symbol}"])
    except Exception as exc:
        return blocked(
            "PAPER_HANDOFF_FRESH_QUOTE_FETCH_FAILED",
            Error_Type=type(exc).__name__,
            Error=str(exc),
        )

    try:
        fresh_quote_validation = validate_fresh_entry_quote(
            quote_response=quote_result,
            trading_symbol=paper_trade_symbol,
            instrument_token=evidence_token,
            risk_contract=contract,
            lot_size=lot_size,
            max_age_seconds=15,
            capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
        )
    except Exception as exc:
        return blocked(
            "PAPER_HANDOFF_FRESH_QUOTE_VALIDATOR_ERROR",
            Error_Type=type(exc).__name__,
            Error=str(exc),
        )

    if (
        not isinstance(fresh_quote_validation, dict)
        or fresh_quote_validation.get("Status")
        != "FRESH_ENTRY_QUOTE_VALIDATED"
    ):
        return blocked(
            "PAPER_HANDOFF_FRESH_QUOTE_REJECTED",
            Fresh_Quote_Validation=fresh_quote_validation,
        )

    fresh_risk_contract = fresh_quote_validation.get("Risk Contract")
    affordable_quantity = fresh_quote_validation.get("Quantity")
    if (
        not isinstance(fresh_risk_contract, dict)
        or fresh_risk_contract.get("Status") != "RISK_STOP_TARGETS_COMPLETE"
        or isinstance(affordable_quantity, bool)
        or not isinstance(affordable_quantity, int)
        or affordable_quantity <= 0
        or affordable_quantity % lot_size != 0
        or paper_trade_quantity > affordable_quantity
    ):
        return blocked(
            "PAPER_HANDOFF_FRESH_QUOTE_SIZING_REJECTED",
            Fresh_Quote_Validation=fresh_quote_validation,
            Requested_Quantity=paper_trade_quantity,
        )

    try:
        net_profit_gate = evaluate_net_profit_risk_gate(
            entry_price=fresh_quote_validation.get("Fresh Entry Price"),
            stop_loss_price=fresh_risk_contract.get("Stop Price"),
            target_price=fresh_risk_contract.get("Target 1"),
            lot_size=lot_size,
            exchange="NFO",
            capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
            max_net_loss=1000.0,
            minimum_net_profit=100.0,
            minimum_risk_reward=1.5,
            slippage_per_side=0.0,
            max_quantity=paper_trade_quantity,
        )
    except Exception as exc:
        return blocked(
            "PAPER_HANDOFF_NET_PROFIT_GATE_ERROR",
            Error_Type=type(exc).__name__,
            Error=str(exc),
        )

    approved_quantity = (
        net_profit_gate.get("Quantity")
        if isinstance(net_profit_gate, dict)
        else None
    )
    if (
        not isinstance(net_profit_gate, dict)
        or net_profit_gate.get("Status") != "GATE_PASSED"
        or isinstance(approved_quantity, bool)
        or not isinstance(approved_quantity, int)
        or approved_quantity != paper_trade_quantity
        or approved_quantity % lot_size != 0
    ):
        return blocked(
            "PAPER_HANDOFF_NET_PROFIT_RISK_GATE_REJECTED",
            Net_Profit_Risk_Gate=net_profit_gate,
            Requested_Quantity=paper_trade_quantity,
        )

    # Reserve the ID only after all final contract, quote, sizing and
    # financial checks have passed. Downstream remains fail-closed.
    try:
        registered = register_trade_id(paper_trade_id)
    except DuplicateTradeIDError as exc:
        return blocked(
            "PAPER_HANDOFF_TRADE_ID_DUPLICATE",
            Error=str(exc),
        )
    except TradeIDRegistryError as exc:
        return blocked(
            "PAPER_HANDOFF_TRADE_ID_REGISTRY_FAILED",
            Error=str(exc),
        )

    if registered is not True:
        return blocked("PAPER_HANDOFF_TRADE_ID_REGISTRATION_NOT_CONFIRMED")

    handoff_result = create_v21_2_v14_5_paper_handoff(
        risk_stop_targets_contract=fresh_risk_contract,
        trade_id=paper_trade_id,
        quantity=paper_trade_quantity,
        instrument_token=evidence_token,
        lot_size=lot_size,
    )

    if (
        not isinstance(handoff_result, dict)
        or handoff_result.get("Status") != "V21_2_V14_5_PAPER_HANDOFF_COMPLETE"
    ):
        return blocked(
            "PAPER_HANDOFF_REJECTED",
            Risk_Result=risk_result,
            Paper_Handoff_Result=handoff_result,
        )

    downstream = handoff_result.get("V17.8.7 Handoff")
    trade = downstream.get("Trade") if isinstance(downstream, dict) else None

    trade_matches = (
        isinstance(trade, dict)
        and trade.get("Status") == "OPEN"
        and trade.get("Trade ID") == paper_trade_id
        and trade.get("Symbol") == paper_trade_symbol
        and trade.get("Original Quantity") == paper_trade_quantity
        and not isinstance(trade.get("Original Quantity"), bool)
        and trade.get("Lot Size") == lot_size
        and not isinstance(trade.get("Lot Size"), bool)
        and trade.get("Instrument Token") == evidence_token
        and not isinstance(trade.get("Instrument Token"), bool)
    )

    if not trade_matches:
        return blocked(
            "PAPER_HANDOFF_TRADE_RECORD_MISMATCH",
            Paper_Handoff_Result=handoff_result,
            Trade_Record=trade,
            Requested_Trade_ID=paper_trade_id,
            Requested_Trading_Symbol=paper_trade_symbol,
            Requested_Quantity=paper_trade_quantity,
            Warning=(
                "A downstream record may have been created. Inspect it; "
                "do not retry automatically."
            ),
        )

    return {
        "Status": "PAPER_HANDOFF_OPENED",
        "Paper Trade Opened": True,
        "Paper Handoff Result": handoff_result,
        "Contract Validation": contract_validation,
        "Verified Lot Size": lot_size,
        "Live Order": LIVE_ORDER,
        "Paper Trade": True,
        "Execution Performed": False,
        "Paper Execution Performed": True,
        "Live Order Execution Performed": False,
        "BUY/SELL Executed": False,
    }


def run_v21_2_21_automated_engine(
    interval_seconds: int = 15,
    max_observations: int = 4,
    strikes_each_side: int = 10,
    current_time=None,
    paper_trade_enabled: bool = False,
    paper_trade_symbol: str = None,
    paper_trade_quantity: int = None,
    paper_trade_id: str = None,
    buyability_scan_enabled: bool = False,
    observation_store=None,
    lifecycle_store=None,
    recovery_journey_store=None,
    progressive_watch_store=None,
) -> Dict[str, Any]:
    """
    Run the V21.2.21 observation-to-risk pipeline.

    Paper execution is opt-in and requires an explicitly
    selected contract, positive integer quantity, and trade ID.
    Live orders remain disabled.
    """

    # Reject non-Boolean flags before any market or broker access.
    if not isinstance(paper_trade_enabled, bool):
        return _safety_result(
            "PAPER_TRADE_FLAG_INVALID",
            Paper_Trade_Requested=paper_trade_enabled,
            Paper_Execution_Performed=False,
            Live_Order_Execution_Performed=False,
        )

    if not isinstance(buyability_scan_enabled, bool):
        return _safety_result(
            "BUYABILITY_SCAN_FLAG_INVALID",
            Buyability_Scan_Requested=buyability_scan_enabled,
            Execution_Performed=False,
        )

    if buyability_scan_enabled and paper_trade_enabled:
        return _safety_result(
            "BUYABILITY_SCAN_PAPER_TRADE_CONFLICT",
            Reason="Read-only buyability scan cannot be combined with paper-trade mode.",
            Execution_Performed=False,
        )

    print()
    print("=" * 75)
    print("JKJ AI TRADER — V21.2.21 AUTOMATED ENGINE")
    print("=" * 75)
    print(
        "Mode:",
        "PAPER TRADE (OPT-IN)" if paper_trade_enabled
        else "OBSERVATION / EVIDENCE / DECISION / RISK ONLY",
    )
    print("Live Order:", LIVE_ORDER)
    print("Paper Trade Requested:", paper_trade_enabled)
    print()

    paper_handoff_result = None
    paper_trade_opened = False

    # ---------------------------------------------------------
    # 1. Zerodha session
    # ---------------------------------------------------------

    print("STEP 1 — Zerodha session validation")

    session_result = get_kite_session()

    if not isinstance(session_result, dict):
        return _safety_result(
            "SESSION_RESULT_INVALID"
        )

    kite = session_result.get("Kite")

    if kite is None:
        return _safety_result(
            "SESSION_NOT_READY",
            Session_Result=session_result,
        )

    print("Session: READY")

    # ---------------------------------------------------------
    # 2. Market session
    # ---------------------------------------------------------

    print()
    print("STEP 2 — Market session check")

    market_session_result = get_market_session_state(
        current_time=current_time
    )

    if not isinstance(market_session_result, dict):
        return _safety_result(
            "MARKET_SESSION_RESULT_INVALID",
            Market_Session_Result=market_session_result,
        )

    if market_session_result.get("Status") != "EVALUATED":
        return _safety_result(
            "MARKET_SESSION_NOT_READY",
            Market_Session_Result=market_session_result,
        )

    session_state = market_session_result.get("Session State")

    allowed_session_states = {
        "BEFORE_PRE_MARKET",
        "PRE_MARKET",
        "MARKET_SESSION",
        "MARKET_CLOSED",
    }

    if session_state not in allowed_session_states:
        return _safety_result(
            "MARKET_SESSION_NOT_READY",
            Market_Session=session_state,
            Market_Session_Result=market_session_result,
        )

    print("Market Session:", session_state)

    if session_state in {
        "BEFORE_PRE_MARKET",
        "PRE_MARKET",
        "MARKET_CLOSED",
    }:
        return _safety_result(
            "MARKET_NOT_AVAILABLE",
            Market_Session=session_state,
        )

    # ---------------------------------------------------------
    # 3. V21.2.19 persistent observation
    # ---------------------------------------------------------

    print()
    print("STEP 3 — V21.2.19 persistent observation")

    observer_result = run_persistent_observer(
        kite=kite,
        interval_seconds=interval_seconds,
        max_observations=max_observations,
        strikes_each_side=strikes_each_side,
        observation_store=observation_store,
        lifecycle_store=lifecycle_store,
        recovery_journey_store=recovery_journey_store,
    )

    if not isinstance(observer_result, dict):
        return _safety_result(
            "OBSERVER_RESULT_INVALID"
        )

    if observer_result.get("Status") != (
        "PERSISTENT_OBSERVER_COMPLETE"
    ):
        return _safety_result(
            "OBSERVER_NOT_COMPLETE",
            Observer_Result=observer_result,
        )

    lifecycle_store = observer_result.get(
        "Candidate Lifecycle",
        {},
    )

    # V21.2.24 progressive watch store must always be a dictionary.
    # The automatic session supplies a persistent store, while isolated
    # engine tests may omit it. Create a local store in that case.
    if not isinstance(progressive_watch_store, dict):
        progressive_watch_store = create_progressive_watch_store()

    # ---------------------------------------------------------
    # V21.2.24 progressive candidate watch
    # Observation / preservation only.
    # No authorization, decision, sizing, or trade.
    # ---------------------------------------------------------

    progressive_watch_result = preserve_progressive_candidates(
        progressive_watch_store,
        lifecycle_store,
    )

    # ---------------------------------------------------------
    # V21.2.24 Progressive Re-evaluation
    # Observation/evidence routing only.
    # No trade authorization is created here.
    # ---------------------------------------------------------

    progressive_reevaluation_results = (
        find_candidates_for_reevaluation(
            progressive_watch_store,
            lifecycle_store,
        )
    )

    # ---------------------------------------------------------
    # V21.2.25 Opportunity Timing
    # Timing / routing observation only.
    # No authorization, sizing, trade, or order.
    # ---------------------------------------------------------

    progressive_timing_results = []

    for reeval_result in progressive_reevaluation_results:
        if not isinstance(reeval_result, dict):
            continue

        symbol = reeval_result.get("Trading Symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            continue

        watch_record = progressive_watch_store.get(symbol, {})
        lifecycle_record = lifecycle_store.get(symbol, {})

        timing_result = evaluate_opportunity_timing(
            watch_record=watch_record,
            lifecycle_record=lifecycle_record,
            reevaluation_result=reeval_result,
        )

        progressive_timing_results.append(timing_result)

    timing_counts = {
        "EARLY": 0,
        "DEVELOPING": 0,
        "ACTIONABLE": 0,
        "TOO_LATE": 0,
        "INVALID": 0,
    }

    for timing_result in progressive_timing_results:
        state = timing_result.get("Opportunity Timing")
        if state in timing_counts:
            timing_counts[state] += 1

    print()
    print("V21.2.25 Opportunity Timing:")
    for state, count in timing_counts.items():
        print(f"  {state}: {count}")

    progressive_reevaluation_selection = (
        build_progressive_re_evaluation_selection(
            progressive_reevaluation_results,
            lifecycle_store,
        )
    )

    progressive_reevaluation_report = (
        build_progressive_re_evaluation_report(
            progressive_reevaluation_results,
            progressive_reevaluation_selection,
        )
    )

    print(
        "V21.2.24 Progressive Re-evaluation Candidates:",
        len(progressive_reevaluation_results),
    )
    print(
        "V21.2.24 Progressive B.2 Candidates:",
        progressive_reevaluation_selection.get(
            "Selected Count",
            0,
        ),
    )

    if not isinstance(progressive_watch_result, dict):
        return _safety_result(
            "PROGRESSIVE_WATCH_RESULT_INVALID",
            Progressive_Watch_Result=progressive_watch_result,
        )

    print()
    print(
        "V21.2.24 Progressive Watch:",
        progressive_watch_result.get(
            "Preserved Count",
            0,
        ),
    )

    observation_store = observer_result.get(
        "Observation Store",
        {},
    )

    # ---------------------------------------------------------
    # Observation baseline mode
    # ---------------------------------------------------------

    baseline_sources = set()

    if isinstance(observation_store, dict):
        for observations in observation_store.values():

            if not isinstance(observations, list):
                continue

            for observation in observations:

                if not isinstance(observation, dict):
                    continue

                source = observation.get(
                    "Baseline Source"
                )

                if source:
                    baseline_sources.add(source)

    if "GENUINE_915" in baseline_sources:
        baseline_mode = "GENUINE_915"
    elif "SESSION_START" in baseline_sources:
        baseline_mode = "SESSION_START"
    else:
        baseline_mode = "UNSPECIFIED"

    print(
        "Observation Baseline Mode:",
        baseline_mode,
    )

    # ---------------------------------------------------------
    # 4. V21.2.20 qualification
    # ---------------------------------------------------------

    print()
    print("STEP 4 — V21.2.20 candidate qualification")

    qualification_result = qualify_candidates(
        lifecycle_store
    )

    if qualification_result.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return _safety_result(
            "QUALIFICATION_NOT_COMPLETE",
            Qualification_Result=qualification_result,
            Observer_Result=observer_result,
        )

    qualified_candidates = qualification_result.get(
        "Qualified Candidates",
        [],
    )

    print(
        "Qualified Candidates:",
        len(qualified_candidates),
    )

    if not qualified_candidates:
        return _safety_result(
            "NO_QUALIFIED_CANDIDATES",
            Observer_Result=observer_result,
            Qualification_Result=qualification_result,
        )

    # ---------------------------------------------------------
    # 5. B v2 developing-candidate refresh
    # ---------------------------------------------------------

    print()
    print(
        "STEP 5 — V21.2.22-B developing-candidate refresh"
    )

    refresh_result = refresh_developing_candidates_v2(
        lifecycle_store
    )

    if not isinstance(refresh_result, dict):
        return _safety_result(
            "B_REFRESH_RESULT_INVALID",
            Refresh_Result=refresh_result,
        )

    if refresh_result.get("Status") != (
        "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE"
    ):
        return _safety_result(
            "B_REFRESH_NOT_COMPLETE",
            Refresh_Result=refresh_result,
        )

    developing_candidates = refresh_result.get(
        "Candidates",
        [],
    )

    print(
        "Developing Candidates:",
        len(developing_candidates),
    )

    if not developing_candidates:
        return _safety_result(
            "NO_DEVELOPING_CANDIDATES",
            Observer_Result=observer_result,
            Qualification_Result=qualification_result,
            Refresh_Result=refresh_result,
        )

    # ---------------------------------------------------------
    # 6. NIFTY-only entry candidate filter
    # ---------------------------------------------------------

    print()
    print("STEP 6 — NIFTY/NFO entry candidate filter")

    nifty_entry_filter_result = filter_nifty_entry_candidates(
        refresh_result,
        qualification_result,
    )

    if nifty_entry_filter_result.get("Status") != (
        "NIFTY_ENTRY_FILTER_COMPLETE"
    ):
        return _safety_result(
            "NIFTY_ENTRY_FILTER_NOT_COMPLETE",
            NIFTY_Entry_Filter_Result=nifty_entry_filter_result,
            Execution_Performed=False,
        )

    filtered_refresh_result = nifty_entry_filter_result.get(
        "Filtered Refresh Result"
    )

    if not isinstance(filtered_refresh_result, dict):
        return _safety_result(
            "NIFTY_FILTERED_REFRESH_INVALID",
            NIFTY_Entry_Filter_Result=nifty_entry_filter_result,
            Execution_Performed=False,
        )

    print(
        "Original Developing Candidates:",
        nifty_entry_filter_result.get("Original Candidate Count"),
    )
    print(
        "NIFTY Entry Candidates:",
        nifty_entry_filter_result.get("NIFTY Candidate Count"),
    )
    print(
        "Other Index Candidates Excluded:",
        nifty_entry_filter_result.get("Excluded Other-Index Count"),
    )
    print(
        "Identity Rejections:",
        nifty_entry_filter_result.get("Rejected Candidate Count"),
    )

    if not filtered_refresh_result.get("Candidates"):
        return _safety_result(
            "NO_NIFTY_ENTRY_CANDIDATES",
            Observer_Result=observer_result,
            Qualification_Result=qualification_result,
            Refresh_Result=refresh_result,
            NIFTY_Entry_Filter_Result=nifty_entry_filter_result,
            Execution_Performed=False,
        )

    # ---------------------------------------------------------
    # 7. B.1 candidate selection — NIFTY/NFO only
    # ---------------------------------------------------------

    print()
    print("STEP 7 — V21.2.22-B.1 NIFTY candidate selection")

    selection_result = select_candidates(
        filtered_refresh_result
    )

    if not isinstance(selection_result, dict):
        return _safety_result(
            "B1_SELECTION_RESULT_INVALID",
            Selection_Result=selection_result,
        )

    if selection_result.get("Status") != (
        "CANDIDATE_SELECTION_COMPLETE"
    ):
        return _safety_result(
            "B1_SELECTION_NOT_COMPLETE",
            Selection_Result=selection_result,
        )

    selected_candidates = selection_result.get(
        "Selected Candidates",
        [],
    )

    print(
        "Selected Candidates:",
        len(selected_candidates),
    )

    for candidate in selected_candidates:
        print(
            "  -",
            candidate.get("Trading Symbol"),
            candidate.get("Category"),
        )

    if not selected_candidates:
        return _safety_result(
            "NO_SELECTED_CANDIDATES",
            Observer_Result=observer_result,
            Qualification_Result=qualification_result,
            Refresh_Result=refresh_result,
            Selection_Result=selection_result,
        )

    # ---------------------------------------------------------
    # 7A. B.3 B.1 selection audit — observation only
    # ---------------------------------------------------------

    b1_selection_audit = build_b1_selection_audit(
        filtered_refresh_result,
        selection_result,
    )

    if not isinstance(b1_selection_audit, dict):
        return _safety_result(
            "B3_B1_SELECTION_AUDIT_INVALID",
            Selection_Result=selection_result,
            B1_Selection_Audit=b1_selection_audit,
        )

    detailed_selection_audit = b1_selection_audit

    print_b1_selection_audit(
        b1_selection_audit,
    )

    # ---------------------------------------------------------
    # 7. B.1 → V21.2.16 qualification restriction
    # ---------------------------------------------------------
    #
    # V21.2.24 Progressive Re-evaluation candidates must enter
    # the SAME qualification/evidence path as normal B.1
    # candidates. This is routing only.
    #
    # No trade authorization is created here.
    # No paper trade is created here.
    # No live order is created here.
    # ---------------------------------------------------------

    print()
    print(
        "STEP 7 — B.1 → V21.2.16 qualification restriction"
    )

    normal_selected_candidates = (
        selection_result.get(
            "Selected Candidates",
            [],
        )
        if isinstance(selection_result, dict)
        else []
    )

    progressive_selected_candidates = (
        progressive_reevaluation_selection.get(
            "Selected Candidates",
            [],
        )
        if isinstance(
            progressive_reevaluation_selection,
            dict,
        )
        else []
    )

    combined_qualification_candidates = []
    combined_qualification_symbols = set()

    # Preserve normal B.1 candidates first.
    for candidate in normal_selected_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol in combined_qualification_symbols
        ):
            continue

        combined_qualification_candidates.append(candidate)
        combined_qualification_symbols.add(symbol)

    # Add materially strengthened Progressive candidates.
    for candidate in progressive_selected_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol in combined_qualification_symbols
        ):
            continue

        if len(combined_qualification_candidates) >= 3:
            break

        combined_qualification_candidates.append(candidate)
        combined_qualification_symbols.add(symbol)

    combined_selection_for_qualification = dict(selection_result)
    combined_selection_for_qualification[
        "Selected Candidates"
    ] = combined_qualification_candidates
    combined_selection_for_qualification[
        "Selected Count"
    ] = len(combined_qualification_candidates)
    combined_selection_for_qualification[
        "Selection Source"
    ] = (
        "V21.2.22_B1_PLUS_V21.2.24_PROGRESSIVE_RE_EVALUATION"
    )
    combined_selection_for_qualification[
        "Progressive Re-Evaluation Included"
    ] = any(
        isinstance(candidate, dict)
        and candidate.get("Progressive Re-Evaluation") is True
        for candidate in combined_qualification_candidates
    )
    combined_selection_for_qualification["Live Order"] = False
    combined_selection_for_qualification["Paper Trade"] = False

    combined_qualification_result = dict(
        qualification_result
    )

    original_qualified_candidates = (
        qualification_result.get(
            "Qualified Candidates",
            [],
        )
        if isinstance(qualification_result, dict)
        else []
    )

    combined_qualified_candidates = []

    for candidate in original_qualified_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol in {
                item.get("Trading Symbol")
                for item in combined_qualified_candidates
                if isinstance(item, dict)
            }
        ):
            continue

        combined_qualified_candidates.append(candidate)

    # Progressive bridge candidates already passed the
    # V21.2.20 qualification restriction inside the bridge.
    for candidate in progressive_selected_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
        ):
            continue

        if any(
            isinstance(item, dict)
            and item.get("Trading Symbol") == symbol
            for item in combined_qualified_candidates
        ):
            continue

        combined_qualified_candidates.append(candidate)

    combined_qualification_result[
        "Qualified Candidates"
    ] = combined_qualified_candidates
    combined_qualification_result[
        "Qualified Candidate Count"
    ] = len(combined_qualified_candidates)
    combined_qualification_result[
        "Live Order"
    ] = False
    combined_qualification_result[
        "Paper Trade"
    ] = False

    selected_qualification = (
        build_selected_qualification_result(
            combined_qualification_result,
            combined_selection_for_qualification,
        )
    )

    if selected_qualification.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return _safety_result(
            "SELECTED_QUALIFICATION_NOT_COMPLETE",
            Selected_Qualification=selected_qualification,
        )

    selected_qualified_candidates = (
        selected_qualification.get(
            "Qualified Candidates",
            [],
        )
    )

    print(
        "B.1 Restricted Candidates:",
        len(selected_qualified_candidates),
    )

    if not selected_qualified_candidates:
        return _safety_result(
            "NO_RESTRICTED_B1_CANDIDATES",
            Selection_Result=selection_result,
            Selected_Qualification=selected_qualification,
        )

    # ---------------------------------------------------------
    # 8. B.2 detailed evidence
    # ---------------------------------------------------------
    #
    # V21.2.24 Progressive Re-evaluation candidates are routed
    # into the EXISTING B.2 evidence gate.
    #
    # Safety:
    #   - No parallel decision path.
    #   - No trade authorization.
    #   - No paper trade.
    #   - No live order.
    #   - Existing B.2 maximum of three candidates is preserved.
    #   - Existing B.3 -> C -> D -> D.1 path remains unchanged.
    # ---------------------------------------------------------

    print()
    print("STEP 8 — V21.2.22-B.2 detailed evidence")

    normal_b2_candidates = (
        selection_result.get(
            "Selected Candidates",
            [],
        )
        if isinstance(selection_result, dict)
        else []
    )

    progressive_b2_candidates = (
        progressive_reevaluation_selection.get(
            "Selected Candidates",
            [],
        )
        if isinstance(
            progressive_reevaluation_selection,
            dict,
        )
        else []
    )

    combined_b2_candidates = []
    seen_b2_symbols = set()

    # Preserve normal B.1 candidates first.
    for candidate in normal_b2_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol in seen_b2_symbols
        ):
            continue

        combined_b2_candidates.append(candidate)
        seen_b2_symbols.add(symbol)

    # Add materially strengthened Progressive candidates.
    # B.2 remains the final evidence gate.
    for candidate in progressive_b2_candidates:
        if not isinstance(candidate, dict):
            continue

        symbol = candidate.get("Trading Symbol")

        if (
            not isinstance(symbol, str)
            or not symbol.strip()
            or symbol in seen_b2_symbols
        ):
            continue

        if len(combined_b2_candidates) >= 3:
            break

        combined_b2_candidates.append(candidate)
        seen_b2_symbols.add(symbol)

    combined_b2_selection = dict(selection_result)
    combined_b2_selection["Selected Candidates"] = (
        combined_b2_candidates
    )
    combined_b2_selection["Selected Count"] = (
        len(combined_b2_candidates)
    )
    combined_b2_selection["Selection Source"] = (
        "V21.2.22_B1_PLUS_V21.2.24_PROGRESSIVE_RE_EVALUATION"
    )
    combined_b2_selection["Progressive Re-Evaluation Included"] = (
        any(
            isinstance(candidate, dict)
            and candidate.get("Progressive Re-Evaluation") is True
            for candidate in combined_b2_candidates
        )
    )
    combined_b2_selection["Live Order"] = False
    combined_b2_selection["Paper Trade"] = False

    print(
        "B.2 Normal B.1 Candidates:",
        len(normal_b2_candidates),
    )
    print(
        "B.2 Progressive Re-Evaluation Candidates:",
        len(progressive_b2_candidates),
    )
    print(
        "B.2 Combined Candidates:",
        len(combined_b2_candidates),
    )

    for index, candidate in enumerate(
        combined_b2_candidates,
        start=1,
    ):
        print(
            f"B.2 Candidate {index}:",
            candidate.get("Trading Symbol"),
            "| Progressive:",
            candidate.get(
                "Progressive Re-Evaluation",
                False,
            ),
        )

    detailed_evidence = collect_detailed_evidence(
        kite=kite,
        selection_result=combined_b2_selection,
        observation_count=4,
        interval_seconds=interval_seconds,
    )

    if not isinstance(detailed_evidence, dict):
        return _safety_result(
            "B2_RESULT_INVALID",
            Detailed_Evidence=detailed_evidence,
        )

    b2_status = detailed_evidence.get("Status")

    print("B.2 Status:", b2_status)

    if b2_status not in {
        "COMPLETE",
        "DETAILED_EVIDENCE_COMPLETE",
    }:
        return _safety_result(
            "B2_NOT_COMPLETE",
            Detailed_Evidence=detailed_evidence,
        )


    # ---------------------------------------------------------
    # 8A. V21.2.26 real market quality
    # ---------------------------------------------------------

    print()
    print("STEP 8A — V21.2.26 real market quality")

    market_quality_result = evaluate_b2_market_quality(
        detailed_evidence=detailed_evidence,
        capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
    )

    if not isinstance(market_quality_result, dict):
        return _safety_result(
            "MARKET_QUALITY_RESULT_INVALID",
            Detailed_Evidence=detailed_evidence,
            Market_Quality=market_quality_result,
        )

    if market_quality_result.get("Status") != (
        "B2_MARKET_QUALITY_COMPLETE"
    ):
        return _safety_result(
            "MARKET_QUALITY_NOT_COMPLETE",
            Detailed_Evidence=detailed_evidence,
            Market_Quality=market_quality_result,
        )

    detailed_evidence["V21.2.26 Market Quality"] = (
        market_quality_result
    )

    print(
        "V21.2.26 Status:",
        market_quality_result.get("Status"),
    )
    print(
        "V21.2.26 Candidates:",
        market_quality_result.get("Candidate Count"),
    )

    for item in market_quality_result.get("Candidates", []):
        print(
            "Market Quality:",
            item.get("Trading Symbol"),
            "| Price:", item.get("Current Price"),
            "| Volume:", item.get("Volume"),
            "| OI:", item.get("Open Interest"),
            "| Lot:", item.get("Lot Size"),
            "| Lot Cost:", item.get("Lot Cost"),
            "| Capital Feasible:", item.get("Capital Feasible"),
            "| Quality:", item.get("Market Quality"),
        )

    # ---------------------------------------------------------
    # 8A. B.2 developing momentum enrichment
    # ---------------------------------------------------------

    print()
    print("STEP 8A — B.2 developing momentum enrichment")

    developing_momentum = analyze_completed_b2_result(
        detailed_evidence
    )

    if not isinstance(developing_momentum, dict):
        return _safety_result(
            "B2_DEVELOPING_MOMENTUM_RESULT_INVALID",
            Developing_Momentum=developing_momentum,
        )

    detailed_evidence["Developing Momentum"] = developing_momentum

    for symbol, item in developing_momentum.get("Results", {}).items():
        print(
            "Developing Momentum:",
            symbol,
            "| Classification:",
            item.get("Developing Momentum Classification"),
            "| Net Movement %:",
            item.get("Net Movement %"),
            "| Latest Direction:",
            item.get("Latest Direction"),
            "| Consecutive Latest UP:",
            item.get("Consecutive Latest UP"),
        )

    # ---------------------------------------------------------
    # 8B. B.3 candidate discovery diagnostic
    # ---------------------------------------------------------

    print()
    print("STEP 8B — V21.2.22-B.3 candidate discovery diagnostic")

    discovery_diagnostic = build_discovery_diagnostic(
        detailed_evidence
    )

    if not isinstance(discovery_diagnostic, dict):
        return _safety_result(
            "B3_DISCOVERY_DIAGNOSTIC_INVALID",
            Discovery_Diagnostic=discovery_diagnostic,
        )

    bottleneck_analysis = analyze_discovery_bottleneck(
        discovery_diagnostic
    )

    if not isinstance(bottleneck_analysis, dict):
        return _safety_result(
            "B3_BOTTLENECK_ANALYSIS_INVALID",
            Discovery_Diagnostic=discovery_diagnostic,
            Bottleneck_Analysis=bottleneck_analysis,
        )

    discovery_diagnostic["Bottleneck Analysis"] = bottleneck_analysis
    detailed_evidence["B3 Discovery Diagnostic"] = discovery_diagnostic

    print(
        "B.3 Status:",
        discovery_diagnostic.get("Status"),
    )

    print(
        "B.3 Candidates:",
        discovery_diagnostic.get("Candidate Count"),
    )

    print(
        "B.3 Stronger Now Than Evidence:",
        bottleneck_analysis.get(
            "Candidates Stronger Now Than Evidence"
        ),
    )

    print(
        "B.3 Current Movement >20%:",
        bottleneck_analysis.get(
            "Candidates With Current Movement > 20%"
        ),
    )

    print(
        "B.3 Evidence Staleness:",
        bottleneck_analysis.get(
            "Potential Evidence Staleness"
        ),
    )

    print(
        "B.3 Potential Shortlist Bottleneck:",
        bottleneck_analysis.get(
            "Potential Shortlist Bottleneck"
        ),
    )

    # ---------------------------------------------------------
    # 9. V12.6 momentum
    # ---------------------------------------------------------

    print()
    print("STEP 9 — V12.6 momentum bridge")

    unified_observation = (
        build_unified_observation_from_detailed_evidence(
            detailed_evidence,
            combined_b2_selection,
            selected_qualification,
        )
    )

    if not isinstance(unified_observation, dict):
        return _safety_result(
            "B2_MOMENTUM_ADAPTER_RESULT_INVALID",
            Unified_Observation=unified_observation,
        )

    if unified_observation.get("Status") != (
        "UNIFIED_OBSERVATION_COMPLETE"
    ):
        return _safety_result(
            "B2_MOMENTUM_ADAPTER_REJECTED",
            Unified_Observation=unified_observation,
        )

    momentum_result = evaluate_unified_observation_momentum(
        unified_observation
    )

    if not isinstance(momentum_result, dict):
        return _safety_result(
            "MOMENTUM_RESULT_INVALID",
            Momentum_Result=momentum_result,
        )


    print(
        "Momentum Status:",
        momentum_result.get("Status"),
    )

    # ---------------------------------------------------------
    # 10. V21.2.22-C reconciliation
    # ---------------------------------------------------------

    print()
    print("STEP 10 — V21.2.22-C evidence reconciliation")

    reconciliation_result = reconcile_candidates(
        selected_qualification,
        detailed_evidence,
        momentum_result,
    )

    if not isinstance(reconciliation_result, dict):
        return _safety_result(
            "RECONCILIATION_RESULT_INVALID",
            Reconciliation_Result=reconciliation_result,
        )

    if reconciliation_result.get("Status") != (
        "EVIDENCE_RECONCILIATION_COMPLETE"
    ):
        return _safety_result(
            "RECONCILIATION_NOT_COMPLETE",
            Reconciliation_Result=reconciliation_result,
        )

    reconciled_candidates = reconciliation_result.get(
        "Candidates",
        [],
    )

    print(
        "Reconciled Candidates:",
        len(reconciled_candidates),
    )

    # ---------------------------------------------------------
    # 11. V21.2.22-D final evidence gate
    # ---------------------------------------------------------

    print()
    print("STEP 11 — V21.2.22-D final evidence gate")

    final_gate_result = evaluate_final_evidence_gate(
        reconciliation_result,
        market_quality_result,
    )

    if not isinstance(final_gate_result, dict):
        return _safety_result(
            "FINAL_GATE_RESULT_INVALID",
            Final_Gate_Result=final_gate_result,
        )

    if final_gate_result.get("Status") != (
        "FINAL_EVIDENCE_GATE_COMPLETE"
    ):
        return _safety_result(
            "FINAL_GATE_NOT_COMPLETE",
            Final_Gate_Result=final_gate_result,
        )

    accepted_candidates = final_gate_result.get(
        "Accepted Candidates",
        [],
    )

    rejected_candidates = final_gate_result.get(
        "Rejected Candidates",
        [],
    )

    print(
        "D Accepted:",
        len(accepted_candidates),
    )
    print(
        "D Rejected:",
        len(rejected_candidates),
    )

    for candidate in accepted_candidates:
        print(
            "  D ACCEPTED:",
            candidate.get("Trading Symbol"),
        )

    for candidate in rejected_candidates:
        print(
            "  D REJECTED:",
            candidate.get("Trading Symbol"),
        )

        failed_checks = candidate.get("Failed Checks", [])
        if isinstance(failed_checks, list) and failed_checks:
            print(
                "    Failed Checks:",
                ", ".join(str(check) for check in failed_checks),
            )

        reason = candidate.get("Reason")
        if isinstance(reason, str) and reason:
            print("    Reason:", reason)

    # ---------------------------------------------------------
    # 12. D.1 evidence-gated entry bridge
    # ---------------------------------------------------------

    print()
    print(
        "STEP 12 — V21.2.22-D.1 evidence-gated entry bridge"
    )

    bridge_result = build_entry_bridge(
        final_gate_result
    )

    if not isinstance(bridge_result, dict):
        return _safety_result(
            "D1_BRIDGE_RESULT_INVALID",
            Bridge_Result=bridge_result,
        )

    if bridge_result.get("Status") != (
        "EVIDENCE_GATED_ENTRY_BRIDGE_COMPLETE"
    ):
        return _safety_result(
            "D1_BRIDGE_NOT_COMPLETE",
            Bridge_Result=bridge_result,
        )

    d1_accepted_count = bridge_result.get(
        "Accepted Candidate Count",
        0,
    )

    d1_rejected_count = bridge_result.get(
        "Rejected Candidate Count",
        0,
    )

    print("D.1 Accepted:", d1_accepted_count)
    print("D.1 Rejected:", d1_rejected_count)

    for candidate in bridge_result.get(
        "Accepted Candidates",
        [],
    ):
        print(
            "  BRIDGED:",
            candidate.get("Trading Symbol"),
            "| Entry Evaluation:",
            candidate.get("Entry Evaluation"),
        )

    # ---------------------------------------------------------
    # 13. D.1 → B.1 authorization boundary
    # ---------------------------------------------------------

    print()
    print(
        "STEP 13 — D.1 → B.1 authorization boundary"
    )

    d1_authorized_b1_result = (
        build_d1_authorized_b1_result(
            selected_qualification,
            bridge_result,
        )
    )

    if not isinstance(
        d1_authorized_b1_result,
        dict,
    ):
        return _safety_result(
            "D1_AUTHORIZATION_RESULT_INVALID",
            D1_Authorization_Result=d1_authorized_b1_result,
        )

    if d1_authorized_b1_result.get("Status") != (
        "D1_AUTHORIZED_B1_RESULT_COMPLETE"
    ):
        return _safety_result(
            "D1_AUTHORIZATION_NOT_COMPLETE",
            D1_Authorization_Result=d1_authorized_b1_result,
        )

    authorized_candidates = (
        d1_authorized_b1_result.get(
            "Qualified Candidates",
            [],
        )
    )

    authorized_count = len(
        authorized_candidates
        if isinstance(authorized_candidates, list)
        else []
    )

    print(
        "Original B.1 Qualified:",
        d1_authorized_b1_result.get(
            "Original B1 Qualified Candidate Count"
        ),
    )

    print(
        "D.1 Accepted:",
        d1_authorized_b1_result.get(
            "D1 Accepted Candidate Count"
        ),
    )

    print(
        "Authorized For V21.2.16:",
        authorized_count,
    )

    print(
        "Blocked By D.1:",
        d1_authorized_b1_result.get(
            "Rejected By D1 Count"
        ),
    )

    for candidate in authorized_candidates:
        print(
            "  AUTHORIZED:",
            candidate.get("Trading Symbol"),
        )

    for candidate in d1_authorized_b1_result.get(
        "Rejected By D1 Candidates",
        [],
    ):
        print(
            "  BLOCKED BY D.1:",
            candidate.get("Trading Symbol"),
        )

    # HARD AUTHORIZATION STOP:
    # No D.1 authorization means no V21.2.16 handoff.
    authorization_count_status = _d1_authorization_count_status(
        authorized_count,
        d1_accepted_count,
    )

    if authorization_count_status == "NO_D1_AUTHORIZED_CANDIDATES":
        return _safety_result(
            "NO_D1_AUTHORIZED_CANDIDATES",
            Observer_Result=observer_result,
            Observation_Baseline_Mode=baseline_mode,
            Qualification_Result=qualification_result,
            Refresh_Result=refresh_result,
            Selection_Result=selection_result,
            Selected_Qualification=selected_qualification,
            Detailed_Evidence=detailed_evidence,
            Momentum_Result=momentum_result,
            Reconciliation_Result=reconciliation_result,
            Final_Gate_Result=final_gate_result,
            Bridge_Result=bridge_result,
            D1_Authorization_Result=d1_authorized_b1_result,
            Authorized_Candidate_Count=0,
            Execution_Performed=False,
        )

    if authorization_count_status == "D1_AUTHORIZATION_COUNT_MISMATCH":
        return _safety_result(
            "D1_AUTHORIZATION_COUNT_MISMATCH",
            Reason=(
                "Authorized candidate count does not match "
                "the D.1 accepted candidate count."
            ),
            D1_Authorization_Result=d1_authorized_b1_result,
            Authorized_Candidate_Count=authorized_count,
            D1_Accepted_Candidate_Count=d1_accepted_count,
            Execution_Performed=False,
        )

    # ---------------------------------------------------------
    # 14. Authorized qualification handoff
    # ---------------------------------------------------------

    print()
    print(
        "STEP 14 — D.1 authorized qualification handoff"
    )

    authorized_qualification = (
        _build_authorized_qualification_result(
            d1_authorized_b1_result
        )
    )

    if authorized_qualification.get("Status") != (
        "CANDIDATE_QUALIFICATION_COMPLETE"
    ):
        return _safety_result(
            "AUTHORIZED_QUALIFICATION_HANDOFF_REJECTED",
            Authorized_Qualification=authorized_qualification,
            D1_Authorization_Result=d1_authorized_b1_result,
        )

    print(
        "Authorized Qualification Candidates:",
        len(
            authorized_qualification.get(
                "Qualified Candidates",
                [],
            )
        ),
    )

    # ---------------------------------------------------------
    # 15. Existing V21.2.20 → V21.2.16 adapter
    # ---------------------------------------------------------

    print()
    print(
        "STEP 15 — Existing V21.2.20 → V21.2.16 adapter"
    )

    unified_observation = (
        build_unified_observation_from_qualified_candidates(
            observation_store,
            authorized_qualification,
        )
    )

    if not isinstance(unified_observation, dict):
        return _safety_result(
            "UNIFIED_OBSERVATION_RESULT_INVALID",
            Unified_Observation=unified_observation,
        )

    if unified_observation.get("Status") != (
        "UNIFIED_OBSERVATION_COMPLETE"
    ):
        return _safety_result(
            "UNIFIED_OBSERVATION_NOT_COMPLETE",
            Unified_Observation=unified_observation,
            Authorized_Qualification=authorized_qualification,
        )

    print(
        "Unified Observation Status:",
        unified_observation.get("Status"),
    )

    print(
        "Unified Observation Count:",
        unified_observation.get("Observation Count"),
    )

    print(
        "Unified Contract Count:",
        unified_observation.get("Contract Count"),
    )

    # ---------------------------------------------------------
    # 16. V21.2.16 decision + entry
    # ---------------------------------------------------------

    print()
    print(
        "STEP 16 — V21.2.16 decision + entry qualification"
    )

    decision_result = evaluate_unified_decision_entry(
        unified_observation
    )

    if not isinstance(decision_result, dict):
        return _safety_result(
            "DECISION_RESULT_INVALID",
            Decision_Result=decision_result,
        )

    if decision_result.get("Status") != (
        "DECISION_ENTRY_COMPLETE"
    ):
        return _safety_result(
            "DECISION_ENTRY_NOT_COMPLETE",
            Decision_Result=decision_result,
        )

    print(
        "Decision Status:",
        decision_result.get("Status"),
    )

    # ---------------------------------------------------------
    # 17. V21.2.17 risk / stop / targets
    # ---------------------------------------------------------

    print()
    print(
        "STEP 17 — V21.2.17 risk + stop + targets"
    )

    risk_result = evaluate_real_market_risk_stop_targets(
        decision_result,
        unified_observation,
    )

    if not isinstance(risk_result, dict):
        return _safety_result(
            "RISK_RESULT_INVALID",
            Risk_Result=risk_result,
        )

    if risk_result.get("Status") != (
        "RISK_STOP_TARGETS_COMPLETE"
    ):
        return _safety_result(
            "RISK_ANALYSIS_NOT_COMPLETE",
            Risk_Result=risk_result,
            Decision_Result=decision_result,
        )

    print(
        "Risk Status:",
        risk_result.get("Status"),
    )

    # ---------------------------------------------------------
    # TEMPORARY BUYABILITY HANDOFF DIAGNOSTIC
    # ---------------------------------------------------------
    print()
    print("=" * 75)
    print("JKJ BUYABILITY HANDOFF — D1 vs RISK")
    print("=" * 75)

    _d1_candidates = (
        d1_authorized_b1_result.get("Qualified Candidates", [])
        if isinstance(d1_authorized_b1_result, dict)
        else []
    )

    _risk_records = (
        risk_result.get("Results", [])
        if isinstance(risk_result, dict)
        else []
    )

    print("D1 Status:", d1_authorized_b1_result.get("Status")
          if isinstance(d1_authorized_b1_result, dict) else None)
    print("D1 Authorized Candidate Count:", len(_d1_candidates))

    print("Risk Status:", risk_result.get("Status")
          if isinstance(risk_result, dict) else None)
    print("Risk Result Count:", len(_risk_records))

    def _identity(record):
        identity, error = normalise_contract_identity(record)
        return identity if error is None else None

    print()
    print("D1 AUTHORIZED CANDIDATES")
    for i, c in enumerate(_d1_candidates, 1):
        print(
            i,
            c.get("Selection Rank"),
            c.get("Trading Symbol"),
            "|",
            c.get("Underlying"),
            "|",
            c.get("Expiry"),
            "|",
            c.get("Strike"),
            "|",
            c.get("Option Type"),
            "| identity =",
            _identity(c),
        )

    print()
    print("RISK RESULTS")
    for i, r in enumerate(_risk_records, 1):
        print(
            i,
            r.get("Trading Symbol"),
            "|",
            r.get("Underlying"),
            "|",
            r.get("Expiry"),
            "|",
            r.get("Strike"),
            "|",
            r.get("Option Type"),
            "| Entry =",
            r.get("Entry Price"),
            "| Stop =",
            r.get("Stop Price"),
            "| Target1 =",
            r.get("Target 1"),
            "| Status =",
            r.get("Status"),
            "| identity =",
            _identity(r),
            "| valid-risk =",
            _valid_risk_contract(r),
        )

    print()
    print("EXACT IDENTITY MATCH CHECK")

    for c in _d1_candidates:
        cid = _identity(c)
        matches = [
            r for r in _risk_records
            if cid is not None
            and _identity(r) is not None
            and _identity(r) == cid
        ]

        print(
            "Rank", c.get("Selection Rank"),
            c.get("Trading Symbol"),
            "=>",
            len(matches),
            "risk match(es)"
        )

        for r in matches:
            print(
                "   Entry:", r.get("Entry Price"),
                "Stop:", r.get("Stop Price"),
                "Target1:", r.get("Target 1"),
                "Valid:", _valid_risk_contract(r),
            )

    print("=" * 75)

    # ---------------------------------------------------------
    # Optional read-only buyability diagnostic
    # ---------------------------------------------------------

    buyability_scan_result = None

    if buyability_scan_enabled:
        print()
        print("STEP 18 — READ-ONLY BUYABILITY SCAN")

        try:
            buyability_scan_result = scan_buyability(
                d1_authorized_b1_result=d1_authorized_b1_result,
                risk_result=risk_result,
                kite=kite,
                capital_allocation=DEFAULT_CAPITAL_ALLOCATION,
                max_age_seconds=15,
            )
        except Exception as exc:
            buyability_scan_result = _safety_result(
                "BUYABILITY_SCAN_ERROR",
                Reason=f"{type(exc).__name__}: {exc}",
                Execution_Performed=False,
            )

        if not isinstance(buyability_scan_result, dict):
            buyability_scan_result = _safety_result(
                "BUYABILITY_SCAN_RESULT_INVALID",
                Execution_Performed=False,
            )

        print("Buyability Scan:", buyability_scan_result.get("Status"))
        print(
            "Candidates Considered:",
            buyability_scan_result.get("Candidates Considered", 0),
        )
        print(
            "Currently Buyable:",
            buyability_scan_result.get("Buyable Candidate Count", 0),
        )
        print(
            "Rejected At Buyability Stage:",
            buyability_scan_result.get("Rejected Candidate Count", 0),
        )

    # ---------------------------------------------------------
    # Optional paper-trade preparation / handoff
    # ---------------------------------------------------------

    automatic_preparation = None

    # Automatic paper preparation is opt-in only. Explicitly supplied
    # symbol/quantity/Trade ID continue to use the existing handoff path.
    if (
        paper_trade_enabled is True
        and not paper_trade_symbol
        and paper_trade_quantity is None
        and not paper_trade_id
    ):
        automatic_preparation = _prepare_automatic_paper_trade(
            d1_authorized_b1_result=d1_authorized_b1_result,
            risk_result=risk_result,
            kite=kite,
            paper_trade_enabled=paper_trade_enabled,
        )

        if automatic_preparation.get("Status") != (
            "AUTOMATIC_PAPER_PREPARATION_COMPLETE"
        ):
            return automatic_preparation

        paper_trade_symbol = automatic_preparation.get(
            "Trading Symbol"
        )
        paper_trade_quantity = automatic_preparation.get(
            "Quantity"
        )
        paper_trade_id = automatic_preparation.get(
            "Trade ID"
        )

    handoff_attempt = _attempt_optional_paper_handoff(
        risk_result=risk_result,
        paper_trade_enabled=paper_trade_enabled,
        paper_trade_symbol=paper_trade_symbol,
        paper_trade_quantity=paper_trade_quantity,
        paper_trade_id=paper_trade_id,
        d1_authorized_b1_result=d1_authorized_b1_result,
        kite=kite,
        detailed_evidence=detailed_evidence,
    )

    if handoff_attempt.get("Status") not in {
        "PAPER_HANDOFF_NOT_REQUESTED",
        "PAPER_HANDOFF_OPENED",
    }:
        return handoff_attempt

    paper_handoff_result = handoff_attempt.get("Paper Handoff Result")
    paper_trade_opened = handoff_attempt.get("Paper Trade Opened") is True

    # ---------------------------------------------------------
    # Final result
    # ---------------------------------------------------------

    print()
    print("=" * 75)
    print("V21.2.21 AUTOMATED ENGINE COMPLETE")
    print("=" * 75)
    print(
        "D.1 Authorized Candidates:",
        authorized_count,
    )
    print(
        "V21.2.16 Decision: COMPLETE"
    )
    print(
        "V21.2.17 Risk: COMPLETE"
    )
    if buyability_scan_result is not None:
        print(
            "Buyable Candidates:",
            buyability_scan_result.get("Buyable Candidate Count", 0),
        )
    print("Live Order:", LIVE_ORDER)
    print("Paper Trade Opened:", paper_trade_opened)
    print("Live Order Execution: NOT PERFORMED")
    print("BUY/SELL: NOT EXECUTED")
    print("=" * 75)

    return {
        "Status": "V21_2_21_AUTOMATED_ENGINE_COMPLETE",
        "Observer Result": observer_result,
        "Observation Baseline Mode": baseline_mode,
        "Qualification Result": qualification_result,
        "Refresh Result": refresh_result,
        "NIFTY Entry Filter Result": nifty_entry_filter_result,
        "Selection Result": selection_result,
        "Selected Qualification": selected_qualification,
        "Detailed Evidence": detailed_evidence,
        "Momentum Result": momentum_result,
        "Reconciliation Result": reconciliation_result,
        "Final Gate Result": final_gate_result,
        "Bridge Result": bridge_result,
        "D1 Authorization Result": d1_authorized_b1_result,
        "Authorized Qualification": authorized_qualification,
        "Unified Observation": unified_observation,
        "Decision Result": decision_result,
        "Risk Result": risk_result,
        "Buyability Scan Enabled": buyability_scan_enabled,
        "Buyability Scan Result": buyability_scan_result,
        "Authorized Candidate Count": authorized_count,
        "Paper Trade Requested": paper_trade_enabled,
        "Paper Handoff Result": paper_handoff_result,
        "Live Order": LIVE_ORDER,
        "Paper Trade": paper_trade_opened,
        "Execution Performed": False,
        "Paper Execution Performed": paper_trade_opened,
        "Live Order Execution Performed": False,
        "BUY/SELL Executed": False,
    }


if __name__ == "__main__":

    result = run_v21_2_21_automated_engine()

    print()
    print("FINAL STATUS:", result.get("Status"))
    print("Live Order:", result.get("Live Order"))
    print("Paper Trade:", result.get("Paper Trade"))
    print(
        "Authorized Candidate Count:",
        result.get("Authorized Candidate Count"),
    )
    print(
        "Execution Performed:",
        result.get("Execution Performed"),
    )
    print(
        "BUY/SELL Executed:",
        result.get("BUY/SELL Executed"),
    )
