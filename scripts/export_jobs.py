"""Export jobs — dumps job data to JSON for backup or analysis.

Usage: python scripts/export_jobs.py
       python scripts/export_jobs.py --status published --output exports/published.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.database import SessionLocal
from src.db.models import DocJobRecord


def export_jobs(status: str | None = None, output: str = "exports/jobs.json"):
    db = SessionLocal()
    try:
        query = db.query(DocJobRecord)
        if status:
            query = query.filter(DocJobRecord.status == status)

        jobs = query.order_by(DocJobRecord.created_at.desc()).all()

        if not jobs:
            print("No jobs found.")
            return

        data = []
        for job in jobs:
            data.append({
                "id": job.id,
                "pipeline": job.pipeline.value if hasattr(job.pipeline, "value") else str(job.pipeline),
                "source_type": job.source_type,
                "source_id": job.source_id,
                "status": job.status.value if hasattr(job.status, "value") else str(job.status),
                "confidence": job.confidence.value if hasattr(job.confidence, "value") and job.confidence else None,
                "error_message": job.error_message,
                "token_usage": job.token_usage,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "reviewed_at": job.reviewed_at.isoformat() if job.reviewed_at else None,
                "published_at": job.published_at.isoformat() if job.published_at else None,
                "output_mdx_length": len(job.output_mdx) if job.output_mdx else 0,
            })

        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

        print(f"Exported {len(data)} jobs to {output_path}")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export doc agent jobs to JSON")
    parser.add_argument("--status", help="Filter by status: processing, pending_review, approved, published, failed")
    parser.add_argument("--output", default="exports/jobs.json", help="Output file path")
    args = parser.parse_args()

    export_jobs(status=args.status, output=args.output)
