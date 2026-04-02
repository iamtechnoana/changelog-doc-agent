"""Structured logging with secret masking.

Production: JSON lines (machine-readable, for log aggregators)
Development: Colored console output (human-readable)

Secret masking: API keys matching known patterns are replaced with ***
"""

import re
import logging

import structlog


# Patterns to mask in log output
SECRET_PATTERNS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_-]+"), "sk-ant-***"),
    (re.compile(r"lin_api_[A-Za-z0-9_-]+"), "lin_api_***"),
    (re.compile(r"ghp_[A-Za-z0-9_-]+"), "ghp_***"),
    (re.compile(r"ghs_[A-Za-z0-9_-]+"), "ghs_***"),
    (re.compile(r"xoxb-[A-Za-z0-9_-]+"), "xoxb-***"),
    (re.compile(r"Bearer [A-Za-z0-9_.-]+"), "Bearer ***"),
]


def mask_secrets(_, __, event_dict: dict) -> dict:
    """structlog processor that masks secrets in all string values."""
    for key, value in list(event_dict.items()):
        if isinstance(value, str):
            for pattern, replacement in SECRET_PATTERNS:
                value = pattern.sub(replacement, value)
            event_dict[key] = value
    return event_dict


def setup_logging(log_level: str = "INFO", json_output: bool = False):
    """Configure structlog + stdlib logging.

    Args:
        log_level: "DEBUG", "INFO", "WARNING", "ERROR"
        json_output: True for production (JSON lines), False for dev (console)
    """
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.CallsiteParameterAdder(
            [
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.FUNC_NAME,
                structlog.processors.CallsiteParameter.LINENO,
            ]
        ),
        mask_secrets,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    if json_output:
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Also configure stdlib logging to go through structlog
    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Quiet noisy loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
