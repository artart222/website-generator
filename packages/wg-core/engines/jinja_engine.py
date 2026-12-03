"""Optional Jinja2 template engine.

Install with ``pip install "wg-core[jinja]"`` and set
``build.template_engine: jinja``. The bundled themes are written for the
Django engine; a Jinja theme sets ``engine: jinja`` in its ``theme.yaml``.
Jinja2 is imported only when this engine is created, so sites on the Django
engine never need it.

Theme helpers are the same as on Django (see :mod:`engines.helpers`), called
as functions: ``{{ t("nav.home") }}``, ``{{ relative_url("/shop/") }}``,
``{{ format_money(price, "IRR") }}``; filters keep their names:
``{{ page_date|jalali }}``.
"""

from __future__ import annotations

import logging
from typing import Any

from .base_engine import TemplateEngine
from .helpers import CONTEXT_HELPERS, FILTERS


class JinjaNotInstalledError(RuntimeError):
    """Raised when the Jinja engine is selected but Jinja2 is not installed."""


def _context_helper(helper):
    def bound(context: Any, *args: Any, **kwargs: Any) -> str:
        return helper(context, *args, **kwargs)

    return bound


class JinjaTemplateEngine(TemplateEngine):
    """Template engine adapter for Jinja2 (autoescaping on, like Django)."""

    def __init__(self, template_dirs: list[str]) -> None:
        try:
            import jinja2
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise JinjaNotInstalledError(
                "build.template_engine is 'jinja' but Jinja2 is not installed. "
                'Install it with: pip install "wg-core[jinja]"'
            ) from exc

        self.logger = logging.getLogger(__name__)
        self.template_dirs = template_dirs
        self._jinja = jinja2
        self.environment = jinja2.Environment(
            loader=jinja2.FileSystemLoader(template_dirs),
            autoescape=jinja2.select_autoescape(
                enabled_extensions=("html", "htm", "xml"), default_for_string=True
            ),
            undefined=jinja2.Undefined,
            keep_trailing_newline=True,
        )
        for name, helper in CONTEXT_HELPERS.items():
            self.environment.globals[name] = jinja2.pass_context(_context_helper(helper))
        self.environment.filters.update(FILTERS)
        self._template_exists: dict[str, bool] = {}

    def has_template(self, template_name: str) -> bool:
        if template_name not in self._template_exists:
            try:
                self.environment.get_template(template_name)
            except self._jinja.TemplateNotFound:
                self._template_exists[template_name] = False
            else:
                self._template_exists[template_name] = True
        return self._template_exists[template_name]

    def render(self, template_name: str, context: dict) -> str:
        try:
            template = self.environment.get_template(template_name)
        except self._jinja.TemplateNotFound as exc:
            msg = f"Template '{template_name}' does not exist."
            self.logger.error(msg)
            raise FileNotFoundError(msg) from exc
        return str(template.render(**context))

    def render_from_string(self, template_string: str, context: dict) -> str:
        return str(self.environment.from_string(template_string).render(**context))
