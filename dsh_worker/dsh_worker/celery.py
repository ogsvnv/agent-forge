"""Celery application for the isolated DSH worker."""

import os

from celery import Celery

broker_url = os.environ.get("CELERY_BROKER_URL")
if not broker_url:
    raise RuntimeError("CELERY_BROKER_URL must be configured")

app = Celery("dsh_worker", broker=broker_url, include=["dsh_worker.tasks"])
app.conf.update(
    task_default_queue="dsh",
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)
