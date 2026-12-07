"""Celery application.

Start: ``celery -A te_worker.celery_app worker -Q pipeline,default -l info``.
KEDA scales workers on queue length in Kubernetes.
"""
from __future__ import annotations

from celery import Celery
from te_core.config import get_settings
from te_core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

app = Celery("tradeeagle", broker=settings.redis_url, backend=None, include=["te_worker.tasks"])
app.conf.update(
    task_acks_late=True,  # redeliver if a worker dies mid-task (tasks are idempotent: pipeline resets its outputs)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # long CPU/LLM-bound tasks: no hoarding
    task_default_queue="default",
    task_routes={"te_worker.tasks.process_verification_pack": {"queue": "pipeline"}},
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
    timezone="UTC",
)
