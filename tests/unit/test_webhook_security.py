"""Tests for webhook signature validation."""

import hashlib
import hmac
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from src.webhooks.security import verify_linear_signature, verify_github_signature


class TestLinearSignatureValidation:
    @pytest.mark.asyncio
    async def test_valid_signature_passes(self):
        body = b'{"action": "update", "data": {}}'
        secret = "test-secret"
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

        mock_request = AsyncMock()
        mock_request.body.return_value = body

        with patch("src.webhooks.security.settings") as mock_settings:
            mock_settings.linear_webhook_secret = secret
            result = await verify_linear_signature(mock_request, signature)
            assert result == body

    @pytest.mark.asyncio
    async def test_invalid_signature_raises_401(self):
        body = b'{"action": "update"}'
        mock_request = AsyncMock()
        mock_request.body.return_value = body

        with patch("src.webhooks.security.settings") as mock_settings:
            mock_settings.linear_webhook_secret = "test-secret"
            with pytest.raises(HTTPException) as exc_info:
                await verify_linear_signature(mock_request, "invalid-signature")
            assert exc_info.value.status_code == 401


class TestGitHubSignatureValidation:
    @pytest.mark.asyncio
    async def test_valid_signature_passes(self):
        body = b'{"action": "closed", "pull_request": {"merged": true}}'
        secret = "gh-secret"
        signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

        mock_request = AsyncMock()
        mock_request.body.return_value = body

        with patch("src.webhooks.security.settings") as mock_settings:
            mock_settings.github_webhook_secret = secret
            result = await verify_github_signature(mock_request, signature)
            assert result == body

    @pytest.mark.asyncio
    async def test_invalid_signature_raises_401(self):
        body = b'{"action": "closed"}'
        mock_request = AsyncMock()
        mock_request.body.return_value = body

        with patch("src.webhooks.security.settings") as mock_settings:
            mock_settings.github_webhook_secret = "gh-secret"
            with pytest.raises(HTTPException) as exc_info:
                await verify_github_signature(mock_request, "sha256=wrong")
            assert exc_info.value.status_code == 401
