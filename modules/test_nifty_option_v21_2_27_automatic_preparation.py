import unittest
from unittest.mock import patch
from modules import nifty_option_v21_2_21_automated_engine as engine

class NoAccessKite:
    def instruments(self, exchange):
        raise AssertionError("Unexpected Kite access")
    def quote(self, instruments):
        raise AssertionError("Unexpected quote access")

class V21227PreparationSafetyTests(unittest.TestCase):
    def test_paper_trade_disabled_blocks_preparation(self):
        with patch.object(engine, "PAPER_TRADE", False):
            with patch.object(engine, "register_trade_id") as register:
                result = engine._prepare_automatic_paper_trade(
                    {}, {}, NoAccessKite(), paper_trade_enabled=False
                )
        self.assertEqual(
            result["Status"],
            "AUTOMATIC_PAPER_PREPARATION_NOT_AUTHORIZED",
        )
        register.assert_not_called()
        self.assertFalse(result["Trade Executed"])
        self.assertFalse(result["Paper Trade Created"])
        self.assertFalse(result["Live Order"])

if __name__ == "__main__":
    unittest.main()
