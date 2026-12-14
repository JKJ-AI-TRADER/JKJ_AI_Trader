"""
JKJ AI Trader
V17.8.7 - Controlled V15 Paper-Trade Handoff

V17.8 provides the paper execution result.
V14.5 provides the authoritative EVALUATED qualification.
V15.3 remains the existing paper-trade coordinator.

No live broker communication.
No live order placement.
No changes to V15/V11/main.py.
"""

from modules.nifty_option_v17_8_v15_entry_boundary import (
    validate_v15_entry_boundary,
)

from modules.nifty_option_paper_trade_coordinator import (
    create_qualified_paper_trade,
)

from modules.nifty_option_paper_trade_qualification import (
    evaluate_paper_trade_qualification,
)


def _blocked(reason):
    return {
        "Status": "V15_PAPER_HANDOFF_BLOCKED",
        "Reason": reason,
        "V15 Handoff": None,
        "V15 Call Permitted": False,
        "V11 Call Permitted": False,
        "Paper Execution": True,
        "Broker Communication": False,
        "Order Placement Permitted": False,
        "Capital Reassignment": False,
        "Automatic Ranking": False,
        "Priority Source": "DECISION_RISK_LAYER",
        "Wisdom Before Wealth": True,
    }


def handoff_to_v15_paper_trade(
    mapped_entry,
    exit_qualification,
    entry_time=None,
):
    """
    Validate the V17.8 mapped execution and genuine V14.5
    EVALUATED qualification, then hand off to V15.3.
    """

    if not isinstance(mapped_entry, dict):
        return _blocked("Mapped entry must be a dictionary")

    boundary = validate_v15_entry_boundary(mapped_entry)

    if boundary.get("Status") != "V15_ENTRY_BOUNDARY_VALIDATED":
        return _blocked(
            boundary.get(
                "Reason",
                "V15 entry boundary validation failed",
            )
        )

    if not isinstance(exit_qualification, dict):
        return _blocked(
            "V14.5 exit qualification must be a dictionary"
        )

    if exit_qualification.get("Status") != "EVALUATED":
        return _blocked(
            "V14.5 exit qualification must have Status EVALUATED"
        )

    required_fields = [
        "Trading Symbol",
        "Underlying",
        "Expiry",
        "Strike",
        "Option Type",
        "Lot Size",
        "Entry Price",
        "Stop Price",
        "Target 1",
        "Target 2",
        "Target 3",
        "Risk Reward 1",
        "Risk Reward 2",
        "Risk Reward 3",
        "Entry Qualification",
        "Entry Risk Context",
        "Stop-Loss Context",
        "Exit Structure",
    ]

    missing = [
        field
        for field in required_fields
        if field not in exit_qualification
    ]

    if missing:
        return _blocked(
            f"V14.5 qualification fields missing: {missing}"
        )

    # Lot size must agree across V17.8, V14.5 and the requested quantity.
    mapped_lot_size = mapped_entry.get("Lot Size")
    qualification_lot_size = exit_qualification.get("Lot Size")

    for value in (mapped_lot_size, qualification_lot_size):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
        ):
            return _blocked("Lot Size must be a positive integer")

    if mapped_lot_size != qualification_lot_size:
        return _blocked("Lot Size mismatch between mapped entry and V14.5")

    # Instrument identity must agree across V17.8 and V14.5.
    mapped_has_token = "Instrument Token" in mapped_entry
    qualification_has_token = (
        "Instrument Token" in exit_qualification
    )

    if mapped_has_token != qualification_has_token:
        return _blocked(
            "Instrument Token must be present in both mapped entry "
            "and V14.5 qualification, or absent from both"
        )

    if mapped_has_token:
        mapped_token = mapped_entry["Instrument Token"]
        qualification_token = exit_qualification["Instrument Token"]

        for token in (mapped_token, qualification_token):
            if (
                isinstance(token, bool)
                or not isinstance(token, int)
                or token <= 0
            ):
                return _blocked(
                    "Instrument Token must be a positive integer"
                )

        if mapped_token != qualification_token:
            return _blocked(
                "Instrument Token mismatch between mapped entry "
                "and V14.5 qualification"
            )

    # Defence in depth: enforce V15.1 permission at this boundary.
    permission = evaluate_paper_trade_qualification(
        exit_qualification
    )

    if not isinstance(permission, dict):
        return _blocked(
            "V15.1 permission evaluator returned an invalid result"
        )

    if (
        permission.get("Status") != "QUALIFIED"
        or permission.get("Paper Trade Permission") != "PERMITTED"
    ):
        return _blocked(
            "V15.1 did not permit this paper-trade handoff"
        )

    payload = boundary.get("V15 Entry Payload")

    if not isinstance(payload, dict):
        return _blocked("V15 entry payload is missing")

    if (
        payload.get("Trading Symbol")
        != exit_qualification.get("Trading Symbol")
    ):
        return _blocked(
            "Paper fill symbol does not match V14.5 qualification"
        )

    trade_id = payload.get("Trade ID")

    if not trade_id:
        return _blocked("Trade ID is required")

    quantity = payload.get("Quantity")

    if (
        not isinstance(quantity, int)
        or isinstance(quantity, bool)
        or quantity <= 0
    ):
        return _blocked("Quantity must be a positive integer")

    if quantity % mapped_lot_size != 0:
        return _blocked("Quantity must be an exact multiple of Lot Size")

    if (
        payload.get("Lot Size") != mapped_lot_size
        or isinstance(payload.get("Lot Size"), bool)
    ):
        return _blocked("V15 entry payload Lot Size mismatch")

    # V14.5 remains authoritative.
    # Do not replace its Entry Price with the V17.8 fill price.
    result = create_qualified_paper_trade(
        exit_qualification=exit_qualification,
        quantity=quantity,
        trade_id=trade_id,
        entry_time=entry_time,
        lot_size=mapped_lot_size,
    )

    if not isinstance(result, dict):
        return _blocked(
            "V15.3 did not return a valid result"
        )

    if result.get("Status") == "PAPER_TRADE_OPENED":
        returned_trade = result.get("Trade")
        if (
            not isinstance(returned_trade, dict)
            or returned_trade.get("Lot Size") != mapped_lot_size
            or isinstance(returned_trade.get("Lot Size"), bool)
        ):
            return _blocked(
                "V15.3 returned a missing or mismatched Lot Size"
            )

        return {
            "Status": "V17_8_7_PAPER_HANDOFF_COMPLETE",
            "Stage": "V15.3",
            "Trade": result.get("Trade"),
            "Paper Trade Qualification": result.get(
                "Paper Trade Qualification"
            ),
            "Entry Request": result.get("Entry Request"),
            "Qualified Entry Price": exit_qualification[
                "Entry Price"
            ],
            "Paper Fill Price": payload["Entry Price"],
            "Quantity": quantity,
            "Lot Size": mapped_lot_size,
            "V15 Handoff": True,
            "V15 Call Permitted": True,
            "V11 Call Permitted": True,
            "Paper Execution": True,
            "Broker Communication": False,
            "Order Placement Permitted": False,
            "Capital Reassignment": False,
            "Automatic Ranking": False,
            "Priority Source": "DECISION_RISK_LAYER",
            "Wisdom Before Wealth": True,
        }

    return {
        "Status": "V17_8_7_PAPER_HANDOFF_REJECTED",
        "Stage": result.get("Stage"),
        "Reason": result.get(
            "Reason",
            "V15.3 rejected the paper-trade handoff",
        ),
        "V15 Result": result,
        "V15 Handoff": False,
        "V15 Call Permitted": True,
        "V11 Call Permitted": False,
        "Paper Execution": True,
        "Broker Communication": False,
        "Order Placement Permitted": False,
        "Capital Reassignment": False,
        "Automatic Ranking": False,
        "Priority Source": "DECISION_RISK_LAYER",
        "Wisdom Before Wealth": True,
    }
