"""Full pipeline flow tests — webhook → task dispatch → DB state.

Tests the complete lifecycle without real external services:
- Linear/GitHub/Claude APIs are mocked
- Celery tasks run synchronously (ALWAYS_EAGER)
- DB is real SQLite (app's data/docagent.db)
- Git operations are mocked

These tests verify the GLUE between components, not individual units.
"""

import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from tests.factories import LinearIssueFactory, LinearWebhookPayloadFactory


def _uid():
    return str(uuid.uuid4())[:12]


@pytest.fixture
def client():
    from src.main import app
    return TestClient(app)


# ═══════════════════════════════════════════
# SENARYO 1: Webhook → Celery Task → DB Record
# ═══════════════════════════════════════════

class TestWebhookToDBFlow:
    """Full flow: webhook arrives → task dispatched → DB updated."""

    def test_linear_webhook_dispatches_and_returns_task_id(self, client, webhook_signature):
        """Webhook should accept valid payload and return a Celery task ID."""
        import sys
        from unittest.mock import MagicMock

        # Mock pipeline module so lazy import works
        mock_pipeline = MagicMock()
        mock_pipeline.generate_doc_from_linear.delay.return_value = MagicMock(id="task-flow-001")
        saved = sys.modules.get("src.pipelines.doc_generate")
        sys.modules["src.pipelines.doc_generate"] = mock_pipeline

        try:
            payload_data = LinearWebhookPayloadFactory()
            payload = json.dumps(payload_data).encode()
            sig = webhook_signature(payload, "test-secret")

            r = client.post("/api/webhook/linear", content=payload, headers={"x-linear-signature": sig})

            assert r.status_code == 200
            body = r.json()
            assert body["status"] == "accepted"
            assert body["task_id"] == "task-flow-001"

            # Verify .delay() was called with correct args
            call_kwargs = mock_pipeline.generate_doc_from_linear.delay.call_args
            assert call_kwargs.kwargs["issue_id"] == payload_data["data"]["id"]
        finally:
            if saved:
                sys.modules["src.pipelines.doc_generate"] = saved
            else:
                sys.modules.pop("src.pipelines.doc_generate", None)

    def test_db_record_created_on_pending_review(self, client):
        """Simulate what happens after pipeline completes — DB has PENDING_REVIEW."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus, PipelineType, ConfidenceLevel

        jid = f"flow-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid,
            pipeline=PipelineType.DOC_GENERATE,
            source_type="linear_issue",
            source_id="RG-500",
            status=JobStatus.PENDING_REVIEW,
            output_mdx="---\ntitle: Test\n---\nContent here.",
            target_path="guides/test-feature.mdx",
            doc_title="Test Feature Guide",
            nav_section="Guides",
            confidence=ConfidenceLevel.HIGH,
            token_usage={"model": "claude-sonnet-4-6", "input_tokens": 2000, "output_tokens": 800, "cost": 0.018},
        ))
        db.commit()

        # Verify record
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job is not None
        assert job.status == JobStatus.PENDING_REVIEW
        assert job.pipeline == PipelineType.DOC_GENERATE
        assert job.output_mdx is not None
        assert len(job.output_mdx) > 0
        assert job.target_path == "guides/test-feature.mdx"
        assert job.doc_title == "Test Feature Guide"
        assert job.confidence == ConfidenceLevel.HIGH
        assert job.source_id == "RG-500"
        assert job.token_usage["cost"] > 0
        db.close()


# ═══════════════════════════════════════════
# SENARYO 2: Approval → Git PR (mock)
# ═══════════════════════════════════════════

class TestApprovalToPublish:
    """Approval triggers GitPython PR creation."""

    def test_approve_triggers_publisher_mock(self, client):
        """Approve with mock publisher — should transition to PUBLISHED."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"pub-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid,
            pipeline="DOC_GENERATE",
            source_type="linear_issue",
            source_id="RG-600",
            status=JobStatus.PENDING_REVIEW,
            output_mdx="---\ntitle: Bulk Update\n---\nStep-by-step guide.",
            target_path="guides/bulk-update.mdx",
            doc_title="Bulk Price Update",
        ))
        db.commit()
        db.close()

        # Mock the publisher so it doesn't call real GitHub
        mock_publish_result = {"pr_url": "https://github.com/retailgrid/docs/pull/42", "branch": "docs/doc-generate/20260402-abc"}

        with patch("src.approval.publisher.DocPublisher") as MockPublisher:
            instance = MockPublisher.return_value
            instance.publish = AsyncMock(return_value=mock_publish_result)

            r = client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})

        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "published"
        assert body["pr_url"] == "https://github.com/retailgrid/docs/pull/42"

        # Verify DB state
        db = SessionLocal()
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job.status == JobStatus.PUBLISHED
        assert job.published_at is not None
        assert job.pr_url == "https://github.com/retailgrid/docs/pull/42"

        # Verify publisher was called with correct args
        instance.publish.assert_called_once()
        call_kwargs = instance.publish.call_args.kwargs
        assert call_kwargs["target_path"] == "guides/bulk-update.mdx"
        assert call_kwargs["title"] == "Bulk Price Update"
        db.close()

    def test_approve_uses_stored_target_path(self, client):
        """Publisher should use target_path from DB, not hardcoded."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"path-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-X",
            status=JobStatus.PENDING_REVIEW,
            output_mdx="content",
            target_path="tutorials/advanced-pricing.mdx",
            doc_title="Advanced Pricing Tutorial",
        ))
        db.commit()
        db.close()

        with patch("src.approval.publisher.DocPublisher") as MockPub:
            instance = MockPub.return_value
            instance.publish = AsyncMock(return_value={"pr_url": "https://example.com/pr/1", "branch": "b"})

            client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})

        call_kwargs = instance.publish.call_args.kwargs
        assert call_kwargs["target_path"] == "tutorials/advanced-pricing.mdx", \
            "Should use stored target_path, not hardcoded 'generated/...'"

    def test_approve_fallback_target_path_when_none(self, client):
        """If target_path is None, should fall back to generated/{id}.mdx."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"fallback-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-Y",
            status=JobStatus.PENDING_REVIEW,
            output_mdx="content",
            target_path=None,
        ))
        db.commit()
        db.close()

        with patch("src.approval.publisher.DocPublisher") as MockPub:
            instance = MockPub.return_value
            instance.publish = AsyncMock(return_value={"pr_url": "url", "branch": "b"})

            client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})

        call_kwargs = instance.publish.call_args.kwargs
        assert call_kwargs["target_path"].startswith("generated/"), \
            "Fallback should use generated/{id}.mdx"


# ═══════════════════════════════════════════
# SENARYO 3: Reject with reason
# ═══════════════════════════════════════════

class TestRejectFlow:
    def test_reject_stores_reason_and_timestamp(self, client):
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"rej-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-Z",
            status=JobStatus.PENDING_REVIEW, output_mdx="bad content",
        ))
        db.commit()
        db.close()

        r = client.post(
            f"/api/admin/reject/{jid}",
            json={"reason": "Inaccurate: step 3 references non-existent button"},
            headers={"x-api-key": "test-internal-key"},
        )

        assert r.status_code == 200
        assert r.json()["status"] == "rejected"

        db = SessionLocal()
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job.status == JobStatus.REJECTED
        assert job.reviewer_notes == "Inaccurate: step 3 references non-existent button"
        assert job.reviewed_at is not None
        db.close()

    def test_reject_does_not_trigger_publisher(self, client):
        """Rejected job should NOT trigger Git publishing."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"nopr-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-W",
            status=JobStatus.PENDING_REVIEW, output_mdx="content",
        ))
        db.commit()
        db.close()

        with patch("src.approval.publisher.DocPublisher") as MockPub:
            r = client.post(
                f"/api/admin/reject/{jid}",
                json={"reason": "wrong"},
                headers={"x-api-key": "test-internal-key"},
            )
            MockPub.assert_not_called()


# ═══════════════════════════════════════════
# SENARYO 4: Dead Letter Queue + Retry
# ═══════════════════════════════════════════

class TestDLQFlow:
    def test_failed_task_appears_in_dlq(self, client):
        """Failed task record should be visible in DLQ endpoint."""
        from src.db.database import SessionLocal
        from src.db.models import FailedTaskRecord

        tid = f"dlq-flow-{_uid()}"
        db = SessionLocal()
        db.add(FailedTaskRecord(
            id=tid,
            task_id=f"celery-{_uid()}",
            pipeline="generate_doc_from_linear",
            exception_type="RetryableError",
            exception_message="Claude API timeout after 3 retries",
            traceback="Traceback...\nTimeoutError: connection timed out",
            retry_count=3,
            status="failed",
            input_data={"kwargs": {"issue_id": "ISS-999", "issue_data": {}}},
        ))
        db.commit()
        db.close()

        r = client.get("/api/admin/dlq", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200

        tasks = r.json()["tasks"]
        found = [t for t in tasks if t["id"] == tid]
        assert len(found) == 1
        assert found[0]["exception_type"] == "RetryableError"
        assert found[0]["retry_count"] == 3

    def test_dlq_filter_by_pipeline(self, client):
        """DLQ should support filtering by pipeline."""
        from src.db.database import SessionLocal
        from src.db.models import FailedTaskRecord

        db = SessionLocal()
        db.add(FailedTaskRecord(id=f"dg-{_uid()}", task_id="t1", pipeline="generate_doc_from_linear", exception_type="RetryableError", exception_message="err", status="failed"))
        db.add(FailedTaskRecord(id=f"qa-{_uid()}", task_id="t2", pipeline="run_doc_qa_sweep", exception_type="PermanentError", exception_message="err", status="failed"))
        db.commit()
        db.close()

        r = client.get("/api/admin/dlq?pipeline=generate_doc_from_linear", headers={"x-api-key": "test-internal-key"})
        tasks = r.json()["tasks"]
        assert all(t["pipeline"] == "generate_doc_from_linear" for t in tasks)

    def test_discard_removes_from_active_dlq(self, client):
        """Discarded task should no longer appear in failed DLQ list."""
        from src.db.database import SessionLocal
        from src.db.models import FailedTaskRecord

        tid = f"disc-{_uid()}"
        db = SessionLocal()
        db.add(FailedTaskRecord(id=tid, task_id="t3", pipeline="generate_changelog", exception_type="PermanentError", exception_message="Empty cycle", status="failed"))
        db.commit()
        db.close()

        # Discard
        r = client.post(f"/api/admin/dlq/{tid}/discard", headers={"x-api-key": "test-internal-key"})
        assert r.json()["status"] == "discarded"

        # Should not appear in failed list
        r = client.get("/api/admin/dlq?status=failed", headers={"x-api-key": "test-internal-key"})
        ids = [t["id"] for t in r.json()["tasks"]]
        assert tid not in ids

    def test_publish_failure_reverts_to_pending(self, client):
        """If publisher fails, job should revert to PENDING_REVIEW."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"revert-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="t", source_id="RG-FAIL",
            status=JobStatus.PENDING_REVIEW, output_mdx="content",
            target_path="guides/will-fail.mdx",
        ))
        db.commit()
        db.close()

        with patch("src.approval.publisher.DocPublisher") as MockPub:
            instance = MockPub.return_value
            instance.publish = AsyncMock(side_effect=Exception("GitHub API 403 Forbidden"))

            r = client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})

        assert r.json()["status"] == "approved_but_publish_failed"
        assert "403" in r.json()["error"]

        db = SessionLocal()
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job.status == JobStatus.PENDING_REVIEW, "Should revert to PENDING_REVIEW on publish failure"
        assert "Publish failed" in (job.reviewer_notes or "")
        db.close()


# ═══════════════════════════════════════════
# FULL LIFECYCLE: Create → Approve → Publish
# ═══════════════════════════════════════════

class TestFullLifecycle:
    def test_create_approve_publish_lifecycle(self, client):
        """Complete lifecycle: create job → approve → publish → verify."""
        from src.db.database import SessionLocal
        from src.db.models import DocJobRecord
        from src.schemas.models import JobStatus

        jid = f"lifecycle-{_uid()}"
        db = SessionLocal()
        db.add(DocJobRecord(
            id=jid, pipeline="DOC_GENERATE", source_type="linear_issue", source_id="RG-LIFE",
            status=JobStatus.PENDING_REVIEW,
            output_mdx="---\ntitle: Lifecycle Test\n---\nContent.",
            target_path="guides/lifecycle.mdx",
            doc_title="Lifecycle Test Guide",
            confidence="HIGH",
            token_usage={"model": "claude-sonnet-4-6", "input_tokens": 1000, "output_tokens": 500, "cost": 0.01},
        ))
        db.commit()
        db.close()

        # Step 1: Verify it shows in pending reviews
        r = client.get("/api/admin/reviews?status=PENDING_REVIEW", headers={"x-api-key": "test-internal-key"})
        assert r.status_code == 200
        ids = [j["id"] for j in r.json()["jobs"]]
        assert jid in ids

        # Step 2: Approve with mock publisher
        with patch("src.approval.publisher.DocPublisher") as MockPub:
            instance = MockPub.return_value
            instance.publish = AsyncMock(return_value={"pr_url": "https://github.com/retailgrid/docs/pull/99", "branch": "docs/b"})

            r = client.post(f"/api/admin/approve/{jid}", headers={"x-api-key": "test-internal-key"})

        assert r.json()["status"] == "published"

        # Step 3: Verify final DB state
        db = SessionLocal()
        job = db.query(DocJobRecord).filter_by(id=jid).first()
        assert job.status == JobStatus.PUBLISHED
        assert job.reviewed_at is not None
        assert job.published_at is not None
        assert job.pr_url == "https://github.com/retailgrid/docs/pull/99"
        db.close()

        # Step 4: Should NOT appear in pending reviews anymore
        r = client.get("/api/admin/reviews?status=PENDING_REVIEW", headers={"x-api-key": "test-internal-key"})
        ids = [j["id"] for j in r.json()["jobs"]]
        assert jid not in ids

        # Step 5: Stats should reflect the publish
        r = client.get("/api/admin/stats", headers={"x-api-key": "test-internal-key"})
        assert r.json()["published"] >= 1
