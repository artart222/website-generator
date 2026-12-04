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


# Reference documents: every English file has a Persian twin, NAME.fa.md,
# next to it (item 2.1).
REFERENCE_ROOT_FILES = ("CHANGELOG.md", "CONTRIBUTING.md", "ARCHITECTURE.md")
REFERENCE_DIRS = ("user", "developer", "api", "examples")


def _reference_docs() -> list[Path]:
    found = [REPO_ROOT / name for name in REFERENCE_ROOT_FILES]
    for folder in REFERENCE_DIRS:
        found += sorted(p for p in (DOCS / folder).rglob("*.md") if not p.name.endswith(".fa.md"))
    return found


REFERENCE_DOCS = _reference_docs()
REFERENCE_IDS = [path.relative_to(REPO_ROOT).as_posix() for path in REFERENCE_DOCS]


def _twin(path: Path) -> Path:
    return path.with_name(path.stem + ".fa.md")


def test_reference_docs_are_found():
    assert len(REFERENCE_DOCS) >= 20
    names = set(REFERENCE_IDS)
    assert {"CHANGELOG.md", "docs/developer/RELEASE_CHECKLIST.md", "docs/api/index.md"} <= names


def test_no_persian_twin_is_left_without_its_english_file():
    roots = [REPO_ROOT, *(DOCS / folder for folder in REFERENCE_DIRS)]
    for root in roots:
        pattern = "*.fa.md" if root == REPO_ROOT else "**/*.fa.md"
        for twin in root.glob(pattern):
            english = twin.with_name(twin.name.removesuffix(".fa.md") + ".md")
            assert english.exists(), twin.relative_to(REPO_ROOT)


@pytest.mark.parametrize("path", REFERENCE_DOCS, ids=REFERENCE_IDS)
def test_reference_doc_has_a_persian_twin_with_the_same_structure(path):
    twin = _twin(path)
    assert twin.exists(), f"missing {twin.relative_to(REPO_ROOT)}"
    assert _structure(path) == _structure(twin), path.name
    if path.name == "CHANGELOG.md":
        # The version sections and their subsections line up one to one.
        heads = re.compile(r"^(##+) (\[[^\]]+\])?", re.MULTILINE)
        assert [m.group(1) for m in heads.finditer(path.read_text(encoding="utf-8"))] == [
            m.group(1) for m in heads.finditer(twin.read_text(encoding="utf-8"))
        ]
        versions = re.compile(r"^## (\[[^\]]+\](?: - \d{4}-\d{2}-\d{2})?)", re.MULTILINE)
        assert versions.findall(path.read_text(encoding="utf-8")) == versions.findall(
            twin.read_text(encoding="utf-8")
        )


@pytest.mark.parametrize("path", REFERENCE_DOCS, ids=REFERENCE_IDS)
def test_reference_doc_and_twin_link_to_each_other(path):
    twin = _twin(path)
    assert f"]({twin.name})" in path.read_text(encoding="utf-8"), path.name
    assert f"]({path.name})" in twin.read_text(encoding="utf-8"), twin.name


@pytest.mark.parametrize("path", REFERENCE_DOCS, ids=REFERENCE_IDS)
def test_reference_twin_is_written_in_persian(path):
    prose = FENCE.sub("", re.sub(r"```.*?```", "", _twin(path).read_text(encoding="utf-8"), flags=re.DOTALL))
    persian = len(re.findall(r"[\u0600-\u06FF]", prose))
    assert persian > 100, f"{_twin(path).name} looks untranslated"


def test_language_index_links_the_reference_docs_in_both_languages():
    index = (DOCS / "index.md").read_text(encoding="utf-8")
    assert "English only" not in index
    for path in REFERENCE_DOCS:
        rel = path.relative_to(DOCS).as_posix() if DOCS in path.parents else f"../{path.name}"
        if "/modules/" in rel:
            continue  # the modules are linked through one entry
        assert f"({rel})" in index, rel
        twin = rel.removesuffix(".md") + ".fa.md"
        assert f"({twin})" in index, twin


@pytest.mark.parametrize("path", REFERENCE_DOCS, ids=REFERENCE_IDS)
def test_relative_links_in_reference_docs_resolve(path):
    for doc in (path, _twin(path)):
        text = re.sub(r"```.*?```", "", doc.read_text(encoding="utf-8"), flags=re.DOTALL)
        text = re.sub(r"`[^`\n]*`", "", text)
        for target in LINK.findall(text):
            if "://" in target or target.startswith(("mailto:", "#")):
                continue
            assert (doc.parent / target).exists(), f"{doc.relative_to(REPO_ROOT)} -> {target}"
