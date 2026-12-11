import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import patch

from modules.nifty_option_v21_2_23_multi_expiry_discovery import (
    run_multi_expiry_discovery,
)
from modules.nifty_option_v21_2_23_1_discovery_selector import (
    select_discovery_candidates,
)
from modules.nifty_option_v21_2_23_2_early_entry_observation import (
    observe_selected_candidates,
)
from modules.nifty_option_v21_2_23_3_underlying_confirmation import (
    evaluate_underlying_confirmation_gate,
)
from modules.nifty_option_v21_2_23_4_discovery_to_lifecycle_adapter import (
    adapt_discovery_to_lifecycle,
)


IDENTITY_FIELDS = (
    "Trading Symbol",
    "Underlying",
    "Exchange",
    "Instrument Token",
    "Expiry",
    "Strike",
    "Option Type",
)


class FakeDiscoveryKite:
    def __init__(self, expiry):
        self.expiry = expiry
        self.option_prices = [100.0, 102.0, 106.0]
        self.option_index = 0

    def instruments(self, exchange):
        assert exchange == "NFO"
        return [{
            "name": "NIFTY",
            "exchange": "NFO",
            "instrument_token": 987654,
            "tradingsymbol": "NIFTY_TEST_22000_CE",
            "expiry": self.expiry,
            "strike": 22000,
            "instrument_type": "CE",
        }]

    def ltp(self, instruments):
        if instruments == ["NSE:NIFTY 50"]:
            return {"NSE:NIFTY 50": {"last_price": 22000.0}}

        result = {}
        for instrument in instruments:
            price = self.option_prices[self.option_index]
            self.option_index += 1
            result[instrument] = {"last_price": price}
        return result


class FakeObservationKite:
    def __init__(self):
        self.nifty_index = 0
        self.option_index = 0
        self.nifty_prices = [
            22000.0, 22005.0, 22010.0, 22015.0, 22020.0
        ]
        self.option_prices = [106.0, 110.0, 116.0, 124.0]

    def ltp(self, instruments):
        price = self.nifty_prices[self.nifty_index]
        self.nifty_index += 1
        return {"NSE:NIFTY 50": {"last_price": price}}

    def quote(self, instruments):
        price = self.option_prices[self.option_index]
        self.option_index += 1
        return {
            "NFO:NIFTY_TEST_22000_CE": {
                "last_price": price,
                "volume": 1000,
                "oi": 5000,
            }
        }


class TestV21223PipelineIdentityIntegration(unittest.TestCase):

    def setUp(self):
        self.expiry = (
            datetime.now(ZoneInfo("Asia/Kolkata")).date()
            + timedelta(days=1)
        )

    def build_pipeline_selection(self):
        discovery_kite = FakeDiscoveryKite(self.expiry)

        discovery = run_multi_expiry_discovery(
            discovery_kite,
            expiry_count=1,
            strikes_each_side=0,
            batch_size=10,
            observation_count=3,
            interval_seconds=0,
        )

        self.assertEqual(
            discovery.get("Status"),
            "MULTI_EXPIRY_DISCOVERY_COMPLETE",
        )
        self.assertFalse(discovery.get("Live Order"))
        self.assertFalse(discovery.get("Paper Trade"))
        self.assertGreaterEqual(
            len(discovery.get("Developing Candidates", [])),
            1,
        )

        selection = select_discovery_candidates(
            discovery,
            max_selected=5,
        )

        self.assertEqual(
            selection.get("Status"),
            "DISCOVERY_CANDIDATE_SELECTION_COMPLETE",
        )
        self.assertGreaterEqual(
            len(selection.get("Selected Candidates", [])),
            1,
        )

        return discovery, selection

    def test_full_discovery_selector_observation_identity_handoff(self):
        discovery, selection = self.build_pipeline_selection()

        discovered = discovery["Developing Candidates"][0]
        selected = selection["Selected Candidates"][0]

        for field in IDENTITY_FIELDS:
            self.assertEqual(
                selected.get(field),
                discovered.get(field),
                f"Identity field changed during selector handoff: {field}",
            )

        observation_kite = FakeObservationKite()

        with patch(
            "modules.nifty_option_v21_2_23_2_early_entry_observation.load_today_baseline",
            return_value={
                "Baseline": [{
                    "Trading Symbol": "NIFTY_TEST_22000_CE",
                    "9:15 Price": 100.0,
                }]
            },
        ), patch("time.sleep"):
            observation = observe_selected_candidates(
                observation_kite,
                selection,
                observation_count=4,
                interval_seconds=0,
            )

        self.assertEqual(
            observation.get("Status"),
            "EARLY_ENTRY_OBSERVATION_COMPLETE",
        )
        self.assertEqual(
            observation.get("Observation Integrity"),
            "COMPLETE",
        )
        self.assertEqual(
            observation.get("Completed Observation Cycles"),
            4,
        )
        self.assertEqual(
            observation.get("Valid Candidate Observations"),
            4,
        )

        history = observation["Observation History"]
        self.assertEqual(len(history), 4)

        for cycle in history:
            self.assertEqual(len(cycle), 1)
            record = cycle[0]

            for field in IDENTITY_FIELDS:
                self.assertEqual(
                    record.get(field),
                    selected.get(field),
                    f"Identity field changed during observation: {field}",
                )

        self.assertFalse(observation.get("Live Order"))
        self.assertFalse(observation.get("Paper Trade"))

        # Stage 4: run the real underlying confirmation gate.
        confirmation = evaluate_underlying_confirmation_gate(
            observation
        )

        self.assertEqual(
            confirmation.get("Status"),
            "UNDERLYING_CONFIRMATION_GATE_COMPLETE",
        )
        self.assertEqual(
            confirmation.get("Confirmed Candidate Count"),
            1,
        )
        self.assertEqual(
            confirmation.get("Rejected Candidate Count"),
            0,
        )
        self.assertFalse(confirmation.get("Live Order"))
        self.assertFalse(confirmation.get("Paper Trade"))

        confirmed = confirmation["Confirmed Candidates"][0]

        self.assertEqual(
            confirmed.get("Underlying Confirmation"),
            "CONFIRMED",
        )
        self.assertEqual(
            confirmed.get("Entry Evaluation"),
            "PENDING_EVIDENCE",
        )

        for field in IDENTITY_FIELDS:
            self.assertEqual(
                confirmed.get(field),
                selected.get(field),
                f"Identity field changed during confirmation: {field}",
            )

        # Stage 5: pass the actual confirmation result into the adapter.
        lifecycle = adapt_discovery_to_lifecycle(
            observation,
            confirmation,
        )

        self.assertEqual(
            lifecycle.get("Status"),
            "DISCOVERY_TO_LIFECYCLE_ADAPTER_COMPLETE",
        )
        self.assertTrue(lifecycle.get("Confirmation Filter Applied"))
        self.assertEqual(lifecycle.get("Confirmed Symbol Count"), 1)
        self.assertEqual(lifecycle.get("Tracked Symbols"), 1)
        self.assertEqual(lifecycle.get("Observation Count"), 4)
        self.assertFalse(lifecycle.get("Live Order"))
        self.assertFalse(lifecycle.get("Paper Trade"))

        # Verify that all four original observations reach the store.
        stored = lifecycle["Observation Store"]
        self.assertEqual(set(stored), {selected["Trading Symbol"]})
        self.assertEqual(len(stored[selected["Trading Symbol"]]), 4)

        for record in stored[selected["Trading Symbol"]]:
            for field in IDENTITY_FIELDS:
                self.assertEqual(
                    record.get(field),
                    selected.get(field),
                    f"Identity field changed during lifecycle handoff: {field}",
                )

    def test_tampered_contract_identity_is_rejected_before_baseline_access(self):
        _, selection = self.build_pipeline_selection()
        tampered_selection = deepcopy(selection)

        tampered_selection["Selected Candidates"][0][
            "Instrument Token"
        ] = True

        with patch(
            "modules.nifty_option_v21_2_23_2_early_entry_observation.load_today_baseline",
            side_effect=AssertionError(
                "Baseline must not be accessed for invalid identity."
            ),
        ):
            result = observe_selected_candidates(
                None,
                tampered_selection,
                observation_count=2,
                interval_seconds=0,
            )

        self.assertEqual(
            result.get("Status"),
            "EARLY_ENTRY_OBSERVATION_REJECTED",
        )
        self.assertIn(
            "invalid broker contract identity",
            result.get("Reason", "").lower(),
        )
        self.assertFalse(result.get("Live Order"))
        self.assertFalse(result.get("Paper Trade"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
