"""
JKJ AI Trader
V21.2.15 — Unified Observation → Momentum Bridge

Purpose:
    Process the ONE observation session captured by V21.2.15
    through the existing V12.4, V12.5 and V12.6 architecture.

Important:
    This module DOES NOT capture new market observations.

Architecture:

    V21.2.15 Unified Observation
              ↓
        V12.4 Movement
              ↓
        V12.5 Interpretation
              ↓
        V12.6 Momentum
              ↓
        V21.2.10-compatible result

Safety:
    NO LIVE ORDERS
    NO PAPER TRADE
"""

from modules.nifty_option_v21_2_momentum_confirmation import (
    _identity_key,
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
from modules.nifty_option_v21_2_movement_quality import (
    evaluate_movement_quality,
)

from modules.nifty_option_contract_identity import (
    validate_observation_history,
)

from modules.jkj_multi_index_config import (
    is_supported_underlying,
)

from modules.nifty_option_multi_index_movement_analyzer import (
    analyze_multi_index_option_movement,
)

from modules.nifty_option_multi_index_interpretation import (
    interpret_multi_index_movement_direction,
    interpret_multi_index_movement_relationship,
    interpret_multi_index_volume_oi_behavior,
    combine_multi_index_movement_interpretation,
    evaluate_multi_index_momentum_evidence,
    evaluate_multi_index_momentum_confirmation,
)


def _evaluate_multi_index_interval(previous_observation, current_observation):
    movement = analyze_multi_index_option_movement(
        previous_observation, current_observation
    )
    direction = interpret_multi_index_movement_direction(movement)
    volume_oi = interpret_multi_index_volume_oi_behavior(movement)
    relationship = interpret_multi_index_movement_relationship(direction)
    combined = combine_multi_index_movement_interpretation(
        direction, volume_oi, relationship
    )
    return movement, direction, combined


def evaluate_unified_observation_momentum(
    unified_observation_result,
):
    """
    Evaluate an already-captured V21.2.15 observation session.

    No new Zerodha observations are captured.
    """

    if not isinstance(unified_observation_result, dict):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Unified observation result must "
                "be a dictionary"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    if unified_observation_result.get("Status") != (
        "UNIFIED_OBSERVATION_COMPLETE"
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Unified observation session is "
                "not complete"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    observation_count = unified_observation_result.get(
        "Observation Count"
    )

    if not isinstance(observation_count, int):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Observation Count must be an integer"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    if observation_count < 4:
        return {
            "Status": "REJECTED",
            "Reason": (
                "At least 4 observations are required "
                "for V12.6 momentum evaluation"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    observations_by_contract = (
        unified_observation_result.get(
            "Observations By Contract"
        )
    )

    if not isinstance(
        observations_by_contract,
        dict,
    ):
        return {
            "Status": "REJECTED",
            "Reason": (
                "Observations By Contract must "
                "be a dictionary"
            ),
            "Live Order": False,
            "Paper Trade": False,
        }

    results = []

    # ---------------------------------------------------------
    # Process each contract using the EXISTING V21.2.10 logic
    # ---------------------------------------------------------

    for identity, observations in (
        observations_by_contract.items()
    ):

        if not isinstance(observations, list):
            results.append({
                "Trading Symbol": identity[0],
                "Underlying": identity[1],
                "Expiry": identity[2],
                "Strike": identity[3],
                "Option Type": identity[4],
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "Contract observation history "
                    "is not a list"
                ),
                "Live Order": False,
                "Paper Trade": False,
            })
            continue

        base_identity = {
            "Trading Symbol": identity[0],
            "Underlying": identity[1],
            "Expiry": identity[2],
            "Strike": identity[3],
            "Option Type": identity[4],
        }

        validated_identity, identity_error = (
            validate_observation_history(
                base_identity,
                observations,
            )
        )

        if identity_error:
            results.append({
                **base_identity,
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "Seven-field contract identity validation failed: "
                    + identity_error
                ),
                "Live Order": False,
                "Paper Trade": False,
            })
            continue

        result_identity = {
            **base_identity,
            "Exchange": validated_identity[2],
            "Instrument Token": validated_identity[3],
        }

        if not is_supported_underlying(
            str(result_identity.get("Underlying", "")).strip().upper()
        ):
            results.append({
                **result_identity,
                "Status": "NOT_EVALUATED",
                "Reason": "Underlying is not an approved JKJ index.",
                "Live Order": False,
                "Paper Trade": False,
            })
            continue

        if len(observations) < 4:
            results.append({
                **result_identity,
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "Contract has fewer than "
                    "4 observations"
                ),
                "Live Order": False,
                "Paper Trade": False,
            })
            continue

        # -----------------------------------------------------
        # V21.2 Movement Quality
        # -----------------------------------------------------
        #
        # This is diagnostic/qualification evidence only.
        # It does not modify V12.4, V12.5, V12.6, D, or D.1.
        movement_quality = evaluate_movement_quality(
            observations
        )

        movement_results = []
        direction_results = []
        combined_results = []

        # -----------------------------------------------------
        # V12.4 → V12.5
        # -----------------------------------------------------

        for index in range(1, len(observations)):

            previous_observation = observations[
                index - 1
            ]

            current_observation = observations[
                index
            ]

            underlying = str(
                result_identity.get("Underlying", "")
            ).strip().upper()

            if underlying == "NIFTY":
                movement_result = None
                direction_result = _build_direction_result(
                    previous_observation,
                    current_observation,
                )
                combined_result = _build_combined_interpretation(
                    previous_observation,
                    current_observation,
                )
            else:
                movement_result, direction_result, combined_result = (
                    _evaluate_multi_index_interval(
                        previous_observation,
                        current_observation,
                    )
                )

            # Preserve every interval, including rejected intervals.
            # Invalid intervals must never be skipped.
            movement_results.append(movement_result)
            direction_results.append(direction_result)
            combined_results.append(combined_result)

        interval_diagnostics = [
            {
                "Interval": interval_index,
                "Previous Timestamp": observations[interval_index - 1].get(
                    "Timestamp",
                    observations[interval_index - 1].get(
                        "Observation Timestamp"
                    ),
                ),
                "Current Timestamp": observations[interval_index].get(
                    "Timestamp",
                    observations[interval_index].get(
                        "Observation Timestamp"
                    ),
                ),
                "Movement Result": movement_results[interval_index - 1],
                "Direction Result": direction_result,
                "Combined Result": combined_results[interval_index - 1],
            }
            for interval_index, direction_result
            in enumerate(direction_results, start=1)
        ]

        # -----------------------------------------------------
        # V12.6 Momentum
        # -----------------------------------------------------

        if not direction_results:

            results.append({
                **result_identity,
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "No valid direction results"
                ),
                "Movement Quality": movement_quality,
                "Live Order": False,
                "Paper Trade": False,
            })

            continue

        momentum_sequence = (
            evaluate_momentum_sequence(
                direction_results
            )
        )

        # A rejected direction interval breaks the continuous
        # sequence. Never calculate persistence by skipping it.
        if momentum_sequence.get("Status") not in {
            "PERSISTENT",
            "NOT_PERSISTENT",
        }:

            results.append({
                **result_identity,
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "V12.6 sequence contains an invalid "
                    "movement interval; persistence cannot "
                    "be established across the gap."
                ),
                "Movement Quality": movement_quality,
                "Momentum Sequence": momentum_sequence,
                "Interval Diagnostics": interval_diagnostics,
                "Live Order": False,
                "Paper Trade": False,
            })

            continue

        # combined_results preserves interval positions.
        # Only the actual latest interval may supply confirmation.
        latest_combined = (
            combined_results[-1]
            if combined_results
            else None
        )

        if (
            not isinstance(latest_combined, dict)
            or latest_combined.get("Status") != "INTERPRETED"
        ):

            results.append({
                **result_identity,
                "Status": "NOT_EVALUATED",
                "Reason": (
                    "Latest observation interval has no valid "
                    "combined interpretation; earlier evidence "
                    "cannot be substituted."
                ),
                "Movement Quality": movement_quality,
                "Momentum Sequence": momentum_sequence,
                "Latest Combined Interpretation": latest_combined,
                "Interval Diagnostics": interval_diagnostics,
                "Live Order": False,
                "Paper Trade": False,
            })

            continue

        underlying = str(
            result_identity.get("Underlying", "")
        ).strip().upper()

        if underlying == "NIFTY":
            momentum_evidence = evaluate_momentum_evidence(
                latest_combined
            )
            momentum_confirmation = evaluate_momentum_confirmation(
                momentum_evidence,
                momentum_sequence,
            )
        else:
            momentum_evidence = evaluate_multi_index_momentum_evidence(
                latest_combined
            )
            momentum_confirmation = evaluate_multi_index_momentum_confirmation(
                momentum_evidence,
                momentum_sequence,
            )

        results.append({
            **result_identity,

            "Observation Count": len(
                observations
            ),

            "Movement Intervals": len(
                direction_results
            ),

            "Latest Combined Interpretation": (
                latest_combined
            ),

            "Movement Quality": movement_quality,

            "Momentum Evidence": (
                momentum_evidence
            ),

            "Momentum Sequence": (
                momentum_sequence
            ),

            "Interval Diagnostics": interval_diagnostics,

            "Momentum Confirmation": (
                momentum_confirmation
            ),

            "Status": momentum_confirmation.get(
                "Momentum Confirmation",
                "NOT_CONFIRMED",
            ),

            "Live Order": False,
            "Paper Trade": False,
        })

    return {
        "Status": "UNIFIED_MOMENTUM_COMPLETE",

        "Observation Count": observation_count,

        "Movement Intervals": (
            observation_count - 1
        ),

        "Contract Count": len(results),

        "Results": results,

        "Source": (
            "V21.2.15 Unified Observation Session"
        ),

        "New Market Observations": False,

        "Live Order": False,
        "Paper Trade": False,
    }