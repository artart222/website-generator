#!/usr/bin/env python3
"""Compile the runtime's gettext ``.po`` catalogs to ``.mo`` without GNU gettext.

Django's ``compilemessages`` needs the ``msgfmt`` program, which is often
missing on Windows, macOS and small VPS images. This script handles the
subset wg uses (``msgid``/``msgstr``, multi-line strings, comments; fuzzy
entries are skipped) and writes byte-identical output for the same input.

    python scripts/compile_messages.py           # compile every catalog
    python scripts/compile_messages.py --check   # fail if a .mo is stale
"""

from __future__ import annotations

import argparse
import ast
import struct
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCALE_ROOTS = [
    REPO_ROOT / "packages" / "wg-runtime" / "wg_runtime" / "locale",
    REPO_ROOT / "packages" / "wg-studio" / "wg_studio" / "locale",
]


def parse_po(text: str) -> dict[str, str]:
    messages: dict[str, str] = {}
    msgid: list[str] | None = None
    msgstr: list[str] | None = None
    current: list[str] | None = None
    fuzzy = False

    def flush() -> None:
        nonlocal msgid, msgstr, fuzzy
        if msgid is not None and msgstr is not None and not fuzzy:
            key, value = "".join(msgid), "".join(msgstr)
            if value or not key:
                messages[key] = value
        msgid = msgstr = None
        fuzzy = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("#,") and "fuzzy" in line:
            flush()
            fuzzy = True
            continue
        if not line or line.startswith("#"):
            if not line and msgstr is not None:
                flush()
            continue
        if line.startswith("msgid "):
            if msgstr is not None:
                was_fuzzy = fuzzy
                flush()
                fuzzy = was_fuzzy
            msgid = [ast.literal_eval(line[6:])]
            current = msgid
        elif line.startswith("msgstr "):
            msgstr = [ast.literal_eval(line[7:])]
            current = msgstr
        elif line.startswith('"') and current is not None:
            current.append(ast.literal_eval(line))
        else:
            raise ValueError(f"Unsupported .po line: {raw_line!r}")
    flush()
    return messages


def build_mo(messages: dict[str, str]) -> bytes:
    keys = sorted(messages)
    ids = [key.encode("utf-8") for key in keys]
    strs = [messages[key].encode("utf-8") for key in keys]
    count = len(keys)
    header_size = 7 * 4
    ids_table = header_size
    strs_table = ids_table + count * 8
    data_start = strs_table + count * 8
    offsets: list[int] = []
    data = b""
    for item in ids:
        offsets += [len(item), data_start + len(data)]
        data += item + b"\0"
    for item in strs:
        offsets += [len(item), data_start + len(data)]
        data += item + b"\0"
    header = struct.pack("<7I", 0x950412DE, 0, count, ids_table, strs_table, 0, 0)
    return header + struct.pack(f"<{4 * count}I", *offsets) + data


def catalogs() -> list[Path]:
    return sorted(path for root in LOCALE_ROOTS for path in root.glob("*/LC_MESSAGES/*.po"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a .mo file is stale")
    args = parser.parse_args(argv)
    stale: list[Path] = []
    for po_path in catalogs():
        mo_path = po_path.with_suffix(".mo")
        compiled = build_mo(parse_po(po_path.read_text(encoding="utf-8")))
        current = mo_path.read_bytes() if mo_path.exists() else b""
        if current == compiled:
            continue
        if args.check:
            stale.append(mo_path)
        else:
            mo_path.write_bytes(compiled)
            print(f"compiled {mo_path.relative_to(REPO_ROOT)}")
    if stale:
        for path in stale:
            print(f"stale: {path.relative_to(REPO_ROOT)} (run scripts/compile_messages.py)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
