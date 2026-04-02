"""Tests for Slack alert system."""

from unittest.mock import patch, MagicMock

from src.alerts import send_alert


class TestSendAlert:
    @patch("src.alerts.settings")
    def test_medium_severity_logs_only(self, mock_settings):
        """Medium severity should log but NOT call Slack."""
        mock_settings.slack_webhook_url = "https://hooks.slack.com/test"
        # Should not raise, should not call Slack
        with patch("src.alerts._send_slack_message") as mock_slack:
            send_alert("medium", "test warning", {"key": "val"})
            mock_slack.assert_not_called()

    @patch("src.alerts.settings")
    def test_low_severity_logs_only(self, mock_settings):
        mock_settings.slack_webhook_url = "https://hooks.slack.com/test"
        with patch("src.alerts._send_slack_message") as mock_slack:
            send_alert("low", "test info", {})
            mock_slack.assert_not_called()

    @patch("src.alerts.settings")
    def test_critical_calls_slack(self, mock_settings):
        """Critical severity should call Slack."""
        mock_settings.slack_webhook_url = "https://hooks.slack.com/test"
        with patch("src.alerts._send_slack_message") as mock_slack:
            send_alert("critical", "DB down", {"error": "timeout"})
            mock_slack.assert_called_once()

    @patch("src.alerts.settings")
    def test_high_calls_slack(self, mock_settings):
        mock_settings.slack_webhook_url = "https://hooks.slack.com/test"
        with patch("src.alerts._send_slack_message") as mock_slack:
            send_alert("high", "Pipeline failed 3x", {})
            mock_slack.assert_called_once()

    @patch("src.alerts.settings")
    def test_no_slack_url_warns_but_no_crash(self, mock_settings):
        """Missing Slack URL should warn, not crash."""
        mock_settings.slack_webhook_url = ""
        # Should not raise
        send_alert("critical", "DB down", {})

    @patch("src.alerts._send_slack_message", side_effect=Exception("network error"))
    @patch("src.alerts.settings")
    def test_slack_failure_does_not_crash(self, mock_settings, mock_send):
        """Slack delivery failure should be logged silently, never crash the caller."""
        mock_settings.slack_webhook_url = "https://hooks.slack.com/test"
        # Must not raise
        send_alert("critical", "DB down", {})
