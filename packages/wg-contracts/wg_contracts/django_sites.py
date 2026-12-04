"""Django glue for :mod:`wg_contracts.sites`: the request middleware and
site-scoped models. Imported only by Django projects (the runtime, the studio).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.db import models
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound
from django.urls import get_script_prefix, set_script_prefix

from .sites import (
    SitesConfigError,
    activate,
    current_site_key,
    get_site,
    load_sites,
    match_site,
    multi_site_enabled,
)


class SiteMiddleware:
    """Pick the site for each request (host, then path prefix, then default).

    For a path site (``path: /tea``) the prefix is moved from the path into
    ``SCRIPT_NAME``, so the URL patterns stay the same and ``reverse()``
    and redirects keep the prefix. Does nothing without ``WG_SITES_FILE``.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if not multi_site_enabled():
            return self.get_response(request)
        spec, prefix = match_site(request.get_host(), request.path_info)
        if spec is None:
            return HttpResponseNotFound("Unknown site.", content_type="text/plain; charset=utf-8")
        previous = get_script_prefix()
        if prefix:
            script = request.META.get("SCRIPT_NAME", "").rstrip("/") + prefix
            request.META["SCRIPT_NAME"] = script
            request.path_info = request.path_info[len(prefix):] or "/"
            set_script_prefix(script + "/")
        request.wg_site = spec  # type: ignore[attr-defined]
        try:
            with activate(spec):
                return self.get_response(request)
        finally:
            set_script_prefix(previous)


class SiteScopedManager(models.Manager):
    """Only the active site's rows; every row when no site is active."""

    def get_queryset(self) -> models.QuerySet:
        queryset = super().get_queryset()
        key = current_site_key()
        return queryset if key is None else queryset.filter(site_key=key)


class SiteScopedModel(models.Model):
    """A row that belongs to one site (``site_key``; "" in single-site mode).

    New rows take the active site. ``objects`` sees the active site only;
    ``all_sites`` sees every row (migrations, the site data command).
    """

    site_key = models.CharField(max_length=64, blank=True, default="", db_index=True, editable=False)

    objects = SiteScopedManager()
    all_sites = models.Manager()

    class Meta:
        abstract = True
        base_manager_name = "all_sites"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.site_key:
            key = current_site_key()
            if key:
                self.site_key = key
                update_fields = kwargs.get("update_fields")
                if update_fields is not None:
                    kwargs["update_fields"] = {*update_fields, "site_key"}
        super().save(*args, **kwargs)


def site_scoped_models() -> list[type[SiteScopedModel]]:
    from django.apps import apps

    return [model for model in apps.get_models() if issubclass(model, SiteScopedModel)]


def unassigned_counts() -> dict[str, int]:
    """Rows without a site (made before several sites were set up), per model."""
    counts = {}
    for model in site_scoped_models():
        count = model.all_sites.filter(site_key="").count()
        if count:
            counts[model._meta.label] = count
    return counts


def assign_unassigned(key: str) -> dict[str, int]:
    """Give every row without a site to site ``key`` (one transaction)."""
    from django.db import transaction

    if get_site(key) is None:
        raise SitesConfigError(f"Unknown site {key!r}: it is not in WG_SITES_FILE.")
    moved = {}
    with transaction.atomic():
        for model in site_scoped_models():
            count = model.all_sites.filter(site_key="").update(site_key=key)
            if count:
                moved[model._meta.label] = count
    return moved


def check_sites(app_configs: Any = None, **kwargs: Any) -> list[Any]:
    """System check: the sites file is valid and every site's config exists."""
    from django.core import checks

    if not multi_site_enabled():
        return []
    try:
        specs = load_sites()
    except SitesConfigError as exc:
        return [checks.Error(str(exc), id="wg_sites.E001")]
    problems: list[Any] = [
        checks.Error(f"Site {spec.key!r}: {spec.config} does not exist.", id="wg_sites.E002")
        for spec in specs
        if not spec.config.is_file()
    ]
    import os

    from django.apps import apps

    if apps.is_installed("wg_studio") and not os.environ.get("WG_STUDIO_DATA_DIR", "").strip():
        problems.append(checks.Warning(
            "Several sites share one studio database: set WG_STUDIO_DATA_DIR to a folder outside the sites.",
            id="wg_sites.W002",
        ))
    return problems


def check_unassigned_rows(app_configs: Any = None, databases: Any = None, **kwargs: Any) -> list[Any]:
    """Database check (``manage.py check --database default``): rows still without a site."""
    from django.core import checks
    from django.db.utils import DatabaseError

    if not multi_site_enabled() or not databases:
        return []
    try:
        counts = unassigned_counts()
    except DatabaseError:
        return []
    if not counts:
        return []
    listed = ", ".join(f"{label}: {count}" for label, count in sorted(counts.items()))
    return [checks.Warning(
        f"Rows without a site ({listed}). They are not shown in any site.",
        hint="Back up the database, then run: manage.py assign_site_data <site-key> --apply",
        id="wg_sites.W001",
    )]


def register_checks() -> None:
    from django.core import checks

    checks.register(check_sites, "wg_sites")
    checks.register(check_unassigned_rows, "wg_sites", checks.Tags.database)
