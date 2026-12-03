"""Optional Tailwind CSS build without downloading anything at build time.

The build uses, in order:

1. ``experimental.tailwind.binary``: a path to the standalone Tailwind CLI
   (a single executable from https://github.com/tailwindlabs/tailwindcss/releases
   that you keep in the project, e.g. ``./bin/tailwindcss``);
2. ``tailwindcss`` on ``PATH``;
3. ``npx tailwindcss``, but only with ``experimental.tailwind.allow_npx: true``,
   because npx may download packages from the npm registry during the build.

With none of them available, a prebuilt ``output`` file (committed to the
project) is used as is, with a warning. Only when that file is missing too
does the build fail.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core.config import Config

logger = logging.getLogger(__name__)


def tailwind_settings(config: Config) -> dict[str, Any]:
    tailwind = config.get("experimental.tailwind", config.get("frontend", {}).get("tailwind", {}))
    return tailwind if isinstance(tailwind, dict) else {}


def resolve_tailwind_command(tailwind: dict[str, Any]) -> list[str] | None:
    """The command prefix that runs the Tailwind CLI, or ``None`` if none is allowed."""
    binary = str(tailwind.get("binary") or "").strip()
    if binary:
        path = Path(binary)
        if not path.is_file():
            raise RuntimeError(
                f"experimental.tailwind.binary points to '{binary}', which does not exist."
            )
        return [str(path)]

    on_path = shutil.which("tailwindcss")
    if on_path:
        return [on_path]

    if tailwind.get("allow_npx", False):
        npx = shutil.which("npx")
        if npx:
            return [npx, "tailwindcss"]
    return None


def build_tailwind(config: Config) -> None:
    """Run the Tailwind CLI, or keep the prebuilt output when no CLI is available."""
    tailwind = tailwind_settings(config)
    if not tailwind.get("enabled", False):
        logger.info("Tailwind build is disabled.")
        return

    input_path = Path(tailwind.get("input", "./styles/tailwind.input.css"))
    output_path = Path(tailwind.get("output", "./styles/tailwind.css"))
    config_path = Path(tailwind.get("config", "./tailwind.config.js"))
    minify = bool(tailwind.get("minify", False))

    command = resolve_tailwind_command(tailwind)
    if command is None:
        if output_path.is_file():
            logger.warning(
                "No Tailwind CLI found; using the prebuilt %s as is. Set "
                "experimental.tailwind.binary to the standalone tailwindcss executable "
                "to rebuild it.",
                output_path,
            )
            return
        msg = (
            f"Tailwind is enabled but no Tailwind CLI was found and {output_path} does not "
            "exist. Download the standalone tailwindcss executable and set "
            "experimental.tailwind.binary, commit a prebuilt CSS file at that path, or set "
            "experimental.tailwind.allow_npx: true to let npx download Tailwind."
        )
        logger.error(msg)
        raise RuntimeError(msg)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    args = [*command]
    if config_path.is_file():
        args += ["-c", str(config_path)]
    args += ["-i", str(input_path), "-o", str(output_path)]
    if minify:
        args.append("--minify")

    logger.info("Running Tailwind build: %s", " ".join(args))
    try:
        subprocess.run(args, check=True)
    except FileNotFoundError as exc:
        msg = f"Tailwind build failed: '{command[0]}' could not be started."
        logger.error(msg)
        raise RuntimeError(msg) from exc
    except subprocess.CalledProcessError as exc:
        msg = "Tailwind build failed. Check Tailwind configuration and inputs."
        logger.error(msg)
        raise RuntimeError(msg) from exc
    logger.info("Tailwind build completed successfully.")
