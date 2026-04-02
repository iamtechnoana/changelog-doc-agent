"""Webhook signature validation — HMAC-SHA256 for Linear and GitHub.

Implemented as FastAPI dependencies so every webhook handler is protected.
"""

import hashlib
import hmac

from fastapi import Depends, Header, HTTPException, Request

from src.config import settings


async def _get_raw_body(request: Request) -> bytes:
    """Read raw request body for signature verification."""
    return await request.body()


async def verify_linear_signature(
    request: Request,
    x_linear_signature: str = Header(..., alias="x-linear-signature"),
) -> bytes:
    """Verify Linear webhook HMAC-SHA256 signature."""
    body = await _get_raw_body(request)
    expected = hmac.new(
        settings.linear_webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, x_linear_signature):
        raise HTTPException(status_code=401, detail="Invalid Linear webhook signature")

    return body


async def verify_github_signature(
    request: Request,
    x_hub_signature_256: str = Header(..., alias="x-hub-signature-256"),
) -> bytes:
    """Verify GitHub webhook HMAC-SHA256 signature."""
    body = await _get_raw_body(request)
    expected = "sha256=" + hmac.new(
        settings.github_webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid GitHub webhook signature")

    return body


async def verify_internal_api_key(
    x_api_key: str = Header(..., alias="x-api-key"),
) -> None:
    """Verify internal API key for n8n → Python calls."""
    if not hmac.compare_digest(x_api_key, settings.internal_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")
