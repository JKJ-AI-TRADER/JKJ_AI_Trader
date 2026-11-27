import unittest

from modules import nifty_option_v21_2_21_automated_engine as engine


class D1AuthorizationCountTests(unittest.TestCase):

    def test_zero_authorized_candidates_must_stop(self):
        result = engine._d1_authorization_count_status(0, 0)
        self.assertEqual(result, "NO_D1_AUTHORIZED_CANDIDATES")

    def test_authorized_count_mismatch_must_stop(self):
        result = engine._d1_authorization_count_status(1, 2)
        self.assertEqual(result, "D1_AUTHORIZATION_COUNT_MISMATCH")

    def test_matching_positive_counts_are_accepted(self):
        result = engine._d1_authorization_count_status(1, 1)
        self.assertEqual(result, "D1_AUTHORIZATION_COUNTS_MATCH")

    def test_safety_flags_remain_disabled(self):
        result = engine._safety_result("TEST_ONLY")
        self.assertFalse(result["Live Order"])
        self.assertFalse(result["Paper Trade"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
