#!/usr/bin/env python3
"""List the studio's translatable strings and check the Persian catalog.

    python scripts/studio_messages.py            # print msgids missing from fa
    python scripts/studio_messages.py --check    # exit 1 when any is missing

Strings come from ``{% translate "..." %}``, ``{% blocktranslate %}...``
blocks (``{{ name }}`` becomes ``%(name)s``, as Django does) and
``_("...")`` / ``gettext*("...")`` calls in the studio's Python files.
Compile the catalog afterwards with ``python scripts/compile_messages.py``.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STUDIO = REPO_ROOT / "packages" / "wg-studio" / "wg_studio"
PO_FILE = STUDIO / "locale" / "fa" / "LC_MESSAGES" / "django.po"

TRANSLATE = re.compile(r"""{%\s*translate\s+(["'])(.*?)\1""", re.DOTALL)
BLOCK = re.compile(r"{%\s*blocktranslate(?P<args>[^%]*)%}(?P<body>.*?){%\s*endblocktranslate\s*%}", re.DOTALL)
VARIABLE = re.compile(r"{{\s*(\w+)\s*}}")
GETTEXT_NAMES = {"_", "gettext", "gettext_lazy", "pgettext", "ngettext"}


def template_messages(text: str) -> set[str]:
    found = {match.group(2) for match in TRANSLATE.finditer(text)}
    for match in BLOCK.finditer(text):
        body = match.group("body")
        if "trimmed" in match.group("args"):
            body = " ".join(line.strip() for line in body.strip().splitlines())
        found.add(VARIABLE.sub(lambda m: f"%({m.group(1)})s", body))
    return found


def python_messages(text: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(text)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in GETTEXT_NAMES
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            found.add(node.args[0].value)
    return found


def studio_messages(root: Path = STUDIO) -> set[str]:
    messages: set[str] = set()
    for path in sorted(root.rglob("*.html")):
        messages |= template_messages(path.read_text(encoding="utf-8"))
    for path in sorted(root.rglob("*.py")):
        if "migrations" in path.parts:
            continue
        messages |= python_messages(path.read_text(encoding="utf-8"))
    return messages


def catalog(path: Path = PO_FILE) -> dict[str, str]:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from compile_messages import parse_po

    return parse_po(path.read_text(encoding="utf-8"))


def missing(root: Path = STUDIO, path: Path = PO_FILE) -> list[str]:
    translated = {key for key, value in catalog(path).items() if key and value}
    return sorted(studio_messages(root) - translated)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    gaps = missing()
    for message in gaps:
        print(message)
    if args.check and gaps:
        print(f"{len(gaps)} studio strings have no Persian translation.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
