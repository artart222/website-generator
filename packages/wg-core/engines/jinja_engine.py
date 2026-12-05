"""The Jinja2 template engine, opt-in with ``build.template_engine: jinja``.

Django templates are the default engine; nothing here runs unless a site
chooses ``jinja``. Jinja2 is installed with wg-core, so opting in needs only
that setting. A theme written for Jinja sets ``engine: jinja``
in its ``theme.yaml``. Templates written for the Django engine (every bundled
theme, the commerce templates, site overrides) also work: the loader rewrites
wg's Django subset into Jinja as it reads them (see
:mod:`engines.django_compat`), so the output is the same with both engines.
A template that uses Django syntax outside that subset (``{% with %}``,
``{% spaceless %}``, ``{% if x|length > 2 %}`` ...) stops a Jinja build with
:class:`JinjaTemplateSyntaxError`, which names the file and the way back.

Theme helpers are the same as on Django (see :mod:`engines.helpers`), called
as functions: ``{{ t("nav.home") }}``, ``{{ relative_url("/shop/") }}``,
``{{ format_money(price, "IRR") }}``; filters keep their names:
``{{ page_date|jalali }}``.
"""

from __future__ import annotations

import logging
from typing import Any

from .base_engine import TemplateEngine
from .django_compat import django_call, django_to_jinja, lookup, stringformat
from .helpers import CONTEXT_HELPERS, FILTERS


class JinjaNotInstalledError(RuntimeError):
    """Raised when the Jinja engine is selected but Jinja2 is not installed."""


class JinjaTemplateSyntaxError(RuntimeError):
    """A template Jinja cannot read (often Django syntax it does not translate)."""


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
                "build.template_engine is 'jinja' but Jinja2 is not installed; "
                "reinstall wg-core (Jinja2 is one of its dependencies)."
            ) from exc

        self.logger = logging.getLogger(__name__)
        self.template_dirs = template_dirs
        self._jinja = jinja2
        class CompatLoader(jinja2.FileSystemLoader):
            """Reads Django-engine templates as Jinja (see engines.django_compat)."""

            def get_source(self, environment: Any, template: str) -> Any:
                source, filename, uptodate = super().get_source(environment, template)
                return django_to_jinja(source), filename, uptodate

        missing = object()

        class CompatEnvironment(jinja2.Environment):
            """``x.key`` prefers a mapping key, as in Django templates."""

            def getattr(self, obj: Any, attribute: str) -> Any:
                found = lookup(obj, attribute, missing)
                if found is not missing:
                    return found
                return super().getattr(obj, attribute)

        self.environment = CompatEnvironment(
            loader=CompatLoader(template_dirs),
            autoescape=jinja2.select_autoescape(
                enabled_extensions=("html", "htm", "xml"), default_for_string=True
            ),
            undefined=jinja2.Undefined,
            keep_trailing_newline=True,
        )
        for name, helper in CONTEXT_HELPERS.items():
            self.environment.globals[name] = jinja2.pass_context(_context_helper(helper))
        self.environment.filters.update(FILTERS)
        self.environment.filters["stringformat"] = stringformat
        self.environment.globals["django_call"] = django_call
        self._template_exists: dict[str, bool] = {}

    def _get_template(self, template_name: str) -> Any:
        try:
            return self.environment.get_template(template_name)
        except self._jinja.TemplateSyntaxError as exc:
            # Template names are forward-slash paths on every platform; Jinja reports the file path.
            where = str(exc.filename or exc.name or template_name).replace("\\", "/")
            msg = (
                f"{where}, line {exc.lineno}: {exc.message}. With build.template_engine: jinja, "
                "templates written for Django may only use the tags wg themes use "
                "(see 'Template engines' in the configuration guide). Build with the default "
                "Django engine (remove build.template_engine or set it to 'django'), or "
                "rewrite this template in Jinja."
            )
            self.logger.error(msg)
            raise JinjaTemplateSyntaxError(msg) from exc

    def has_template(self, template_name: str) -> bool:
        if template_name not in self._template_exists:
            try:
                self._get_template(template_name)
            except self._jinja.TemplateNotFound:
                self._template_exists[template_name] = False
            else:
                self._template_exists[template_name] = True
        return self._template_exists[template_name]

    def render(self, template_name: str, context: dict) -> str:
        try:
            template = self._get_template(template_name)
        except self._jinja.TemplateNotFound as exc:
            msg = f"Template '{template_name}' does not exist."
            self.logger.error(msg)
            raise FileNotFoundError(msg) from exc
        return str(template.render(**context))

    def render_from_string(self, template_string: str, context: dict) -> str:
        source = django_to_jinja(template_string)
        return str(self.environment.from_string(source).render(**context))
