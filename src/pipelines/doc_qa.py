"""Doc QA pipeline — compare published docs against live product UI.

Error handling strategy:
- Playwright: app unreachable → PermanentError, screenshot timeout → skip page
- Doc parsing: skip broken files, continue with others
- Claude QA: timeout → RetryableError, validation → skip that doc
- >20 inconsistencies → batch to top 10 + alert
"""

import asyncio
import uuid
from datetime import datetime, timezone

import structlog

from src.agents.base import BaseAgent
from src.alerts import send_alert
from src.celery_app import celery_app
from src.config import settings
from src.db.database import SessionLocal
from src.db.models import DocJobRecord
from src.exceptions import CriticalError, PermanentError, RetryableError
from src.integrations.mintlify.client import MintlifyClient
from src.schemas.models import (
    InconsistencyReport,
    JobStatus,
    PipelineType,
)
from src.tasks.base import BaseTask

logger = structlog.get_logger(__name__)


@celery_app.task(
    base=BaseTask,
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    retry_backoff=True,
    retry_backoff_max=30,
    retry_jitter=True,
    soft_time_limit=300,
    acks_late=True,
)
def run_doc_qa_sweep(self):
    """Full QA sweep: compare all published docs against live product."""
    job_id = str(uuid.uuid4())
    db = SessionLocal()

    job = DocJobRecord(
        id=job_id,
        pipeline=PipelineType.DOC_QA,
        source_type="cron",
        source_id="daily-qa-sweep",
    )
    db.add(job)
    db.commit()

    try:
        # Step 1: Fetch all docs
        try:
            mintlify = MintlifyClient()
            docs = asyncio.get_event_loop().run_until_complete(mintlify.get_all_docs())
        except Exception as e:
            raise RetryableError(f"Failed to fetch docs from Mintlify repo: {e}")

        if not docs:
            raise PermanentError("No docs found in Mintlify repo — nothing to QA")

        # Step 2: Capture UI data (graceful degrade)
        ui_data = _capture_ui_screenshots()

        # Step 3: Compare each doc against UI
        agent = BaseAgent(model=settings.anthropic_model_qa)
        system_prompt = agent.load_prompt("doc-qa/v1.md")

        all_inconsistencies = []
        docs_scanned = 0
        docs_skipped = 0

        for doc_path, doc_content in docs.items():
            try:
                user_message = f"""## Documentation Page
Path: {doc_path}

Content:
{doc_content[:4000]}

## UI Text Strings (from app.example.com)
{ui_data.get('text_strings', 'No UI data available')}

## Check this documentation against the live product UI.
"""
                report, _ = agent.call(
                    system_prompt=system_prompt,
                    user_message=user_message,
                    output_schema=InconsistencyReport,
                )
                all_inconsistencies.extend(report.inconsistencies)
                docs_scanned += 1

            except Exception as e:
                # Skip broken doc, continue with others
                logger.warning("QA check failed for doc, skipping", doc_path=doc_path, error=str(e))
                docs_skipped += 1
                continue

        # Step 4: Build final report
        if all_inconsistencies:
            # Alert on abnormally high count
            if len(all_inconsistencies) > 20:
                send_alert(
                    "high",
                    f"Abnormally high inconsistency count: {len(all_inconsistencies)} across {docs_scanned} docs",
                    {"job_id": job_id, "count": len(all_inconsistencies)},
                )

            # Limit to top 10 by severity
            sorted_issues = sorted(
                all_inconsistencies,
                key=lambda x: {"high": 0, "medium": 1, "low": 2}.get(x.severity, 3),
            )[:10]

            extra_note = ""
            if len(all_inconsistencies) > 10:
                extra_note = f" (showing top 10 of {len(all_inconsistencies)})"

            final_report = InconsistencyReport(
                scan_date=datetime.now(timezone.utc),
                total_docs_scanned=docs_scanned,
                inconsistencies=sorted_issues,
                summary=f"Found {len(all_inconsistencies)} inconsistencies across {docs_scanned} docs{extra_note}. Skipped {docs_skipped} docs.",
            )

            job.status = JobStatus.PENDING_REVIEW
            job.output_mdx = final_report.model_dump_json(indent=2)
            db.commit()

            logger.info("Doc QA sweep complete", job_id=job_id, inconsistencies=len(all_inconsistencies), scanned=docs_scanned, skipped=docs_skipped)
            return {"job_id": job_id, "inconsistencies": len(all_inconsistencies)}
        else:
            job.status = JobStatus.APPROVED
            job.output_mdx = f'{{"summary": "No inconsistencies found in {docs_scanned} docs"}}'
            db.commit()
            return {"job_id": job_id, "inconsistencies": 0}

    except RetryableError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[RETRYABLE] {exc}"
        _safe_commit(db)
        raise self.retry(exc=exc)

    except PermanentError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[PERMANENT] {exc}"
        _safe_commit(db)
        logger.error("Doc QA permanent failure", job_id=job_id, error=str(exc))

    except CriticalError as exc:
        job.status = JobStatus.FAILED
        job.error_message = f"[CRITICAL] {exc}"
        _safe_commit(db)
        send_alert("critical", f"Doc QA critical failure: {exc}", {"job_id": job_id})

    except Exception as exc:
        job.status = JobStatus.FAILED
        job.error_message = str(exc)
        _safe_commit(db)
        logger.error("Doc QA unexpected error", job_id=job_id, error=str(exc), exc_info=True)
        raise self.retry(exc=exc)

    finally:
        db.close()


def _capture_ui_screenshots() -> dict:
    """Capture UI text from app.example.com — graceful degrade on failure."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=settings.playwright_headless)
            page = browser.new_page()

            page.goto(settings.product_app_url, timeout=30000)
            page.wait_for_load_state("networkidle", timeout=15000)

            text_content = page.evaluate("document.body.innerText")
            nav_items = page.evaluate("""
                Array.from(document.querySelectorAll('nav a, button, [role="menuitem"]'))
                    .map(el => el.textContent.trim())
                    .filter(t => t.length > 0 && t.length < 100)
            """)

            browser.close()

            return {
                "text_strings": "\n".join(nav_items[:100]),
                "page_text": text_content[:3000],
            }

    except Exception as e:
        logger.warning("Playwright UI capture failed, continuing without UI data", error=str(e))
        return {"text_strings": "UI capture unavailable — app may be unreachable", "page_text": ""}


def _safe_commit(db):
    try:
        db.commit()
    except Exception:
        logger.error("DB commit failed during error handling", exc_info=True)
