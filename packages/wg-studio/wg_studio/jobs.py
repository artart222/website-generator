"""Start a build or publish run without blocking the request.

A background thread runs ``python -m wg_studio.worker`` in the site folder,
streams its output into :class:`StudioRun.log` and records success or
failure. One run at a time per site; a run left "running" by a restart is marked
failed after ``STALE_AFTER``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import timedelta

from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from .models import StudioRun
from .site import config_path, site_root

MAX_LOG = 200_000
STALE_AFTER = timedelta(hours=1)
FLUSH_EVERY = 20


class RunBusy(Exception):
    """Another build or publish is still running."""


def _start_thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="wg-studio-run", daemon=True).start()


# Tests replace this with ``lambda work: work()`` to run synchronously.
start_in_background: Callable[[Callable[[], None]], None] = _start_thread


def expire_stale_runs() -> None:
    cutoff = timezone.now() - STALE_AFTER
    for run in StudioRun.objects.filter(
        status__in=[StudioRun.STATUS_QUEUED, StudioRun.STATUS_RUNNING], created_at__lt=cutoff
    ):
        run.status = StudioRun.STATUS_FAILED
        run.log += "\nThe run did not finish (the server stopped?).\n"
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "log", "finished_at"])


def start_run(kind: str, actor: str, target: str = "") -> StudioRun:
    expire_stale_runs()
    with transaction.atomic():
        busy = StudioRun.objects.select_for_update().filter(
            status__in=[StudioRun.STATUS_QUEUED, StudioRun.STATUS_RUNNING]
        )
        if busy.exists():
            raise RunBusy
        run = StudioRun.objects.create(kind=kind, target=target, actor=actor)
    start_in_background(lambda: execute(run.pk))
    return run  # type: ignore[no-any-return]  # untyped Django ORM


def worker_command(run: StudioRun) -> list[str]:
    command = [sys.executable, "-m", "wg_studio.worker", run.kind, "--config", str(config_path())]
    if run.target:
        command += ["--target", run.target]
    return command


def _trim(text: str) -> str:
    return text if len(text) <= MAX_LOG else "...\n" + text[-MAX_LOG:]


def execute(run_id: int) -> None:
    """Run the worker for ``run_id`` in its site and record its log and outcome."""
    from wg_contracts.sites import activate, multi_site_enabled

    close_old_connections()
    site_key = StudioRun.all_sites.filter(pk=run_id).values_list("site_key", flat=True).first()
    if site_key and multi_site_enabled():
        with activate(site_key):
            _execute(run_id)
    else:
        _execute(run_id)


def _execute(run_id: int) -> None:
    run = StudioRun.objects.get(pk=run_id)
    run.status = StudioRun.STATUS_RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_at"])
    lines: list[str] = []
    result: dict[str, object] = {}
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("DJANGO_SETTINGS_MODULE", None)
    if run.site_key:
        env["WG_STUDIO_SITE_KEY"] = run.site_key  # the worker publishes into this site's folder
    try:
        process = subprocess.Popen(
            worker_command(run),
            cwd=site_root(),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        assert process.stdout is not None
        for count, line in enumerate(process.stdout, 1):
            if line.startswith("WG_RESULT "):
                try:
                    result = json.loads(line[len("WG_RESULT "):])
                except ValueError:
                    result = {}
                continue
            lines.append(line)
            if count % FLUSH_EVERY == 0:
                StudioRun.objects.filter(pk=run.pk).update(log=_trim("".join(lines)))
        code = process.wait()
    except OSError as exc:
        lines.append(f"Could not start the build: {exc}\n")
        code = 1
    run.log = _trim("".join(lines))
    run.url = str(result.get("url") or "")[:500]
    run.status = StudioRun.STATUS_SUCCEEDED if code == 0 else StudioRun.STATUS_FAILED
    run.finished_at = timezone.now()
    run.save(update_fields=["log", "url", "status", "finished_at"])
    if threading.current_thread() is not threading.main_thread():
        connection.close()
