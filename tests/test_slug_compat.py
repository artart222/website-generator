"""Slugs stay byte-identical to python-slugify 9.2.1 after the 10.x upgrade.

python-slugify 10 dropped the legacy algorithm that 9.x used by default, which
changes some slugs (Persian ezafe headings, HTML entities such as ``&apos;``,
invisible characters). The generator keeps the 9.2.1 output through
:mod:`core.slugify_legacy`. The fixture holds the 9.2.1 output of ``make_slug``
(styles ``auto``, ``ascii`` and ``unicode``) and of ``slugify`` (ASCII and
Unicode mode, as used for extension asset folders) for every Markdown heading,
front-matter title/name/slug/label and Markdown file name in this repository,
plus Persian (ezafe, diacritics, ZWNJ), HTML entity, invisible-character,
Hindi, Tamil, CJK, emoji and seeded random cases.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest
from core.extension_manager import slugify as extension_slugify
from core.l10n import make_slug
from core.slugify_legacy import legacy_slugify

FIXTURE = Path(__file__).parent / "fixtures" / "slugify_9_2_1_outputs.json.gz"


def _cases() -> list[dict]:
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        data = json.load(handle)
    assert data["generator"] == "python-slugify 9.2.1"
    return data["cases"]


CASES = _cases()


def test_fixture_covers_the_repository_and_edge_cases():
    kinds = {kind for case in CASES for kind in case["kinds"]}
    assert {"heading", "explicit-slug", "synthetic", "fuzz"} <= kinds
    assert sum("heading" in case["kinds"] for case in CASES) > 800


@pytest.mark.parametrize(
    "key, slug",
    [
        ("make_slug_auto", lambda text: make_slug(text)),
        ("make_slug_ascii", lambda text: make_slug(text, "ascii")),
        ("make_slug_unicode", lambda text: make_slug(text, "unicode")),
        ("slugify_ascii", extension_slugify),
        ("slugify_ascii", lambda text: legacy_slugify(text)),
        ("slugify_unicode", lambda text: legacy_slugify(text, allow_unicode=True)),
    ],
)
def test_slugs_match_python_slugify_9_2_1(key, slug):
    mismatches = [
        (case["input"], case[key], slug(case["input"]))
        for case in CASES
        if slug(case["input"]) != case[key]
    ]
    assert not mismatches, f"{len(mismatches)} slugs differ from 9.2.1: {mismatches[:10]!r}"


def test_known_legacy_outputs_are_kept():
    # Persian ezafe: 9.2.1 drops the combining hamza, 10.x keeps it.
    assert make_slug("تاریخچهٔ تغییرات") == "تاریخچه-تغییرات"
    # &apos; is not an HTML 4 entity, so 9.2.1 keeps the letters "apos".
    assert make_slug("Tom&apos;s Diner") == "tom-apos-s-diner"
    assert make_slug("a&#39;b") == "ab"
    assert make_slug("&#X41;") == "x41"
