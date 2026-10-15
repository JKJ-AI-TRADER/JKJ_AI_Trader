import unittest

from modules.nifty_option_v21_2_18_early_surge_scanner import _ltp_batch


class FakeKite:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def ltp(self, symbols):
        self.calls.append(symbols)
        return self.response


class LtpBatchValidationTests(unittest.TestCase):
    def test_keeps_valid_positive_prices(self):
        kite = FakeKite({
            "NFO:NIFTY26OCT25000CE": {"last_price": 125.5},
            "NFO:NIFTY26OCT25000PE": {"last_price": 80},
        })

        result = _ltp_batch(kite, [
            {"tradingsymbol": "NIFTY26OCT25000CE"},
            {"tradingsymbol": "NIFTY26OCT25000PE"},
        ])

        self.assertEqual(result, {
            "NFO:NIFTY26OCT25000CE": 125.5,
            "NFO:NIFTY26OCT25000PE": 80.0,
        })
        self.assertEqual(len(kite.calls), 1)

    def test_skips_invalid_prices_and_preserves_valid_quote(self):
        kite = FakeKite({
            "NFO:VALID": {"last_price": 10.5},
            "NFO:NAN": {"last_price": float("nan")},
            "NFO:POS_INF": {"last_price": float("inf")},
            "NFO:NEG_INF": {"last_price": float("-inf")},
            "NFO:ZERO": {"last_price": 0},
            "NFO:NEGATIVE": {"last_price": -1},
            "NFO:BOOLEAN": {"last_price": True},
            "NFO:STRING": {"last_price": "12.5"},
            "NFO:NONE": {"last_price": None},
            "NFO:MALFORMED": None,
        })

        result = _ltp_batch(kite, [{"tradingsymbol": "VALID"}])

        self.assertEqual(result, {"NFO:VALID": 10.5})

    def test_non_dictionary_response_returns_empty_result(self):
        kite = FakeKite(["unexpected response"])

        result = _ltp_batch(kite, [{"tradingsymbol": "VALID"}])

        self.assertEqual(result, {})

    def test_empty_instrument_list_does_not_call_kite(self):
        kite = FakeKite({})

        result = _ltp_batch(kite, [])

        self.assertEqual(result, {})
        self.assertEqual(kite.calls, [])


if __name__ == "__main__":
    unittest.main()
