"""Comprehensive webhook handler tests.

Tests signature validation, payload filtering, and Celery task dispatch
for all webhook endpoints: Linear, GitHub, Linear Cycle, and n8n triggers.

Uses FastAPI TestClient with mocked pipeline modules to avoid
heavy dependency imports (anthropic, chromadb, etc.).
"""

import hashlib
import hmac
import json
import sys
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from tests.factories import (
    CycleWebhookPayloadFactory,
    GitHubPRPayloadFactory,
    LinearIssueFactory,
    LinearWebhookPayloadFactory,
)


# ─── Fixtures ───

@pytest.fixture(autouse=True)
def _mock_pipeline_modules():
    """Inject mock pipeline modules so lazy imports in handlers don't pull real deps."""
    saved = {}
    mocks = {
        "src.pipelines.doc_generate": MagicMock(
            generate_doc_from_linear=MagicMock(delay=MagicMock(return_value=MagicMock(id="task-linear-123"))),
            analyze_code_change=MagicMock(delay=MagicMock(return_value=MagicMock(id="task-github-456"))),
        ),
        "src.pipelines.changelog": MagicMock(
            generate_changelog=MagicMock(delay=MagicMock(return_value=MagicMock(id="task-changelog-789"))),
        ),
        "src.pipelines.doc_qa": MagicMock(
            run_doc_qa_sweep=MagicMock(delay=MagicMock(return_value=MagicMock(id="task-qa-101"))),
        ),
        "src.pipelines.structure_analyze": MagicMock(
            analyze_doc_structure=MagicMock(delay=MagicMock(return_value=MagicMock(id="task-struct-102"))),
        ),
    }
    for mod, mock in mocks.items():
        saved[mod] = sys.modules.get(mod)
        sys.modules[mod] = mock

    yield mocks

    for mod, orig in saved.items():
        if orig is None:
            sys.modules.pop(mod, None)
        else:
            sys.modules[mod] = orig


LINEAR_SECRET = "test-secret"
GITHUB_SECRET = "test-secret"
INTERNAL_KEY = "test-internal-key"


@pytest.fixture
def client():
    from src.main import app
    return TestClient(app)


def _linear_sig(payload: bytes) -> str:
    return hmac.new(LINEAR_SECRET.encode(), payload, hashlib.sha256).hexdigest()


def _github_sig(payload: bytes) -> str:
    return "sha256=" + hmac.new(GITHUB_SECRET.encode(), payload, hashlib.sha256).hexdigest()


# ═══════════════════════════════════════════
# LINEAR WEBHOOK TESTS
# ═══════════════════════════════════════════

class TestLinearWebhookSignature:
    """Signature validation for POST /api/webhook/linear."""

    def test_valid_signature_returns_200(self, client):
        """Valid HMAC-SHA256 signature should pass and return 200."""
        payload_data = LinearWebhookPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload), "content-type": "application/json"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"

    def test_invalid_signature_returns_401(self, client):
        """Wrong signature should be rejected with 401."""
        payload = b'{"action": "update", "data": {}}'

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": "definitely-wrong-signature", "content-type": "application/json"},
        )
        assert r.status_code == 401, "Invalid signature should return 401"

    def test_missing_signature_returns_422(self, client):
        """Missing x-linear-signature header should return 422 (FastAPI validation)."""
        r = client.post(
            "/api/webhook/linear",
            content=b'{"action": "update"}',
            headers={"content-type": "application/json"},
        )
        # FastAPI returns 422 for missing required header
        assert r.status_code == 422, "Missing signature header should return 422"

    def test_empty_signature_returns_401(self, client):
        """Empty signature string should be rejected."""
        r = client.post(
            "/api/webhook/linear",
            content=b'{"action": "update"}',
            headers={"x-linear-signature": "", "content-type": "application/json"},
        )
        assert r.status_code == 401


class TestLinearWebhookFiltering:
    """Payload filtering logic for Linear webhook."""

    def test_completed_issue_with_doc_label_dispatches_task(self, client, _mock_pipeline_modules):
        """Completed issue with doc-required label should dispatch Celery task."""
        payload_data = LinearWebhookPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "accepted", f"Expected accepted, got: {body}"
        assert "task_id" in body

    def test_without_doc_label_skips(self, client):
        """Issue without doc-required label should be skipped."""
        payload_data = LinearWebhookPayloadFactory(without_doc_label=True)
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "skipped"
        assert "label" in body["reason"], f"Reason should mention label, got: {body['reason']}"

    def test_non_completed_issue_skips(self, client):
        """Issue not in completed state should be skipped."""
        payload_data = LinearWebhookPayloadFactory(not_completed=True)
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.status_code == 200
        assert r.json()["status"] == "skipped"
        assert "completed" in r.json()["reason"]

    def test_non_update_action_skips(self, client):
        """Non-update action should be skipped."""
        payload_data = {"action": "create", "data": {"state": {"type": "completed"}}}
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.status_code == 200
        assert r.json()["status"] == "skipped"

    def test_labels_flat_format(self, client):
        """Labels as flat list [{"name": "x"}] should work."""
        issue = LinearIssueFactory()
        issue["labels"] = [{"name": "doc-required"}, {"name": "feature"}]
        payload = json.dumps({"action": "update", "data": issue}).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.json()["status"] == "accepted"

    def test_labels_nested_format(self, client):
        """Labels as nested {"nodes": [{"name": "x"}]} should work."""
        issue = LinearIssueFactory()
        issue["labels"] = {"nodes": [{"name": "doc-required"}]}
        payload = json.dumps({"action": "update", "data": issue}).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.json()["status"] == "accepted"

    def test_empty_issue_body_accepted(self, client):
        """Issue with empty description should be accepted (pipeline handles it)."""
        issue = LinearIssueFactory(empty_description=True)
        payload = json.dumps({"action": "update", "data": issue}).encode()

        r = client.post(
            "/api/webhook/linear",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        # Webhook layer accepts it — pipeline will raise PermanentError for empty desc
        assert r.json()["status"] == "accepted"


# ═══════════════════════════════════════════
# GITHUB WEBHOOK TESTS
# ═══════════════════════════════════════════

class TestGitHubWebhookSignature:
    """Signature validation for POST /api/webhook/github."""

    def test_valid_signature_returns_200(self, client):
        payload_data = GitHubPRPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": _github_sig(payload)},
        )
        assert r.status_code == 200

    def test_invalid_signature_returns_401(self, client):
        r = client.post(
            "/api/webhook/github",
            content=b'{"action": "closed"}',
            headers={"x-hub-signature-256": "sha256=wrong"},
        )
        assert r.status_code == 401

    def test_missing_signature_returns_422(self, client):
        r = client.post(
            "/api/webhook/github",
            content=b'{"action": "closed"}',
        )
        assert r.status_code == 422

    def test_signature_without_prefix_returns_401(self, client):
        """GitHub sig must start with sha256= prefix."""
        payload = b'{"action": "closed"}'
        raw_sig = hmac.new(GITHUB_SECRET.encode(), payload, hashlib.sha256).hexdigest()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": raw_sig},  # missing sha256= prefix
        )
        assert r.status_code == 401


class TestGitHubWebhookFiltering:
    """Payload filtering logic for GitHub webhook."""

    def test_merged_pr_dispatches_task(self, client):
        payload_data = GitHubPRPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": _github_sig(payload)},
        )

        assert r.json()["status"] == "accepted"
        assert "task_id" in r.json()

    def test_closed_not_merged_skips(self, client):
        payload_data = GitHubPRPayloadFactory(not_merged=True)
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": _github_sig(payload)},
        )

        assert r.json()["status"] == "skipped"
        assert "not merged" in r.json()["reason"].lower()

    def test_opened_action_skips(self, client):
        """PR opened (not closed) should be skipped."""
        payload_data = {"action": "opened", "pull_request": {"merged": False, "number": 1}}
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": _github_sig(payload)},
        )

        assert r.json()["status"] == "skipped"

    def test_pr_number_in_response(self, client):
        """Response should include the PR number."""
        payload_data = GitHubPRPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/github",
            content=payload,
            headers={"x-hub-signature-256": _github_sig(payload)},
        )

        assert r.json()["pr_number"] == payload_data["pull_request"]["number"]


# ═══════════════════════════════════════════
# LINEAR CYCLE WEBHOOK TESTS
# ═══════════════════════════════════════════

class TestLinearCycleWebhook:
    """Tests for POST /api/webhook/linear-cycle."""

    def test_completed_cycle_dispatches(self, client):
        payload_data = CycleWebhookPayloadFactory()
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear-cycle",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.json()["status"] == "accepted"

    def test_incomplete_cycle_skips(self, client):
        """Cycle without completedAt should be skipped."""
        payload_data = {"action": "update", "data": {"id": "c1", "completedAt": None}}
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear-cycle",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.json()["status"] == "skipped"

    def test_non_update_action_skips(self, client):
        payload_data = {"action": "create", "data": {"completedAt": "2026-01-01"}}
        payload = json.dumps(payload_data).encode()

        r = client.post(
            "/api/webhook/linear-cycle",
            content=payload,
            headers={"x-linear-signature": _linear_sig(payload)},
        )

        assert r.json()["status"] == "skipped"

    def test_invalid_signature_returns_401(self, client):
        r = client.post(
            "/api/webhook/linear-cycle",
            content=b'{}',
            headers={"x-linear-signature": "bad"},
        )
        assert r.status_code == 401


# ═══════════════════════════════════════════
# N8N TRIGGER ENDPOINT TESTS
# ═══════════════════════════════════════════

class TestTriggerEndpoints:
    """Tests for n8n-triggered scheduled endpoints."""

    def test_doc_qa_trigger_accepted(self, client):
        r = client.post("/api/trigger/doc-qa", headers={"x-api-key": INTERNAL_KEY})
        assert r.status_code == 200
        assert r.json()["status"] == "accepted"

    def test_doc_qa_wrong_key_returns_401(self, client):
        r = client.post("/api/trigger/doc-qa", headers={"x-api-key": "wrong-key"})
        assert r.status_code == 401

    def test_doc_qa_missing_key_returns_422(self, client):
        r = client.post("/api/trigger/doc-qa")
        assert r.status_code == 422

    def test_structure_analysis_trigger_accepted(self, client):
        r = client.post("/api/trigger/structure-analysis", headers={"x-api-key": INTERNAL_KEY})
        assert r.status_code == 200
        assert r.json()["status"] == "accepted"

    def test_structure_analysis_wrong_key_returns_401(self, client):
        r = client.post("/api/trigger/structure-analysis", headers={"x-api-key": "wrong"})
        assert r.status_code == 401


# ═══════════════════════════════════════════
# PARAMETRIZED TESTS (cross-endpoint patterns)
# ═══════════════════════════════════════════

class TestSignatureValidationCrossEndpoint:
    """Same signature patterns tested across all webhook endpoints."""

    @pytest.mark.parametrize("endpoint,sig_header,sig_fn", [
        ("/api/webhook/linear", "x-linear-signature", _linear_sig),
        ("/api/webhook/linear-cycle", "x-linear-signature", _linear_sig),
        ("/api/webhook/github", "x-hub-signature-256", _github_sig),
    ])
    def test_tampered_body_returns_401(self, client, endpoint, sig_header, sig_fn):
        """Signature computed on different body than what's sent should fail."""
        original = b'{"action": "update", "data": {}}'
        tampered = b'{"action": "update", "data": {"injected": true}}'

        r = client.post(
            endpoint,
            content=tampered,
            headers={sig_header: sig_fn(original)},
        )
        assert r.status_code == 401, f"Tampered body should fail for {endpoint}"

    @pytest.mark.parametrize("endpoint,sig_header", [
        ("/api/webhook/linear", "x-linear-signature"),
        ("/api/webhook/linear-cycle", "x-linear-signature"),
        ("/api/webhook/github", "x-hub-signature-256"),
    ])
    def test_replay_different_endpoint_fails(self, client, endpoint, sig_header):
        """Signature from one payload shouldn't work on a different one."""
        payload_a = b'{"action": "update", "data": {"id": "1"}}'
        payload_b = b'{"action": "update", "data": {"id": "2"}}'

        # Sign payload_a, send payload_b
        if "github" in endpoint:
            sig = _github_sig(payload_a)
        else:
            sig = _linear_sig(payload_a)

        r = client.post(endpoint, content=payload_b, headers={sig_header: sig})
        assert r.status_code == 401
