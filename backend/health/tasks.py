"""Prototype periodic tasks used to verify the Celery worker."""

import logging

from celery import shared_task

logger = logging.getLogger(__name__)


@shared_task(name="health.tasks.heartbeat")
def heartbeat() -> str:
    """Write a heartbeat to the Celery worker log."""
    logger.info("Agent Forge Celery heartbeat")
    return "ok"
