"""Doc generation pipeline — Linear issue → Claude → MDX draft → DB.

Error handling strategy:
- Linear/GitHub API: 429/5xx → RetryableError, 404/4xx → PermanentError
- Claude API: timeout/5xx → RetryableError, validation → PermanentError
- RAG/ChromaDB: graceful degrade (continue without RAG context)
- DB: connection lost → CriticalError
"""

import asyncio
import uuid

import httpx
import structlog
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError as DBOperationalError

from src.agents.base import BaseAgent
from src.alerts import send_alert
from src.celery_app import celery_app
from src.db.database import SessionLocal
from src.db.models import DocJobRecord
from src.exceptions import CriticalError, PermanentError, RetryableError
from src.integrations.linear.client import LinearClient
from src.rag.store import DocStore
from src.schemas.models import (
    CodeChangeSummary,
    ConfidenceLevel,
    DocDraft,
    FeatureSummary,
    JobStatus,
    PipelineType,
)
from src.tasks.base import BaseTask
from src.validators.hallucination import HallucinationGuard

logger = structlog.get_logger(__name__)

MAX_DIFF_CHARS = 100_000


@celery_app.task(
    base=BaseTask,
    bind=True,
    max_retries=3,
    default_retry_delay=1,
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    soft_time_limit=300,
    acks_late=True,
)
def generate_doc_from_linear(self, issue_id: str, issue_data: dict):
    """Full doc generation pipeline triggered by Linear webhook."""
    job_id = str(uuid.uuid4())
    db = SessionLocal()

    try:
        job = DocJobRecord(
            id=job_id,
            pipeline=PipelineType.DOC_GENERATE,
            source_type="linear_issue",
            source_id=issue_id,
            input_data=issue_data,
        )
        db.add(job)
        db.commit()
    except DBOperationalError as e:
        raise CriticalError(f"DB connection lost during job creation: {e}")

    try:
        # Step 1: Get full issue details from Linear
        issue = _fetch_linear_issue(issue_id)

        if not issue.get("description"):
            raise PermanentError(f"Linear issue {issue_id} has no description — insufficient data")

        # Step 2: Extract feature summary using Claude
        agent = BaseAgent()
        system_prompt = agent.load_prompt("doc-generator/v1.md")

        feature_summary, usage_1 = _call_claude_safe(
            agent,
            system_prompt="""You are a product analyst. Extract a structured feature summary from this Linear issue.
Return JSON matching FeatureSummary schema.""",
            user_message=_format_issue_context(issue),
            output_schema=FeatureSummary,
            context="feature summary extraction",
        )

        # Step 3: Get related docs via RAG (graceful degrade)
        rag_context = _get_rag_context(
            f"{feature_summary.feature_name} {feature_summary.description}"
        )

        # Step 4: Generate MDX documentation
        user_message = _build_doc_generation_prompt(
            feature_summary=feature_summary,
            rag_context=rag_context,
        )

        doc_draft, usage_2 = _call_claude_safe(
            agent,
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=DocDraft,
            context="MDX doc generation",
        )

        # Step 5: Hallucination guard
        guard = HallucinationGuard()
        source_texts = [
            issue.get("description", ""),
            issue.get("title", ""),
            *(c.get("body", "") for c in issue.get("comments", {}).get("nodes", [])),
        ]
        validation = guard.validate(
            generated_content=doc_draft.mdx_content,
            source_texts=source_texts,
            confidence=doc_draft.confidence,
        )

        # Step 6: Save to DB
        total_usage = {
            "model": usage_2["model"],
            "input_tokens": usage_1["input_tokens"] + usage_2["input_tokens"],
            "output_tokens": usage_1["output_tokens"] + usage_2["output_tokens"],
            "cost": usage_1["cost"] + usage_2["cost"],
        }

        try:
            job.status = JobStatus.PENDING_REVIEW
            job.output_mdx = doc_draft.mdx_content
            job.target_path = doc_draft.target_path
            job.doc_title = doc_draft.title
            job.nav_section = doc_draft.nav_section
            job.confidence = ConfidenceLevel(validation["confidence"])
            job.token_usage = total_usage
            if validation["warnings"]:
                job.reviewer_notes = "Hallucination warnings: " + "; ".join(validation["warnings"])
            db.commit()
        except DBOperationalError as e:
            raise CriticalError(f"DB connection lost during save: {e}")

        logger.info("Doc generation complete", job_id=job_id, issue_id=issue_id, confidence=validation["confidence"])
        return {"job_id": job_id, "status": "pending_review", "confidence": validation["confidence"]}

    except RetryableError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[RETRYABLE] {exc}"
        _safe_commit(db)
        logger.warning("Doc generation retryable error", job_id=job_id, error=str(exc))
        raise self.retry(exc=exc)

    except PermanentError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[PERMANENT] {exc}"
        _safe_commit(db)
        logger.error("Doc generation permanent failure", job_id=job_id, error=str(exc))

    except CriticalError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[CRITICAL] {exc}"
        _safe_commit(db)
        send_alert("critical", f"Doc generation critical failure: {exc}", {"job_id": job_id, "issue_id": issue_id})

    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        _safe_commit(db)
        logger.error("Doc generation unexpected error", job_id=job_id, error=str(exc), exc_info=True)
        raise self.retry(exc=exc)

    finally:
        db.close()


@celery_app.task(
    base=BaseTask,
    bind=True,
    max_retries=3,
    default_retry_delay=1,
    retry_backoff=True,
    retry_jitter=True,
    soft_time_limit=300,
    acks_late=True,
)
def analyze_code_change(self, pr_number: int, pr_data: dict):
    """Analyze a merged PR for documentation impact."""
    job_id = str(uuid.uuid4())
    db = SessionLocal()

    job = DocJobRecord(
        id=job_id,
        pipeline=PipelineType.DOC_GENERATE,
        source_type="github_pr",
        source_id=str(pr_number),
        input_data=pr_data,
    )
    db.add(job)
    db.commit()

    try:
        # Truncate large diffs
        body = pr_data.get("body", "No description")
        if len(body) > MAX_DIFF_CHARS:
            logger.warning("PR body too large, truncating", pr_number=pr_number, original_len=len(body))
            body = body[:MAX_DIFF_CHARS] + "\n\n[TRUNCATED — original was too large]"

        agent = BaseAgent()
        summary, usage = _call_claude_safe(
            agent,
            system_prompt="""You are a code analyst. Analyze this PR and summarize what product areas
were affected and whether UI changes were made. Return JSON matching CodeChangeSummary schema.""",
            user_message=f"""PR #{pr_number}: {pr_data.get('title', '')}

Description: {body}

Changed files: {', '.join(f.get('filename', '') for f in pr_data.get('files', [])[:20])}
""",
            output_schema=CodeChangeSummary,
            context="code change analysis",
        )

        job.status = JobStatus.PENDING_REVIEW
        job.output_mdx = summary.summary
        job.token_usage = usage
        db.commit()

        return {"job_id": job_id, "summary": summary.summary}

    except RetryableError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[RETRYABLE] {exc}"
        _safe_commit(db)
        raise self.retry(exc=exc)

    except PermanentError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[PERMANENT] {exc}"
        _safe_commit(db)
        logger.error("Code analysis permanent failure", job_id=job_id, error=str(exc))

    except CriticalError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[CRITICAL] {exc}"
        _safe_commit(db)
        send_alert("critical", f"Code analysis critical failure: {exc}", {"job_id": job_id, "pr": pr_number})

    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        _safe_commit(db)
        raise self.retry(exc=exc)

    finally:
        db.close()


# --- Shared helpers with specific error handling ---

def _fetch_linear_issue(issue_id: str) -> dict:
    """Fetch Linear issue with httpx-level error categorization."""
    linear = LinearClient()
    try:
        return asyncio.get_event_loop().run_until_complete(linear.get_issue(issue_id))
    except httpx.TimeoutException:
        raise RetryableError(f"Linear API timeout for issue {issue_id}")
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        if status == 429:
            retry_after = e.response.headers.get("Retry-After", "60")
            raise RetryableError(f"Linear rate limited, retry after {retry_after}s")
        elif status == 404:
            raise PermanentError(f"Linear issue not found: {issue_id}")
        elif status >= 500:
            raise RetryableError(f"Linear server error: {status}")
        else:
            raise PermanentError(f"Linear client error: {status} - {e.response.text[:200]}")


def _call_claude_safe(agent, system_prompt, user_message, output_schema, context):
    """Call Claude with proper error categorization."""
    try:
        return agent.call(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=output_schema,
        )
    except ValidationError as e:
        raise PermanentError(f"{context} validation failed: {e}")
    except Exception as e:
        err_str = str(e).lower()
        if "timeout" in err_str or "timed out" in err_str:
            raise RetryableError(f"Claude API timeout during {context}")
        elif "overloaded" in err_str or "529" in err_str:
            raise RetryableError(f"Claude API overloaded during {context}")
        elif "rate" in err_str and "limit" in err_str or "429" in err_str:
            raise RetryableError(f"Claude API rate limited during {context}")
        elif "500" in err_str or "server" in err_str:
            raise RetryableError(f"Claude API server error during {context}")
        elif "auth" in err_str or "401" in err_str or "403" in err_str:
            raise CriticalError(f"Claude API auth failure during {context}: {e}")
        else:
            raise RetryableError(f"Claude API error during {context}: {e}")


def _get_rag_context(query: str) -> str:
    """Get RAG context — graceful degrade on failure."""
    try:
        rag = DocStore()
        related_docs = rag.query(query, n_results=3)
        if related_docs:
            return "\n\n---\n\n".join([chunk["content"] for chunk in related_docs])
        return ""
    except Exception as e:
        logger.warning("RAG retrieval failed, continuing without context", error=str(e))
        return ""


def _safe_commit(db):
    """Commit DB changes, silently handle failures (best-effort)."""
    try:
        db.commit()
    except Exception:
        logger.error("DB commit failed during error handling", exc_info=True)


def _format_issue_context(issue: dict) -> str:
    """Format Linear issue data into a clean context string for the LLM."""
    comments_text = ""
    comments = issue.get("comments", {}).get("nodes", [])
    if comments:
        comments_text = "\n\nComments:\n" + "\n".join(
            f"- {c.get('user', {}).get('name', 'Unknown')}: {c.get('body', '')}"
            for c in comments[:10]
        )

    return f"""Linear Issue: {issue.get('identifier', '')} — {issue.get('title', '')}

Project: {issue.get('project', {}).get('name', 'N/A')}
Team: {issue.get('team', {}).get('name', 'N/A')}
Labels: {', '.join(l.get('name', '') for l in issue.get('labels', {}).get('nodes', []))}

Description:
{issue.get('description', 'No description provided')}
{comments_text}
"""


def _build_doc_generation_prompt(
    feature_summary: FeatureSummary,
    rag_context: str,
    code_context: str | None = None,
) -> str:
    """Build the user message for doc generation with all context."""
    parts = [
        "## Feature Summary",
        f"Name: {feature_summary.feature_name}",
        f"Module: {feature_summary.affected_module}",
        f"Description: {feature_summary.description}",
        f"User Benefit: {feature_summary.user_benefit}",
    ]

    if feature_summary.prerequisites:
        parts.append(f"Prerequisites: {', '.join(feature_summary.prerequisites)}")

    if feature_summary.related_features:
        parts.append(f"Related Features: {', '.join(feature_summary.related_features)}")

    parts.append(f"Source: {feature_summary.linear_issue_id}")

    if code_context:
        parts.append(f"\n## Code Changes\n{code_context}")

    if rag_context:
        parts.append(f"\n## Related Existing Documentation\n{rag_context}")
    else:
        parts.append("\n## Related Existing Documentation\nNo related documentation found.")

    parts.append("\n## Task\nGenerate a complete Mintlify MDX documentation page for this feature.")

    return "\n".join(parts)
