"""Shared test fixtures — powered by Factory Boy."""

import hashlib
import hmac
import sys
from unittest.mock import MagicMock

import pytest

# Mock heavy dependencies that may not be installed or configured in test env
for _mod in ["anthropic"]:
    if _mod not in sys.modules:
        sys.modules[_mod] = MagicMock()

from tests.factories import (
    CycleWebhookPayloadFactory,
    GitHubPRPayloadFactory,
    LinearIssueFactory,
    LinearWebhookPayloadFactory,
)


@pytest.fixture
def webhook_signature():
    def _sign(payload: bytes, secret: str, prefix: str = "") -> str:
        sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
        return f"{prefix}{sig}"
    return _sign


@pytest.fixture
def sample_linear_issue():
    return LinearIssueFactory()


@pytest.fixture
def sample_linear_webhook_payload():
    return LinearWebhookPayloadFactory()


@pytest.fixture
def sample_cycle_webhook_payload():
    return CycleWebhookPayloadFactory()


@pytest.fixture
def sample_github_pr_payload():
    return GitHubPRPayloadFactory()
