"""
JKJ AI Trader
V21.2.16 — Same-Session Evidence Chain Diagnostic

Captures ONE observation session and prints:
Raw observations -> V12.4/V12.5 -> V12.6 -> V21.2.16.

Read-only. No live orders. No paper trades.
"""

from modules.jkj_daily_zerodha_auth import authenticate_today
from modules.nifty_option_v21_2_candidate_preparation import (
    prepare_nifty_candidates,
)
from modules.nifty_option_v21_2_15_unified_observation import (
    capture_unified_observation_session,
)
from modules.nifty_option_v21_2_15_momentum_bridge import (
    _build_direction_result,
    _build_combined_interpretation,
)
from modules.nifty_option_momentum_sequence import (
    evaluate_momentum_sequence,
)
from modules.nifty_option_momentum_evidence import (
    evaluate_momentum_evidence,
)
from modules.nifty_option_momentum_confirmation import (
    evaluate_momentum_confirmation,
)
from modules.nifty_option_v21_2_16_decision_entry import (
    evaluate_unified_decision_entry,
)


def show(label, value):
    print(f"{label}: {value}")


def main():
    print("=" * 76)
    print("JKJ V21.2.16 SAME-SESSION EVIDENCE CHAIN DIAGNOSTIC")
    print("=" * 76)

    preparation = prepare_nifty_candidates(
        contracts_per_side=2
    )

    if preparation.get("Status") != "CANDIDATES_READY":
        print("CANDIDATE PREPARATION FAILED")
        print(preparation)
        return

    candidates = preparation.get("All Candidates", [])
    print("Candidates:", len(candidates))

    session = authenticate_today()

    if session.get("Status") not in {
        "SESSION_REUSED",
        "AUTHENTICATED_AND_SAVED",
    }:
        print("ZERODHA AUTHENTICATION FAILED")
        print(session)
        return

    kite = session.get("Kite")

    if kite is None:
        print("KITE SESSION UNAVAILABLE")
        return

    show("Zerodha Session", session.get("Status"))

    print()
    print("Capturing ONE observation session...")
    print("Observations per contract: 4")
    print("Interval seconds: 10")

    unified = capture_unified_observation_session(
        kite,
        candidates,
        observation_count=4,
        interval_seconds=10,
    )

    show("Observation Status", unified.get("Status"))

    if unified.get("Status") != "UNIFIED_OBSERVATION_COMPLETE":
        print("OBSERVATION SESSION FAILED")
        print(unified)
        return

    histories = unified.get("Observations By Contract", {})

    print("Session Timestamp:", unified.get("Session Timestamp"))
    print("Contract Count:", len(histories))
    print("Observation Count:", unified.get("Observation Count"))
    print("Live Order:", False)
    print("Paper Trade:", False)

    print()
    print("=" * 76)
    print("PER-CONTRACT EVIDENCE")
    print("=" * 76)

    for identity, observations in histories.items():
        print()
        print("-" * 76)
        print("CONTRACT:", identity[0])
        print("UNDERLYING:", identity[1])
        print("EXPIRY:", identity[2])
        print("STRIKE:", identity[3])
        print("OPTION TYPE:", identity[4])
        print("-" * 76)

        if not isinstance(observations, list):
            print("INVALID OBSERVATION HISTORY")
            continue

        print()
        print("RAW OBSERVATIONS")

        for index, observation in enumerate(observations, start=1):
            print(
                f"  Observation {index}: "
                f"Time={observation.get('Timestamp')} | "
                f"Option Price={observation.get('Current Price')} | "
                f"NIFTY Spot={observation.get('NIFTY Spot Price')} | "
                f"Volume={observation.get('Volume')} | "
                f"OI={observation.get('Open Interest')} | "
                f"Status={observation.get('Status')}"
            )

        direction_results = []
        combined_results = []

        print()
        print("V12.4 / V12.5 MOVEMENT INTERVALS")

        for index in range(1, len(observations)):
            previous = observations[index - 1]
            current = observations[index]

            direction = _build_direction_result(
                previous,
                current,
            )
            combined = _build_combined_interpretation(
                previous,
                current,
            )

            # Preserve every interval, including invalid ones.
            direction_results.append(direction)
            combined_results.append(combined)

            print(f"  Interval {index}:")
            print(
                "    Option Price:",
                previous.get("Current Price"),
                "->",
                current.get("Current Price"),
            )
            print(
                "    Option Change:",
                direction.get("Option Price Change"),
            )
            print(
                "    Option Direction:",
                direction.get("Option Direction"),
            )
            print(
                "    NIFTY Spot Change:",
                direction.get("NIFTY Spot Change"),
            )
            print(
                "    NIFTY Direction:",
                direction.get("NIFTY Direction"),
            )
            print(
                "    Direction Status:",
                direction.get("Status"),
            )
            print(
                "    Combined Status:",
                combined.get("Status"),
            )

            if combined.get("Status") == "INTERPRETED":
                print(
                    "    Volume Behaviour:",
                    combined.get("Volume Behaviour"),
                )
                print(
                    "    Open Interest Behaviour:",
                    combined.get("Open Interest Behaviour"),
                )
                print(
                    "    Movement Relationship:",
                    combined.get("Movement Relationship"),
                )
            else:
                print(
                    "    Combined Reason:",
                    combined.get("Reason"),
                )

        print()
        print("V12.6 PERSISTENCE")

        sequence = evaluate_momentum_sequence(
            direction_results
        )

        print("  Status:", sequence.get("Status"))
        print("  Direction Sequence:", sequence.get("Direction Sequence"))
        print("  Persistence Status:", sequence.get("Persistence Status"))
        print("  Reason:", sequence.get("Reason"))

        print()
        print("V12.6 LATEST INTERVAL EVIDENCE")

        latest = combined_results[-1] if combined_results else None

        if not isinstance(latest, dict) or latest.get("Status") != "INTERPRETED":
            print("  Latest combined interpretation unavailable.")
            print("  Earlier intervals will not substitute for latest.")
            continue

        evidence = evaluate_momentum_evidence(latest)

        print("  Evidence Status:", evidence.get("Status"))
        print("  Option Direction:", evidence.get("Option Direction"))
        print("  Price Movement Evidence:", evidence.get("Price Movement Evidence"))
        print("  NIFTY Movement Evidence:", evidence.get("NIFTY Movement Evidence"))
        print("  Volume Evidence:", evidence.get("Volume Evidence"))
        print("  Open Interest Evidence:", evidence.get("Open Interest Evidence"))
        print("  Movement Relationship:", evidence.get("Movement Relationship"))

        confirmation = evaluate_momentum_confirmation(
            evidence,
            sequence,
        )

        print()
        print("V12.6 MOMENTUM CONFIRMATION")
        print("  Status:", confirmation.get("Status"))
        print("  Persistence:", confirmation.get("Persistence Status"))
        print("  Option Direction:", confirmation.get("Option Direction"))
        print("  Confirmation:", confirmation.get("Momentum Confirmation"))
        print("  Reason:", confirmation.get("Reason"))

    print()
    print("=" * 76)
    print("V21.2.16 DECISION + ENTRY — SAME OBSERVATION SESSION")
    print("=" * 76)

    decision = evaluate_unified_decision_entry(unified)

    print("Status:", decision.get("Status"))
    print("Contract Count:", decision.get("Contract Count"))
    print("Live Order:", decision.get("Live Order"))
    print("Paper Trade:", decision.get("Paper Trade"))

    for item in decision.get("Results", []):
        print()
        print("Trading Symbol:", item.get("Trading Symbol"))
        print("Status:", item.get("Status"))
        print("Stage:", item.get("Stage"))
        print("Reason:", item.get("Reason"))
        print("Option Direction:", item.get("Option Direction"))
        print("Momentum Confirmation:", item.get("Momentum Confirmation"))
        print("Market Context:", item.get("Market Context"))
        print("Momentum Context:", item.get("Momentum Context"))
        print("Opportunity:", item.get("Opportunity Classification"))
        print("Opportunity Strength:", item.get("Opportunity Strength"))
        print("Risk:", item.get("Risk Classification"))
        print("Trade Quality:", item.get("Trade Quality"))
        print("Entry Qualification:", item.get("Entry Qualification"))

        if item.get("Status") == "REJECTED":
            print("Rejection Evidence:")
            print(" ", item.get("Context_Evidence"))
            print(" ", item.get("Entry_Qualification"))

    print()
    print("=" * 76)
    print("DIAGNOSTIC COMPLETE")
    print("New Market Observations after initial session: False")
    print("Live Order: False")
    print("Paper Trade: False")
    print("=" * 76)


if __name__ == "__main__":
    main()
