"""Celery application — async task processing for doc pipelines."""

from celery import Celery

from src.config import settings

celery_app = Celery(
    "changelog_doc_agent",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,  # one task at a time per worker
    task_routes={
        "src.pipelines.doc_generate.*": {"queue": "doc-generate"},
        "src.pipelines.doc_qa.*": {"queue": "doc-qa"},
        "src.pipelines.changelog.*": {"queue": "changelog"},
    },
)

# Auto-discover tasks in pipelines
celery_app.autodiscover_tasks(["src.pipelines"])
