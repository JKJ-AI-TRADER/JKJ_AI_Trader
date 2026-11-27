"""
JKJ AI Trader
V3 Contract Mapper Hardening Tests
"""

import unittest

from modules.intraday_option_contract_mapper import (
    map_option_contracts,
)


class TestContractMapperV3(unittest.TestCase):

    def setUp(self):
        self.candidate = {
            "Underlying": "NIFTY",
            "Expiry": "2030-01-01",
            "Strike": 25000,
            "Option Type": "CE",
            "Exchange": "NFO",
        }

        self.record = {
            "name": "NIFTY",
            "expiry": "2030-01-01",
            "strike": 25000,
            "instrument_type": "CE",
            "tradingsymbol": "NIFTY01JAN3025000CE",
            "instrument_token": 123456,
            "lot_size": 65,
            "exchange": "NFO",
        }

    def test_normalized_expiry(self):
        candidate = dict(self.candidate)
        candidate["Expiry"] = "01-01-2030"

        result = map_option_contracts(
            [candidate], [self.record]
        )

        self.assertEqual(result["Status"], "READY")

    def test_duplicate_broker_records(self):
        result = map_option_contracts(
            [self.candidate],
            [self.record, dict(self.record)]
        )

        self.assertEqual(result["Status"], "AMBIGUOUS")
        self.assertEqual(result["Matched Count"], 0)

    def test_duplicate_logical_candidate(self):
        result = map_option_contracts(
            [self.candidate, dict(self.candidate)],
            [self.record]
        )

        self.assertEqual(result["Status"], "PARTIAL MATCH")
        self.assertEqual(result["Matched Count"], 1)
        self.assertEqual(result["Unmatched Count"], 1)

    def test_invalid_expiry(self):
        candidate = dict(self.candidate)
        candidate["Expiry"] = "not-a-date"

        result = map_option_contracts(
            [candidate], [self.record]
        )

        self.assertEqual(result["Status"], "NO MATCH")
        self.assertEqual(result["Matched Count"], 0)

    def test_invalid_strike(self):
        candidate = dict(self.candidate)
        candidate["Strike"] = float("nan")

        result = map_option_contracts(
            [candidate], [self.record]
        )

        self.assertEqual(result["Status"], "NO MATCH")

    def test_invalid_token(self):
        record = dict(self.record)
        record["instrument_token"] = 0

        result = map_option_contracts(
            [self.candidate], [record]
        )

        self.assertEqual(result["Status"], "NO MATCH")

    def test_invalid_lot_size(self):
        record = dict(self.record)
        record["lot_size"] = 0

        result = map_option_contracts(
            [self.candidate], [record]
        )

        self.assertEqual(result["Status"], "NO MATCH")

    def test_wrong_index_rejected(self):
        candidate = dict(self.candidate)
        candidate["Underlying"] = "SENSEX"

        result = map_option_contracts(
            [candidate], [self.record]
        )

        self.assertEqual(result["Status"], "NO MATCH")

    def test_invalid_option_type(self):
        candidate = dict(self.candidate)
        candidate["Option Type"] = "XX"

        result = map_option_contracts(
            [candidate], [self.record]
        )

        self.assertEqual(result["Status"], "NO MATCH")


if __name__ == "__main__":
    unittest.main(verbosity=2)
