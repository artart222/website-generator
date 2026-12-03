#!/usr/bin/env python
"""Smoke-test an installed website-generator (not the source checkout).

Used by CI after installing the built wheels (or a TestPyPI release) into a
fresh virtual environment. Run it from outside the repository so imports
resolve to the installed packages::

    python /path/to/scripts/smoke_install.py

It checks the package versions, runs ``wg --help``, creates a starter site
with ``wg init`` and builds it with ``wg build``.

The bundled themes live in the repository's ``themes/`` folder and are not
part of the wheels yet, so ``--themes-from themes`` copies them into the
starter site (a project-local ``themes/`` folder is a supported layout).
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

DISTRIBUTIONS = ["website-generator", "wg-core", "wg-contracts", "wg-runtime", "wg-commerce"]


def _wg() -> list[str]:
    script = shutil.which("wg", path=str(Path(sys.executable).parent))
    return [script] if script else [sys.executable, "-m", "cli"]


def smoke(
    workdir: Path,
    run: Callable[[Sequence[str], Path], None],
    versions: Callable[[str], str] = importlib.metadata.version,
    themes_from: Path | None = None,
) -> dict[str, str]:
    found = {name: versions(name) for name in DISTRIBUTIONS}
    wg = _wg()
    run([*wg, "--help"], workdir)
    run([*wg, "init", "site", "--starter", "blog"], workdir)
    site = workdir / "site"
    if themes_from is not None:
        shutil.copytree(themes_from, site / "themes", dirs_exist_ok=True)
    run([*wg, "build", "--config", str(site / "config.yaml")], site)
    index = site / "output" / "index.html"
    if not index.exists():
        raise SystemExit(f"wg build did not produce {index}")
    return found


def _run(argv: Sequence[str], cwd: Path) -> None:
    print("+", " ".join(argv), flush=True)
    subprocess.run(list(argv), cwd=cwd, check=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test an installed website-generator.")
    parser.add_argument("--themes-from", type=Path, default=None)
    args = parser.parse_args(argv)
    themes = args.themes_from.resolve() if args.themes_from else None
    with tempfile.TemporaryDirectory(prefix="wg-smoke-") as tmp:
        found = smoke(Path(tmp), _run, themes_from=themes)
    for name, version in found.items():
        print(f"{name}=={version}")
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
