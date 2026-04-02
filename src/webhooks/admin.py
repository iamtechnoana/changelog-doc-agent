"""Admin API endpoints — DLQ management, job approval/rejection, stats.

Protected by internal API key (same as n8n triggers).
"""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.db.database import get_db
from src.db.models import DocJobRecord, FailedTaskRecord
from src.schemas.models import JobStatus
from src.webhooks.security import verify_internal_api_key

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(verify_internal_api_key)])


# --- Request models ---

class RejectRequest(BaseModel):
    reason: str = "No reason provided"


# --- DLQ Endpoints ---

@router.get("/dlq")
def list_failed_tasks(
    pipeline: str | None = None,
    status: str = "failed",
    db: Session = Depends(get_db),
):
    """List failed tasks from DLQ."""
    query = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == status)
    if pipeline:
        query = query.filter(FailedTaskRecord.pipeline == pipeline)
    tasks = query.order_by(FailedTaskRecord.created_at.desc()).limit(50).all()
    return {
        "count": len(tasks),
        "tasks": [
            {
                "id": t.id,
                "task_id": t.task_id,
                "pipeline": t.pipeline,
                "exception_type": t.exception_type,
                "exception_message": t.exception_message[:200],
                "retry_count": t.retry_count,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in tasks
        ],
    }


@router.post("/retry-failed/{task_record_id}")
def retry_failed_task(task_record_id: str, db: Session = Depends(get_db)):
    """Retry a single failed task from DLQ."""
    record = db.query(FailedTaskRecord).filter_by(id=task_record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Failed task not found")

    if record.status != "failed":
        raise HTTPException(status_code=400, detail=f"Task status is '{record.status}', not 'failed'")

    # Re-dispatch based on pipeline
    task = _dispatch_retry(record)
    if not task:
        raise HTTPException(status_code=400, detail=f"No retry handler for pipeline '{record.pipeline}'")

    record.status = "retrying"
    record.retry_count += 1
    db.commit()

    logger.info("DLQ task retried", task_record_id=task_record_id, pipeline=record.pipeline)
    return {"status": "retrying", "new_task_id": task.id}


@router.post("/retry-failed")
def retry_all_failed(pipeline: str | None = None, db: Session = Depends(get_db)):
    """Retry all failed tasks, optionally filtered by pipeline."""
    query = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "failed")
    if pipeline:
        query = query.filter(FailedTaskRecord.pipeline == pipeline)

    records = query.all()
    retried = 0
    for record in records:
        task = _dispatch_retry(record)
        if task:
            record.status = "retrying"
            record.retry_count += 1
            retried += 1

    db.commit()
    logger.info("DLQ bulk retry", pipeline=pipeline, retried=retried, total=len(records))
    return {"retried": retried, "total": len(records)}


@router.post("/dlq/{task_record_id}/discard")
def discard_failed_task(task_record_id: str, db: Session = Depends(get_db)):
    """Mark a failed task as discarded (won't be retried)."""
    record = db.query(FailedTaskRecord).filter_by(id=task_record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Failed task not found")

    record.status = "discarded"
    record.resolved_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "discarded"}


# --- Job Approval/Rejection ---

@router.post("/approve/{job_id}")
async def approve_job(job_id: str, db: Session = Depends(get_db)):
    """Approve a pending review job and trigger publishing."""
    job = db.query(DocJobRecord).filter_by(id=job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.PENDING_REVIEW:
        raise HTTPException(status_code=400, detail=f"Job status is '{job.status}', not 'pending_review'")

    job.status = JobStatus.APPROVED
    job.reviewed_at = datetime.now(timezone.utc)
    db.commit()

    # Trigger publishing if there's content to publish
    pr_url = None
    if job.output_mdx:
        from src.approval.publisher import DocPublisher

        target_path = job.target_path or f"generated/{job.id[:8]}.mdx"
        title = job.doc_title or f"Auto-generated doc ({job.pipeline})"
        pipeline = job.pipeline.value if hasattr(job.pipeline, "value") else str(job.pipeline)

        try:
            publisher = DocPublisher()
            result = await publisher.publish(
                job_id=job.id,
                mdx_content=job.output_mdx,
                target_path=target_path,
                title=title,
                pipeline=pipeline,
            )
            job.status = JobStatus.PUBLISHED
            job.published_at = datetime.now(timezone.utc)
            job.pr_url = result.get("pr_url", "")
            db.commit()
            pr_url = result.get("pr_url")
            logger.info("Job approved and published", job_id=job_id, pr_url=pr_url)
        except Exception as e:
            # Publish failed — revert to PENDING_REVIEW so user can retry
            job.status = JobStatus.PENDING_REVIEW
            job.reviewer_notes = (job.reviewer_notes or "") + f"\nPublish failed: {e}"
            db.commit()
            logger.error("Publish failed after approval", job_id=job_id, error=str(e))
            return {"status": "approved_but_publish_failed", "job_id": job_id, "error": str(e)}

    return {"status": "published" if pr_url else "approved", "job_id": job_id, "pr_url": pr_url}


@router.post("/reject/{job_id}")
def reject_job(job_id: str, body: RejectRequest, db: Session = Depends(get_db)):
    """Reject a pending review job with a reason."""
    job = db.query(DocJobRecord).filter_by(id=job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.PENDING_REVIEW:
        raise HTTPException(status_code=400, detail=f"Job status is '{job.status}', not 'pending_review'")

    job.status = JobStatus.REJECTED
    job.reviewed_at = datetime.now(timezone.utc)
    job.reviewer_notes = body.reason
    db.commit()

    logger.info("Job rejected", job_id=job_id, reason=body.reason)
    return {"status": "rejected", "job_id": job_id}


# --- Stats ---

@router.get("/reviews")
def list_reviews(
    status: str | None = None,
    pipeline: str | None = None,
    db: Session = Depends(get_db),
):
    """List doc jobs, optionally filtered by status and pipeline."""
    query = db.query(DocJobRecord)
    if status:
        query = query.filter(DocJobRecord.status == status)
    if pipeline:
        query = query.filter(DocJobRecord.pipeline == pipeline)

    jobs = query.order_by(DocJobRecord.created_at.desc()).limit(50).all()
    return {
        "count": len(jobs),
        "jobs": [
            {
                "id": j.id,
                "pipeline": j.pipeline.value if hasattr(j.pipeline, "value") else str(j.pipeline),
                "source_type": j.source_type,
                "source_id": j.source_id,
                "status": j.status.value if hasattr(j.status, "value") else str(j.status),
                "confidence": j.confidence.value if hasattr(j.confidence, "value") and j.confidence else None,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in jobs
        ],
    }


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Pipeline stats summary."""
    total = db.query(DocJobRecord).count()
    pending = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.PENDING_REVIEW).count()
    published = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.PUBLISHED).count()
    rejected = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.REJECTED).count()
    failed = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.FAILED).count()

    dlq_failed = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "failed").count()
    dlq_resolved = db.query(FailedTaskRecord).filter(FailedTaskRecord.status == "resolved").count()

    # Cost
    all_jobs = db.query(DocJobRecord).filter(DocJobRecord.token_usage.isnot(None)).all()
    total_cost = sum((j.token_usage or {}).get("cost", 0) for j in all_jobs)

    return {
        "total": total,
        "pending": pending,
        "published": published,
        "rejected": rejected,
        "failed": failed,
        "dlq_failed": dlq_failed,
        "dlq_resolved": dlq_resolved,
        "total_cost": round(total_cost, 4),
    }


# --- Worker Health ---

@router.get("/worker-status")
def get_worker_status():
    """Check Celery worker status via inspect."""
    from src.celery_app import celery_app

    try:
        inspector = celery_app.control.inspect(timeout=3)
        active = inspector.active() or {}
        stats = inspector.stats() or {}

        workers = []
        for name, tasks in active.items():
            workers.append({
                "name": name,
                "active_tasks": len(tasks),
                "pool": stats.get(name, {}).get("pool", {}).get("implementation", "unknown"),
            })

        return {
            "status": "ok" if workers else "no_workers",
            "worker_count": len(workers),
            "workers": workers,
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "worker_count": 0, "workers": []}


# --- Helper ---

def _dispatch_retry(record: FailedTaskRecord):
    """Re-dispatch a failed task to the appropriate pipeline."""
    input_data = record.input_data or {}
    kwargs = input_data.get("kwargs", {})

    pipeline = record.pipeline

    if pipeline == "generate_doc_from_linear":
        from src.pipelines.doc_generate import generate_doc_from_linear
        return generate_doc_from_linear.delay(
            issue_id=kwargs.get("issue_id", ""),
            issue_data=kwargs.get("issue_data", {}),
        )
    elif pipeline == "analyze_code_change":
        from src.pipelines.doc_generate import analyze_code_change
        return analyze_code_change.delay(
            pr_number=int(kwargs.get("pr_number", 0)),
            pr_data=kwargs.get("pr_data", {}),
        )
    elif pipeline == "generate_changelog":
        from src.pipelines.changelog import generate_changelog
        return generate_changelog.delay(
            cycle_id=kwargs.get("cycle_id", ""),
            cycle_data=kwargs.get("cycle_data", {}),
        )
    elif pipeline == "run_doc_qa_sweep":
        from src.pipelines.doc_qa import run_doc_qa_sweep
        return run_doc_qa_sweep.delay()
    elif pipeline == "analyze_doc_structure":
        from src.pipelines.structure_analyze import analyze_doc_structure
        return analyze_doc_structure.delay()

    return None
