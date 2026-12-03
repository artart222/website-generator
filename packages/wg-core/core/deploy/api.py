"""The deploy API shared by ``wg deploy`` and the panel (Phase 3)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from .base import (
    CommandRunner,
    DeployAdapter,
    DeployContext,
    DeployError,
    DeployResult,
    subprocess_runner,
)
from .cloudflare_pages import CloudflarePagesAdapter
from .github_pages import GitHubPagesAdapter
from .same_server import SameServerAdapter

_ADAPTERS: dict[str, Callable[[], DeployAdapter]] = {
    "same_server": SameServerAdapter,
    "github_pages": GitHubPagesAdapter,
    "cloudflare_pages": CloudflarePagesAdapter,
}

# Keys that must never hold a secret value in config.yaml.
_SECRET_KEYS = ("token", "api_token", "password", "secret", "api_key")


def register_deploy_adapter(name: str, factory: Callable[[], DeployAdapter]) -> None:
    _ADAPTERS[str(name)] = factory


def available_adapters() -> list[str]:
    return sorted(_ADAPTERS)


def list_targets(config: Any) -> dict[str, dict[str, Any]]:
    """Configured targets (name -> settings); safe to show, holds no secrets."""
    section = config.get("deploy", {}) or {}
    targets = section.get("targets", {}) if isinstance(section, Mapping) else {}
    if not isinstance(targets, Mapping):
        raise DeployError("deploy.targets must be a mapping of target names to settings.")
    return {str(name): dict(value or {}) for name, value in targets.items()}


def resolve_target(config: Any, name: str | None = None) -> tuple[str, dict[str, Any]]:
    targets = list_targets(config)
    if not targets:
        raise DeployError(
            "No deploy targets are configured. Add deploy.targets to config.yaml "
            "(see docs: same_server, github_pages, cloudflare_pages)."
        )
    if not name:
        section = config.get("deploy", {}) or {}
        name = str(section.get("default", "") or "") if isinstance(section, Mapping) else ""
        if not name:
            if len(targets) != 1:
                raise DeployError(
                    f"Several deploy targets ({', '.join(sorted(targets))}); name one or set deploy.default."
                )
            name = next(iter(targets))
    if name not in targets:
        raise DeployError(f"Unknown deploy target '{name}'. Configured: {', '.join(sorted(targets))}.")
    target = targets[name]
    for key in target:
        if key.lower() in _SECRET_KEYS:
            raise DeployError(
                f"deploy.targets.{name}.{key} looks like a secret. Secrets are never read from "
                "config.yaml; put it in an environment variable (for git: token_env: VARIABLE)."
            )
    return name, target


def deploy(
    config: Any,
    target: str | None = None,
    *,
    build: bool | Callable[[Any], Any] = True,
    runner: CommandRunner = subprocess_runner,
    env: Mapping[str, str] | None = None,
    dry_run: bool = False,
) -> DeployResult:
    """Build (unless ``build=False``) and publish the site to ``target``.

    ``build`` may be a callable ``build(config)`` (the CLI passes one that
    honours ``--force``). ``runner`` executes commands (tests pass a fake);
    ``env`` replaces ``os.environ`` as the source of credentials. Raises
    :class:`DeployError` on configuration or command errors.
    """
    name, settings = resolve_target(config, target)
    adapter_name = str(settings.get("adapter", "") or "")
    factory = _ADAPTERS.get(adapter_name)
    if factory is None:
        raise DeployError(
            f"Deploy target '{name}' has unknown adapter '{adapter_name}'. "
            f"Available: {', '.join(available_adapters())}."
        )
    adapter = factory()

    project_root = Path(getattr(config, "project_root", Path.cwd()))
    output_dir = Path(config.get("build.output_directory"))
    if not output_dir.is_absolute():
        output_dir = project_root / output_dir
    ctx = DeployContext(
        config=config,
        target_name=name,
        target=settings,
        output_dir=output_dir,
        project_root=project_root,
        runner=runner,
        env=env,
        dry_run=dry_run,
    )
    adapter.validate(ctx)

    if build and not dry_run:
        if callable(build):
            build(config)
        else:
            from core.composition import build_project

            build_project(config).build()
    if not dry_run and (not output_dir.is_dir() or not any(output_dir.iterdir())):
        raise DeployError(f"Nothing to deploy: {output_dir} is missing or empty. Run 'wg build'.")

    result = adapter.deploy(ctx)
    result.commands = ctx.commands
    result.dry_run = dry_run
    return result
