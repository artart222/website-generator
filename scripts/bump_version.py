#!/usr/bin/env python3
"""Move every package to one new version.

    python scripts/bump_version.py 0.10.0          # rewrite the files
    python scripts/bump_version.py 0.10.0 --check  # list what would change

The seven packages always share one version. This rewrites the ``version``
of the root and ``packages/*/pyproject.toml``, the exact ``==`` pins between
our packages (dependencies and the root extras), ``wg_studio.__version__``,
the pins in ``.github/workflows/tests.yml``, the default of
``.github/workflows/testpypi-trial.yml`` and the install example in
``README.md``. The changelogs are edited by hand (see
``docs/developer/RELEASE_CHECKLIST.md``).
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("website-generator", "wg-contracts", "wg-themes", "wg-core", "wg-commerce", "wg-runtime", "wg-studio")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")


def current_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def files() -> list[Path]:
    return [
        ROOT / "pyproject.toml",
        *sorted(ROOT.glob("packages/*/pyproject.toml")),
        ROOT / "packages/wg-studio/wg_studio/__init__.py",
        ROOT / ".github/workflows/tests.yml",
        ROOT / ".github/workflows/testpypi-trial.yml",
        ROOT / "README.md",
    ]


def rewrite(text: str, old: str, new: str) -> str:
    o = re.escape(old)
    names = "|".join(re.escape(name) for name in PACKAGES)
    text = re.sub(rf'^(version\s*=\s*"){o}(")', rf"\g<1>{new}\2", text, flags=re.MULTILINE)
    text = re.sub(rf'^(__version__\s*=\s*"){o}(")', rf"\g<1>{new}\2", text, flags=re.MULTILINE)
    text = re.sub(rf"((?:{names})(?:\[[a-z,]+\])?==){o}\b", rf"\g<1>{new}", text)
    text = re.sub(rf'(default:\s*"){o}(")', rf"\g<1>{new}\2", text)
    return re.sub(rf"(\(e\.g\. ){o}(\))", rf"\g<1>{new}\2", text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("version")
    parser.add_argument("--check", action="store_true", help="only list the files that would change")
    args = parser.parse_args(argv)
    if not VERSION.match(args.version):
        parser.error("the version must look like 1.2.3")
    old = current_version()
    changed = []
    for path in files():
        text = path.read_text(encoding="utf-8")
        updated = rewrite(text, old, args.version)
        if updated != text:
            changed.append(path.relative_to(ROOT).as_posix())
            if not args.check:
                path.write_text(updated, encoding="utf-8", newline="\n")
    print(f"{old} -> {args.version}: {', '.join(changed) or 'nothing to change'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
