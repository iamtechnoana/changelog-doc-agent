"""Pydantic schemas for all agent inputs/outputs.

Every LLM call returns structured output validated against these models.
Parse failure → retry with different temperature (max 2).
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# --- Enums ---

class PipelineType(str, Enum):
    DOC_GENERATE = "doc-generate"
    DOC_QA = "doc-qa"
    CHANGELOG = "changelog"
    STRUCTURE_ANALYSIS = "structure-analysis"


class JobStatus(str, Enum):
    PROCESSING = "processing"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    EDITING = "editing"
    REJECTED = "rejected"
    PUBLISHED = "published"
    FAILED = "failed"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ChangeCategory(str, Enum):
    NEW_FEATURE = "New Feature"
    IMPROVEMENT = "Improvement"
    BUG_FIX = "Bug Fix"
    DEPRECATION = "Deprecation"


# --- Linear Ingestion ---

class FeatureSummary(BaseModel):
    """Output of Linear issue analysis — what the feature does for the user."""
    feature_name: str = Field(description="User-facing feature name")
    description: str = Field(description="What this feature lets the user do")
    user_benefit: str = Field(description="Why a retail team member would care")
    affected_module: str = Field(description="Product area: pricing, forecasting, etc.")
    prerequisites: list[str] = Field(default_factory=list, description="What user needs before using this")
    related_features: list[str] = Field(default_factory=list, description="Related existing features")
    linear_issue_id: str = Field(description="Source Linear issue ID")


# --- Code Analysis ---

class CodeChangeSummary(BaseModel):
    """Output of GitHub PR analysis — what changed in the codebase."""
    changed_areas: list[str] = Field(description="Affected product areas")
    ui_changes: bool = Field(description="Whether UI was modified")
    new_endpoints: list[str] = Field(default_factory=list, description="New API endpoints added")
    breaking_changes: bool = Field(default=False)
    summary: str = Field(description="Plain-English summary of technical changes")
    pr_number: int
    pr_url: str


# --- Doc Generation ---

class DocDraft(BaseModel):
    """Generated documentation draft — MDX content ready for Mintlify."""
    title: str = Field(description="Page title for Mintlify frontmatter")
    description: str = Field(description="SEO description for frontmatter")
    mdx_content: str = Field(description="Full MDX content including frontmatter")
    doc_type: str = Field(description="user-guide | feature-doc | tutorial")
    target_path: str = Field(description="Path in docs repo: e.g. guides/pricing.mdx")
    nav_section: str = Field(description="mint.json navigation section")
    confidence: ConfidenceLevel
    sources: list[str] = Field(description="Linear issue IDs, PR numbers used as source")
    screenshot_placeholders: list[str] = Field(
        default_factory=list,
        description="UI locations where screenshots should be captured"
    )


# --- Doc QA ---

class Inconsistency(BaseModel):
    """Single inconsistency found between docs and live product."""
    doc_path: str = Field(description="Path of the affected doc file")
    issue_type: str = Field(description="outdated_screenshot | wrong_terminology | missing_step | broken_link")
    description: str = Field(description="What is wrong")
    suggested_fix: str = Field(description="Proposed correction")
    severity: str = Field(description="high | medium | low")


class InconsistencyReport(BaseModel):
    """Output of doc QA sweep — all issues found."""
    scan_date: datetime
    total_docs_scanned: int
    inconsistencies: list[Inconsistency]
    summary: str = Field(description="Overview of findings")


# --- Changelog ---

class ChangelogItem(BaseModel):
    """Single changelog entry."""
    title: str = Field(description="User-friendly change title")
    description: str = Field(description="What changed, in user language")
    category: ChangeCategory
    linear_issue_id: str


class ChangelogEntry(BaseModel):
    """Full changelog for a release cycle."""
    version: str = Field(description="Release version or cycle name")
    date: str = Field(description="Release date YYYY-MM-DD")
    items: list[ChangelogItem]
    mdx_content: str = Field(description="Ready-to-publish MDX")
    summary: str = Field(description="One-line release summary")


# --- Structure Analysis ---

class StructureSuggestion(BaseModel):
    """Single suggestion for docs structure improvement."""
    suggestion_type: str = Field(description="add_section | move_page | merge_pages | add_landing")
    description: str = Field(description="What to change")
    rationale: str = Field(description="Why this improves the docs")
    affected_paths: list[str] = Field(description="Docs paths affected")


class StructureReport(BaseModel):
    """Output of docs structure analysis."""
    current_page_count: int
    orphan_pages: list[str] = Field(description="Pages not in navigation")
    max_depth: int = Field(description="Deepest navigation level")
    suggestions: list[StructureSuggestion]
    proposed_nav: dict | None = Field(default=None, description="Proposed mint.json navigation")


# --- Job Record (DB) ---

class DocJob(BaseModel):
    """Represents a documentation job in the database."""
    id: str
    pipeline: PipelineType
    source_type: str  # linear_issue | github_pr | cron
    source_id: str | None = None
    status: JobStatus = JobStatus.PROCESSING
    input_data: dict | None = None
    output_mdx: str | None = None
    reviewer_notes: str | None = None
    confidence: ConfidenceLevel | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    reviewed_at: datetime | None = None
    published_at: datetime | None = None
    error_message: str | None = None
    token_usage: dict | None = None  # {model, input_tokens, output_tokens, cost}
