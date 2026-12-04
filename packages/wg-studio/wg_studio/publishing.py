"""Publish targets for the studio: ``deploy.targets`` from ``config.yaml``,
plus ``this_server`` when ``WG_STUDIO_PUBLISH_DIR`` is set (Docker Compose:
the folder nginx serves). No Django here; the worker imports it too.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

STUDIO_TARGET = "this_server"


def studio_target(environ: Mapping[str, str] | None = None) -> dict[str, Any] | None:
    env = os.environ if environ is None else environ
    folder = env.get("WG_STUDIO_PUBLISH_DIR", "").strip()
    if not folder:
        return None
    site_key = env.get("WG_STUDIO_SITE_KEY", "").strip()
    if not site_key and environ is None:
        from wg_contracts.sites import current_site_key

        site_key = current_site_key() or ""
    if site_key:
        # Several sites: each publishes into its own subfolder (<dir>/<key>).
        folder = os.path.join(folder, site_key)
    return {"adapter": "same_server", "root": folder}


def targets_from_data(data: Mapping[str, Any], environ: Mapping[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """Target name -> settings (adapter, root, ...). Holds no secrets."""
    deploy = data.get("deploy") if isinstance(data.get("deploy"), Mapping) else {}
    targets = deploy.get("targets") if isinstance(deploy, Mapping) else {}
    found = {str(name): dict(value or {}) for name, value in (targets or {}).items() if isinstance(value, Mapping | type(None))}
    extra = studio_target(environ)
    if extra is not None:
        found.setdefault(STUDIO_TARGET, extra)
    return found


def add_studio_target(config: Any, environ: Mapping[str, str] | None = None) -> None:
    """Make ``this_server`` known to the deploy API for this run (config.yaml is not changed)."""
    extra = studio_target(environ)
    if extra is None:
        return
    deploy = config.settings.setdefault("deploy", {})
    if not isinstance(deploy, dict):
        return
    targets = deploy.setdefault("targets", {})
    if isinstance(targets, dict):
        targets.setdefault(STUDIO_TARGET, extra)
