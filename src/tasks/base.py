"""Base Celery task with DLQ on_failure hook.

All pipeline tasks inherit from this. When a task exhausts retries,
on_failure writes to the failed_tasks table and sends alerts.
"""

import traceback as tb

import celery
import structlog

from src.alerts import send_alert
from src.db.database import SessionLocal
from src.db.models import FailedTaskRecord
from src.exceptions import CriticalError

logger = structlog.get_logger(__name__)


class BaseTask(celery.Task):
    """Custom Celery Task base — writes to DLQ on final failure."""

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Called when task fails after all retries exhausted."""
        pipeline = self.name.rsplit(".", 1)[-1] if self.name else "unknown"
        exception_type = type(exc).__name__
        exception_msg = str(exc)
        traceback_str = tb.format_exception(type(exc), exc, exc.__traceback__)
        traceback_text = "".join(traceback_str)

        # Serialize input data
        input_data = {}
        if args:
            input_data["args"] = [str(a)[:500] for a in args]
        if kwargs:
            input_data["kwargs"] = {k: str(v)[:500] for k, v in kwargs.items()}

        db = SessionLocal()
        try:
            record = FailedTaskRecord(
                task_id=task_id,
                pipeline=pipeline,
                input_data=input_data,
                exception_type=exception_type,
                exception_message=exception_msg[:2000],
                traceback=traceback_text[:5000],
                retry_count=self.request.retries or 0,
                status="failed",
            )
            db.add(record)
            db.commit()

            logger.error(
                "Task moved to DLQ",
                task_id=task_id,
                pipeline=pipeline,
                exception_type=exception_type,
                retry_count=self.request.retries,
            )
        except Exception as db_err:
            logger.error("Failed to write to DLQ", error=str(db_err), task_id=task_id)
        finally:
            db.close()

        # Alert on critical errors
        if isinstance(exc, CriticalError):
            send_alert(
                "critical",
                f"Task {pipeline} critical failure after {self.request.retries} retries: {exception_msg}",
                {"task_id": task_id, "pipeline": pipeline},
            )
        elif self.request.retries and self.request.retries >= (self.max_retries or 3):
            send_alert(
                "high",
                f"Task {pipeline} exhausted {self.request.retries} retries: {exception_msg}",
                {"task_id": task_id, "pipeline": pipeline},
            )

        super().on_failure(exc, task_id, args, kwargs, einfo)
