import unittest

from modules.nifty_option_v21_2_22_d1_entry_bridge import build_entry_bridge
from modules.nifty_option_v21_2_22_d1_to_b1_authorization import (
    build_d1_authorized_b1_result as _build_d1_authorized_b1_result,
)

IDENTITY = {
    "Trading Symbol": "NIFTY26NOV25000CE",
    "Underlying": "NIFTY",
    "Exchange": "NFO",
    "Instrument Token": 123456,
    "Expiry": "2026-11-26",
    "Strike": 25000,
    "Option Type": "CE",
}
FIELDS = tuple(IDENTITY)


def candidate(overrides=None, remove_field=None):
    item = dict(IDENTITY)
    item.update({
        "Lifecycle": "MATURE",
        "Qualification": "QUALIFIED",
        "V12.6 Persistence": 4,
        "V12.6 Direction": "UP",
        "V12.6 Confirmation": True,
        "Overall Movement %": 30.0,
        "Latest Movement %": 8.0,
    })
    if overrides:
        item.update(overrides)
    if remove_field:
        item.pop(remove_field, None)
    return item


def make_d1(overrides=None, remove_field=None):
    return build_entry_bridge({
        "Status": "FINAL_EVIDENCE_GATE_COMPLETE",
        "Accepted Candidates": [candidate(overrides, remove_field)],
        "Rejected Candidates": [],
    }, session_date="2026-11-25")


def make_b1(overrides=None, remove_field=None):
    return {
        "Status": "CANDIDATE_QUALIFICATION_COMPLETE",
        "Qualified Candidates": [candidate(overrides, remove_field)],
        "Candidates": {},
        "Selection Source": "Offline identity test",
    }


def authorize(b1, d1, session_date="2026-11-25"):
    return _build_d1_authorized_b1_result(
        b1, d1, session_date=session_date
    )


class TestD1IdentityOffline(unittest.TestCase):

    def test_entry_bridge_rejects_expired_contract(self):
        result = build_entry_bridge({
            "Status": "FINAL_EVIDENCE_GATE_COMPLETE",
            "Accepted Candidates": [candidate()],
            "Rejected Candidates": [],
        }, session_date="2026-11-27")
        self.assertEqual(result["Accepted Candidate Count"], 0)
        self.assertEqual(result["Rejected Candidate Count"], 1)
        self.assertIn(
            "Expired contract",
            result["Rejected Candidates"][0]["Reason"],
        )

    def test_entry_bridge_accepts_contract_on_expiry_date(self):
        result = build_entry_bridge({
            "Status": "FINAL_EVIDENCE_GATE_COMPLETE",
            "Accepted Candidates": [candidate()],
            "Rejected Candidates": [],
        }, session_date="2026-11-26")
        self.assertEqual(result["Accepted Candidate Count"], 1)

    def test_entry_bridge_rejects_malformed_expiry(self):
        for expiry in ("2026-13-40", "26-11-2026", "20261126", ""):
            with self.subTest(expiry=expiry):
                result = build_entry_bridge({
                    "Status": "FINAL_EVIDENCE_GATE_COMPLETE",
                    "Accepted Candidates": [candidate({"Expiry": expiry})],
                    "Rejected Candidates": [],
                }, session_date="2026-11-25")
                self.assertEqual(result["Accepted Candidate Count"], 0)

    def test_entry_bridge_preserves_all_seven_identity_fields(self):
        result = make_d1()
        self.assertEqual(result["Accepted Candidate Count"], 1)
        forwarded = result["Accepted Candidates"][0]
        for field in FIELDS:
            self.assertEqual(forwarded[field], IDENTITY[field])

    def test_entry_bridge_rejects_each_missing_identity_field(self):
        for field in FIELDS:
            with self.subTest(field=field):
                result = make_d1(remove_field=field)
                self.assertEqual(result["Accepted Candidate Count"], 0)
                self.assertEqual(result["Rejected Candidate Count"], 1)

    def test_entry_bridge_rejects_invalid_instrument_tokens(self):
        for token in (None, 0, -1, True, "123456"):
            with self.subTest(token=token):
                result = make_d1({"Instrument Token": token})
                self.assertEqual(result["Accepted Candidate Count"], 0)

    def test_authorization_rejects_expired_d1_contract(self):
        stale_d1 = {
            "Status": "EVIDENCE_GATED_ENTRY_BRIDGE_COMPLETE",
            "Accepted Candidates": [candidate()],
        }
        result = authorize(
            make_b1(), stale_d1, session_date="2026-11-27"
        )
        self.assertEqual(result["Authorized Candidate Count"], 0)
        self.assertEqual(result["D1 Invalid Identity Candidate Count"], 1)
        self.assertIn(
            "Expired contract",
            result["Rejected D1 Identity Candidates"][0]["Reason"],
        )

    def test_authorization_rejects_expired_b1_contract(self):
        result = authorize(
            make_b1(), make_d1(), session_date="2026-11-27"
        )
        self.assertEqual(result["Authorized Candidate Count"], 0)
        self.assertEqual(result["Rejected By D1 Count"], 1)
        self.assertIn(
            "Expired contract",
            result["Rejected By D1 Candidates"][0]["Reason"],
        )

    def test_authorization_accepts_contract_on_expiry_date(self):
        result = authorize(
            make_b1(), make_d1(), session_date="2026-11-26"
        )
        self.assertEqual(result["Authorized Candidate Count"], 1)

    def test_authorization_rejects_malformed_expiry(self):
        for expiry in ("2026-13-40", "26-11-2026", "20261126", ""):
            with self.subTest(expiry=expiry):
                invalid_d1 = {
                    "Status": "EVIDENCE_GATED_ENTRY_BRIDGE_COMPLETE",
                    "Accepted Candidates": [candidate({"Expiry": expiry})],
                }
                result = authorize(make_b1(), invalid_d1)
                self.assertEqual(result["Authorized Candidate Count"], 0)
                self.assertEqual(
                    result["D1 Invalid Identity Candidate Count"], 1
                )

    def test_authorization_accepts_exact_complete_identity(self):
        result = authorize(make_b1(), make_d1())
        self.assertEqual(result["Authorized Candidate Count"], 1)
        self.assertEqual(result["D1 Accepted Candidate Count"], 1)

    def test_authorization_rejects_each_identity_mismatch(self):
        wrong = {
            "Trading Symbol": "NIFTY26NOV25100CE",
            "Underlying": "BANKNIFTY",
            "Exchange": "BFO",
            "Instrument Token": 654321,
            "Expiry": "2026-12-03",
            "Strike": 25100,
            "Option Type": "PE",
        }
        for field, value in wrong.items():
            with self.subTest(field=field):
                result = authorize(
                    make_b1({field: value}), make_d1()
                )
                self.assertEqual(result["Authorized Candidate Count"], 0)
                self.assertEqual(result["Rejected By D1 Count"], 1)

    def test_authorization_rejects_each_missing_b1_identity_field(self):
        for field in FIELDS:
            with self.subTest(field=field):
                result = authorize(
                    make_b1(remove_field=field), make_d1()
                )
                self.assertEqual(result["Authorized Candidate Count"], 0)

    def test_authorization_rejects_each_missing_d1_identity_field(self):
        for field in FIELDS:
            with self.subTest(field=field):
                invalid_d1 = {
                    "Status": "EVIDENCE_GATED_ENTRY_BRIDGE_COMPLETE",
                    "Accepted Candidates": [candidate(remove_field=field)],
                }
                result = authorize(make_b1(), invalid_d1)
                self.assertEqual(result["Authorized Candidate Count"], 0)
                self.assertEqual(
                    result["D1 Invalid Identity Candidate Count"], 1
                )

    def test_authorization_rejects_invalid_b1_instrument_tokens(self):
        for token in (None, 0, -1, True, "123456"):
            with self.subTest(token=token):
                result = authorize(
                    make_b1({"Instrument Token": token}), make_d1()
                )
                self.assertEqual(result["Authorized Candidate Count"], 0)

    def test_execution_flags_remain_disabled(self):
        bridge = make_d1()
        authorized = authorize(make_b1(), bridge)
        self.assertIs(bridge["Live Order"], False)
        self.assertIs(bridge["Paper Trade"], False)
        self.assertIs(authorized["Live Order"], False)
        self.assertIs(authorized["Paper Trade"], False)


if __name__ == "__main__":
    unittest.main()
