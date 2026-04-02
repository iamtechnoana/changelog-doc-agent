"""SQLAlchemy ORM models — DB-agnostic, PostgreSQL-ready."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.db.database import Base
from src.schemas.models import ConfidenceLevel, JobStatus, PipelineType


def _utcnow():
    return datetime.now(timezone.utc)


def _new_id():
    return str(uuid.uuid4())


class DocJobRecord(Base):
    __tablename__ = "doc_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    pipeline: Mapped[str] = mapped_column(Enum(PipelineType), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(
        Enum(JobStatus), nullable=False, default=JobStatus.PROCESSING
    )
    input_data: Mapped[dict | None] = mapped_column(JSON)
    output_mdx: Mapped[str | None] = mapped_column(Text)
    target_path: Mapped[str | None] = mapped_column(String(200))
    doc_title: Mapped[str | None] = mapped_column(String(200))
    nav_section: Mapped[str | None] = mapped_column(String(100))
    reviewer_notes: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[str | None] = mapped_column(Enum(ConfidenceLevel))
    error_message: Mapped[str | None] = mapped_column(Text)
    token_usage: Mapped[dict | None] = mapped_column(JSON)
    pr_url: Mapped[str | None] = mapped_column(String(500))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    published_at: Mapped[datetime | None] = mapped_column(DateTime)


class FailedTaskRecord(Base):
    __tablename__ = "failed_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    task_id: Mapped[str] = mapped_column(String(100), nullable=False)
    pipeline: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    input_data: Mapped[dict | None] = mapped_column(JSON)
    exception_type: Mapped[str] = mapped_column(String(50), nullable=False)
    exception_message: Mapped[str] = mapped_column(Text, nullable=False)
    traceback: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="failed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class TerminologyRecord(Base):
    __tablename__ = "terminology"

    term: Mapped[str] = mapped_column(String(100), primary_key=True)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    usage_context: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(50))  # ui_string | marketing | manual
