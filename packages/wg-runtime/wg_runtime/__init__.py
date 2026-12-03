"""Local runtime companion utilities for dynamic integrations."""

from .celery_worker import app as celery_app

__all__ = ["celery_app"]
