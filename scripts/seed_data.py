"""Seed test data — populates DB with sample jobs and terminology.

Usage: python scripts/seed_data.py
       make seed
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import datetime, timezone

from src.db.database import SessionLocal
from src.db.models import DocJobRecord, TerminologyRecord
from src.schemas.models import ConfidenceLevel, JobStatus, PipelineType


def seed_terminology():
    """Insert RetailGrid product terminology for RAG consistency."""
    terms = [
        ("workbook", "The main data workspace in RetailGrid where users view and edit product data in a spreadsheet-like interface", "Always use 'workbook' — never 'spreadsheet', 'table', or 'sheet'", "ui_string"),
        ("workspace", "The top-level container that holds workbooks, settings, and team configuration", "Always use 'workspace' — never 'dashboard' or 'homepage'", "ui_string"),
        ("column", "A data field in a workbook (e.g. Price, Margin, Forecast)", "Always use 'column' — never 'field' or 'attribute'", "ui_string"),
        ("template", "A pre-configured workbook layout with predefined columns and rules", "Always use 'template' — never 'preset' or 'layout'", "ui_string"),
        ("enrichment", "Automated data enhancement that adds external data to workbook columns", "Always use 'enrichment' — never 'data augmentation' or 'enhancement'", "ui_string"),
        ("pricing rule", "An automated rule that adjusts product prices based on defined conditions", "Use 'pricing rule' — never 'pricing algorithm' or 'price formula'", "ui_string"),
        ("assortment", "The curated selection of products for a specific store, region, or channel", "Use 'assortment' — standard retail term", "marketing"),
        ("forecast", "AI-generated demand prediction for products over a future time period", "Use 'forecast' — never 'prediction model' or 'projection'", "ui_string"),
        ("promotion", "A time-limited pricing or marketing campaign for selected products", "Use 'promotion' — never 'discount event' or 'sale'", "marketing"),
        ("import", "Bringing external data (CSV, Excel) into a RetailGrid workbook", "Use 'import' — as in 'Import your CSV file'", "ui_string"),
    ]

    db = SessionLocal()
    try:
        for term, definition, context, source in terms:
            existing = db.query(TerminologyRecord).filter_by(term=term).first()
            if not existing:
                db.add(TerminologyRecord(
                    term=term,
                    definition=definition,
                    usage_context=context,
                    source=source,
                ))
        db.commit()
        print(f"Seeded {len(terms)} terminology entries")
    finally:
        db.close()


def seed_sample_jobs():
    """Insert sample doc jobs for dashboard testing."""
    jobs = [
        {
            "id": "seed-001-doc-gen",
            "pipeline": PipelineType.DOC_GENERATE,
            "source_type": "linear_issue",
            "source_id": "RG-142",
            "status": JobStatus.PENDING_REVIEW,
            "output_mdx": """---
title: "How to Update Prices in Bulk"
description: "Learn to update prices for multiple products at once"
icon: "dollar-sign"
---

Update prices for hundreds of products in a single action instead of editing them one by one.

## Prerequisites

- You have a workbook with pricing columns set up
- You have edit permissions in your workspace

<Steps>
  <Step title="Open your pricing workbook">
    Navigate to your workspace and open the workbook containing the products you want to update.
  </Step>
  <Step title="Select products">
    Click the checkbox next to each product, or use **Select All** to choose all visible products.

    <!-- SCREENSHOT: Workbook view with checkboxes visible -->
  </Step>
  <Step title="Click Bulk Update">
    Click the **Bulk Update** button in the toolbar above the workbook.

    <!-- SCREENSHOT: Toolbar with Bulk Update button highlighted -->
  </Step>
  <Step title="Set new prices">
    Choose the pricing column to update, enter the new value or formula, and click **Apply**.
  </Step>
</Steps>

## What to Expect

All selected products will show updated prices immediately. Changes are saved automatically.

<Note>
Bulk updates are logged in the workbook history. You can undo changes within 24 hours.
</Note>
""",
            "confidence": ConfidenceLevel.HIGH,
            "token_usage": {"model": "claude-sonnet-4-6-20250514", "input_tokens": 2340, "output_tokens": 890, "cost": 0.0204},
        },
        {
            "id": "seed-002-changelog",
            "pipeline": PipelineType.CHANGELOG,
            "source_type": "linear_cycle",
            "source_id": "cycle-2024-12",
            "status": JobStatus.PENDING_REVIEW,
            "output_mdx": """---
title: "Changelog — December 2024"
description: "What's new in RetailGrid this month"
---

# December 2024

Bulk pricing, faster workbooks, and improved forecasting.

## New Features

- **Bulk Price Update**: You can now update prices for multiple products at once — select products, click Bulk Update, and apply changes in seconds.
- **CSV Import Templates**: Save your import column mappings as templates so you don't have to configure them every time.

## Improvements

- **Faster Workbook Loading**: Workbooks with 10,000+ products now load 3x faster.
- **Forecast Accuracy**: Improved demand forecasting model with 15% better accuracy for seasonal products.

## Bug Fixes

- **Fixed**: Column filters were reset when switching between workbook tabs.
- **Fixed**: Export to CSV was missing the last row of data in some workbooks.
""",
            "confidence": ConfidenceLevel.HIGH,
            "token_usage": {"model": "claude-sonnet-4-6-20250514", "input_tokens": 1800, "output_tokens": 650, "cost": 0.0152},
        },
        {
            "id": "seed-003-qa",
            "pipeline": PipelineType.DOC_QA,
            "source_type": "cron",
            "source_id": "daily-qa-sweep",
            "status": JobStatus.PENDING_REVIEW,
            "output_mdx": """{
  "scan_date": "2024-12-15T02:00:00Z",
  "total_docs_scanned": 12,
  "inconsistencies": [
    {
      "doc_path": "guides/getting-started.mdx",
      "issue_type": "wrong_terminology",
      "description": "Doc says 'Open your spreadsheet' but UI shows 'Open your workbook'",
      "suggested_fix": "Replace 'spreadsheet' with 'workbook' on line 23",
      "severity": "high"
    },
    {
      "doc_path": "guides/import-csv.mdx",
      "issue_type": "missing_step",
      "description": "Doc doesn't mention the new 'Save as Template' checkbox added in the import dialog",
      "suggested_fix": "Add step after column mapping: 'Optionally check Save as Template to reuse this mapping'",
      "severity": "medium"
    }
  ],
  "summary": "Found 2 inconsistencies across 12 docs"
}""",
            "confidence": ConfidenceLevel.MEDIUM,
            "token_usage": {"model": "claude-haiku-4-5-20251001", "input_tokens": 8500, "output_tokens": 320, "cost": 0.0081},
        },
        {
            "id": "seed-004-published",
            "pipeline": PipelineType.DOC_GENERATE,
            "source_type": "linear_issue",
            "source_id": "RG-138",
            "status": JobStatus.PUBLISHED,
            "output_mdx": "Published doc content...",
            "confidence": ConfidenceLevel.HIGH,
            "published_at": datetime(2024, 12, 10, 14, 30, tzinfo=timezone.utc),
            "reviewed_at": datetime(2024, 12, 10, 14, 25, tzinfo=timezone.utc),
            "token_usage": {"model": "claude-sonnet-4-6-20250514", "input_tokens": 2100, "output_tokens": 780, "cost": 0.0180},
        },
        {
            "id": "seed-005-failed",
            "pipeline": PipelineType.DOC_GENERATE,
            "source_type": "linear_issue",
            "source_id": "RG-145",
            "status": JobStatus.FAILED,
            "error_message": "Claude API timeout after 3 retries (exponential backoff: 1s, 2s, 4s)",
            "token_usage": {"model": "claude-sonnet-4-6-20250514", "input_tokens": 500, "output_tokens": 0, "cost": 0.0015},
        },
    ]

    db = SessionLocal()
    try:
        for job_data in jobs:
            existing = db.query(DocJobRecord).filter_by(id=job_data["id"]).first()
            if not existing:
                db.add(DocJobRecord(**job_data))
        db.commit()
        print(f"Seeded {len(jobs)} sample jobs")
    finally:
        db.close()


if __name__ == "__main__":
    print("Seeding database...")
    seed_terminology()
    seed_sample_jobs()
    print("Done!")
