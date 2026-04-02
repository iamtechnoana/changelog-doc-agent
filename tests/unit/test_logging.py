"""Tests for structlog setup and secret masking."""

from src.logging import mask_secrets


class TestSecretMasking:
    def test_masks_anthropic_key(self):
        result = mask_secrets(None, None, {"event": "test", "key": "sk-ant-abc123xyz789"})
        assert result["key"] == "sk-ant-***"

    def test_masks_linear_key(self):
        result = mask_secrets(None, None, {"event": "test", "token": "lin_api_secretvalue"})
        assert result["token"] == "lin_api_***"

    def test_masks_github_pat(self):
        result = mask_secrets(None, None, {"event": "test", "gh": "ghp_abc123"})
        assert result["gh"] == "ghp_***"

    def test_masks_github_server(self):
        result = mask_secrets(None, None, {"event": "test", "gh": "ghs_abc123"})
        assert result["gh"] == "ghs_***"

    def test_masks_bearer_token(self):
        result = mask_secrets(None, None, {"event": "test", "auth": "Bearer eyJhbGciOi.xyz"})
        assert result["auth"] == "Bearer ***"

    def test_masks_slack_token(self):
        result = mask_secrets(None, None, {"event": "test", "slack": "xoxb-123-456-abc"})
        assert result["slack"] == "xoxb-***"

    def test_does_not_mask_normal_strings(self):
        result = mask_secrets(None, None, {"event": "test", "msg": "hello world"})
        assert result["msg"] == "hello world"

    def test_ignores_non_string_values(self):
        result = mask_secrets(None, None, {"event": "test", "count": 42, "flag": True})
        assert result["count"] == 42
        assert result["flag"] is True

    def test_masks_multiple_secrets_in_one_call(self):
        result = mask_secrets(None, None, {
            "event": "test",
            "a": "sk-ant-key1",
            "b": "ghp_token2",
            "c": "normal",
        })
        assert result["a"] == "sk-ant-***"
        assert result["b"] == "ghp_***"
        assert result["c"] == "normal"
