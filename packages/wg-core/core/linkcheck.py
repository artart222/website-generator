"""``wg check``: scan a built site for broken links, missing images and missing alt text.

The check reads the HTML files in the output folder only (standard library
``html.parser``); it does not need the sources or a running server.

Errors (they fail the command):

* ``broken-link``: an ``href``/``src`` that points to a page or file that is not in
  the output, or to a root-relative URL that does not start with ``site.base_path``.
* ``broken-anchor``: a ``#fragment`` whose ``id`` (or ``<a name>``) is not on the page
  it points to.
* ``missing-image``: an ``<img>`` (or ``srcset``/``<source>`` in a ``<picture>``) whose
  file is not in the output, or an ``<img>`` with an empty ``src``.

Warnings (they fail the command only with ``--strict``):

* ``missing-alt``: an ``<img>`` with no ``alt`` attribute. ``alt=""`` is allowed: it
  marks the image as decorative on purpose (so does ``role="presentation"``).
* ``external-link``: only with ``--external``: an ``http(s)`` link to another site that
  did not answer or answered with an error. Other sites are not under your control, so
  these never count as errors.

URLs on the site's own origin (``site.base_url``) are checked like internal ones.
Lookups use the exact spelling of the file names (not the file system's rules), so a
link that works on macOS or Windows but not on a Linux server is reported.
"""

from __future__ import annotations

import json
import posixpath
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .accessibility import image_needs_alt_warning

ERROR = "error"
WARNING = "warning"

RULES: dict[str, tuple[str, str]] = {
    # rule -> (severity, title)
    "broken-link": (ERROR, "Broken internal link"),
    "broken-anchor": (ERROR, "Broken anchor (no element with that id)"),
    "missing-image": (ERROR, "Missing image"),
    "missing-alt": (WARNING, "Image without alt attribute"),
    "external-link": (WARNING, "External link did not answer"),
    "missing-llms": (ERROR, "Missing llms file"),
    "empty-llms": (ERROR, "Empty llms file"),
    "malformed-llms": (ERROR, "Malformed llms file"),
}

LLMS_FILE = "llms.txt"
LLMS_FULL_FILE = "llms-full.txt"

# <link rel="..."> values that load a resource; other relations (canonical,
# alternate, preconnect, ...) are metadata and are not followed.
_RESOURCE_RELS = {
    "stylesheet",
    "icon",
    "shortcut",
    "apple-touch-icon",
    "preload",
    "modulepreload",
    "manifest",
}
_SKIPPED_SCHEMES = {
    "mailto",
    "tel",
    "sms",
    "javascript",
    "data",
    "blob",
    "about",
    "geo",
    "magnet",
}
_MAX_ELEMENT_LENGTH = 120


@dataclass(frozen=True)
class Problem:
    severity: str
    rule: str
    file: str
    line: int
    column: int
    element: str
    target: str
    message: str


@dataclass
class CheckReport:
    pages: int = 0
    links: int = 0  # internal links and resources that were looked up
    external: int = 0  # distinct external URLs seen (fetched only with --external)
    problems: list[Problem] = field(default_factory=list)

    @property
    def errors(self) -> int:
        return sum(1 for p in self.problems if p.severity == ERROR)

    @property
    def warnings(self) -> int:
        return sum(1 for p in self.problems if p.severity == WARNING)

    def exit_code(self, *, strict: bool = False) -> int:
        if self.errors or (strict and self.warnings):
            return 1
        return 0


@dataclass
class _Reference:
    kind: str  # "link" | "image" | "resource"
    url: str
    line: int
    column: int
    element: str


@dataclass
class _Page:
    path: str  # site-relative, forward slashes: "blog/index.html"
    ids: set[str] = field(default_factory=set)
    references: list[_Reference] = field(default_factory=list)
    images_without_alt: list[tuple[int, int, str, str]] = field(default_factory=list)


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _short(element: str) -> str:
    element = " ".join(element.split())
    if len(element) > _MAX_ELEMENT_LENGTH:
        element = element[: _MAX_ELEMENT_LENGTH - 3] + "..."
    return element


def _srcset_urls(value: str) -> list[str]:
    urls = []
    for candidate in value.split(","):
        parts = candidate.strip().split()
        if parts and not parts[0].startswith("data:"):
            urls.append(parts[0])
    return urls


class _PageParser(HTMLParser):
    def __init__(self, page: _Page) -> None:
        super().__init__(convert_charrefs=True)
        self.page = page
        self._picture_depth = 0

    def handle_endtag(self, tag: str) -> None:
        if tag == "picture" and self._picture_depth:
            self._picture_depth -= 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name.lower(): (value or "") for name, value in attrs}
        has = {name.lower() for name, _ in attrs}
        line, column = self.getpos()
        element = _short(self.get_starttag_text() or f"<{tag}>")
        page = self.page

        if values.get("id"):
            page.ids.add(values["id"])
        if tag == "a" and values.get("name"):
            page.ids.add(values["name"])

        def add(kind: str, url: str) -> None:
            page.references.append(_Reference(kind, url, line, column + 1, element))

        if tag == "picture":
            self._picture_depth += 1
        if tag in {"a", "area"} and "href" in has:
            add("link", values["href"])
        elif tag == "link" and "href" in has:
            rels = set(values.get("rel", "").lower().split())
            if rels & _RESOURCE_RELS:
                add("resource", values["href"])
        elif tag == "img":
            if image_needs_alt_warning(attrs):
                page.images_without_alt.append(
                    (line, column + 1, element, values.get("src", ""))
                )
            if "src" in has:
                add("image", values["src"])
            if "srcset" in has:
                for url in _srcset_urls(values["srcset"]):
                    add("image", url)
        elif tag == "source":
            kind = "image" if self._picture_depth else "resource"
            if "src" in has:
                add(kind, values["src"])
            if "srcset" in has:
                for url in _srcset_urls(values["srcset"]):
                    add(kind, url)
        elif (
            tag in {"script", "iframe", "audio", "video", "track", "embed"}
            and "src" in has
        ):
            add("resource", values["src"])
        if tag == "video" and values.get("poster"):
            add("image", values["poster"])


class _Site:
    """What exists in the output folder, with exact (case-sensitive) names."""

    def __init__(self, output_dir: Path) -> None:
        self.root = output_dir
        self.files: set[str] = set()
        self.dirs: set[str] = {""}
        for path in sorted(output_dir.rglob("*")):
            relative = _nfc(path.relative_to(output_dir).as_posix())
            if path.is_dir():
                self.dirs.add(relative)
            elif path.is_file():
                self.files.add(relative)
                parent = posixpath.dirname(relative)
                while parent and parent not in self.dirs:
                    self.dirs.add(parent)
                    parent = posixpath.dirname(parent)

    def resolve(self, path: str) -> str | None:
        """The file a site-relative URL path serves, or None.

        ``a/b/`` and ``a/b`` both serve ``a/b/index.html``.
        """
        path = _nfc(path.strip("/"))
        if path in self.files:
            return path
        if path in self.dirs:
            index = f"{path}/index.html" if path else "index.html"
            if index in self.files:
                return index
        return None

    def is_directory_without_index(self, path: str) -> bool:
        return _nfc(path.strip("/")) in self.dirs and self.resolve(path) is None


def _origin(base_url: str) -> str:
    parts = urlsplit(base_url.strip())
    return parts.netloc.lower() if parts.scheme and parts.netloc else ""


def _page_url_directory(page_path: str) -> str:
    """The directory a relative URL on this page is resolved against ("" is the root)."""
    return posixpath.dirname(page_path)


@dataclass
class _Lookup:
    """The outcome of resolving one reference: a target page/file or a problem."""

    target_file: str | None = None
    shown: str = ""
    message: str = ""  # set when the reference is broken
    external: bool = False
    skip: bool = False


def _resolve_reference(
    url: str,
    page: _Page,
    site: _Site,
    *,
    base_path: str,
    site_host: str,
) -> _Lookup:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    if scheme in _SKIPPED_SCHEMES:
        return _Lookup(skip=True)
    if scheme in {"http", "https"} or url.startswith("//"):
        if site_host and parts.netloc.lower() == site_host:
            internal_path = parts.path or "/"
        else:
            return _Lookup(external=True)
    elif scheme:
        return _Lookup(skip=True)  # some other scheme (ftp:, ...): not checked
    else:
        internal_path = parts.path

    if not internal_path:  # "#frag" or "?q": the same page
        return _Lookup(target_file=page.path, shown=f"#{unquote(parts.fragment)}")
    path = unquote(internal_path)
    if path.startswith("/"):
        if base_path:
            if path != base_path and not path.startswith(base_path + "/"):
                return _Lookup(
                    message=f"root-relative URL does not start with site.base_path ({base_path})"
                )
            path = path[len(base_path) :] or "/"
        site_path = path
    else:
        site_path = posixpath.normpath(
            posixpath.join(posixpath.dirname(page.path), path)
        )
        if site_path == ".":
            site_path = ""
        if site_path.startswith(".."):
            return _Lookup(message="relative URL goes above the site root")
        if path.endswith("/") and not site_path.endswith("/"):
            site_path += "/"
    shown = "/" + site_path.strip("/")
    target_file = site.resolve(site_path)
    if target_file is None:
        if site.is_directory_without_index(site_path):
            return _Lookup(message=f"{shown}/ is a folder with no index.html")
        return _Lookup(message=f"{shown} is not in the output")
    return _Lookup(target_file=target_file, shown=shown)


def check_output(
    output_dir: str | Path,
    *,
    base_path: str = "",
    base_url: str = "",
    external: bool = False,
    timeout: float = 10.0,
    llms: dict[str, bool] | None = None,
) -> CheckReport:
    """Check every HTML page in ``output_dir``.

    ``llms`` is the resolved ``llms`` setting (``enabled``, ``full_output``);
    when enabled, the matching ``llms.txt`` / ``llms-full.txt`` files are checked.
    """
    root = Path(output_dir)
    site = _Site(root)
    pages: dict[str, _Page] = {}
    for relative in sorted(f for f in site.files if f.endswith((".html", ".htm"))):
        page = _Page(relative)
        parser = _PageParser(page)
        parser.feed((root / relative).read_text(encoding="utf-8", errors="replace"))
        parser.close()
        pages[relative] = page

    report = CheckReport(pages=len(pages))
    site_host = _origin(base_url)
    external_urls: dict[str, tuple[str, int, int, str]] = {}

    def add(
        rule: str, page: _Page, where: tuple[int, int, str], target: str, message: str
    ) -> None:
        line, column, element = where
        report.problems.append(
            Problem(
                RULES[rule][0], rule, page.path, line, column, element, target, message
            )
        )

    for page in pages.values():
        for line, column, element, src in page.images_without_alt:
            message = '<img> has no alt attribute (use alt="" for a decorative image)'
            add("missing-alt", page, (line, column, element), src, message)
        for ref in page.references:
            url = ref.url.strip()
            where = (ref.line, ref.column, ref.element)
            rule = "missing-image" if ref.kind == "image" else "broken-link"
            if not url:
                if ref.kind == "image":
                    add(rule, page, where, "", "image has an empty src")
                continue
            lookup = _resolve_reference(
                url, page, site, base_path=base_path, site_host=site_host
            )
            if lookup.skip:
                continue
            if lookup.external:
                external_urls.setdefault(url, (page.path, *where))
                continue
            report.links += 1
            if lookup.message:
                add(rule, page, where, url, lookup.message)
                continue
            fragment = unquote(urlsplit(url).fragment)
            target = lookup.target_file
            if (
                fragment
                and fragment.lower() != "top"
                and target in pages
                and fragment not in pages[target].ids
            ):
                place = "this page" if target == page.path else lookup.shown
                add(
                    "broken-anchor",
                    page,
                    where,
                    url,
                    f'no element with id "{fragment}" on {place}',
                )

    report.problems.extend(check_llms_files(root, llms))
    report.external = len(external_urls)
    if external and external_urls:
        _check_external(report, external_urls, timeout)
    report.problems.sort(
        key=lambda p: (p.severity != ERROR, p.rule, p.file, p.line, p.column)
    )
    return report


def check_llms_files(
    output_dir: str | Path, llms: dict[str, bool] | None
) -> list[Problem]:
    """Check the enabled ``llms.txt`` / ``llms-full.txt`` files in ``output_dir``.

    Each enabled file must exist, hold some text, be valid UTF-8 and start
    with a ``# `` heading (the site name). Nothing is checked when the
    option is off.
    """
    settings = llms or {}
    if not settings.get("enabled"):
        return []
    names = [LLMS_FILE]
    if settings.get("full_output"):
        names.append(LLMS_FULL_FILE)
    root = Path(output_dir)
    problems: list[Problem] = []

    def add(rule: str, name: str, line: int, message: str) -> None:
        problems.append(Problem(RULES[rule][0], rule, name, line, 0, "", name, message))

    for name in names:
        path = root / name
        if not path.is_file():
            add(
                "missing-llms",
                name,
                0,
                f"{name} is enabled in llms but not in the output",
            )
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            add("malformed-llms", name, 0, f"{name} is not valid UTF-8")
            continue
        text = text.lstrip("﻿")
        if not text.strip():
            add("empty-llms", name, 0, f"{name} is empty")
            continue
        lines = text.splitlines()
        first = next(i for i, line in enumerate(lines) if line.strip())
        heading = lines[first]
        if not heading.startswith("# ") or not heading[2:].strip():
            add(
                "malformed-llms",
                name,
                first + 1,
                f'{name} must start with a "# " heading with the site name',
            )
    return problems


def _fetch_status(url: str, timeout: float) -> str | None:
    """None when the URL answers with a success or redirect, else a short reason."""
    if url.startswith("//"):
        url = "https:" + url
    reason: str | None = None
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(
            url, method=method, headers={"User-Agent": "wg-check (website-generator)"}
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status < 400:
                    return None
                reason = f"HTTP {response.status}"
        except urllib.error.HTTPError as exc:
            reason = f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
    return reason


def _check_external(
    report: CheckReport,
    urls: dict[str, tuple[str, int, int, str]],
    timeout: float,
) -> None:
    ordered = sorted(urls)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda u: _fetch_status(u, timeout), ordered))
    for url, reason in zip(ordered, results, strict=True):
        if reason is None:
            continue
        file, line, column, element = urls[url]
        report.problems.append(
            Problem(
                WARNING,
                "external-link",
                file,
                line,
                column,
                element,
                url,
                f"{url} did not answer ({reason})",
            )
        )


def format_text(report: CheckReport) -> str:
    """A grouped, human-readable report ending with a summary line."""
    lines: list[str] = []
    for severity, heading in ((ERROR, "Errors"), (WARNING, "Warnings")):
        items = [p for p in report.problems if p.severity == severity]
        if not items:
            continue
        lines.append(f"{heading} ({len(items)})")
        for rule in RULES:
            group = [p for p in items if p.rule == rule]
            if not group:
                continue
            lines.append(f"  {RULES[rule][1]} ({len(group)})")
            for item in group:
                lines.append(
                    f"    {item.file}:{item.line}:{item.column}  {item.element}"
                )
                lines.append(f"      {item.message}")
        lines.append("")
    lines.append(_summary(report))
    return "\n".join(lines)


def _summary(report: CheckReport) -> str:
    counts = Counter(p.rule for p in report.problems)
    detail = ", ".join(f"{counts[rule]} {rule}" for rule in RULES if counts[rule])
    problems = f"{report.errors} error{'s' if report.errors != 1 else ''}, {report.warnings} warning{'s' if report.warnings != 1 else ''}"
    text = f"Checked {report.pages} page{'s' if report.pages != 1 else ''}, {report.links} internal link{'s' if report.links != 1 else ''}: {problems}"
    if detail:
        text += f" ({detail})"
    return text


def format_json(report: CheckReport, *, strict: bool = False) -> str:
    return json.dumps(
        {
            "ok": report.exit_code(strict=strict) == 0,
            "summary": {
                "pages": report.pages,
                "links": report.links,
                "external": report.external,
                "errors": report.errors,
                "warnings": report.warnings,
            },
            "problems": [asdict(p) for p in report.problems],
        },
        indent=2,
        ensure_ascii=False,
    )
