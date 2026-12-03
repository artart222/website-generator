"""Copy a built site into a web root, under the site's ``base_path``.

Used by the Dockerfile after ``wg build``::

    python docker/stage_site.py --config config.yaml --dest /srv/www

With ``site.base_path: /shop`` the files land in ``/srv/www/shop/`` and
``/srv/www/index.html`` redirects ``/`` there, so nginx can serve the
folder as-is without rewrites.
"""

from __future__ import annotations

import argparse
import html
import shutil
from pathlib import Path

from core.bootstrap import bootstrap
from core.urls import base_path_from_config


def stage(config_path: str | Path, dest: str | Path) -> Path:
    config = bootstrap(config_path)
    output = Path(config.get("build.output_directory"))
    if not (output / "index.html").exists() and not any(output.glob("*.html")):
        raise SystemExit(f"No built site in {output}; run 'wg build' first.")
    base_path = base_path_from_config(config).strip("/")
    root = Path(dest)
    target = root.joinpath(*base_path.split("/")) if base_path else root
    if target.exists():
        shutil.rmtree(target)
    resolved_output = output.resolve()

    def _skip_private(directory: str, names: list[str]) -> list[str]:
        # output/runtime holds server-side exports (e.g. accounting), never public.
        return ["runtime"] if Path(directory).resolve() == resolved_output else []

    shutil.copytree(output, target, ignore=_skip_private)
    if base_path:
        href = html.escape(f"/{base_path}/", quote=True)
        (root / "index.html").write_text(
            "<!doctype html><meta charset=\"utf-8\">"
            f"<meta http-equiv=\"refresh\" content=\"0; url={href}\">"
            f"<link rel=\"canonical\" href=\"{href}\"><a href=\"{href}\">{href}</a>\n",
            encoding="utf-8",
            newline="\n",
        )
        not_found = target / "404.html"
        if not_found.exists():
            shutil.copy2(not_found, root / "404.html")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dest", required=True)
    args = parser.parse_args(argv)
    target = stage(args.config, args.dest)
    print(f"Staged the site into {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
