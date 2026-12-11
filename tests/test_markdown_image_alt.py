"""Report missing image alt text while reading Markdown sources."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from core import discovery

from tests.site_factory import make_site, page


def test_build_warns_about_empty_image_alt_without_failing(tmp_path):
    source = Path("source/blog/image-alt.md")
    root = make_site(
        tmp_path / "site",
        files={
            source.as_posix(): page(
                "Image alt",
                '''
![](empty.png)

![ ](blank.png)

![][diagram]

[diagram]: reference.png

![Wind map](map.png)

<img src="raw.png">

<img src="raw-empty.png" alt="">

<img src="decorative.png" alt="" role="presentation">

```markdown
![](example.png)
<img src="another-example.png">
```
''',
                date="2026-01-02",
            ),
        },
    )
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "cli", "build"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    warnings = [line for line in result.stderr.splitlines() if "alt text" in line]
    assert len(warnings) == 5, result.stderr
    expected_images = (
        "empty.png",
        "blank.png",
        "reference.png",
        "raw.png",
        "raw-empty.png",
    )
    for warning, image in zip(warnings, expected_images, strict=True):
        assert str(source) in warning
        assert f"'{image}'" in warning
    output = root / "output/blog/image-alt/index.html"
    assert 'src="empty.png"' in output.read_text(encoding="utf-8")


def test_parse_worker_reports_the_source_file(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(discovery, "_WORKER_PROCESSORS", {})
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text("![](first.png)", encoding="utf-8")
    second.write_text("![](second.png)", encoding="utf-8")

    discovery._parse_source(first)
    discovery._parse_source(second)

    warnings = [
        record.getMessage()
        for record in caplog.records
        if "alt text" in record.getMessage()
    ]
    assert len(warnings) == 2
    for warning, source in zip(warnings, (first, second), strict=True):
        assert str(source) in warning
        assert f"'{source.stem}.png'" in warning
