"""Phase 5: every bundled theme renders the same HTML with Django and Jinja."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.site_factory import build_site

THEMES = [
    "minimal-blog",
    "docs-basic",
    "editorial-ledger",
    "midnight-zine",
    "sunlit-notes",
]


def _build(
    root: Path, starter: str, language: str, theme: str, engine: str, monkeypatch
):
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    scaffold_starter(root, starter, FileSystemManager(), language=language)
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config.setdefault("theme", {})["name"] = theme
    config.setdefault("build", {})["template_engine"] = engine
    (root / "config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True), encoding="utf-8"
    )
    monkeypatch.chdir(root)
    project = build_site(root)
    assert type(project.template_engine).__name__.lower().startswith(engine)
    output = root / "output"
    return {
        path.relative_to(output).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(output.rglob("*.html"))
    }


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize(
    ("starter", "language"),
    [("blog", "en"), ("blog", "fa"), ("store", "fa"), ("store", "en")],
)
def test_jinja_output_matches_django(tmp_path, monkeypatch, starter, language, theme):
    django = _build(
        tmp_path / "django", starter, language, theme, "django", monkeypatch
    )
    jinja = _build(tmp_path / "jinja", starter, language, theme, "jinja", monkeypatch)
    assert django.keys() == jinja.keys() and django
    assert [name for name in django if django[name] != jinja[name]] == []


@pytest.mark.parametrize(
    ("django", "jinja"),
    [
        (
            '{% load wg_template_tags %}<a href="{% relative_url "/" %}">',
            '<a href="{{ relative_url("/") }}">',
        ),
        ('{% t "k" n=forloop.counter %}', '{{ t("k", n=loop.index) }}'),
        ('{% t "k" as label %}', '{% set label = t("k") %}'),
        ("{{ a|default:'x' }}", "{{ a|default('x', true) }}"),
        ('{{ n|stringformat:"02d" }}', '{{ n|stringformat("02d") }}'),
        ("{% cycle 'a' 'b' %}", "{{ loop.cycle('a', 'b') }}"),
        (
            "{% for k, v in d.items %}{% empty %}{% endfor %}",
            "{% for k, v in django_call(d.items) %}{% else %}{% endfor %}",
        ),
        ("{{ block.super }}", "{{ super() }}"),
        ('{{ "forloop.counter|x:y" }}', '{{ "forloop.counter|x:y" }}'),
        ('{{ t("already jinja") }}', '{{ t("already jinja") }}'),
        ("{% raw %}{% t 'x' %}{% endraw %}", "{% raw %}{% t 'x' %}{% endraw %}"),
    ],
)
def test_django_to_jinja(django, jinja):
    from engines.django_compat import django_to_jinja

    assert django_to_jinja(django) == jinja


def test_mapping_keys_win_over_methods_like_django(tmp_path):
    from engines.jinja_engine import JinjaTemplateEngine

    engine = JinjaTemplateEngine([str(tmp_path)])
    html = engine.render_from_string(
        "{% for item in block.items %}{{ item }},{% endfor %}|{% for k, v in d.items %}{{ k }}={{ v }}{% endfor %}",
        {"block": {"items": ["a", "b"]}, "d": {"x": 1}},
    )
    assert html == "a,b,|x=1"
