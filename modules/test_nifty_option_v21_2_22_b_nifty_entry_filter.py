import unittest
from datetime import date

from modules.nifty_option_v21_2_22_b_nifty_entry_filter import (
    filter_nifty_entry_candidates,
)


def contract(symbol, underlying, exchange, token, strike, rank):
    return {
        "Trading Symbol": symbol,
        "Underlying": underlying,
        "Exchange": exchange,
        "Instrument Token": token,
        "Expiry": date(2026, 11, 26),
        "Strike": strike,
        "Option Type": "CE",
        "Category": "CURRENT_DEVELOPING",
        "Selection Rank": rank,
        "Ranking Score": 90.0 - rank,
        "Live Order": False,
        "Paper Trade": False,
    }


def scenario():
    nifty = contract("NIFTY_A_CE", "NIFTY", "NFO", 101, 25000, 1)
    banknifty = contract(
        "BANKNIFTY_A_CE", "BANKNIFTY", "NFO", 301, 58000, 2
    )
    finnifty = contract(
        "FINNIFTY_A_CE", "FINNIFTY", "NFO", 401, 27000, 3
    )
    sensex = contract("SENSEX_A_CE", "SENSEX", "BFO", 201, 83000, 4)

    refresh = {
        "Status": "DEVELOPING_CANDIDATE_REFRESH_V2_COMPLETE",
        "Candidates": [nifty, banknifty, finnifty, sensex],
        "Candidate Count": 4,
        "Live Order": False,
        "Paper Trade": False,
    }

    qualification = {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Qualified Candidates": [
            dict(nifty),
            dict(banknifty),
            dict(finnifty),
            dict(sensex),
        ],
        "Live Order": False,
        "Paper Trade": False,
    }

    return refresh, qualification


class NiftyEntryFilterTests(unittest.TestCase):

    def test_accepts_only_nifty_and_excludes_other_approved_indexes(self):
        refresh, qualification = scenario()

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(result["Status"], "NIFTY_ENTRY_FILTER_COMPLETE")
        self.assertEqual(result["Original Candidate Count"], 4)
        self.assertEqual(result["NIFTY Candidate Count"], 1)
        self.assertEqual(result["Excluded Other-Index Count"], 3)
        self.assertEqual(result["Rejected Candidate Count"], 0)

        self.assertEqual(
            [item["Trading Symbol"] for item in result["NIFTY Candidates"]],
            ["NIFTY_A_CE"],
        )

        self.assertEqual(
            {
                item["Trading Symbol"]
                for item in result["Excluded Candidates"]
            },
            {"BANKNIFTY_A_CE", "FINNIFTY_A_CE", "SENSEX_A_CE"},
        )

    def test_preserves_order_scores_and_original_inputs(self):
        refresh, qualification = scenario()

        original_refresh = {
            "Candidates": [dict(item) for item in refresh["Candidates"]]
        }

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        accepted = result["NIFTY Candidates"]

        self.assertEqual(
            [item["Selection Rank"] for item in accepted],
            [1],
        )

        self.assertEqual(
            [item["Ranking Score"] for item in accepted],
            [89.0],
        )

        self.assertEqual(
            refresh["Candidates"],
            original_refresh["Candidates"],
        )

        self.assertEqual(
            refresh["Candidate Count"],
            4,
        )

    def test_rejects_seven_field_identity_mismatch(self):
        refresh, qualification = scenario()

        refresh["Candidates"][0]["Instrument Token"] = 999

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(result["NIFTY Candidate Count"], 0)
        self.assertEqual(result["Excluded Other-Index Count"], 3)
        self.assertEqual(result["Rejected Candidate Count"], 1)
        self.assertEqual(result["NIFTY Candidates"], [])

    def test_rejects_missing_identity(self):
        refresh, qualification = scenario()

        del refresh["Candidates"][0]["Instrument Token"]

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(result["NIFTY Candidate Count"], 0)
        self.assertEqual(result["Excluded Other-Index Count"], 3)
        self.assertEqual(result["Rejected Candidate Count"], 1)

    def test_rejects_wrong_exchange(self):
        refresh, qualification = scenario()

        wrong_exchange = contract(
            "FINNIFTY_WRONG_EXCHANGE",
            "FINNIFTY",
            "BFO",
            501,
            27000,
            5,
        )

        refresh["Candidates"].append(wrong_exchange)
        qualification["Qualified Candidates"].append(
            dict(wrong_exchange)
        )

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(result["NIFTY Candidate Count"], 1)
        self.assertEqual(result["Excluded Other-Index Count"], 4)

        excluded_symbols = [
            item["Trading Symbol"]
            for item in result["Excluded Candidates"]
        ]

        self.assertIn(
            "FINNIFTY_WRONG_EXCHANGE",
            excluded_symbols,
        )

    def test_rejects_unsupported_underlying(self):
        refresh, qualification = scenario()

        unsupported = contract(
            "MIDCPNIFTY_A_CE",
            "MIDCPNIFTY",
            "NFO",
            601,
            13000,
            5,
        )

        refresh["Candidates"].append(unsupported)
        qualification["Qualified Candidates"].append(
            dict(unsupported)
        )

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(result["NIFTY Candidate Count"], 1)
        self.assertEqual(result["Excluded Other-Index Count"], 4)

        unsupported_records = [
            item
            for item in result["Excluded Candidates"]
            if item.get("Trading Symbol") == "MIDCPNIFTY_A_CE"
        ]
        self.assertEqual(len(unsupported_records), 1)
        self.assertEqual(
            unsupported_records[0]["Underlying"],
            "MIDCPNIFTY",
        )

    def test_rejects_duplicate_qualified_identity(self):
        refresh, qualification = scenario()

        qualification["Qualified Candidates"].append(
            dict(qualification["Qualified Candidates"][0])
        )

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(
            result["Status"],
            "NIFTY_ENTRY_FILTER_REJECTED",
        )

        self.assertEqual(
            result["NIFTY Candidates"],
            [],
        )

    def test_rejects_unsafe_input_flags(self):
        refresh, qualification = scenario()

        refresh["Paper Trade"] = True

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(
            result["Status"],
            "NIFTY_ENTRY_FILTER_REJECTED",
        )

    def test_rejects_unsafe_qualification_flags(self):
        refresh, qualification = scenario()

        qualification["Live Order"] = True

        result = filter_nifty_entry_candidates(
            refresh,
            qualification,
        )

        self.assertEqual(
            result["Status"],
            "NIFTY_ENTRY_FILTER_REJECTED",
        )


if __name__ == "__main__":
    unittest.main()
