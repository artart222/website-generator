"""Build (Phase 3.6) and the run log pages; publishing (3.7) uses the same runs."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from . import jobs
from .auth import content_required, owner_required
from .models import StudioRun
from .money import when
from .publishing import targets_from_data
from .sitefiles import load_site_config
from .views import studio_context

STATUS_LABELS = {
    StudioRun.STATUS_QUEUED: gettext_lazy("Waiting"),
    StudioRun.STATUS_RUNNING: gettext_lazy("Running"),
    StudioRun.STATUS_SUCCEEDED: gettext_lazy("Succeeded"),
    StudioRun.STATUS_FAILED: gettext_lazy("Failed"),
}
STATUS_BADGES = {
    StudioRun.STATUS_QUEUED: "run",
    StudioRun.STATUS_RUNNING: "run",
    StudioRun.STATUS_SUCCEEDED: "ok",
    StudioRun.STATUS_FAILED: "fail",
}
ADAPTER_LABELS = {
    "same_server": gettext_lazy("A folder on this server"),
    "github_pages": gettext_lazy("GitHub Pages"),
    "cloudflare_pages": gettext_lazy("Cloudflare Pages"),
    "git_push": gettext_lazy("A Git repository"),
}
KIND_LABELS = {StudioRun.KIND_BUILD: gettext_lazy("Build"), StudioRun.KIND_PUBLISH: gettext_lazy("Publish")}


def describe(run: StudioRun) -> dict[str, object]:
    return {
        "run": run,
        "status": STATUS_LABELS.get(run.status, run.status),
        "badge": STATUS_BADGES.get(run.status, ""),
        "kind": KIND_LABELS.get(run.kind, run.kind),
        "when": when(run.created_at),
        "seconds": round(run.duration, 1) if run.duration is not None else None,
    }


def publish_targets() -> dict[str, dict[str, object]]:
    site = load_site_config()
    return targets_from_data(site.data) if not site.error else {}


@content_required
def build_page(request: HttpRequest) -> HttpResponse:
    jobs.expire_stale_runs()
    runs = [describe(run) for run in StudioRun.objects.all()[:20]]
    active = StudioRun.objects.filter(status__in=[StudioRun.STATUS_QUEUED, StudioRun.STATUS_RUNNING]).first()
    targets = [
        {"name": name, "adapter": str(cfg.get("adapter", "")), "label": ADAPTER_LABELS.get(str(cfg.get("adapter", "")), "")}
        for name, cfg in publish_targets().items()
    ]
    return render(
        request, "wg_studio/build.html", studio_context(request, runs=runs, active=active, targets=targets)
    )


@owner_required
@require_POST
def publish_start(request: HttpRequest) -> HttpResponse:
    target = request.POST.get("target", "")
    if target not in publish_targets():
        messages.error(request, _("Choose one of the publish targets."))
        return redirect("wg_studio:build")
    return _start(request, StudioRun.KIND_PUBLISH, target)


def _start(request: HttpRequest, kind: str, target: str = "") -> HttpResponse:
    try:
        run = jobs.start_run(kind, request.user.get_username(), target)
    except jobs.RunBusy:
        messages.error(request, _("Another build or publish is still running. Wait for it to finish."))
        return redirect("wg_studio:build")
    return redirect("wg_studio:run", pk=run.pk)


@content_required
@require_POST
def build_start(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    if site.error:
        messages.error(request, _("The site's config.yaml could not be read. Fix it in a text editor, then reload this page."))
        return redirect("wg_studio:build")
    return _start(request, StudioRun.KIND_BUILD)


@content_required
def run_detail(request: HttpRequest, pk: int) -> HttpResponse:
    run = get_object_or_404(StudioRun, pk=pk)
    return render(request, "wg_studio/run.html", studio_context(request, item=describe(run)))
