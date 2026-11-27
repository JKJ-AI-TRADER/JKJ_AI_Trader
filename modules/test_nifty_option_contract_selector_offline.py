"""Offline unit tests for NIFTY option contract selection."""

import unittest
from datetime import date

from modules.nifty_option_contract_selector import select_nearby_contracts


EXPIRY = date(2026, 10, 29)


def make_contract(symbol, token, option_type, strike=23000):
    return {
        "tradingsymbol": symbol,
        "instrument_token": token,
        "name": "NIFTY",
        "expiry": EXPIRY,
        "strike": strike,
        "instrument_type": option_type,
    }


def sample_instruments():
    return [
        make_contract("NIFTY26OCT23000CE", 101, "CE", 23000),
        make_contract("NIFTY26OCT23000PE", 102, "PE", 23000),
        make_contract("NIFTY26OCT22900CE", 103, "CE", 22900),
        make_contract("NIFTY26OCT23100PE", 104, "PE", 23100),
    ]


class ContractSelectorOfflineTests(unittest.TestCase):
    def test_selects_nearest_call_and_put(self):
        result = select_nearby_contracts(
            sample_instruments(), 23000.0, EXPIRY, 1
        )
        self.assertEqual(result["Status"], "SELECTED")
        self.assertEqual(len(result["Contracts"]), 2)
        self.assertEqual(
            {item["instrument_type"] for item in result["Contracts"]},
            {"CE", "PE"},
        )

    def test_rejects_nan_spot(self):
        result = select_nearby_contracts(
            sample_instruments(), float("nan"), EXPIRY, 1
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_infinite_spot(self):
        result = select_nearby_contracts(
            sample_instruments(), float("inf"), EXPIRY, 1
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_boolean_contract_count(self):
        result = select_nearby_contracts(
            sample_instruments(), 23000.0, EXPIRY, True
        )
        self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_nan_strike(self):
        instruments = [
            make_contract("TESTCE", 101, "CE", float("nan")),
            make_contract("TESTPE", 102, "PE", 23000),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_infinite_strike(self):
        instruments = [
            make_contract("TESTCE", 101, "CE", float("inf")),
            make_contract("TESTPE", 102, "PE", 23000),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertEqual(result["Status"], "REJECTED")

    def test_missing_put_side_is_not_a_complete_selection(self):
        instruments = [make_contract("TESTCE", 101, "CE")]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertNotEqual(result["Status"], "SELECTED")

    def test_duplicate_contract_identity_is_rejected(self):
        contract = make_contract("TESTCE", 101, "CE")
        instruments = [
            contract,
            dict(contract),
            make_contract("TESTPE", 102, "PE"),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertEqual(result["Status"], "REJECTED")


    def test_rejects_insufficient_call_contracts(self):
        instruments = [
            make_contract("TESTCE", 101, "CE"),
            make_contract("TESTPE1", 102, "PE"),
            make_contract("TESTPE2", 103, "PE", 23100),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 2)
        self.assertNotEqual(result["Status"], "SELECTED")

    def test_rejects_insufficient_put_contracts(self):
        instruments = [
            make_contract("TESTCE1", 101, "CE"),
            make_contract("TESTCE2", 102, "CE", 23100),
            make_contract("TESTPE", 103, "PE"),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 2)
        self.assertNotEqual(result["Status"], "SELECTED")

    def test_rejects_missing_trading_symbol(self):
        instruments = [
            make_contract("", 101, "CE"),
            make_contract("TESTPE", 102, "PE"),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertEqual(result["Status"], "REJECTED")

    def test_rejects_invalid_instrument_token(self):
        instruments = [
            make_contract("TESTCE", True, "CE"),
            make_contract("TESTPE", 102, "PE"),
        ]
        result = select_nearby_contracts(instruments, 23000.0, EXPIRY, 1)
        self.assertEqual(result["Status"], "REJECTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
