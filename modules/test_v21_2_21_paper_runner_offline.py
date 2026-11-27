import unittest
from unittest.mock import patch
from modules import run_v21_2_21_paper_trade as runner
from modules import nifty_option_v21_2_21_automated_engine as engine


class TestV21221PaperRunnerOffline(unittest.TestCase):
    def run_runner(self, inputs, engine_result=None):
        with patch.object(runner, "input", side_effect=inputs, create=True):
            with patch.object(
                runner,
                "run_v21_2_21_automated_engine",
                return_value=engine_result,
            ) as mocked_engine:
                with patch("builtins.print") as mocked_print:
                    runner.main()
        return mocked_engine, mocked_print

    def test_none_engine_result_is_handled_safely(self):
        mocked_engine, mocked_print = self.run_runner(
            ["NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"],
            None,
        )
        mocked_engine.assert_called_once()
        output = " ".join(
            " ".join(str(arg) for arg in call.args)
            for call in mocked_print.call_args_list
        )
        self.assertIn("invalid result", output)
        self.assertIn("NOT OPENED/NOT CONFIRMED", output)

    def test_non_dictionary_engine_result_is_handled_safely(self):
        mocked_engine, mocked_print = self.run_runner(
            ["NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"],
            "unexpected result",
        )
        mocked_engine.assert_called_once()
        output = " ".join(
            " ".join(str(arg) for arg in call.args)
            for call in mocked_print.call_args_list
        )
        self.assertIn("invalid result", output)

    def test_declined_confirmation_does_not_call_engine(self):
        mocked_engine, _ = self.run_runner(
            ["NIFTY26N0322500CE", "65", "NO"],
        )
        mocked_engine.assert_not_called()

    def test_engine_is_called_only_after_exact_confirmation(self):
        mocked_engine, mocked_print = self.run_runner(
            ["NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"],
            {},
        )
        mocked_engine.assert_called_once()
        kwargs = mocked_engine.call_args.kwargs
        self.assertTrue(kwargs["paper_trade_enabled"])
        self.assertEqual(kwargs["paper_trade_symbol"], "NIFTY26N0322500CE")
        self.assertEqual(kwargs["paper_trade_quantity"], 65)
        self.assertTrue(kwargs["paper_trade_id"].startswith("JKJ-PAPER-"))


    def test_paper_flag_is_enabled_only_during_confirmed_engine_call(self):
        def engine_call(**kwargs):
            self.assertIs(engine.PAPER_TRADE, True)
            self.assertIs(engine.LIVE_ORDER, False)
            self.assertTrue(kwargs["paper_trade_enabled"])
            return {}

        with patch.object(engine, "PAPER_TRADE", False):
            with patch.object(engine, "LIVE_ORDER", False):
                with patch.object(runner, "input", side_effect=[
                    "NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"
                ], create=True):
                    with patch.object(
                        runner,
                        "run_v21_2_21_automated_engine",
                        side_effect=engine_call,
                    ):
                        with patch("builtins.print"):
                            runner.main()

                self.assertIs(engine.PAPER_TRADE, False)

    def test_unexpected_live_order_flag_blocks_runner(self):
        with patch.object(engine, "PAPER_TRADE", False):
            with patch.object(engine, "LIVE_ORDER", True):
                with patch.object(runner, "input", side_effect=[
                    "NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"
                ], create=True):
                    with patch.object(
                        runner, "run_v21_2_21_automated_engine"
                    ) as mocked_engine:
                        with patch("builtins.print"):
                            runner.main()
                mocked_engine.assert_not_called()
                self.assertIs(engine.PAPER_TRADE, False)

    def test_pre_enabled_paper_flag_blocks_runner(self):
        with patch.object(engine, "PAPER_TRADE", True):
            with patch.object(engine, "LIVE_ORDER", False):
                with patch.object(runner, "input", side_effect=[
                    "NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"
                ], create=True):
                    with patch.object(
                        runner, "run_v21_2_21_automated_engine"
                    ) as mocked_engine:
                        with patch("builtins.print"):
                            runner.main()
                mocked_engine.assert_not_called()
                self.assertIs(engine.PAPER_TRADE, True)

    def test_paper_flag_is_restored_when_engine_raises(self):
        with patch.object(engine, "PAPER_TRADE", False):
            with patch.object(engine, "LIVE_ORDER", False):
                with patch.object(runner, "input", side_effect=[
                    "NIFTY26N0322500CE", "65", "OPEN PAPER TRADE"
                ], create=True):
                    with patch.object(
                        runner,
                        "run_v21_2_21_automated_engine",
                        side_effect=RuntimeError("simulated engine failure"),
                    ):
                        with patch("builtins.print"):
                            with self.assertRaisesRegex(
                                RuntimeError, "simulated engine failure"
                            ):
                                runner.main()

                self.assertIs(engine.PAPER_TRADE, False)


if __name__ == "__main__":
    unittest.main()
