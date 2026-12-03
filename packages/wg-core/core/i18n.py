"""String translation for themes, generated pages and the islands script.

Catalogs are flat JSON files named after the language (``fa.json``,
``en.json``) that map a key to a string::

    {"commerce.buy_now": "خرید", "footer.generated_with": "ساخته‌شده با {tool}"}

They are merged from lowest to highest priority:

1. ``core/locales/`` - strings used by wg itself (generated pages, islands)
2. ``<theme>/locales/`` - a theme's own strings
3. ``<site-theme>/locales/`` - local theme overrides
4. ``<project>/locales/`` - site-wide overrides
5. ``site.translations`` in ``config.yaml`` (``{fa: {key: text}}``)

A key is looked up in the site language (``fa-IR``), then its primary
language (``fa``), then English, and finally the key itself is returned so a
missing string is visible but never breaks the build. ``{name}`` placeholders
are filled from keyword arguments; unknown placeholders are left untouched.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from .l10n import primary_language

logger = logging.getLogger(__name__)

CORE_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
FALLBACK_LANGUAGE = "en"
SUPPORTED_LANGUAGES = ("fa", "en")


class _KeepMissing(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def language_chain(language: str) -> list[str]:
    """``fa-IR`` -> ``["fa-IR", "fa", "en"]`` (no duplicates)."""
    chain: list[str] = []
    for candidate in (str(language or "").strip(), primary_language(language), FALLBACK_LANGUAGE):
        if candidate and candidate not in chain:
            chain.append(candidate)
    return chain


@lru_cache(maxsize=256)
def _read_catalog(path: str, mtime_ns: int) -> dict[str, str]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring unreadable translation catalog %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("Ignoring translation catalog %s: expected a JSON object", path)
        return {}
    return {str(key): str(value) for key, value in data.items() if not str(key).startswith("_")}


def read_catalog(directory: Path, language: str) -> dict[str, str]:
    path = Path(directory) / f"{language}.json"
    try:
        mtime_ns = path.stat().st_mtime_ns
    except OSError:
        return {}
    return _read_catalog(str(path), mtime_ns)


class Translator:
    def __init__(self, language: str, catalogs: Mapping[str, Mapping[str, str]]) -> None:
        self.language = language
        self.chain = language_chain(language)
        self._catalogs = {lang: dict(catalogs.get(lang, {})) for lang in self.chain}

    def has(self, key: str) -> bool:
        return any(key in self._catalogs[lang] for lang in self.chain)

    def gettext(self, key: str, **params: Any) -> str:
        text = key
        for lang in self.chain:
            if key in self._catalogs[lang]:
                text = self._catalogs[lang][key]
                break
        if params:
            text = text.format_map(_KeepMissing({k: str(v) for k, v in params.items()}))
        return text

    __call__ = gettext

    def messages(self, prefix: str) -> dict[str, str]:
        """All keys starting with ``prefix`` (prefix removed), e.g. for the islands script."""
        keys: set[str] = set()
        for lang in self.chain:
            keys.update(key for key in self._catalogs[lang] if key.startswith(prefix))
        return {key[len(prefix) :]: self.gettext(key) for key in sorted(keys)}


def build_translator(
    language: str,
    locale_dirs: Iterable[Path],
    overrides: Mapping[str, Mapping[str, str]] | None = None,
) -> Translator:
    """Merge ``locale_dirs`` (lowest priority first) and ``overrides`` for ``language``."""
    dirs = [CORE_LOCALES_DIR, *[Path(d) for d in locale_dirs]]
    catalogs: dict[str, dict[str, str]] = {}
    for lang in language_chain(language):
        merged: dict[str, str] = {}
        for directory in dirs:
            merged.update(read_catalog(directory, lang))
        for key, value in ((overrides or {}).get(lang) or {}).items():
            merged[str(key)] = str(value)
        catalogs[lang] = merged
    return Translator(language, catalogs)


def project_locale_dir(config: Any) -> Path:
    root = getattr(config, "project_root", None) or Path.cwd()
    return Path(root) / "locales"


def config_overrides(config: Any) -> dict[str, dict[str, str]]:
    raw = config.get("site.translations", {}) or {}
    if not isinstance(raw, dict):
        return {}
    return {str(lang): dict(values) for lang, values in raw.items() if isinstance(values, dict)}


def translator_from_config(config: Any, theme_dirs: Iterable[Path] = ()) -> Translator:
    """Translator for the site language.

    ``theme_dirs`` are theme folders from lowest to highest priority; their
    ``locales/`` folders are merged between the core and project catalogs.
    """
    language = str(config.get("site.language", "en") or "en").strip() or "en"
    dirs = [Path(d) / "locales" for d in theme_dirs]
    dirs.append(project_locale_dir(config))
    return build_translator(language, dirs, config_overrides(config))
