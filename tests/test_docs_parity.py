"""The English and Persian docs (docs/en, docs/fa) keep the same structure."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.site_factory import REPO_ROOT

DOCS = REPO_ROOT / "docs"
EN = DOCS / "en"
FA = DOCS / "fa"
CHAPTERS = sorted(path.name for path in EN.glob("*.md"))
REQUIRED = {"README.md", "install.md", "docker.md", "iran.md", "deploy.md"}
FENCE = re.compile(r"^```(\S*)", re.MULTILINE)
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def _structure(path: Path) -> tuple[int, list[str]]:
    text = path.read_text(encoding="utf-8")
    headings = len(re.findall(r"^## ", text, re.MULTILINE))
    # Opening fences carry the language; closing fences are bare.
    fences = FENCE.findall(text)
    return headings, fences


def test_both_languages_have_the_same_chapters():
    assert REQUIRED <= set(CHAPTERS)
    assert sorted(path.name for path in FA.glob("*.md")) == CHAPTERS


@pytest.mark.parametrize("chapter", CHAPTERS)
def test_chapters_have_the_same_sections_and_examples(chapter):
    assert _structure(EN / chapter) == _structure(FA / chapter), chapter


@pytest.mark.parametrize("chapter", CHAPTERS)
def test_each_chapter_links_to_its_translation(chapter):
    assert f"(../fa/{chapter})" in (EN / chapter).read_text(encoding="utf-8")
    assert f"(../en/{chapter})" in (FA / chapter).read_text(encoding="utf-8")


def test_persian_chapters_are_written_in_persian():
    for chapter in CHAPTERS:
        text = (FA / chapter).read_text(encoding="utf-8")
        prose = FENCE.sub("", text)
        persian = len(re.findall(r"[\u0600-\u06FF]", prose))
        assert persian > 100, f"fa/{chapter} looks untranslated"


def test_language_index_and_readme_link_both_trees():
    index = (DOCS / "index.md").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for chapter in CHAPTERS:
        assert f"(en/{chapter})" in index and f"(fa/{chapter})" in index, chapter
    assert "docs/en/README.md" in readme and "docs/fa/README.md" in readme


def test_relative_links_in_the_docs_resolve():
    for path in [DOCS / "index.md", *EN.glob("*.md"), *FA.glob("*.md")]:
        for target in LINK.findall(path.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("mailto:"):
                continue
            assert (path.parent / target).exists(), f"{path.relative_to(REPO_ROOT)} -> {target}"
