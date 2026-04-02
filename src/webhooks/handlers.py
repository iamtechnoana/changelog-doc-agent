"""Webhook handlers — receive events from Linear, GitHub, and n8n triggers.

These handlers validate signatures, extract relevant data, and dispatch
Celery tasks. No LLM logic lives here — that's in pipelines/.
"""

import json
import structlog

from fastapi import APIRouter, Depends

from src.config import settings
from src.webhooks.security import (
    verify_github_signature,
    verify_internal_api_key,
    verify_linear_signature,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/webhook", tags=["webhooks"])
trigger_router = APIRouter(prefix="/api/trigger", tags=["triggers"])


# --- Linear Webhooks ---

@router.post("/linear")
async def handle_linear_webhook(body: bytes = Depends(verify_linear_signature)):
    """Handle Linear issue completion events.

    Filters for issues with the doc-required label, then dispatches
    doc generation pipeline via Celery.
    """
    from src.pipelines.doc_generate import generate_doc_from_linear

    payload = json.loads(body)
    action = payload.get("action")
    issue_data = payload.get("data", {})

    # Only process completed issues with doc-required label
    if action != "update":
        return {"status": "skipped", "reason": "not an update event"}

    state = issue_data.get("state", {})
    if state.get("type") != "completed":
        return {"status": "skipped", "reason": "issue not completed"}

    raw_labels = issue_data.get("labels", [])
    # Handle both formats: [{"name": "x"}] and {"nodes": [{"name": "x"}]}
    if isinstance(raw_labels, dict):
        raw_labels = raw_labels.get("nodes", [])
    labels = [l.get("name", "") for l in raw_labels if isinstance(l, dict)]
    if settings.linear_doc_label not in labels:
        return {"status": "skipped", "reason": f"missing {settings.linear_doc_label} label"}

    issue_id = issue_data.get("id")
    logger.info("Linear doc generation triggered", extra={"issue_id": issue_id})

    task = generate_doc_from_linear.delay(issue_id=issue_id, issue_data=issue_data)

    return {"status": "accepted", "task_id": task.id, "issue_id": issue_id}


@router.post("/linear-cycle")
async def handle_linear_cycle_webhook(body: bytes = Depends(verify_linear_signature)):
    """Handle Linear cycle completion events — triggers changelog generation."""
    from src.pipelines.changelog import generate_changelog

    payload = json.loads(body)
    action = payload.get("action")
    cycle_data = payload.get("data", {})

    if action != "update":
        return {"status": "skipped", "reason": "not an update event"}

    if not cycle_data.get("completedAt"):
        return {"status": "skipped", "reason": "cycle not completed"}

    cycle_id = cycle_data.get("id")
    logger.info("Changelog generation triggered", extra={"cycle_id": cycle_id})

    task = generate_changelog.delay(cycle_id=cycle_id, cycle_data=cycle_data)

    return {"status": "accepted", "task_id": task.id, "cycle_id": cycle_id}


# --- GitHub Webhooks ---

@router.post("/github")
async def handle_github_webhook(body: bytes = Depends(verify_github_signature)):
    """Handle GitHub PR merge events — triggers code analysis for doc context."""
    from src.pipelines.doc_generate import analyze_code_change

    payload = json.loads(body)
    action = payload.get("action")
    pr = payload.get("pull_request", {})

    # Only process merged PRs
    if action != "closed" or not pr.get("merged"):
        return {"status": "skipped", "reason": "PR not merged"}

    pr_number = pr.get("number")
    logger.info("Code analysis triggered", extra={"pr_number": pr_number})

    task = analyze_code_change.delay(pr_number=pr_number, pr_data=pr)

    return {"status": "accepted", "task_id": task.id, "pr_number": pr_number}


# --- n8n Trigger Endpoints (scheduled) ---

@trigger_router.post("/doc-qa")
async def trigger_doc_qa(_: None = Depends(verify_internal_api_key)):
    """Triggered by n8n daily cron — runs doc QA sweep."""
    from src.pipelines.doc_qa import run_doc_qa_sweep

    logger.info("Doc QA sweep triggered by cron")
    task = run_doc_qa_sweep.delay()

    return {"status": "accepted", "task_id": task.id}


@trigger_router.post("/structure-analysis")
async def trigger_structure_analysis(_: None = Depends(verify_internal_api_key)):
    """Triggered by n8n weekly cron — analyzes doc structure."""
    from src.pipelines.structure_analyze import analyze_doc_structure

    logger.info("Structure analysis triggered by cron")
    task = analyze_doc_structure.delay()

    return {"status": "accepted", "task_id": task.id}
