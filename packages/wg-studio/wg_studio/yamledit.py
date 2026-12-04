"""Round-trip YAML editing for the studio's saves.

The files the owner also edits by hand (``config.yaml``,
``theme.settings.yaml`` and the front matter of pages and posts) are
changed with ruamel.yaml in round-trip mode: comments, key order, blank
lines, quotes and the file's indentation are kept, and only the values the studio sets are rewritten. Block lists are
written in the style of the first list in the file.
"""

from __future__ import annotations

import io
import itertools
from pathlib import Path
from typing import Any

import yaml
from core.content_files import write_text_atomic
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import CommentMark
from ruamel.yaml.error import YAMLError as RuamelYAMLError
from ruamel.yaml.tokens import CommentToken


class YamlEditError(Exception):
    """The file is not a YAML mapping the studio can edit safely."""


def guess_indent(text: str) -> tuple[int, int, int]:
    """``(mapping, sequence, offset)`` as ruamel.yaml's ``indent()`` takes them, read from the file.

    The first nested mapping gives the mapping indent; the first block list
    under a key gives where its dashes and items start.
    """
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    mapping: int | None = None
    sequence: int | None = None
    offset: int | None = None
    for parent, line in itertools.pairwise(lines):
        head = parent.split(" #", 1)[0].rstrip()
        if not head.endswith(":"):
            continue
        parent_col = len(parent) - len(parent.lstrip(" "))
        body = line.lstrip(" ")
        col = len(line) - len(body)
        if body == "-" or body.startswith("- "):
            if sequence is None:
                after = body[1:]
                offset = col - parent_col
                sequence = col + 1 + (len(after) - len(after.lstrip(" "))) - parent_col
        elif col > parent_col and mapping is None:
            mapping = col - parent_col
        if mapping is not None and sequence is not None:
            break
    mapping = mapping or 2
    if sequence is None or offset is None or offset < 0:
        offset, sequence = 2, mapping + 2
    return mapping, max(sequence, offset + 2), offset


def parse(text: str) -> tuple[YAML, CommentedMap]:
    """YAML text as an editable mapping and the handler that writes it back the same way."""
    return _round_trip(text)


def _round_trip(text: str) -> tuple[YAML, CommentedMap]:
    handler = YAML(typ="rt")
    handler.preserve_quotes = True
    handler.width = 4096  # never re-wrap long lines
    mapping, sequence, offset = guess_indent(text)
    handler.indent(mapping=mapping, sequence=sequence, offset=offset)
    if not text.strip():
        return handler, CommentedMap()
    try:
        data = handler.load(text)
    except RuamelYAMLError as exc:
        raise YamlEditError(str(exc)) from exc
    if data is None:
        return handler, CommentedMap()
    if not isinstance(data, CommentedMap):
        raise YamlEditError("not a mapping")
    return handler, data


def load_for_edit(path: Path) -> tuple[YAML, CommentedMap]:
    """The file as an editable mapping (empty when the file does not exist yet)."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return _round_trip(text)


def dump(handler: YAML, data: CommentedMap) -> str:
    buffer = io.StringIO()
    handler.dump(data, buffer)
    text = buffer.getvalue()
    # What the build reads (PyYAML) must still read the same data.
    yaml.safe_load(text)
    return text


def write(path: Path, handler: YAML, data: CommentedMap) -> None:
    write_text_atomic(path, dump(handler, data))


def section(data: CommentedMap, key: str) -> CommentedMap:
    """``data[key]`` as a mapping, created at the end when missing or not a mapping."""
    value = data.get(key)
    if not isinstance(value, dict):
        value = CommentedMap()
        if key in data:
            data[key] = value
        else:
            _append(data, key, value)
    return value  # type: ignore[no-any-return]


def _append(target: dict[str, Any], key: str, value: Any) -> None:
    """Add ``key`` at the end of ``target``, before the blank lines and comments that close it.

    ruamel.yaml stores the blank lines and comments after a mapping's last
    value on that value; they are moved to the new last key so the new key
    sits with its siblings and the gap stays before the next section.
    """
    keys = list(target)
    comments = getattr(target, "ca", None)
    item = comments.items.get(keys[-1]) if comments is not None and keys else None
    token = item[2] if item and len(item) > 2 else None
    target[key] = value
    text = getattr(token, "value", None)
    if comments is None or item is None or token is None or not isinstance(text, str) or "\n" not in text:
        return
    first, rest = text.split("\n", 1)
    if not rest:
        return
    if first.strip():
        token.value = first + "\n"
    else:
        item[2] = None
    comments.items[key] = [None, None, CommentToken("\n" + rest, CommentMark(0)), None]


def set_value(target: dict[str, Any], key: str, value: Any) -> None:
    """Set ``key`` only when the value changes, so untouched values keep their quotes."""
    if key not in target:
        _append(target, key, value)
    elif target[key] != value:
        target[key] = value
