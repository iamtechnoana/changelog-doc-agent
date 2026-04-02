"""Changelog pipeline — Linear cycle completion → user-friendly changelog.

Error handling strategy:
- Empty cycle → PermanentError (no retry)
- Issues without description → partial changelog with note
- Linear API errors → categorized (429→Retryable, 404→Permanent)
"""

import asyncio
import uuid

import httpx
import structlog
from pydantic import ValidationError

from src.agents.base import BaseAgent
from src.alerts import send_alert
from src.celery_app import celery_app
from src.db.database import SessionLocal
from src.db.models import DocJobRecord
from src.exceptions import CriticalError, PermanentError, RetryableError
from src.integrations.linear.client import LinearClient
from src.schemas.models import (
    ChangelogEntry,
    JobStatus,
    PipelineType,
)
from src.tasks.base import BaseTask

logger = structlog.get_logger(__name__)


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
def generate_changelog(self, cycle_id: str, cycle_data: dict):
    """Generate changelog from completed Linear cycle."""
    job_id = str(uuid.uuid4())
    db = SessionLocal()

    job = DocJobRecord(
        id=job_id,
        pipeline=PipelineType.CHANGELOG,
        source_type="linear_cycle",
        source_id=cycle_id,
        input_data=cycle_data,
    )
    db.add(job)
    db.commit()

    try:
        # Step 1: Fetch cycle and issues from Linear
        linear = LinearClient()
        loop = asyncio.get_event_loop()

        try:
            cycle = loop.run_until_complete(linear.get_cycle(cycle_id))
            issues = loop.run_until_complete(linear.get_cycle_issues(cycle_id))
        except httpx.TimeoutException:
            raise RetryableError(f"Linear API timeout for cycle {cycle_id}")
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            if status == 429:
                raise RetryableError(f"Linear rate limited")
            elif status == 404:
                raise PermanentError(f"Linear cycle not found: {cycle_id}")
            elif status >= 500:
                raise RetryableError(f"Linear server error: {status}")
            else:
                raise PermanentError(f"Linear client error: {status}")

        if not issues:
            raise PermanentError(f"Empty cycle {cycle_id} — no completed issues")

        # Check for issues with missing descriptions
        issues_with_desc = [i for i in issues if i.get("description")]
        missing_desc_count = len(issues) - len(issues_with_desc)
        desc_note = ""
        if missing_desc_count > 0:
            desc_note = f"\n\nNote: {missing_desc_count} of {len(issues)} issues have no description — changelog may be incomplete."
            logger.warning("Some issues lack descriptions", cycle_id=cycle_id, missing=missing_desc_count, total=len(issues))

        # Step 2: Generate changelog with Claude
        agent = BaseAgent()
        system_prompt = agent.load_prompt("changelog/v1.md")

        issues_text = _format_issues_for_changelog(issues)
        user_message = f"""## Cycle Info
Name: {cycle.get('name', f'Cycle #{cycle.get("number", "?")}')}
Period: {cycle.get('startsAt', '?')} → {cycle.get('endsAt', '?')}
Completed: {cycle.get('completedAt', '?')}

## Completed Issues ({len(issues)} total)
{issues_text}
{desc_note}

## Task
Generate a user-friendly changelog entry for this release cycle.
"""

        try:
            changelog, usage = agent.call(
                system_prompt=system_prompt,
                user_message=user_message,
                output_schema=ChangelogEntry,
            )
        except ValidationError as e:
            raise PermanentError(f"Changelog validation failed: {e}")
        except Exception as e:
            err_str = str(e).lower()
            if "timeout" in err_str or "timed out" in err_str or "overloaded" in err_str or "529" in err_str:
                raise RetryableError(f"Claude API timeout/overload during changelog: {e}")
            elif "rate" in err_str and "limit" in err_str or "429" in err_str:
                raise RetryableError(f"Claude API rate limited during changelog: {e}")
            elif "500" in err_str or "server" in err_str:
                raise RetryableError(f"Claude API server error during changelog: {e}")
            elif "auth" in err_str or "401" in err_str or "403" in err_str:
                raise CriticalError(f"Claude API auth failure during changelog: {e}")
            raise RetryableError(f"Claude API error during changelog: {e}")

        # Step 3: Save to DB
        job.status = JobStatus.PENDING_REVIEW
        job.output_mdx = changelog.mdx_content
        job.token_usage = usage
        if desc_note:
            job.reviewer_notes = f"{missing_desc_count} issues had no description"
        db.commit()

        logger.info("Changelog generation complete", job_id=job_id, cycle_id=cycle_id, items=len(changelog.items))
        return {"job_id": job_id, "status": "pending_review", "items": len(changelog.items)}

    except RetryableError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[RETRYABLE] {exc}"
        _safe_commit(db)
        logger.warning("Changelog retryable error", job_id=job_id, error=str(exc))
        raise self.retry(exc=exc)

    except PermanentError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[PERMANENT] {exc}"
        _safe_commit(db)
        logger.error("Changelog permanent failure", job_id=job_id, error=str(exc))

    except CriticalError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[CRITICAL] {exc}"
        _safe_commit(db)
        send_alert("critical", f"Changelog critical failure: {exc}", {"job_id": job_id, "cycle_id": cycle_id})

    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        _safe_commit(db)
        logger.error("Changelog unexpected error", job_id=job_id, error=str(exc), exc_info=True)
        raise self.retry(exc=exc)

    finally:
        db.close()


def _format_issues_for_changelog(issues: list[dict]) -> str:
    lines = []
    for issue in issues:
        labels = ", ".join(l.get("name", "") for l in issue.get("labels", {}).get("nodes", []))
        lines.append(
            f"- {issue.get('identifier', '?')}: {issue.get('title', 'Untitled')}"
            f"  [Labels: {labels or 'none'}]"
            f"\n  Description: {(issue.get('description', '') or 'No description')[:200]}"
        )
    return "\n".join(lines)


def _safe_commit(db):
    try:
        db.commit()
    except Exception:
        logger.error("DB commit failed during error handling", exc_info=True)
