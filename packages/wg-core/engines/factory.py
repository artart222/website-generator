"""Template engine registry.

Engines are looked up by name. Built-in engines are referenced lazily as
``"module:Class"`` strings so that choosing one engine never imports another
(the Django engine does not need Jinja2 and vice versa). Extensions can add
engines with ``register_template_engines``; code can call
:func:`register_template_engine`.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable

from .base_engine import TemplateEngine

logger = logging.getLogger(__name__)

EngineFactory = Callable[[list[str]], TemplateEngine]

_BUILTIN_ENGINES: dict[str, str] = {
    "django": "engines.django_engine:DjangoTemplateEngine",
    "jinja": "engines.jinja_engine:JinjaTemplateEngine",
}
_REGISTERED_ENGINES: dict[str, EngineFactory] = {}


def register_template_engine(name: str, factory: EngineFactory) -> None:
    """Make ``factory(template_dirs)`` available as ``build.template_engine: name``."""
    _REGISTERED_ENGINES[str(name)] = factory


def unregister_template_engine(name: str) -> None:
    _REGISTERED_ENGINES.pop(str(name), None)


def available_template_engines() -> list[str]:
    return sorted({*_BUILTIN_ENGINES, *_REGISTERED_ENGINES})


def _load_builtin(reference: str) -> EngineFactory:
    module_name, _, attr = reference.partition(":")
    module = importlib.import_module(module_name)
    factory: EngineFactory = getattr(module, attr)
    return factory


def create_template_engine(name: str, template_dirs: list[str]) -> TemplateEngine:
    """Return an instance of the template engine called ``name``.

    Raises:
        ValueError: If no template engine is registered under ``name``.
    """
    logger.info("Attempting to create '%s' template engine.", name)
    factory = _REGISTERED_ENGINES.get(name)
    if factory is None and name in _BUILTIN_ENGINES:
        factory = _load_builtin(_BUILTIN_ENGINES[name])
    if factory is None:
        msg = (
            f"Unknown template engine: '{name}'. Available engines: "
            f"{', '.join(available_template_engines())}."
        )
        logger.error(msg)
        raise ValueError(msg)

    logger.info("Successfully created '%s' template engine.", name)
    return factory(template_dirs)
