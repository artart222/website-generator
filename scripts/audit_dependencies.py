#!/usr/bin/env python
"""Audit pinned requirements and the installed third-party environment.

``pip-audit --strict --skip-editable`` cannot be used here. ``--strict``
treats any skipped package as a failure, so an intentional skip of the
editable in-tree installs (``website-generator``, ``wg-core``,
``wg-runtime``, ``wg-contracts``, ``wg-commerce``) exits non-zero with
"distribution marked as editable".

This script instead:

1. Audits the pinned ``requirements.txt`` and the Docker image's
   ``docker/requirements.txt`` (listed pins only, nothing installed).
2. Exports the installed environment with ``pip freeze --exclude-editable``
   (so those in-tree packages never appear) and audits that file with
   ``--strict``.

Requires ``pip-audit`` to be installed (``pip install 'pip-audit>=2.9'``,
or the ``.[dev]`` extra). Run after
``python scripts/install_editable.py``.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(argv: list[str]) -> None:
    print("+", " ".join(argv), flush=True)
    subprocess.check_call(argv, cwd=ROOT)


def main() -> int:
    _run(
        [
            sys.executable,
            "-m",
            "pip_audit",
            "--strict",
            "--requirement",
            str(ROOT / "requirements.txt"),
        ]
    )

    # The Docker image's pins (Linux wheels): audited as listed, without
    # resolving or installing them on this machine.
    _run(
        [
            sys.executable,
            "-m",
            "pip_audit",
            "--strict",
            "--no-deps",
            "--disable-pip",
            "--requirement",
            str(ROOT / "docker" / "requirements.txt"),
        ]
    )

    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix="-installed.txt",
        prefix="wg-pip-audit-",
        delete=False,
        encoding="utf-8",
    ) as handle:
        freeze_path = Path(handle.name)

    try:
        print(
            f"+ {sys.executable} -m pip freeze --exclude-editable > {freeze_path}",
            flush=True,
        )
        with freeze_path.open("w", encoding="utf-8") as handle:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "freeze", "--exclude-editable"],
                cwd=ROOT,
                stdout=handle,
            )
        _run(
            [
                sys.executable,
                "-m",
                "pip_audit",
                "--strict",
                "--requirement",
                str(freeze_path),
            ]
        )
    finally:
        freeze_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
