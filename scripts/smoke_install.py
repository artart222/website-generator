#!/usr/bin/env python
"""Smoke-test an installed website-generator (not the source checkout).

Used by CI after installing the built wheels (or a TestPyPI release) into a
fresh virtual environment. Run it from outside the repository so imports
resolve to the installed packages::

    python /path/to/scripts/smoke_install.py --profile core   # pip install website-generator
    python /path/to/scripts/smoke_install.py --profile shop   # ... website-generator[commerce,runtime]

Both profiles check the package versions, run ``wg --help``, create a
starter site with ``wg init`` and build it with ``wg build``. The starters
have no ``themes/`` folder, so the build proves the theme comes from the
installed ``wg-themes`` package.

``core`` uses the blog starter and fails when ``wg_commerce`` or
``wg_runtime`` can be imported: the default install must not bring the shop.
``shop`` uses the store starter and checks the product page was built.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

CORE_DISTRIBUTIONS = ["website-generator", "wg-core", "wg-contracts", "wg-themes"]
SHOP_DISTRIBUTIONS = [*CORE_DISTRIBUTIONS, "wg-runtime", "wg-commerce"]
# Kept for callers of the old single-profile script.
DISTRIBUTIONS = SHOP_DISTRIBUTIONS
OPTIONAL_MODULES = ["wg_commerce", "wg_runtime"]

PROFILES = {
    "core": {"distributions": CORE_DISTRIBUTIONS, "starter": "blog", "page": "index.html"},
    "shop": {"distributions": SHOP_DISTRIBUTIONS, "starter": "store", "page": "index.html"},
}


def _wg() -> list[str]:
    script = shutil.which("wg", path=str(Path(sys.executable).parent))
    return [script] if script else [sys.executable, "-m", "cli"]


def assert_not_installed(
    modules: Sequence[str], find_spec: Callable[[str], object | None] = importlib.util.find_spec
) -> None:
    """Fail when any of ``modules`` is importable (the core-only install check)."""
    present = [name for name in modules if find_spec(name) is not None]
    if present:
        raise SystemExit(
            "The core install must not include the optional packages, found: " + ", ".join(present)
        )


def smoke(
    workdir: Path,
    run: Callable[[Sequence[str], Path], None],
    versions: Callable[[str], str] = importlib.metadata.version,
    *,
    profile: str = "shop",
    find_spec: Callable[[str], object | None] = importlib.util.find_spec,
) -> dict[str, str]:
    settings = PROFILES[profile]
    found = {name: versions(name) for name in settings["distributions"]}
    if profile == "core":
        assert_not_installed(OPTIONAL_MODULES, find_spec)
    wg = _wg()
    run([*wg, "--help"], workdir)
    run([*wg, "init", "site", "--starter", str(settings["starter"])], workdir)
    site = workdir / "site"
    if (site / "themes").exists() and any((site / "themes").iterdir()):
        raise SystemExit("The starter brought its own themes/; the package themes were not tested.")
    run([*wg, "build", "--config", str(site / "config.yaml")], site)
    index = site / "output" / str(settings["page"])
    if not index.exists():
        raise SystemExit(f"wg build did not produce {index}")
    if profile == "shop":
        products = list((site / "output").rglob("*.html"))
        if not any("purchase-panel" in path.read_text(encoding="utf-8") for path in products):
            raise SystemExit("The store starter built no product page with a purchase panel.")
    return found


def _run(argv: Sequence[str], cwd: Path) -> None:
    print("+", " ".join(argv), flush=True)
    subprocess.run(list(argv), cwd=cwd, check=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test an installed website-generator.")
    parser.add_argument("--profile", choices=sorted(PROFILES), default="shop")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="wg-smoke-") as tmp:
        found = smoke(Path(tmp), _run, profile=args.profile)
    for name, version in found.items():
        print(f"{name}=={version}")
    print(f"Smoke test passed ({args.profile}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
