"""Slack alert system — sends notifications based on severity.

critical/high → Slack channel immediately
medium → log only (collected in daily digest)
low → log only (weekly report)

The alert system itself must never crash the caller — all errors are logged silently.
"""

from typing import Literal

import httpx
import structlog

from src.config import settings

logger = structlog.get_logger(__name__)

Severity = Literal["critical", "high", "medium", "low"]

SEVERITY_EMOJI = {
    "critical": ":rotating_light:",
    "high": ":warning:",
    "medium": ":information_source:",
    "low": ":memo:",
}


def send_alert(
    severity: Severity,
    message: str,
    context: dict | None = None,
) -> None:
    """Send an alert based on severity level.

    critical/high: POST to Slack webhook immediately
    medium/low: log only (no Slack)

    This function NEVER raises — alert failures are logged silently.
    """
    context = context or {}

    log_method = logger.error if severity in ("critical", "high") else logger.warning
    log_method(message, alert_severity=severity, **context)

    # Only send to Slack for critical/high
    if severity not in ("critical", "high"):
        return

    if not settings.slack_webhook_url:
        logger.warning("Slack alert skipped — SLACK_WEBHOOK_URL not configured", severity=severity)
        return

    try:
        _send_slack_message(severity, message, context)
    except Exception as e:
        # Alert system must never crash the caller
        logger.error("Slack alert delivery failed", error=str(e), original_message=message)


def _send_slack_message(severity: Severity, message: str, context: dict) -> None:
    """POST to Slack incoming webhook."""
    emoji = SEVERITY_EMOJI.get(severity, ":bell:")
    channel = settings.slack_channel_alerts

    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{emoji} Doc Agent Alert — {severity.upper()}",
            },
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": message,
            },
        },
    ]

    if context:
        context_lines = "\n".join(f"*{k}:* {v}" for k, v in context.items())
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": context_lines,
            },
        })

    payload = {
        "channel": channel,
        "blocks": blocks,
        "text": f"[{severity.upper()}] {message}",  # fallback for notifications
    }

    with httpx.Client(timeout=10) as client:
        response = client.post(settings.slack_webhook_url, json=payload)
        response.raise_for_status()

    logger.info("Slack alert sent", severity=severity, channel=channel)
