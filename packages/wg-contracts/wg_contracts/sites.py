"""Several sites in one runtime/studio process (Phase 5).

Without ``WG_SITES_FILE`` nothing changes: one site, configured as before
(``WG_RUNTIME_CONFIG_PATH``, ``WG_STUDIO_SITE_DIR`` ...). With it, the file
lists the sites::

    sites:
      - key: tea                      # [a-z0-9-], stored on every row
        name: Tea House
        config: /srv/sites/tea/config.yaml
        hosts: [tea.example, www.tea.example]
      - key: books
        config: /srv/sites/books/config.yaml
        path: /books                  # selected by path prefix instead
        default: true                 # requests that match nothing

Each request is matched to one site, by host first, then by the longest
path prefix, then the ``default`` site; anything else is answered 404.
The matched site is *active* for the request (a context variable) and every
site-scoped query, file path and config lookup uses it. Background work
(outbox events, studio builds) activates the site stored on its row.

No Django and no hard YAML dependency here, so the generator, the studio
worker and the commerce adapters can import it.
"""

from __future__ import annotations

import contextvars
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
PATH_PATTERN = re.compile(r"^/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*$")


class SitesConfigError(ValueError):
    """``WG_SITES_FILE`` is missing, unreadable or inconsistent."""


@dataclass(frozen=True)
class SiteSpec:
    key: str
    config: Path
    name: str = ""
    hosts: tuple[str, ...] = ()
    path: str = ""
    default: bool = False
    extra: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    @property
    def root(self) -> Path:
        """The site folder (the folder of its ``config.yaml``)."""
        return self.config.parent


_active: contextvars.ContextVar[SiteSpec | None] = contextvars.ContextVar("wg_active_site", default=None)
_cache: dict[str, tuple[int, tuple[SiteSpec, ...]]] = {}


def sites_file() -> str:
    return os.environ.get("WG_SITES_FILE", "").strip()


def multi_site_enabled() -> bool:
    return bool(sites_file())


def _parse(data: Any, base: Path) -> tuple[SiteSpec, ...]:
    entries = data.get("sites") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise SitesConfigError("WG_SITES_FILE needs a non-empty 'sites:' list.")
    specs: list[SiteSpec] = []
    keys: set[str] = set()
    hosts: set[str] = set()
    paths: set[str] = set()
    for index, entry in enumerate(entries, 1):
        if not isinstance(entry, dict):
            raise SitesConfigError(f"Site #{index} must be a mapping.")
        key = str(entry.get("key", "")).strip()
        if not KEY_PATTERN.match(key):
            raise SitesConfigError(f"Site #{index}: 'key' must be lower-case letters, digits and dashes (got {key!r}).")
        if key in keys:
            raise SitesConfigError(f"Site key {key!r} is used twice.")
        config_value = str(entry.get("config", "")).strip()
        if not config_value:
            raise SitesConfigError(f"Site {key!r}: 'config' (the path of its config.yaml) is required.")
        config = Path(config_value).expanduser()
        config = (config if config.is_absolute() else base / config).resolve()
        site_hosts = tuple(str(h).strip().lower().rstrip(".") for h in entry.get("hosts") or [] if str(h).strip())
        for host in site_hosts:
            if host in hosts:
                raise SitesConfigError(f"Host {host!r} belongs to two sites.")
            hosts.add(host)
        path = str(entry.get("path") or "").strip().rstrip("/")
        if path:
            if not PATH_PATTERN.match(path):
                raise SitesConfigError(f"Site {key!r}: 'path' must look like /shop (got {path!r}).")
            if path in paths:
                raise SitesConfigError(f"Path {path!r} belongs to two sites.")
            paths.add(path)
        if not site_hosts and not path and not entry.get("default"):
            raise SitesConfigError(f"Site {key!r} needs 'hosts', a 'path' or 'default: true'.")
        keys.add(key)
        known = {"key", "name", "config", "hosts", "path", "default"}
        specs.append(SiteSpec(
            key=key, config=config, name=str(entry.get("name") or key), hosts=site_hosts, path=path,
            default=bool(entry.get("default")), extra={k: v for k, v in entry.items() if k not in known},
        ))
    if sum(1 for spec in specs if spec.default) > 1:
        raise SitesConfigError("Only one site can be 'default: true'.")
    return tuple(specs)


def load_sites() -> tuple[SiteSpec, ...]:
    """The configured sites (empty without ``WG_SITES_FILE``); re-read when the file changes."""
    path = sites_file()
    if not path:
        return ()
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError as exc:
        raise SitesConfigError(f"WG_SITES_FILE {path!r} cannot be read: {exc}") from exc
    cached = _cache.get(path)
    if cached and cached[0] == stamp:
        return cached[1]
    import yaml

    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise SitesConfigError(f"WG_SITES_FILE {path!r} is not valid YAML: {exc}") from exc
    specs = _parse(data, Path(path).resolve().parent)
    _cache[path] = (stamp, specs)
    return specs


def get_site(key: str) -> SiteSpec | None:
    return next((spec for spec in load_sites() if spec.key == key), None)


def match_site(host: str, path: str) -> tuple[SiteSpec | None, str]:
    """The site for a request and the path prefix to strip ("" for host matches)."""
    name = host.split(":", 1)[0].strip().lower().rstrip(".") if not host.startswith("[") else host.lower()
    specs = load_sites()
    for spec in specs:
        if name in spec.hosts:
            return spec, ""
    best: SiteSpec | None = None
    for spec in specs:
        matches = spec.path and (path == spec.path or path.startswith(spec.path + "/"))
        if matches and (best is None or len(spec.path) > len(best.path)):
            best = spec
    if best is not None:
        return best, best.path
    default = next((spec for spec in specs if spec.default), None)
    return default, ""


def current_site() -> SiteSpec | None:
    """The active site (None in single-site mode or outside a request)."""
    return _active.get()


def current_site_key() -> str | None:
    """The key to scope data by: None means "do not filter" (single-site mode,
    or a management command that has not chosen a site)."""
    site = _active.get()
    return site.key if site is not None else None


@contextmanager
def activate(site: SiteSpec | str | None) -> Iterator[SiteSpec | None]:
    """Make ``site`` (or the site with that key) active inside the block."""
    if isinstance(site, str):
        spec = get_site(site) if site else None
        if site and spec is None:
            raise SitesConfigError(f"Unknown site {site!r}.")
    else:
        spec = site
    token = _active.set(spec)
    try:
        yield spec
    finally:
        _active.reset(token)


def site_subdir(base: Path) -> Path:
    """``base/sites/<key>`` while a site is active, else ``base`` (per-site private files)."""
    site = _active.get()
    return base / "sites" / site.key if site is not None else base
