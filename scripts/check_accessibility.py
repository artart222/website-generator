#!/usr/bin/env python3
"""Check built HTML for common accessibility mistakes.

    python scripts/check_accessibility.py output/           # every *.html below
    python scripts/check_accessibility.py page.html other.html

The checks are the ones a machine can make reliably (WCAG 2.2 level A/AA):

* ``<html>`` has a ``lang`` and a ``dir`` of ``ltr`` or ``rtl``;
* exactly one ``<main>`` with an ``id``, and the first link in ``<body>`` is a
  skip link to it; a page ``<header>`` and ``<footer>`` (banner and
  contentinfo landmarks) outside it;
* every ``<nav>`` has a name (``aria-label`` / ``aria-labelledby``);
* every ``<img>`` has an ``alt`` (empty for decorative images) and every
  ``<iframe>`` a ``title``;
* every form control has a label (``<label for>``, a wrapping ``<label>``,
  ``aria-label`` or ``aria-labelledby``);
* every link and button has a text, ``aria-label`` or an image with ``alt``;
* one ``<h1>``, and headings do not skip a level going down;
* no positive ``tabindex``, no duplicate ``id``, ``aria-*`` references
  (``aria-labelledby``, ``aria-describedby``, ``aria-controls``) point at
  existing ids;
* a viewport meta tag lets the page reflow on phones (``width=device-width``);
* a checkbox that controls a panel (the themes' menu toggle) has a label with
  visible text, so keyboard and screen reader users can find and name it.

Exit code 1 when anything is found. Colour contrast is checked against the
theme tokens by ``tests/test_accessibility.py``; keyboard use and screen
reader output still need a person.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from itertools import pairwise
from pathlib import Path

from bs4 import BeautifulSoup, Tag

CONTROLS = ("input", "select", "textarea")
UNLABELLED_INPUT_TYPES = {"hidden", "submit", "button", "reset", "image"}
ID_REFERENCES = ("aria-labelledby", "aria-describedby", "aria-controls")


def _text(tag: Tag) -> str:
    parts = [tag.get_text(" ", strip=True)]
    parts += [str(img.get("alt", "")) for img in tag.find_all("img")]
    parts += [str(svg.get("aria-label", "")) for svg in tag.find_all("svg")]
    return " ".join(part for part in parts if part).strip()


def _named(tag: Tag, ids: set[str]) -> bool:
    if str(tag.get("aria-label", "")).strip() or str(tag.get("title", "")).strip():
        return True
    labelledby = str(tag.get("aria-labelledby", "")).split()
    return bool(labelledby) and all(ref in ids for ref in labelledby)


def check_html(html: str, name: str = "page") -> list[str]:
    """Return one message per problem found in ``html``."""
    soup = BeautifulSoup(html, "html.parser")
    problems: list[str] = []

    def problem(message: str) -> None:
        problems.append(f"{name}: {message}")

    all_ids = [str(tag["id"]) for tag in soup.find_all(id=True)]
    ids = set(all_ids)
    for duplicate in sorted({i for i in all_ids if all_ids.count(i) > 1}):
        problem(f'duplicate id="{duplicate}"')

    root = soup.find("html")
    if not isinstance(root, Tag):
        problem("no <html> element")
    else:
        if not str(root.get("lang", "")).strip():
            problem("<html> has no lang")
        if root.get("dir") not in ("ltr", "rtl"):
            problem('<html> has no dir="ltr" or dir="rtl"')


    head = soup.find("head")
    viewport = None
    scope = head if isinstance(head, Tag) else soup
    for meta in scope.find_all("meta"):
        if str(meta.get("name", "")).strip().lower() == "viewport":
            viewport = str(meta.get("content", "")).lower()
            break
    if viewport is None:
        problem("no viewport meta tag")
    elif "width=device-width" not in viewport.replace(" ", ""):
        problem('viewport meta does not include width=device-width')

    mains = soup.find_all("main")
    if len(mains) != 1:
        problem(f"{len(mains)} <main> elements (want 1)")
    elif not mains[0].get("id"):
        problem("<main> has no id for the skip link")
    else:
        body = soup.find("body")
        first = body.find("a") if isinstance(body, Tag) else None
        if not isinstance(first, Tag) or first.get("href") != f"#{mains[0]['id']}":
            problem(f"the first link is not a skip link to #{mains[0]['id']}")

    sectioning = ("article", "aside", "main", "nav", "section")
    for landmark in ("header", "footer"):
        if not any(tag.find_parent(sectioning) is None for tag in soup.find_all(landmark)):
            problem(f"no <{landmark}> landmark outside <main>")

    for nav in soup.find_all("nav"):
        if not _named(nav, ids):
            problem("<nav> without aria-label")
    for img in soup.find_all("img"):
        if not img.has_attr("alt"):
            problem(f"<img src={img.get('src')!r}> without alt")
    for frame in soup.find_all("iframe"):
        if not str(frame.get("title", "")).strip():
            problem("<iframe> without title")

    labelled = {str(label["for"]) for label in soup.find_all("label") if label.get("for")}
    for control in soup.find_all(CONTROLS):
        if control.name == "input" and str(control.get("type", "text")).lower() in UNLABELLED_INPUT_TYPES:
            continue
        if control.get("id") in labelled or control.find_parent("label") or _named(control, ids):
            continue
        problem(f"<{control.name} name={control.get('name')!r}> has no label")

    for toggle in soup.find_all("input", attrs={"type": "checkbox", "aria-controls": True}):
        toggle_id = str(toggle.get("id", ""))
        label = soup.find("label", attrs={"for": toggle_id}) if toggle_id else None
        if not isinstance(label, Tag) or not label.get_text(strip=True):
            problem(f'toggle checkbox (aria-controls="{toggle["aria-controls"]}") has no label with text')

    for link in soup.find_all("a", href=True):
        if not _text(link) and not _named(link, ids):
            problem(f"link to {link['href']!r} has no text")
    for button in soup.find_all("button"):
        if not _text(button) and not _named(button, ids):
            problem("<button> has no text")

    headings = [int(tag.name[1]) for tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    if headings.count(1) != 1:
        problem(f"{headings.count(1)} <h1> elements (want 1)")
    for before, after in pairwise(headings):
        if after > before + 1:
            problem(f"heading jumps from h{before} to h{after}")

    for tag in soup.find_all(tabindex=True):
        try:
            if int(str(tag["tabindex"])) > 0:
                problem(f'<{tag.name}> has tabindex="{tag["tabindex"]}"')
        except ValueError:
            problem(f'<{tag.name}> has tabindex="{tag["tabindex"]}"')
    for attribute in ID_REFERENCES:
        for tag in soup.find_all(attrs={attribute: True}):
            for ref in str(tag[attribute]).split():
                if ref not in ids:
                    problem(f'{attribute}="{ref}" points at no element')
    return problems


def html_files(paths: Iterable[Path]) -> list[Path]:
    found: list[Path] = []
    for path in paths:
        found += sorted(path.rglob("*.html")) if path.is_dir() else [path]
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check built HTML for common accessibility mistakes.")
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    files = html_files(args.paths)
    problems: list[str] = []
    for path in files:
        problems += check_html(path.read_text(encoding="utf-8"), path.as_posix())
    for line in problems:
        print(line)
    print(f"{len(files)} file(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
