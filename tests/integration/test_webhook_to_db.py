"""Integration tests — webhook → pipeline → DB flow.

Uses real app DB (file-based SQLite, created by main.py).
Webhook secrets match env vars set in test environment.
"""

import json
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def _mock_heavy_deps():
    """Mock heavy dependencies — cleanup after test to avoid polluting other tests."""
    import sys

    # Track what we inject so we can clean up
    injected = []

    for mod in ["chromadb", "chromadb.config", "sentence_transformers"]:
        if mod not in sys.modules:
            sys.modules[mod] = MagicMock()
            injected.append(mod)

    # Pre-inject pipeline modules so handler lazy imports find mock tasks
    pipeline_mods = {
        "src.pipelines.doc_generate": MagicMock(
            generate_doc_from_linear=MagicMock(delay=MagicMock(return_value=MagicMock(id="mock-task"))),
            analyze_code_change=MagicMock(delay=MagicMock(return_value=MagicMock(id="mock-task"))),
        ),
        "src.pipelines.changelog": MagicMock(
            generate_changelog=MagicMock(delay=MagicMock(return_value=MagicMock(id="mock-task"))),
        ),
        "src.pipelines.doc_qa": MagicMock(
            run_doc_qa_sweep=MagicMock(delay=MagicMock(return_value=MagicMock(id="mock-task"))),
        ),
        "src.pipelines.structure_analyze": MagicMock(
            analyze_doc_structure=MagicMock(delay=MagicMock(return_value=MagicMock(id="mock-task"))),
        ),
    }

    saved = {}
    for mod, mock in pipeline_mods.items():
        saved[mod] = sys.modules.get(mod)
        sys.modules[mod] = mock

    yield

    # Restore original modules
    for mod in injected:
        sys.modules.pop(mod, None)
    for mod, orig in saved.items():
        if orig is None:
            sys.modules.pop(mod, None)
        else:
            sys.modules[mod] = orig


@pytest.fixture
def client():
    from src.main import app
    return TestClient(app)


def _uid():
    return str(uuid.uuid4())[:12]


class TestLinearWebhookFiltering:
    def test_completed_with_label_dispatches(self, client, sample_linear_webhook_payload, webhook_signature):
        payload = json.dumps(sample_linear_webhook_payload).encode()
        sig = webhook_signature(payload, "test-secret")
        r = client.post("/api/webhook/linear", content=payload, headers={"x-linear-signature": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "accepted"

    def test_without_label_skipped(self, client, webhook_signature):
        data = {"action": "update", "data": {"id": "x", "state": {"type": "completed"}, "labels": [{"name": "bug"}]}}
        payload = json.dumps(data).encode()
        r = client.post("/api/webhook/linear", content=payload, headers={"x-linear-signature": webhook_signature(payload, "test-secret")})
        assert r.json()["status"] == "skipped"

    def test_not_completed_skipped(self, client, webhook_signature):
        data = {"action": "update", "data": {"state": {"type": "started"}, "labels": [{"name": "doc-required"}]}}
        payload = json.dumps(data).encode()
        r = client.post("/api/webhook/linear", content=payload, headers={"x-linear-signature": webhook_signature(payload, "test-secret")})
        assert r.json()["status"] == "skipped"

    def test_invalid_signature_401(self, client):
        r = client.post("/api/webhook/linear", content=b'{}', headers={"x-linear-signature": "bad"})
        assert r.status_code == 401


class TestGitHubWebhookFiltering:
    def test_merged_pr_dispatches(self, client, sample_github_pr_payload, webhook_signature):
        payload = json.dumps(sample_github_pr_payload).encode()
        sig = webhook_signature(payload, "test-secret", prefix="sha256=")
        r = client.post("/api/webhook/github", content=payload, headers={"x-hub-signature-256": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "accepted"

    def test_not_merged_skipped(self, client, webhook_signature):
        data = {"action": "closed", "pull_request": {"merged": False, "number": 99}}
        payload = json.dumps(data).encode()
        r = client.post("/api/webhook/github", content=payload, headers={"x-hub-signature-256": webhook_signature(payload, "test-secret", prefix="sha256=")})
        assert r.json()["status"] == "skipped"


class TestCycleWebhook:
    def test_completed_cycle_dispatches(self, client, sample_cycle_webhook_payload, webhook_signature):
        payload = json.dumps(sample_cycle_webhook_payload).encode()
        sig = webhook_signature(payload, "test-secret")
        r = client.post("/api/webhook/linear-cycle", content=payload, headers={"x-linear-signature": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "accepted"


class TestAdminApproveReject:
    def test_approve_job_without_content(self, client):
        """Approve job with no output_mdx — should approve without publishing."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"approve-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-1", status=JobStatus.PENDING_REVIEW, output_mdx=None))
        db.commit()
        db.close()

        r = client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["status"] == "approved"

    def test_approve_with_content_publish_fails_gracefully(self, client):
        """Approve job with content — publish fails (no GitHub token) but status reverts."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"approve-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-1", status=JobStatus.PENDING_REVIEW, output_mdx="test content"))
        db.commit()
        db.close()

        r = client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        # Publish fails (no real GitHub token) — status should indicate failure
        assert r.json()["status"] == "approved_but_publish_failed"

        # Job should be reverted to PENDING_REVIEW
        db = SessionLocal()
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job.status == JobStatus.PENDING_REVIEW
        assert "Publish failed" in (job.reviewer_notes or "")
        db.close()

    def test_reject_with_reason(self, client):
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"reject-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-2", status=JobStatus.PENDING_REVIEW, output_mdx="x"))
        db.commit()
        db.close()

        r = client.post(f"/api/admin/reject/{jid}", json={"reason": "Error in step 3"}, headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["status"] == "rejected"

    def test_approve_nonexistent_404(self, client):
        r = client.post("/api/admin/approve/nonexistent", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 404


class TestAdminStats:
    def test_stats_returns_counts(self, client):
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        db = SessionLocal()
        db.add(DocJobRecord(id=f"st-{_uid()}", pipeline="DOC_GENERATE", source_type="t", status=JobStatus.PENDING_REVIEW))
        db.add(DocJobRecord(id=f"st-{_uid()}", pipeline="CHANGELOG", source_type="t", status=JobStatus.PUBLISHED))
        db.commit()
        db.close()

        r = client.get("/api/admin/stats", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["total"] >= 2

    def test_reviews_filter_by_status(self, client):
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        db = SessionLocal()
        db.add(DocJobRecord(id=f"rf-{_uid()}", pipeline="DOC_GENERATE", source_type="t", status=JobStatus.PENDING_REVIEW))
        db.add(DocJobRecord(id=f"rf-{_uid()}", pipeline="DOC_GENERATE", source_type="t", status=JobStatus.PUBLISHED))
        db.commit()
        db.close()

        r = client.get("/api/admin/reviews?status=PENDING_REVIEW", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["count"] >= 1


class TestDLQEndpoints:
    def test_dlq_list(self, client):
        from src.db.database import SessionLocal
        from src.db.models import FailedTaskRecord

        db = SessionLocal()
        db.add(FailedTaskRecord(id=f"dlq-{_uid()}", task_id="celery-abc", pipeline="generate_doc_from_linear", exception_type="RetryableError", exception_message="Claude timeout", status="failed"))
        db.commit()
        db.close()

        r = client.get("/api/admin/dlq", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["count"] >= 1

    def test_discard_dlq_task(self, client):
        from src.db.database import SessionLocal
        from src.db.models import FailedTaskRecord

        tid = f"dlq-{_uid()}"
        db = SessionLocal()
        db.add(FailedTaskRecord(id=tid, task_id="celery-xyz", pipeline="run_doc_qa_sweep", exception_type="PermanentError", exception_message="No docs", status="failed"))
        db.commit()
        db.close()

        r = client.post(f"/api/admin/dlq/{tid}/discard", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        assert r.json()["status"] == "discarded"
