
import unittest
from unittest.mock import Mock, patch

from kiteconnect.exceptions import NetworkException, TokenException

from modules import intraday_zerodha_session_manager as session_manager


class SessionValidationOfflineTests(unittest.TestCase):

    def test_valid_session_is_accepted(self):
        kite = Mock()
        kite.profile.return_value = {"user_id": "offline-test"}

        self.assertTrue(session_manager.validate_kite_session(kite))
        kite.profile.assert_called_once_with()

    def test_missing_kite_is_rejected(self):
        self.assertFalse(session_manager.validate_kite_session(None))

    def test_network_failure_is_reported_as_false_by_legacy_validator(self):
        kite = Mock()
        kite.profile.side_effect = NetworkException("offline test")

        self.assertFalse(session_manager.validate_kite_session(kite))

    def test_token_failure_is_reported_as_false_by_legacy_validator(self):
        kite = Mock()
        kite.profile.side_effect = TokenException("offline test")

        self.assertFalse(session_manager.validate_kite_session(kite))

    @patch.dict("os.environ", {"JKJ_KITE_API_KEY": "offline-test-key"})
    @patch("kiteconnect.KiteConnect")
    def test_builder_accepts_valid_token(self, mock_kite_connect):
        kite = Mock()
        kite.profile.return_value = {"user_id": "offline-test"}
        mock_kite_connect.return_value = kite

        result = session_manager._build_kite_from_token_result("mock-token")

        self.assertEqual(result["Status"], "VALID")
        self.assertIs(result["Kite"], kite)
        kite.set_access_token.assert_called_once_with("mock-token")
        kite.profile.assert_called_once_with()

    @patch.dict("os.environ", {"JKJ_KITE_API_KEY": "offline-test-key"})
    @patch("kiteconnect.KiteConnect")
    def test_builder_classifies_rejected_token_as_invalid(self, mock_kite_connect):
        kite = Mock()
        kite.profile.side_effect = TokenException("offline test")
        mock_kite_connect.return_value = kite

        result = session_manager._build_kite_from_token_result("mock-token")

        self.assertEqual(result["Status"], "INVALID")
        self.assertIsNone(result["Kite"])

    @patch.dict("os.environ", {"JKJ_KITE_API_KEY": "offline-test-key"})
    @patch("kiteconnect.KiteConnect")
    def test_builder_preserves_network_failure_as_inconclusive(
        self, mock_kite_connect
    ):
        kite = Mock()
        kite.profile.side_effect = NetworkException("offline test")
        mock_kite_connect.return_value = kite

        result = session_manager._build_kite_from_token_result("mock-token")

        self.assertEqual(result["Status"], "INCONCLUSIVE")
        self.assertIsNone(result["Kite"])

    @patch.object(session_manager, "read_session_token", return_value="mock-token")
    @patch.object(session_manager, "delete_session")
    @patch("modules.intraday_zerodha_auth.create_zerodha_session")
    @patch.object(session_manager, "_build_kite_from_token_result")
    def test_network_failure_does_not_delete_session_or_start_login(
        self,
        mock_build,
        mock_auth,
        mock_delete,
        mock_read_token,
    ):
        mock_build.return_value = {
            "Status": "INCONCLUSIVE",
            "Kite": None,
            "Reason": "Network validation failed: offline test",
        }

        result = session_manager.get_kite_session()

        mock_delete.assert_not_called()
        mock_auth.assert_not_called()
        self.assertEqual(result["Status"], "FAILED")


if __name__ == "__main__":
    unittest.main()
