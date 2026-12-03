"""``python -m wg_studio.worker build|publish``: one build or publish, in its own process.

Runs in the site folder and uses the same code as ``wg build`` and
``wg deploy`` (``BuildPipeline`` through ``Project.build()`` and the
``core.deploy`` API). No Django here: it prints a readable log and exits
with 0 on success. The last line ``WG_RESULT {json}`` carries the outcome.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

RESULT_PREFIX = "WG_RESULT "
logger = logging.getLogger("wg_studio.worker")


def _result(**data: Any) -> None:
    print(RESULT_PREFIX + json.dumps(data, ensure_ascii=False), flush=True)


def _count_pages(output: Path) -> int:
    return sum(1 for _ in output.rglob("*.html")) if output.is_dir() else 0


def run(kind: str, config_path: str, target: str = "") -> int:
    from core.bootstrap import bootstrap
    from core.composition import build_project

    started = time.monotonic()
    config = bootstrap(config_path)
    root = Path(getattr(config, "project_root", Path.cwd()))
    output = Path(config.get("build.output_directory"))
    output = output if output.is_absolute() else root / output

    def build(cfg: Any) -> None:
        logger.info("Building the site in %s", root)
        build_project(cfg).build()
        logger.info("Built %d pages into %s", _count_pages(output), output)

    if kind == "build":
        build(config)
        _result(ok=True, seconds=round(time.monotonic() - started, 2), pages=_count_pages(output))
        return 0

    from core.deploy import DeployError, deploy

    from .publishing import add_studio_target

    add_studio_target(config)
    try:
        result = deploy(config, target or None, build=build)
    except DeployError as exc:
        logger.error("%s", exc)
        _result(ok=False, error=str(exc))
        return 1
    for command in result.commands:
        logger.info("$ %s", " ".join(str(part) for part in command))
    (logger.info if result.ok else logger.error)("%s", result.message)
    _result(ok=bool(result.ok), url=result.url or "", message=result.message,
            seconds=round(time.monotonic() - started, 2))
    return 0 if result.ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m wg_studio.worker")
    parser.add_argument("kind", choices=["build", "publish"])
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--target", default="")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S",
        force=True,
    )
    try:
        return run(args.kind, args.config, args.target)
    except Exception as exc:  # noqa: BLE001 - the log must say what went wrong
        traceback.print_exc(file=sys.stdout)
        logger.error("%s: %s", type(exc).__name__, exc)
        _result(ok=False, error=f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
