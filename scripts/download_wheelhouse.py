#!/usr/bin/env python
"""Download the Docker image's pinned wheels into docker/wheelhouse/.

Run this on any machine that can reach PyPI (or a mirror), then copy the
repository (with the wheels) to the machine that builds the images. The
Dockerfile then installs with ``--no-index`` and needs no network for
Python packages::

    python scripts/download_wheelhouse.py                 # linux/amd64
    python scripts/download_wheelhouse.py --arch arm64    # linux/arm64
    python scripts/download_wheelhouse.py --index-url https://mirror.example/simple
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "docker" / "requirements.txt"
WHEELHOUSE = ROOT / "docker" / "wheelhouse"
# Must match the Python of the PYTHON_IMAGE build argument.
PYTHON_VERSION = "3.13"
PLATFORMS = {
    "amd64": ["manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"],
    "arm64": ["manylinux_2_28_aarch64", "manylinux_2_17_aarch64", "manylinux2014_aarch64"],
}


def pip_download_argv(
    arch: str,
    *,
    index_url: str = "",
    dest: Path = WHEELHOUSE,
    requirements: Path = REQUIREMENTS,
    python_version: str = PYTHON_VERSION,
) -> list[str]:
    if arch not in PLATFORMS:
        raise ValueError(f"Unknown arch '{arch}'. Use one of: {', '.join(PLATFORMS)}")
    argv = [
        sys.executable,
        "-m",
        "pip",
        "download",
        "--only-binary=:all:",
        "--no-deps",
        "--python-version",
        python_version,
        "--implementation",
        "cp",
        "--dest",
        str(dest),
        "--requirement",
        str(requirements),
    ]
    for platform in PLATFORMS[arch]:
        argv += ["--platform", platform]
    if index_url:
        argv += ["--index-url", index_url]
    return argv


def main(
    argv: Sequence[str] | None = None,
    run: Callable[[list[str]], object] = lambda cmd: subprocess.run(cmd, check=True),
) -> int:
    parser = argparse.ArgumentParser(description="Fill docker/wheelhouse/ for an offline image build.")
    parser.add_argument("--arch", choices=sorted(PLATFORMS), default="amd64")
    parser.add_argument("--index-url", default="", help="PyPI mirror (default: pip's configured index)")
    parser.add_argument("--dest", type=Path, default=WHEELHOUSE)
    args = parser.parse_args(argv)
    args.dest.mkdir(parents=True, exist_ok=True)
    cmd = pip_download_argv(args.arch, index_url=args.index_url, dest=args.dest)
    print("+", " ".join(cmd), flush=True)
    run(cmd)
    print(f"Wheels for linux/{args.arch} are in {args.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
