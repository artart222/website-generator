from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

# Only light imports at module level: `wg --help` and argument errors must
# not load the build pipeline, Django or Celery. Each command imports what
# it needs (see _LAZY_ATTRIBUTES for the names other code imports from cli).
from core.starters import STARTER_NAMES

if TYPE_CHECKING:
    from core.config import Config
    from core.project import Project

logger = logging.getLogger(__name__)

# Names that used to be imported at the top of this module; still importable
# from ``cli`` (``from cli import BasePathRequestHandler``), loaded on use.
_LAZY_ATTRIBUTES = {
    "BasePathRequestHandler": ("core.devserver", "BasePathRequestHandler"),
    "LiveReloadHub": ("core.devserver", "LiveReloadHub"),
    "Project": ("core.project", "Project"),
    "ThemeManager": ("core.theme_manager", "ThemeManager"),
    "FileSystemManager": ("utils.fs_manager", "FileSystemManager"),
    "scaffold_starter": ("core.starters", "scaffold_starter"),
    "serve_mock_runtime": ("wg_runtime.mock_server", "serve_mock_runtime"),
}


def __getattr__(name: str) -> Any:
    try:
        module_name, attribute = _LAZY_ATTRIBUTES[name]
    except KeyError:
        raise AttributeError(f"module 'cli' has no attribute '{name}'") from None
    import importlib

    return getattr(importlib.import_module(module_name), attribute)


def bootstrap(config_path: str | Path) -> Config:
    from core.bootstrap import bootstrap as _bootstrap

    return _bootstrap(config_path)


def compose_project(config: Config, **kwargs: Any) -> Project:
    from core.composition import build_project as _compose

    return _compose(config, **kwargs)


def base_path_from_config(config: Config) -> str:
    from core.urls import base_path_from_config as _base_path

    return _base_path(config)


def make_slug(text: str) -> str:
    from core.l10n import make_slug as _make_slug

    return _make_slug(text)


def build_project(
    config_path: str = "config.yaml",
    *,
    strict: bool = True,
    force: bool = False,
    workers: str | None = None,
) -> Project:
    config = bootstrap(config_path)
    if not strict:
        config.settings["build"]["strict"] = False
    if workers:
        config.settings["build"]["workers"] = (
            workers if workers == "auto" else int(workers)
        )
    project = compose_project(config, allow_output_outside_project=force)
    project.build()
    return project


def cmd_build(args: argparse.Namespace) -> int:
    build_project(
        args.config,
        strict=not getattr(args, "lenient", False),
        force=bool(getattr(args, "force", False)),
        workers=getattr(args, "workers", None),
    )
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from http.server import ThreadingHTTPServer

    from core.devserver import BasePathRequestHandler, LiveReloadHub

    config = bootstrap(args.config)
    force = bool(getattr(args, "force", False))
    watch = bool(getattr(args, "watch", False))
    if args.build_first or watch:
        compose_project(config, allow_output_outside_project=force).build()

    output_dir = Path(
        config.get("build.output_directory", config.get("output_directory"))
    )
    if not output_dir.exists():
        raise FileNotFoundError(
            f"Output directory does not exist: {output_dir}. Run 'wg build' first or use '--build-first'."
        )
    if not output_dir.is_dir():
        raise NotADirectoryError(f"Output path is not a directory: {output_dir}")
    resolved_output = output_dir.resolve()
    base_path = base_path_from_config(config)
    hub = (
        LiveReloadHub() if watch and not getattr(args, "no_livereload", False) else None
    )
    handler = partial(
        BasePathRequestHandler,
        directory=str(resolved_output),
        base_path=base_path,
        livereload=hub,
    )
    server = ThreadingHTTPServer((args.host, args.port), handler)
    server.daemon_threads = True
    logger.info(
        "Serving %s at http://%s:%s%s/",
        resolved_output,
        args.host,
        server.server_port,
        base_path,
    )
    stop = threading.Event()
    watch_thread = None
    if watch:
        watch_thread = threading.Thread(
            target=_watch_and_rebuild,
            args=(args, stop),
            kwargs={"on_rebuilt": hub.notify if hub else None},
            daemon=True,
        )
        watch_thread.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Stopping server.")
    finally:
        stop.set()
        if hub is not None:
            hub.close()
        server.server_close()
        if watch_thread is not None:
            watch_thread.join(timeout=2)
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    config = bootstrap(args.config)
    force = bool(getattr(args, "force", False))
    logger.info("Starting watch mode.")
    compose_project(config, allow_output_outside_project=force).build()
    try:
        _watch_and_rebuild(args, threading.Event())
    except KeyboardInterrupt:
        logger.info("Watch mode stopped.")
    return 0


def _watch_and_rebuild(
    args: argparse.Namespace,
    stop: threading.Event,
    *,
    on_rebuilt: Callable[[], None] | None = None,
) -> None:
    """Rebuild after each batch of file changes until ``stop`` is set.

    Rebuilds are incremental unless ``--full`` is given: only pages whose
    inputs changed are rendered again (a template, config or theme change
    rebuilds everything). A failed rebuild is logged and watching continues.
    """
    from core.watcher import create_watcher, run_watch_loop

    config_path = Path(args.config)
    force = bool(getattr(args, "force", False))
    incremental = not getattr(args, "full", False)

    def make_watcher():
        config = bootstrap(args.config)
        paths = _collect_watch_paths(config, config_path)
        output = Path(config.get("build.output_directory")).resolve()
        watcher = create_watcher(
            paths,
            ignore=[output],
            interval=float(getattr(args, "interval", 0.5)),
            force_polling=bool(getattr(args, "poll", False)),
        )
        logger.info("Watching %d paths (%s).", len(paths), watcher.backend)
        return watcher

    watcher = make_watcher()

    def rebuild(changed: set[Path]) -> None:
        nonlocal watcher
        if config_path.resolve() in changed:
            # The config may point at other folders now. Swap the watcher
            # before building so edits saved during the build are not lost.
            watcher.close()
            watcher = make_watcher()
        config = bootstrap(args.config)
        if incremental:
            config.settings["build"]["incremental"] = True
        started = time.monotonic()
        compose_project(config, allow_output_outside_project=force).build()
        logger.info("Rebuilt in %.2fs.", time.monotonic() - started)
        if on_rebuilt is not None:
            on_rebuilt()

    class _Current:
        def wait_for_changes(self, timeout=None):
            return watcher.wait_for_changes(timeout)

        def close(self):
            watcher.close()

    try:
        run_watch_loop(_Current(), rebuild, stop=stop)
    finally:
        watcher.close()


def cmd_check(args: argparse.Namespace) -> int:
    from core.linkcheck import (
        check_output,
        format_json,
        format_text,
        load_source_products,
    )
    from core.llms import llms_settings
    from core.urls import base_path_from_config

    config = bootstrap(args.config)
    if not args.no_build:
        compose_project(config, allow_output_outside_project=bool(args.force)).build()
    output_dir = Path(config.get("build.output_directory", config.get("output_directory")))
    if not output_dir.is_dir():
        logger.error("Output folder not found: %s (run `wg build` first, or drop --no-build)", output_dir)
        return 2
    config_dir = Path(args.config).resolve().parent
    report = check_output(
        output_dir,
        base_path=base_path_from_config(config),
        base_url=str(config.get("site.base_url", "") or ""),
        external=args.external,
        timeout=args.timeout,
        llms=llms_settings(config),
        products=load_source_products(config, base_dir=config_dir),
    )
    if not report.pages:
        logger.error("No HTML pages found in %s", output_dir)
        return 2
    if args.json:
        print(format_json(report, strict=args.strict))
    else:
        print(format_text(report))
    return report.exit_code(strict=args.strict)



def cmd_backup(args: argparse.Namespace) -> int:
    import json

    from core.backup import create_backup, verify_backup
    from core.output_guard import UnsafeOutputDirectoryError

    verify_arg = getattr(args, "verify", False)
    if isinstance(verify_arg, str):
        report = verify_backup(verify_arg)
        if args.json:
            print(
                json.dumps(
                    {
                        "archive": str(report.archive),
                        "verified": report.ok,
                        "file_count": report.file_count,
                        "issues": report.issues,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
        elif report.ok:
            print(f"Verified backup: {report.archive} ({report.file_count} files, ok)")
        else:
            print(f"Backup verification failed: {report.archive}")
            for issue in report.issues:
                print(f"- {issue}")
        return 0 if report.ok else 1

    config = bootstrap(args.config)
    try:
        result = create_backup(
            config,
            config_path=args.config,
            output=args.output,
            allow_outside_project=bool(args.force),
        )
    except UnsafeOutputDirectoryError as exc:
        logger.error("%s", exc)
        return 1

    report = None
    if verify_arg:
        report = verify_backup(
            result.archive,
            expected_config_name=Path(args.config).name,
        )

    if args.json:
        payload: dict[str, object] = {
            "archive": str(result.archive),
            "file_count": len(result.files),
            "skipped_count": len(result.skipped),
            "files": result.files,
        }
        if report is not None:
            payload["verified"] = report.ok
            payload["issues"] = report.issues
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(
            f"Created backup: {result.archive} "
            f"({len(result.files)} files, {len(result.skipped)} skipped)"
        )
        if report is not None:
            if report.ok:
                print(f"Verified backup: {report.archive} ({report.file_count} files, ok)")
            else:
                print(f"Backup verification failed: {report.archive}")
                for issue in report.issues:
                    print(f"- {issue}")
    return 0 if (report is None or report.ok) else 1

def cmd_deploy(args: argparse.Namespace) -> int:
    from core.deploy import DeployError, deploy, list_targets

    config = bootstrap(args.config)
    if args.list:
        for name, target in list_targets(config).items():
            print(f"{name}: {target.get('adapter', '?')}")
        return 0
    force = bool(getattr(args, "force", False))

    def build(cfg):
        compose_project(cfg, allow_output_outside_project=force).build()

    try:
        result = deploy(
            config,
            args.target,
            build=False if args.no_build else build,
            dry_run=args.dry_run,
        )
    except DeployError as exc:
        logger.error("%s", exc)
        return 1
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=False))
    else:
        if result.dry_run:
            for command in result.commands:
                print("$ " + " ".join(command))
        print(result.message)
        if result.url:
            print(result.url)
    return 0 if result.ok else 1


# Optional packages: the default install is the static generator only.
OPTIONAL_PACKAGES = {
    "wg_commerce": "commerce",
    "wg_runtime": "runtime",
    "wg_studio": "studio",
}


def optional_package_missing(module: str) -> str | None:
    """An install hint when the optional ``module`` is not installed, else None."""
    import importlib.util

    if importlib.util.find_spec(module) is not None:
        return None
    extra = OPTIONAL_PACKAGES.get(module, module)
    return (
        f"This needs the optional '{module}' package. Install it with:\n"
        f'  pip install "website-generator[{extra}]"'
    )


def _require_optional(module: str) -> bool:
    hint = optional_package_missing(module)
    if hint is not None:
        print(hint, file=sys.stderr)
        return False
    return True


def cmd_runtime_mock(args: argparse.Namespace) -> int:
    if not _require_optional("wg_runtime"):
        return 2
    from wg_runtime.mock_server import serve_mock_runtime

    serve_mock_runtime(
        host=args.host,
        port=args.port,
        config_path=args.config,
    )
    return 0


def cmd_runtime_django(args: argparse.Namespace) -> int:
    if not _require_optional("wg_runtime"):
        return 2
    import importlib.util

    spec = importlib.util.find_spec("wg_runtime")
    origin = spec.origin if spec is not None else None
    manage_py = (
        Path(origin).resolve().parent / "manage.py"
        if origin
        else Path(__file__).resolve().parent
        / "packages"
        / "wg-runtime"
        / "wg_runtime"
        / "manage.py"
    )
    if not manage_py.exists():
        raise FileNotFoundError(
            f"Unable to find Django runtime entrypoint: {manage_py}"
        )

    command = [sys.executable, str(manage_py), "runserver", f"{args.host}:{args.port}"]
    process = subprocess.Popen(command)
    try:
        process.wait()
    except KeyboardInterrupt:
        process.terminate()
        process.wait()
    return 0


def studio_environment(
    site: str, environ: dict[str, str] | None = None
) -> dict[str, str]:
    """Environment for the studio subprocesses: which site, and dev defaults."""
    env = dict(os.environ if environ is None else environ)
    site_dir = Path(site).expanduser().resolve()
    env["WG_STUDIO_SITE_DIR"] = str(site_dir)
    env.setdefault("WG_CONFIG_PATH", str(site_dir / "config.yaml"))
    # `wg studio` runs on your own computer (Django's development server).
    env.setdefault("DJANGO_DEBUG", "True")
    return env


def _studio_manage(args: list[str], env: dict[str, str]) -> int:
    return subprocess.call([sys.executable, "-m", "wg_studio.manage", *args], env=env)


def cmd_studio(args: argparse.Namespace) -> int:
    if not _require_optional("wg_studio"):
        return 2
    env = studio_environment(args.site)
    action = getattr(args, "studio_command", None) or "serve"
    if action == "create-owner":
        return _studio_manage(["migrate", "--verbosity", "0"], env) or _studio_manage(
            ["create_studio_owner", args.username], env
        )
    if _studio_manage(["migrate", "--verbosity", "0"], env):
        return 1
    if action == "check":
        return _studio_manage(["check"], env)
    print(f"Studio: http://{args.host}:{args.port}/studio/ (Ctrl+C to stop)")
    try:
        return _studio_manage(
            ["runserver", "--noreload", f"{args.host}:{args.port}"], env
        )
    except KeyboardInterrupt:
        return 0


def cmd_init(args: argparse.Namespace) -> int:
    from core.starters import StarterUnavailable, scaffold_starter, starter_builder
    from utils.fs_manager import FileSystemManager

    starter_name = getattr(args, "starter", "blog")
    try:
        starter_builder(starter_name)
    except StarterUnavailable as exc:
        # Before creating anything: the shop starters need wg-commerce.
        print(exc, file=sys.stderr)
        return 2
    target_dir = Path(args.directory).resolve()
    fs_manager = FileSystemManager()
    fs_manager.create_directory(target_dir)
    scaffold_starter(
        target_dir, starter_name, fs_manager, language=getattr(args, "language", "en")
    )
    return 0


def cmd_new_page(args: argparse.Namespace) -> int:
    return _create_content_file(args, default_collection="pages")


def cmd_new_post(args: argparse.Namespace) -> int:
    return _create_content_file(args, default_collection="blog")


def cmd_theme_create(args: argparse.Namespace) -> int:
    from utils.fs_manager import FileSystemManager

    theme_dir = Path("themes") / args.name
    fs_manager = FileSystemManager()
    for relative_dir in [
        "layouts",
        "partials",
        "blocks",
        "styles",
        "assets",
    ]:
        fs_manager.create_directory(theme_dir / relative_dir)

    manifest_path = theme_dir / "theme.yaml"
    if not manifest_path.exists():
        fs_manager.write_file(
            manifest_path,
            f"""name: {args.name}
version: 1
engine: django
layouts:
  base: layouts/base.html
  document: layouts/document.html
  collection: layouts/collection.html
  not_found: layouts/404.html
assets:
  styles:
    base: styles/base.css
  static_dirs:
    - assets
tokens:
  colors:
    bg: "#ffffff"
    surface: "#ffffff"
    text: "#111827"
    muted: "#6b7280"
    accent: "#2563eb"
    border: "#e5e7eb"
  typography:
    body-family: "'Segoe UI', sans-serif"
    heading-family: "'Georgia', serif"
presets:
  default:
    components:
      header: default
      footer: default
      cards: default
      post: default
      buttons: default
blocks:
  core:
    - hero
    - rich_text
    - feature_grid
    - gallery
    - cta
    - faq
  custom: []
supports:
  blocks: true
""",
        )

    _write_if_missing(
        theme_dir / "layouts" / "base.html",
        """<!DOCTYPE html>
<html lang="{{ site_language|default:'en' }}" dir="{{ site_direction|default:'ltr' }}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  {% for css_path in stylesheets %}
  <link rel="stylesheet" href="{{ css_path }}">
  {% endfor %}
  {% if seo_head %}{{ seo_head|safe }}{% else %}<title>{{ page_title }}</title>
  <meta name="description" content="{{ page_description }}">
  <link rel="canonical" href="{{ page_url }}">{% endif %}
</head>
<body>
  <a class="skip-link" href="#main-content">{% t "a11y.skip_to_content" %}</a>
  {% include "partials/header.html" %}
  <main id="main-content" tabindex="-1">{% block content %}{% endblock %}</main>
</body>
</html>
""",
    )
    _write_if_missing(
        theme_dir / "layouts" / "document.html",
        """{% extends "layouts/base.html" %}
{% block content %}
{{ rendered_blocks|safe }}
{{ content|safe }}
{% endblock %}
""",
    )
    _write_if_missing(
        theme_dir / "layouts" / "collection.html",
        """{% extends "layouts/base.html" %}
{% block content %}
<h1>{{ page_title }}</h1>
{{ content|safe }}
{% endblock %}
""",
    )
    _write_if_missing(
        theme_dir / "layouts" / "404.html",
        """{% extends "layouts/base.html" %}
{% block content %}
<h1>404</h1>
<p>Page not found.</p>
{% endblock %}
""",
    )
    _write_if_missing(
        theme_dir / "partials" / "header.html",
        """<header>
  <a href="/">{{ site_name }}</a>
  <nav aria-label="{% t "nav.primary" %}">
    <ul>
      {% for item in navigation_items %}
      <li><a href="{{ item.url }}"{% if item.is_current %} aria-current="page"{% endif %}>{{ item.title }}</a></li>
      {% endfor %}
    </ul>
  </nav>
</header>
""",
    )
    _write_if_missing(
        theme_dir / "styles" / "base.css",
        """body { background: var(--colors-bg); color: var(--colors-text); font-family: var(--typography-body-family); }
.skip-link { position: absolute; inset-inline-start: 1rem; top: -100px; }
.skip-link:focus { top: 1rem; }
:focus-visible { outline: 3px solid var(--colors-accent); outline-offset: 2px; }
""",
    )
    return 0


def cmd_theme_inspect(args: argparse.Namespace) -> int:
    from core.theme_manager import ThemeManager
    from utils.fs_manager import FileSystemManager

    config = bootstrap(args.config)
    theme_manager = ThemeManager(config, FileSystemManager())
    print(json.dumps(theme_manager.manifest, indent=2))
    return 0


def cmd_theme_eject(args: argparse.Namespace) -> int:
    from core.theme_locator import eject_theme_file
    from core.theme_manager import ThemeManager
    from utils.fs_manager import FileSystemManager

    config = bootstrap(args.config)
    theme_manager = ThemeManager(config, FileSystemManager())
    eject_theme_file(theme_manager.theme_dir, theme_manager.site_theme_dir, args.target)
    return 0


def _create_content_file(args: argparse.Namespace, default_collection: str) -> int:
    from core.content_files import new_entry_text
    from utils.fs_manager import FileSystemManager

    config = bootstrap(args.config)
    collections = config.get("content.collections", {})
    collection_name = args.collection or default_collection
    collection_cfg = collections.get(collection_name)
    if not isinstance(collection_cfg, dict):
        raise ValueError(  # noqa: TRY004 - callers catch ValueError
            f"Collection '{collection_name}' is not configured."
        )

    collection_path = Path(collection_cfg.get("path", "./source"))
    fs_manager = FileSystemManager()
    fs_manager.create_directory(collection_path)

    slug = make_slug(args.slug or args.title)
    file_path = collection_path / f"{slug}.md"
    if file_path.exists():
        raise FileExistsError(
            f"Content file already exists: {file_path}. Choose a different title or pass --slug."
        )
    template = new_entry_text(args.title, slug, collection_name, collection_cfg)
    fs_manager.write_file(file_path, template)
    return 0


def _theme_dir(theme_name: str, root: Path) -> Path:
    from core.theme_locator import find_theme

    return find_theme(theme_name, root) or root / "themes" / theme_name


def _collect_watch_paths(config, config_path: Path) -> list[Path]:
    """Every input of a build: config, content, data, theme, overrides, locales, assets."""
    root = getattr(config, "project_root", Path("."))
    theme_name = str(config.get("theme.name", "minimal-blog"))
    candidates = [
        config.get("content.source_directory", "./source"),
        config.get("content.data_dir", "./source/data"),
        config.get("theme.settings", "./theme.settings.yaml"),
        config.get("theme.site_theme_dir", "./site-theme"),
        _theme_dir(theme_name, Path(root)),
        Path(root) / "locales",
        *(config.get("build.asset_dirs", []) or []),
        *(config.get("build.template_dirs", []) or []),
    ]
    for collection in (config.get("content.collections", {}) or {}).values():
        if isinstance(collection, dict) and collection.get("path"):
            candidates.append(collection["path"])
    paths = [config_path.resolve()]
    settings = Path(config.get("theme.settings", "./theme.settings.yaml"))
    if not settings.is_absolute():
        settings = Path(root) / settings
    if not settings.exists() and settings.parent.is_dir():
        # Watch the theme settings file even before it exists, so creating it
        # while the dev server runs applies its tokens.
        paths.append(settings.resolve())
    for candidate in candidates:
        path = Path(candidate)
        if not path.is_absolute():
            path = Path(root) / path
        if path.exists():
            resolved = path.resolve()
            if not any(
                resolved == p or p in resolved.parents for p in paths if p.is_dir()
            ):
                paths.append(resolved)
    return paths


def _write_if_missing(path: Path, content: str) -> None:
    from utils.fs_manager import FileSystemManager

    fs_manager = FileSystemManager()
    if not path.exists():
        fs_manager.write_file(path, content)


def _add_watch_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--interval",
        type=float,
        default=0.5,
        help="Polling interval in seconds (only used without file events).",
    )
    parser.add_argument(
        "--poll",
        action="store_true",
        help="Poll for changes even when file events (watchdog) are available.",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Rebuild the whole site on every change (default: incremental).",
    )


def _workers_arg(value: str) -> str:
    value = str(value).strip().lower()
    if value == "auto" or (value.isdigit() and int(value) >= 1):
        return value
    raise argparse.ArgumentTypeError("use a number of 1 or more, or 'auto'")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wg", description="Website generator CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build", help="Build the site")
    build_parser.add_argument("--config", default="config.yaml")
    build_parser.add_argument(
        "--lenient",
        action="store_true",
        help="Continue the build when a plugin or runtime integration fails (default: strict).",
    )
    build_parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Allow build.output_directory outside the project folder. The folder is "
            "emptied before each build; the root, home and project folders are never allowed."
        ),
    )
    build_parser.add_argument(
        "-j",
        "--workers",
        type=_workers_arg,
        default=None,
        help=(
            "Render pages in parallel: a number of workers or 'auto' (one per CPU). "
            "Overrides build.workers; the output is the same as a serial build."
        ),
    )
    build_parser.set_defaults(func=cmd_build)

    serve_parser = subparsers.add_parser("serve", help="Serve the output directory")
    serve_parser.add_argument("--config", default="config.yaml")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--build-first", action="store_true")
    serve_parser.add_argument(
        "--watch",
        action="store_true",
        help="Rebuild on changes and reload open browser tabs (live reload).",
    )
    serve_parser.add_argument(
        "--no-livereload",
        action="store_true",
        help="With --watch: rebuild on changes but do not inject the reload script.",
    )
    _add_watch_options(serve_parser)
    serve_parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Allow build.output_directory outside the project folder. The folder is "
            "emptied before each build; the root, home and project folders are never allowed."
        ),
    )
    serve_parser.set_defaults(func=cmd_serve)

    watch_parser = subparsers.add_parser("watch", help="Watch content and rebuild")
    watch_parser.add_argument("--config", default="config.yaml")
    _add_watch_options(watch_parser)
    watch_parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Allow build.output_directory outside the project folder. The folder is "
            "emptied before each build; the root, home and project folders are never allowed."
        ),
    )
    watch_parser.set_defaults(func=cmd_watch)

    check_parser = subparsers.add_parser(
        "check",
        help="Build the site and check it for broken links, missing images and missing alt text",
    )
    check_parser.add_argument("--config", default="config.yaml")
    check_parser.add_argument(
        "--no-build",
        action="store_true",
        help="Check the existing output folder without building first.",
    )
    check_parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on warnings (images without alt text) as well as errors.",
    )
    check_parser.add_argument(
        "--json", action="store_true", help="Print the report as JSON"
    )
    check_parser.add_argument(
        "--external",
        action="store_true",
        help="Also request external http(s) links (reported as warnings; needs network).",
    )
    check_parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Seconds to wait for each external link with --external (default: 10).",
    )
    check_parser.add_argument(
        "--force",
        action="store_true",
        help="Allow build.output_directory outside the project folder.",
    )
    check_parser.set_defaults(func=cmd_check)

    backup_parser = subparsers.add_parser(
        "backup",
        help="Bundle config, content, theme settings and assets into a secret-free archive",
    )
    backup_parser.add_argument("--config", default="config.yaml")
    backup_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Archive file path or folder (default: backups/wg-backup-<timestamp>.tar.gz).",
    )
    backup_parser.add_argument(
        "--force",
        action="store_true",
        help="Allow writing the backup archive outside the project folder.",
    )
    backup_parser.add_argument(
        "--verify",
        nargs="?",
        const=True,
        default=False,
        metavar="ARCHIVE",
        help=(
            "Verify archive integrity, safe paths, config presence and secret exclusions. "
            "Pass an existing archive path to verify it without creating a new backup."
        ),
    )
    backup_parser.add_argument(
        "--json",
        action="store_true",
        help="Print a JSON summary of the backup or verification result.",
    )
    backup_parser.set_defaults(func=cmd_backup)

    deploy_parser = subparsers.add_parser(
        "deploy", help="Build and publish the site to a deploy target"
    )
    deploy_parser.add_argument(
        "target",
        nargs="?",
        help="Target name from deploy.targets (default: deploy.default)",
    )
    deploy_parser.add_argument("--config", default="config.yaml")
    deploy_parser.add_argument(
        "--list", action="store_true", help="List the configured targets"
    )
    deploy_parser.add_argument(
        "--no-build", action="store_true", help="Publish the existing output"
    )
    deploy_parser.add_argument(
        "--dry-run", action="store_true", help="Show the commands without running them"
    )
    deploy_parser.add_argument(
        "--json", action="store_true", help="Print the result as JSON"
    )
    deploy_parser.add_argument(
        "--force",
        action="store_true",
        help="Allow build.output_directory outside the project folder.",
    )
    deploy_parser.set_defaults(func=cmd_deploy)

    init_parser = subparsers.add_parser("init", help="Scaffold a new site")
    init_parser.add_argument("directory", nargs="?", default=".")
    init_parser.add_argument("--starter", choices=STARTER_NAMES, default="blog")
    init_parser.add_argument(
        "--language",
        default="en",
        help="Site language, e.g. fa for a Persian right-to-left site (default: en)",
    )
    init_parser.set_defaults(func=cmd_init)

    new_page_parser = subparsers.add_parser("new", help="Create a new page or post")
    new_subparsers = new_page_parser.add_subparsers(dest="new_command", required=True)

    page_parser = new_subparsers.add_parser("page", help="Create a page")
    page_parser.add_argument("title")
    page_parser.add_argument("--slug")
    page_parser.add_argument("--collection")
    page_parser.add_argument("--config", default="config.yaml")
    page_parser.set_defaults(func=cmd_new_page)

    post_parser = new_subparsers.add_parser("post", help="Create a post")
    post_parser.add_argument("title")
    post_parser.add_argument("--slug")
    post_parser.add_argument("--collection")
    post_parser.add_argument("--config", default="config.yaml")
    post_parser.set_defaults(func=cmd_new_post)

    theme_parser = subparsers.add_parser("theme", help="Theme tools")
    theme_subparsers = theme_parser.add_subparsers(dest="theme_command", required=True)

    theme_create_parser = theme_subparsers.add_parser("create", help="Create a theme")
    theme_create_parser.add_argument("name")
    theme_create_parser.set_defaults(func=cmd_theme_create)

    theme_inspect_parser = theme_subparsers.add_parser(
        "inspect", help="Inspect the active theme"
    )
    theme_inspect_parser.add_argument("--config", default="config.yaml")
    theme_inspect_parser.set_defaults(func=cmd_theme_inspect)

    theme_eject_parser = theme_subparsers.add_parser(
        "eject", help="Copy a theme file into site-theme"
    )
    theme_eject_parser.add_argument("target")
    theme_eject_parser.add_argument("--config", default="config.yaml")
    theme_eject_parser.set_defaults(func=cmd_theme_eject)

    runtime_parser = subparsers.add_parser("runtime", help="Runtime companion tools")
    runtime_subparsers = runtime_parser.add_subparsers(
        dest="runtime_command", required=True
    )

    runtime_mock_parser = runtime_subparsers.add_parser(
        "mock", help="Run the local mock commerce runtime"
    )
    runtime_mock_parser.add_argument("--config", default="config.yaml")
    runtime_mock_parser.add_argument("--host", default="127.0.0.1")
    runtime_mock_parser.add_argument("--port", type=int, default=8787)
    runtime_mock_parser.set_defaults(func=cmd_runtime_mock)

    runtime_django_parser = runtime_subparsers.add_parser(
        "django", help="Run the local Django commerce runtime"
    )
    runtime_django_parser.add_argument("--host", default="127.0.0.1")
    runtime_django_parser.add_argument("--port", type=int, default=8787)
    runtime_django_parser.set_defaults(func=cmd_runtime_django)

    studio_parser = subparsers.add_parser(
        "studio",
        help="The web panel: edit, build and publish in a browser (needs [studio])",
    )
    studio_parser.add_argument(
        "--site", default=".", help="Site folder (with config.yaml)"
    )
    studio_parser.add_argument("--host", default="127.0.0.1")
    studio_parser.add_argument("--port", type=int, default=8790)
    studio_parser.set_defaults(func=cmd_studio, studio_command="serve")
    studio_subparsers = studio_parser.add_subparsers(dest="studio_command")
    studio_subparsers.add_parser(
        "serve", help="Run the studio on this computer (default)"
    )
    studio_subparsers.add_parser(
        "check", help="Create the studio database and run Django's checks"
    )
    owner_parser = studio_subparsers.add_parser(
        "create-owner", help="Create the owner account (asks for the password)"
    )
    owner_parser.add_argument("username")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
