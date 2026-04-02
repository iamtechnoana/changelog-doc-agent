"""Tests for Pydantic schema validation."""

import pytest
from pydantic import ValidationError

from src.schemas.models import (
    ChangeCategory,
    ChangelogEntry,
    ChangelogItem,
    ConfidenceLevel,
    DocDraft,
    FeatureSummary,
    Inconsistency,
    InconsistencyReport,
)
from datetime import datetime


class TestFeatureSummary:
    def test_valid_feature_summary(self):
        summary = FeatureSummary(
            feature_name="Batch Price Update",
            description="Update prices for multiple products at once",
            user_benefit="Save time when managing large product catalogs",
            affected_module="pricing",
            linear_issue_id="RG-123",
        )
        assert summary.feature_name == "Batch Price Update"
        assert summary.affected_module == "pricing"
        assert summary.prerequisites == []

    def test_feature_summary_missing_required_field(self):
        with pytest.raises(ValidationError):
            FeatureSummary(
                feature_name="Test",
                # missing description, user_benefit, affected_module, linear_issue_id
            )


class TestDocDraft:
    def test_valid_doc_draft(self):
        draft = DocDraft(
            title="How to Update Prices in Bulk",
            description="Learn to update prices for multiple products",
            mdx_content="---\ntitle: Test\n---\nContent here",
            doc_type="user-guide",
            target_path="guides/bulk-pricing.mdx",
            nav_section="Pricing",
            confidence=ConfidenceLevel.HIGH,
            sources=["RG-123", "PR #45"],
        )
        assert draft.confidence == ConfidenceLevel.HIGH
        assert len(draft.sources) == 2

    def test_doc_draft_with_screenshot_placeholders(self):
        draft = DocDraft(
            title="Test",
            description="Test",
            mdx_content="content",
            doc_type="tutorial",
            target_path="tutorials/test.mdx",
            nav_section="Tutorials",
            confidence=ConfidenceLevel.MEDIUM,
            sources=["RG-100"],
            screenshot_placeholders=[
                "Workbook view with pricing columns visible",
                "Bulk update dialog after clicking 'Update All'",
            ],
        )
        assert len(draft.screenshot_placeholders) == 2


class TestChangelogEntry:
    def test_valid_changelog(self):
        entry = ChangelogEntry(
            version="2024.12",
            date="2024-12-01",
            items=[
                ChangelogItem(
                    title="Batch Price Updates",
                    description="You can now update prices for multiple products at once",
                    category=ChangeCategory.NEW_FEATURE,
                    linear_issue_id="RG-123",
                ),
                ChangelogItem(
                    title="Faster Workbook Loading",
                    description="Workbooks with 10,000+ products now load 3x faster",
                    category=ChangeCategory.IMPROVEMENT,
                    linear_issue_id="RG-124",
                ),
            ],
            mdx_content="---\ntitle: Changelog\n---\n# 2024.12",
            summary="Batch pricing and performance improvements",
        )
        assert len(entry.items) == 2
        assert entry.items[0].category == ChangeCategory.NEW_FEATURE


class TestInconsistencyReport:
    def test_valid_report(self):
        report = InconsistencyReport(
            scan_date=datetime.utcnow(),
            total_docs_scanned=15,
            inconsistencies=[
                Inconsistency(
                    doc_path="guides/pricing.mdx",
                    issue_type="wrong_terminology",
                    description="Doc says 'spreadsheet' but UI shows 'workbook'",
                    suggested_fix="Replace 'spreadsheet' with 'workbook'",
                    severity="high",
                ),
            ],
            summary="Found 1 terminology inconsistency",
        )
        assert report.total_docs_scanned == 15
        assert len(report.inconsistencies) == 1

    def test_empty_report(self):
        report = InconsistencyReport(
            scan_date=datetime.utcnow(),
            total_docs_scanned=10,
            inconsistencies=[],
            summary="No inconsistencies found",
        )
        assert len(report.inconsistencies) == 0
