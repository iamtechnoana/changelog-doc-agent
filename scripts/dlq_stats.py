"""DLQ stats — shows failed task counts by pipeline and status.

Usage: python scripts/dlq_stats.py
       make dlq-stats
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.database import SessionLocal
from src.db.models import FailedTaskRecord


def show_stats():
    db = SessionLocal()
    try:
        total = db.query(FailedTaskRecord).count()
        failed = db.query(FailedTaskRecord).filter_by(status="failed").count()
        retrying = db.query(FailedTaskRecord).filter_by(status="retrying").count()
        resolved = db.query(FailedTaskRecord).filter_by(status="resolved").count()
        discarded = db.query(FailedTaskRecord).filter_by(status="discarded").count()

        print("=" * 45)
        print("  DLQ STATS")
        print("=" * 45)
        print(f"  Total:     {total}")
        print(f"  Failed:    {failed}")
        print(f"  Retrying:  {retrying}")
        print(f"  Resolved:  {resolved}")
        print(f"  Discarded: {discarded}")

        # By pipeline
        pipelines = db.query(
            FailedTaskRecord.pipeline,
            FailedTaskRecord.status,
        ).all()

        by_pipeline = {}
        for p, s in pipelines:
            by_pipeline.setdefault(p, {})
            by_pipeline[p][s] = by_pipeline[p].get(s, 0) + 1

        if by_pipeline:
            print(f"\n  BY PIPELINE")
            print(f"  {'-' * 40}")
            for p, counts in sorted(by_pipeline.items()):
                parts = ", ".join(f"{s}={c}" for s, c in counts.items())
                print(f"  {p:35s} {parts}")

        print("=" * 45)
    finally:
        db.close()


if __name__ == "__main__":
    show_stats()
