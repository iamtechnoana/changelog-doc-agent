"""Structure analysis pipeline — audit docs navigation and hierarchy.

Error handling:
- mint.json not found → PermanentError
- Unreadable MDX files → skip, partial analysis
"""

import asyncio
import uuid

import structlog
from pydantic import ValidationError

from src.agents.base import BaseAgent
from src.alerts import send_alert
from src.celery_app import celery_app
from src.db.database import SessionLocal
from src.db.models import DocJobRecord
from src.exceptions import CriticalError, PermanentError, RetryableError
from src.integrations.mintlify.client import MintlifyClient
from src.schemas.models import (
    JobStatus,
    PipelineType,
    StructureReport,
)
from src.tasks.base import BaseTask

logger = structlog.get_logger(__name__)


@celery_app.task(
    base=BaseTask,
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    retry_backoff=True,
    retry_jitter=True,
    soft_time_limit=300,
    acks_late=True,
)
def analyze_doc_structure(self):
    """Analyze Mintlify docs structure and propose improvements."""
    job_id = str(uuid.uuid4())
    db = SessionLocal()

    job = DocJobRecord(
        id=job_id,
        pipeline=PipelineType.STRUCTURE_ANALYSIS,
        source_type="cron",
        source_id="weekly-structure-analysis",
    )
    db.add(job)
    db.commit()

    try:
        mintlify = MintlifyClient()
        loop = asyncio.get_event_loop()

        # mint.json is critical
        try:
            navigation = loop.run_until_complete(mintlify.get_navigation())
        except Exception as e:
            raise PermanentError(f"mint.json not found or unreadable: {e}")

        # MDX files — skip unreadable ones
        try:
            doc_files = loop.run_until_complete(mintlify.list_doc_files())
        except Exception as e:
            raise RetryableError(f"Failed to list doc files: {e}")

        if not doc_files:
            raise PermanentError("No MDX files found in docs repo")

        agent = BaseAgent()
        system_prompt = """You are a documentation architect. Analyze the Mintlify docs structure
and suggest improvements. Check for:
- Missing landing pages for product modules
- Navigation depth (should be max 3 levels)
- Orphan pages (files not referenced in navigation)
- Logical grouping of content
- Gaps where documentation should exist but doesn't

Return JSON matching StructureReport schema:
{
  "current_page_count": int,
  "orphan_pages": ["path1.mdx", "path2.mdx"],
  "max_depth": int,
  "suggestions": [
    {
      "suggestion_type": "add_section | move_page | merge_pages | add_landing",
      "description": "What to change",
      "rationale": "Why this improves the docs",
      "affected_paths": ["path1.mdx"]
    }
  ],
  "proposed_nav": null or {updated mint.json navigation object}
}"""

        user_message = f"""## Current Navigation (mint.json)
```json
{str(navigation)[:3000]}
```

## All Doc Files ({len(doc_files)} total)
{chr(10).join(f'- {f}' for f in doc_files)}

## Task
Analyze this docs structure and propose improvements.
"""

        try:
            report, usage = agent.call(
                system_prompt=system_prompt,
                user_message=user_message,
                output_schema=StructureReport,
            )
        except ValidationError as e:
            raise PermanentError(f"Structure analysis validation failed: {e}")
        except Exception as e:
            err_str = str(e).lower()
            if "timeout" in err_str or "timed out" in err_str or "overloaded" in err_str or "529" in err_str:
                raise RetryableError(f"Claude API timeout/overload during structure analysis: {e}")
            elif "rate" in err_str and "limit" in err_str or "429" in err_str:
                raise RetryableError(f"Claude API rate limited during structure analysis: {e}")
            elif "500" in err_str or "server" in err_str:
                raise RetryableError(f"Claude API server error during structure analysis: {e}")
            elif "auth" in err_str or "401" in err_str or "403" in err_str:
                raise CriticalError(f"Claude API auth failure during structure analysis: {e}")
            raise RetryableError(f"Claude API error during structure analysis: {e}")

        job.status = JobStatus.PENDING_REVIEW
        job.output_mdx = report.model_dump_json(indent=2)
        job.token_usage = usage
        db.commit()

        logger.info("Structure analysis complete", job_id=job_id, suggestions=len(report.suggestions))
        return {"job_id": job_id, "suggestions": len(report.suggestions)}

    except RetryableError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[RETRYABLE] {exc}"
        _safe_commit(db)
        raise self.retry(exc=exc)

    except PermanentError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[PERMANENT] {exc}"
        _safe_commit(db)
        logger.error("Structure analysis permanent failure", job_id=job_id, error=str(exc))

    except CriticalError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[CRITICAL] {exc}"
        _safe_commit(db)
        send_alert("critical", f"Structure analysis critical failure: {exc}", {"job_id": job_id})

    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        _safe_commit(db)
        logger.error("Structure analysis unexpected error", job_id=job_id, error=str(exc), exc_info=True)
        raise self.retry(exc=exc)

    finally:
        db.close()


def _safe_commit(db):
    try:
        db.commit()
    except Exception:
        logger.error("DB commit failed during error handling", exc_info=True)
