"""``python -m wg_studio.manage <command>``: Django management for the studio.

Uses the runtime settings when ``wg-runtime`` is installed (one Django
project serves the API, the admin and the studio), else the standalone
studio settings. ``DJANGO_SETTINGS_MODULE`` overrides the choice.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from collections.abc import Sequence


def settings_module() -> str:
    if importlib.util.find_spec("wg_runtime") is not None:
        return "wg_runtime.settings"
    return "wg_studio.settings"


def main(argv: Sequence[str] | None = None) -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", settings_module())
    from django.core.management import execute_from_command_line

    execute_from_command_line(["wg-studio", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    main()
