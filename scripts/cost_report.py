"""Cost report — summarizes Claude API usage and costs.

Usage: python scripts/cost_report.py
       python scripts/cost_report.py --days 7
       python scripts/cost_report.py --pipeline doc-generate
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.database import SessionLocal
from src.db.models import DocJobRecord


def generate_cost_report(days: int = 30, pipeline: str | None = None):
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        query = db.query(DocJobRecord).filter(
            DocJobRecord.created_at >= cutoff,
            DocJobRecord.token_usage.isnot(None),
        )

        if pipeline:
            query = query.filter(DocJobRecord.pipeline == pipeline)

        jobs = query.all()

        if not jobs:
            print(f"No jobs with token usage in the last {days} days.")
            return

        # Aggregate
        total_cost = 0.0
        total_input = 0
        total_output = 0
        by_pipeline = {}
        by_model = {}
        by_status = {}

        for job in jobs:
            usage = job.token_usage or {}
            cost = usage.get("cost", 0)
            inp = usage.get("input_tokens", 0)
            out = usage.get("output_tokens", 0)
            model = usage.get("model", "unknown")
            p = job.pipeline.value if hasattr(job.pipeline, "value") else str(job.pipeline)
            s = job.status.value if hasattr(job.status, "value") else str(job.status)

            total_cost += cost
            total_input += inp
            total_output += out

            by_pipeline.setdefault(p, {"cost": 0, "count": 0})
            by_pipeline[p]["cost"] += cost
            by_pipeline[p]["count"] += 1

            by_model.setdefault(model, {"cost": 0, "input": 0, "output": 0})
            by_model[model]["cost"] += cost
            by_model[model]["input"] += inp
            by_model[model]["output"] += out

            by_status.setdefault(s, 0)
            by_status[s] += 1

        # Print report
        print(f"{'=' * 60}")
        print(f"  COST REPORT — Last {days} days")
        print(f"{'=' * 60}")
        print(f"  Total jobs:         {len(jobs)}")
        print(f"  Total cost:         ${total_cost:.4f}")
        print(f"  Total input tokens: {total_input:,}")
        print(f"  Total output tokens:{total_output:,}")
        print(f"  Avg cost/job:       ${total_cost / len(jobs):.4f}")

        print(f"\n  BY PIPELINE")
        print(f"  {'-' * 50}")
        for p, data in sorted(by_pipeline.items()):
            print(f"  {p:25s} {data['count']:4d} jobs  ${data['cost']:.4f}")

        print(f"\n  BY MODEL")
        print(f"  {'-' * 50}")
        for m, data in sorted(by_model.items()):
            print(f"  {m:40s}")
            print(f"    Cost: ${data['cost']:.4f}  Input: {data['input']:,}  Output: {data['output']:,}")

        print(f"\n  BY STATUS")
        print(f"  {'-' * 50}")
        for s, count in sorted(by_status.items()):
            print(f"  {s:20s} {count:4d}")

        print(f"{'=' * 60}")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Claude API cost report")
    parser.add_argument("--days", type=int, default=30, help="Report period in days (default: 30)")
    parser.add_argument("--pipeline", help="Filter by pipeline type")
    args = parser.parse_args()

    generate_cost_report(days=args.days, pipeline=args.pipeline)
