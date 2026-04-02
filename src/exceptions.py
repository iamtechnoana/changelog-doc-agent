"""Custom exception hierarchy for error categorization.

RetryableError  → Celery retries (exponential backoff)
PermanentError  → No retry, log + save as FAILED
CriticalError   → No retry, alert + save as FAILED

Usage in pipelines:
    from src.exceptions import RetryableError, PermanentError, CriticalError

    try:
        result = agent.call(...)
    except anthropic.APITimeoutError:
        raise RetryableError("Claude API timeout")
    except ValidationError as e:
        raise PermanentError(f"Output validation failed: {e}")
    except sqlalchemy.exc.OperationalError:
        raise CriticalError("Database connection lost")
"""


class RetryableError(Exception):
    """Transient failure — Celery should retry.

    Examples: Claude API timeout, 5xx, rate limit 429, network blip.
    """
    pass


class PermanentError(Exception):
    """Non-recoverable failure — do NOT retry, log and move on.

    Examples: Pydantic validation failure, 4xx client error,
    malformed webhook payload, empty Linear issue.
    """
    pass


class CriticalError(Exception):
    """Infrastructure failure — alert immediately, do NOT retry.

    Examples: DB connection lost, Redis down, auth failure,
    all API keys expired.
    """
    pass
