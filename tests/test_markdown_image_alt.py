"""Report Markdown images without an alt attribute while reading sources."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from core import discovery
from core.accessibility import image_needs_alt_warning
from core.linkcheck import check_output
from processor.markdown_processor import MarkdownProcessor, process_source_content

from tests.site_factory import make_site, page

BODY = """
![](empty.png)

![ ](blank.png)

![][diagram]

[diagram]: reference.png

![Wind map](map.png)

<img src="raw.png">

<img src="raw-empty.png" alt="">

<img src="decorative.png" alt="" role="presentation">

<img src="decorative-role.png" role="none">

```markdown
![](example.png)
<img src="another-example.png">
```
"""


def _build(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "cli", "build"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _alt_warnings(text: str) -> list[str]:
    return [line for line in text.splitlines() if "no alt attribute" in line]


def test_build_warns_about_images_without_alt_without_failing(tmp_path):
    source = Path("source/blog/image-alt.md")
    root = make_site(
        tmp_path / "site",
        files={source.as_posix(): page("Image alt", BODY, date="2026-01-02")},
    )
    result = _build(root)

    assert result.returncode == 0, result.stderr
    warnings = _alt_warnings(result.stderr)
    # Only the raw <img> without an alt attribute. Markdown images always get
    # an alt attribute, and alt="" or a decorative role means decorative.
    assert len(warnings) == 1, result.stderr
    assert str(source) in warnings[0]
    assert "'raw.png'" in warnings[0]
    assert f"{source}:5:" in warnings[0], warnings[0]
    output = root / "output/blog/image-alt/index.html"
    assert 'src="raw.png"' in output.read_text(encoding="utf-8")


def test_parse_worker_reports_the_source_file_and_line(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(discovery, "_WORKER_PROCESSORS", {})
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text('<img src="first.png">', encoding="utf-8")
    second.write_text('Text\n\n<img src="second.png">', encoding="utf-8")

    discovery._parse_source(first)
    discovery._parse_source(second)

    warnings = _alt_warnings("\n".join(r.getMessage() for r in caplog.records))
    assert len(warnings) == 2
    assert warnings[0].startswith(f"{first}:1:")
    assert "'first.png'" in warnings[0]
    assert warnings[1].startswith(f"{second}:2:")
    assert "'second.png'" in warnings[1]


@pytest.mark.parametrize(
    ("attrs", "expected"),
    [
        ([("src", "a.png")], True),
        ([("src", "a.png"), ("alt", None)], False),
        ([("src", "a.png"), ("alt", "")], False),
        ([("src", "a.png"), ("alt", " ")], False),
        ([("src", "a.png"), ("alt", "A map")], False),
        ([("src", "a.png"), ("ALT", "")], False),
        ([("src", "a.png"), ("role", "presentation")], False),
        ([("src", "a.png"), ("role", " None ")], False),
        ([("src", "a.png"), ("role", "img")], True),
        ([("src", "a.png"), ("alt", ""), ("role", "presentation")], False),
    ],
)
def test_shared_rule_matches_the_html_convention(attrs, expected):
    assert image_needs_alt_warning(attrs) is expected


def test_build_warning_and_wg_check_agree(tmp_path, caplog):
    source = tmp_path / "agree.md"
    source.write_text(BODY, encoding="utf-8")
    process_source_content(MarkdownProcessor(extensions=["extra"]), BODY, source)
    build_images = sorted(
        message.split("image ")[1].split(" has no alt")[0]
        for message in (r.getMessage() for r in caplog.records)
        if "no alt attribute" in message
    )

    root = make_site(
        tmp_path / "site",
        files={"source/blog/image-alt.md": page("Image alt", BODY, date="2026-01-02")},
    )
    assert _build(root).returncode == 0
    report = check_output(root / "output")
    check_images = sorted(
        repr(p.target) for p in report.problems if p.rule == "missing-alt"
    )

    assert build_images == ["'raw.png'"]
    assert check_images == build_images
