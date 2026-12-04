"""Django templates are the default engine; Jinja2 is opt-in (Phase 5, t65u).

A site that does not set ``build.template_engine`` is rendered by Django and
never touches the Jinja engine, so existing Django themes, overrides and
blocks, including Django features the Jinja translator does not cover,
keep working unchanged. ``build.template_engine: jinja`` switches to Jinja2.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.site_factory import build_site

# A site override in plain Django template language, using tags and filter
# syntax that only Django understands (the Jinja translator leaves them alone).
DJANGO_ONLY_LAYOUT = """{% extends "layouts/base.html" %}
{% block content %}{% spaceless %}
<article class="custom">
  {% comment %}Django-only tags below{% endcomment %}
  {% with heading=page_title|upper %}<h1>{{ heading }}</h1>{% endwith %}
  {% filter lower %}<p class="shout">LOUD {{ page_title }}</p>{% endfilter %}
  {% if page_title|length > 2 %}<p class="long">{% t "taxonomy.tags" %}</p>{% endif %}
  <p class="tag">{% templatetag openblock %} raw {% templatetag closeblock %}</p>
  {% firstof page_summary "no summary" %}
  {{ content|safe }}
</article>
{% endspaceless %}{% endblock %}
"""


def _site(root: Path, monkeypatch, *, engine: str | None = None, override: bool = False) -> Path:
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    scaffold_starter(root, "blog", FileSystemManager(), language="en")
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config.setdefault("build", {}).pop("template_engine", None)
    if engine is not None:
        config["build"]["template_engine"] = engine
    (root / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    if override:
        layouts = root / "site-theme" / "layouts"
        layouts.mkdir(parents=True)
        (layouts / "document.html").write_text(DJANGO_ONLY_LAYOUT, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def test_the_default_engine_is_django():
    from core.config import Config

    assert Config().get("build.template_engine") == "django"


def test_a_default_build_uses_django_and_never_creates_the_jinja_engine(tmp_path, monkeypatch):
    from engines import jinja_engine
    from engines.django_engine import DjangoTemplateEngine

    def refuse(*_args, **_kwargs):
        raise AssertionError("the Jinja engine must not be used by a default build")

    monkeypatch.setattr(jinja_engine.JinjaTemplateEngine, "__init__", refuse)
    root = _site(tmp_path / "site", monkeypatch)
    project = build_site(root)
    assert type(project.template_engine) is DjangoTemplateEngine
    assert (root / "output" / "index.html").exists()


def test_an_existing_django_theme_override_works_unchanged_by_default(tmp_path, monkeypatch):
    from engines.django_engine import DjangoTemplateEngine

    root = _site(tmp_path / "site", monkeypatch, override=True)
    project = build_site(root)
    assert type(project.template_engine) is DjangoTemplateEngine
    pages = [p for p in (root / "output").rglob("*.html") if 'class="custom"' in p.read_text(encoding="utf-8")]
    assert pages, "the Django-only override was not used"
    html = pages[0].read_text(encoding="utf-8")
    assert '<p class="shout">loud ' in html and "{% raw %}" in html
    assert "<h1>" in html and "</article>" in html


def test_opting_in_uses_jinja2(tmp_path, monkeypatch):
    from engines.jinja_engine import JinjaTemplateEngine

    root = _site(tmp_path / "site", monkeypatch, engine="jinja")
    project = build_site(root)
    assert type(project.template_engine) is JinjaTemplateEngine
    assert (root / "output" / "index.html").exists()


def test_a_django_only_override_is_refused_clearly_under_jinja(tmp_path, monkeypatch):
    """Opting in is a choice: tags outside the translated subset stop the build."""
    root = _site(tmp_path / "site", monkeypatch, engine="jinja", override=True)
    from engines.jinja_engine import JinjaTemplateSyntaxError

    with pytest.raises(JinjaTemplateSyntaxError) as caught:
        build_site(root)
    message = str(caught.value)
    assert "site-theme/layouts/document.html" in message and "spaceless" in message
    assert "set it to 'django'" in message
