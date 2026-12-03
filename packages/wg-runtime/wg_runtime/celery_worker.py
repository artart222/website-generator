from __future__ import annotations

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "wg_runtime.settings")

app = Celery("wg_runtime")
app.config_from_object("django.conf:settings", namespace="CELERY")
# Tasks live in runtime.integrations.tasks (not in a per-app tasks.py), so list the package.
app.autodiscover_tasks(["wg_runtime.runtime.integrations"])
