"""Reading and writing content files (YAML front matter + Markdown body).

Shared by ``wg new`` and the studio editor so both write the same files.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import tempfile
from pathlib import Path
from typing import Any

import yaml

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FrontMatterError(ValueError):
    """The front matter is not a YAML mapping."""


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """``(front_matter, body)``; the same rules as the Markdown processor."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            try:
                parsed = yaml.safe_load("\n".join(lines[1:index])) or {}
            except yaml.YAMLError as exc:
                raise FrontMatterError(str(exc)) from exc
            if not isinstance(parsed, dict):
                raise FrontMatterError("Markdown front matter must be a YAML mapping.")
            body = "\n".join(lines[index + 1 :])
            return parsed, body.lstrip("\n")
    return {}, text


def plain_value(value: Any) -> Any:
    """A front matter value as the file stores it: ``YYYY-MM-DD`` strings become dates."""
    if isinstance(value, str) and _ISO_DATE.match(value.strip()):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return value
    return value


def compose(front_matter: dict[str, Any], body: str) -> str:
    """A content file: ``---`` YAML ``---`` then the body, LF line endings."""
    data = {key: plain_value(value) for key, value in front_matter.items()}
    header = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    return join_front_matter(header, body)


def join_front_matter(header: str, body: str) -> str:
    """``---`` + the YAML ``header`` + ``---`` + the body, LF line endings."""
    body = body.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    header = header if header.endswith("\n") or not header else header + "\n"
    return f"---\n{header}---\n\n{body}\n"


def new_entry_text(title: str, slug: str, collection_name: str, collection_cfg: dict[str, Any]) -> str:
    """The starting text of a new page or post (what ``wg new`` writes)."""
    return f"""---
title: {title}
slug: {slug}
type: {collection_cfg.get('type', collection_name)}
layout: {collection_cfg.get('layout', 'document')}
summary: 
date: {dt.date.today().strftime('%Y-%m-%d')}
---

# {title}

"""


def write_text_atomic(path: Path, text: str) -> None:
    """Write UTF-8 with LF endings; readers never see a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
