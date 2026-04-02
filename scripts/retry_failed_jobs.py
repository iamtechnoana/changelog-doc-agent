"""Retry failed jobs — re-queues failed pipeline jobs via Celery.

Usage: python scripts/retry_failed_jobs.py
       python scripts/retry_failed_jobs.py --pipeline doc-generate
       python scripts/retry_failed_jobs.py --job-id seed-005-failed
       make retry-failed
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.database import SessionLocal
from src.db.models import DocJobRecord
from src.schemas.models import JobStatus, PipelineType


def retry_failed_jobs(pipeline: str | None = None, job_id: str | None = None):
    db = SessionLocal()
    try:
        query = db.query(DocJobRecord).filter(DocJobRecord.status == JobStatus.FAILED)

        if job_id:
            query = query.filter(DocJobRecord.id == job_id)
        elif pipeline:
            pipeline_map = {
                "doc-generate": PipelineType.DOC_GENERATE,
                "doc-qa": PipelineType.DOC_QA,
                "changelog": PipelineType.CHANGELOG,
                "structure-analysis": PipelineType.STRUCTURE_ANALYSIS,
            }
            if pipeline not in pipeline_map:
                print(f"Unknown pipeline: {pipeline}")
                print(f"Available: {', '.join(pipeline_map.keys())}")
                return
            query = query.filter(DocJobRecord.pipeline == pipeline_map[pipeline])

        failed_jobs = query.all()

        if not failed_jobs:
            print("No failed jobs found.")
            return

        print(f"Found {len(failed_jobs)} failed job(s):\n")

        for job in failed_jobs:
            print(f"  {job.id[:12]}... | {job.pipeline.value if hasattr(job.pipeline, 'value') else job.pipeline} | {job.source_type}:{job.source_id}")
            print(f"    Error: {(job.error_message or 'unknown')[:80]}")

            # Re-dispatch based on pipeline type
            pipeline_type = job.pipeline.value if hasattr(job.pipeline, 'value') else job.pipeline

            if pipeline_type == "doc-generate" and job.source_type == "linear_issue":
                from src.pipelines.doc_generate import generate_doc_from_linear
                task = generate_doc_from_linear.delay(
                    issue_id=job.source_id,
                    issue_data=job.input_data or {},
                )
                print(f"    Re-queued → Celery task: {task.id}")

            elif pipeline_type == "doc-generate" and job.source_type == "github_pr":
                from src.pipelines.doc_generate import analyze_code_change
                task = analyze_code_change.delay(
                    pr_number=int(job.source_id),
                    pr_data=job.input_data or {},
                )
                print(f"    Re-queued → Celery task: {task.id}")

            elif pipeline_type == "doc-qa":
                from src.pipelines.doc_qa import run_doc_qa_sweep
                task = run_doc_qa_sweep.delay()
                print(f"    Re-queued → Celery task: {task.id}")

            elif pipeline_type == "changelog":
                from src.pipelines.changelog import generate_changelog
                task = generate_changelog.delay(
                    cycle_id=job.source_id,
                    cycle_data=job.input_data or {},
                )
                print(f"    Re-queued → Celery task: {task.id}")

            else:
                print(f"    Skipped — no retry handler for {pipeline_type}/{job.source_type}")
                continue

            # Reset job status
            job.status = JobStatus.PROCESSING
            job.error_message = None

        db.commit()
        print(f"\nRetried {len(failed_jobs)} job(s).")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Retry failed doc agent jobs")
    parser.add_argument("--pipeline", help="Filter by pipeline: doc-generate, doc-qa, changelog, structure-analysis")
    parser.add_argument("--job-id", help="Retry a specific job by ID")
    args = parser.parse_args()

    retry_failed_jobs(pipeline=args.pipeline, job_id=args.job_id)
