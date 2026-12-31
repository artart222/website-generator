"""python-slugify 9.x default ("legacy") slug output, kept for stable URLs.

python-slugify 10 removed the legacy algorithm that was the 9.x default, and
the new algorithm produces different slugs for some inputs: it decodes HTML
entities before transliteration, keeps combining marks (such as the Persian
ezafe) in Unicode mode, and drops some invisible characters. Existing sites
depend on the old output, so ``make_slug`` in :mod:`core.l10n` and the
extension asset folders use this module instead of calling ``slugify``.

The code below is adapted from the frozen ``slugify/_legacy.py`` module of
python-slugify 9.2.1 (https://github.com/un33k/python-slugify), reduced to the
default options the generator uses (separator ``-``, lowercase, no length
limit, no stopwords, replacements or custom pattern), with the transliteration
backend fixed to ``text-unidecode`` (the backend python-slugify uses when
Unidecode is not installed). python-slugify is MIT licensed::

    The MIT License

    Copyright (c) Val Neekman @ Neekware Inc. http://neekware.com

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in
    all copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
    THE SOFTWARE.
"""

from __future__ import annotations

import re
import unicodedata
from html.entities import name2codepoint

from text_unidecode import unidecode

# Legacy named-entity decoding knows the HTML 4 names only (no &apos;).
_CHAR_ENTITY_PATTERN = re.compile(r"&({});".format("|".join(name2codepoint)))
_DECIMAL_PATTERN = re.compile(r"&#(\d+);")
# Legacy hexadecimal references need a lowercase "x".
_HEX_PATTERN = re.compile(r"&#x([\da-fA-F]+);")
_QUOTE_PATTERN = re.compile(r"[']+")
_DISALLOWED_CHARS_PATTERN = re.compile(r"[^-a-zA-Z0-9]+")
_DISALLOWED_UNICODE_CHARS_PATTERN = re.compile(r"[\W_]+")
_DUPLICATE_DASH_PATTERN = re.compile(r"-{2,}")
_NUMBERS_PATTERN = re.compile(r"(?<=\d),(?=\d)")
_SEPARATOR = "-"


def _decode_entities(text: str) -> str:
    text = _CHAR_ENTITY_PATTERN.sub(lambda m: chr(name2codepoint[m.group(1)]), text)
    # Legacy numeric decoding is all-or-nothing for each reference kind.
    try:
        text = _DECIMAL_PATTERN.sub(lambda m: chr(int(m.group(1))), text)
    except (ValueError, OverflowError):
        pass
    try:
        text = _HEX_PATTERN.sub(lambda m: chr(int(m.group(1), 16)), text)
    except (ValueError, OverflowError):
        pass
    return text


def legacy_slugify(text: str, allow_unicode: bool = False) -> str:
    """Return the slug python-slugify 9.2.1 gave for ``text`` by default."""
    # Legacy replaces ASCII apostrophes with the separator before
    # transliteration, but decodes entities only after it, so an apostrophe
    # that comes from an entity is removed later instead.
    text = _QUOTE_PATTERN.sub(_SEPARATOR, text)
    if allow_unicode:
        text = unicodedata.normalize("NFKC", text)
    elif not text.isascii():
        text = str(unidecode(unicodedata.normalize("NFKD", text)))
    else:
        text = unicodedata.normalize("NFKD", text)
    text = _decode_entities(text)
    text = unicodedata.normalize("NFKC" if allow_unicode else "NFKD", text)
    text = text.lower()
    text = _QUOTE_PATTERN.sub("", text)
    text = _NUMBERS_PATTERN.sub("", text)
    pattern = (
        _DISALLOWED_UNICODE_CHARS_PATTERN
        if allow_unicode
        else _DISALLOWED_CHARS_PATTERN
    )
    text = pattern.sub(_SEPARATOR, text)
    return _DUPLICATE_DASH_PATTERN.sub(_SEPARATOR, text).strip(_SEPARATOR)
