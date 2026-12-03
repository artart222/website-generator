"""Environment helpers for Django settings (no Django imports).

Shared by the runtime (``wg_runtime.settings``) and the studio
(``wg_studio.settings``), unit-tested without configuring Django and reused
by the container entrypoint. Secrets only ever come from the environment or
from files named by ``*_FILE`` variables.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

POSTGRES_SCHEMES = {"postgres", "postgresql", "pgsql"}
SQLITE_SCHEMES = {"sqlite", "sqlite3"}


def env_secret(name: str, environ: Mapping[str, str] | None = None) -> str:
    """Return ``$NAME``, or the contents of the file named by ``$NAME_FILE``.

    A value set directly wins over the file, so a deployment can override a
    generated secret. Surrounding whitespace (the trailing newline of a
    secret file) is stripped. Missing or unreadable files give ``""``.
    """
    env = os.environ if environ is None else environ
    value = env.get(name, "")
    if value:
        return value
    path = env.get(f"{name}_FILE", "")
    if not path:
        return ""
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def database_from_url(url: str, *, password: str = "", base_dir: Path | None = None) -> dict[str, Any]:
    """Translate a database URL into a Django ``DATABASES['default']`` entry.

    Supported forms::

        postgres://user[:password]@host[:port]/name[?sslmode=require]
        sqlite:////absolute/path/db.sqlite3
        sqlite:///relative/path.sqlite3   (relative to ``base_dir``)

    ``password`` (usually read from a secret file) is used when the URL has
    none, so the URL itself never has to carry the secret.
    """
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme in SQLITE_SCHEMES:
        raw = unquote(parts.path)
        # sqlite:////abs/db -> path "//abs/db"; sqlite:///rel/db -> "/rel/db".
        if raw.startswith("//"):
            name = raw[1:]
        else:
            name = raw.removeprefix("/")
            if name and base_dir is not None and not Path(name).is_absolute():
                name = str(base_dir / name)
        if not name:
            raise ValueError("A sqlite database URL needs a file path, e.g. sqlite:////data/db.sqlite3")
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": name}
    if scheme in POSTGRES_SCHEMES:
        name = unquote(parts.path.lstrip("/"))
        if not name:
            raise ValueError("A postgres database URL needs a database name, e.g. postgres://wg@db:5432/wg")
        config: dict[str, Any] = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": name,
            "USER": unquote(parts.username or ""),
            "PASSWORD": unquote(parts.password or "") or password,
            "HOST": parts.hostname or "",
            "PORT": str(parts.port or ""),
        }
        options = {key: values[-1] for key, values in parse_qs(parts.query).items() if values}
        if options:
            config["OPTIONS"] = options
        return config
    raise ValueError(
        f"Unsupported database URL scheme '{parts.scheme}'. Use postgres:// or sqlite:///."
    )
