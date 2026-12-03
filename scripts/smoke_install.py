#!/usr/bin/env python
"""Smoke-test an installed website-generator (not the source checkout).

Used by CI after installing the built wheels (or a TestPyPI release) into a
fresh virtual environment. Run it from outside the repository so imports
resolve to the installed packages::

    python /path/to/scripts/smoke_install.py

It checks the package versions, runs ``wg --help``, creates a starter site
with ``wg init`` and builds it with ``wg build``. The starter has no
``themes/`` folder, so the build proves the theme comes from the installed
``wg-themes`` package.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

DISTRIBUTIONS = [
    "website-generator",
    "wg-core",
    "wg-contracts",
    "wg-themes",
    "wg-runtime",
    "wg-commerce",
]


def _wg() -> list[str]:
    script = shutil.which("wg", path=str(Path(sys.executable).parent))
    return [script] if script else [sys.executable, "-m", "cli"]


def smoke(
    workdir: Path,
    run: Callable[[Sequence[str], Path], None],
    versions: Callable[[str], str] = importlib.metadata.version,
) -> dict[str, str]:
    found = {name: versions(name) for name in DISTRIBUTIONS}
    wg = _wg()
    run([*wg, "--help"], workdir)
    run([*wg, "init", "site", "--starter", "blog"], workdir)
    site = workdir / "site"
    if (site / "themes").exists() and any((site / "themes").iterdir()):
        raise SystemExit("The starter brought its own themes/; the package themes were not tested.")
    run([*wg, "build", "--config", str(site / "config.yaml")], site)
    index = site / "output" / "index.html"
    if not index.exists():
        raise SystemExit(f"wg build did not produce {index}")
    return found


def _run(argv: Sequence[str], cwd: Path) -> None:
    print("+", " ".join(argv), flush=True)
    subprocess.run(list(argv), cwd=cwd, check=True)


def main(argv: Sequence[str] | None = None) -> int:
    argparse.ArgumentParser(description="Smoke-test an installed website-generator.").parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="wg-smoke-") as tmp:
        found = smoke(Path(tmp), _run)
    for name, version in found.items():
        print(f"{name}=={version}")
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
