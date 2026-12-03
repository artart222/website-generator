"""Publish to a folder on this server (the web server's root) and reload it.

    deploy:
      targets:
        production:
          adapter: same_server
          root: /var/www/example.com          # nginx "root" for the site
          reload_command: [sudo, systemctl, reload, nginx]   # optional

The new files are copied next to ``root`` first and then swapped in, so
visitors never see a half-copied site; the previous version is removed after
the swap (``keep_previous: true`` keeps it as ``<root>.previous``).
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from .base import DeployAdapter, DeployContext, DeployError, DeployResult


def _forbidden_roots(ctx: DeployContext) -> list[Path]:
    home = Path.home().resolve()
    return [Path(Path.cwd().anchor).resolve(), home, ctx.project_root.resolve()]


class SameServerAdapter(DeployAdapter):
    name = "same_server"

    def _root(self, ctx: DeployContext) -> Path:
        raw = ctx.setting("root")
        if not raw:
            raise DeployError(f"Deploy target '{ctx.target_name}' needs 'root' (the web root).")
        root = Path(str(raw)).expanduser()
        if not root.is_absolute():
            root = ctx.project_root / root
        root = root.resolve()
        output = ctx.output_dir.resolve()
        if root in _forbidden_roots(ctx) or root == output or output in root.parents or root in output.parents:
            raise DeployError(
                f"Refusing to deploy into {root}: use a dedicated web root, not the file "
                "system root, your home folder, the project or the output folder."
            )
        return root

    def validate(self, ctx: DeployContext) -> None:
        self._root(ctx)
        command = ctx.setting("reload_command")
        if command is not None and not (
            isinstance(command, list) and all(isinstance(part, str) for part in command)
        ):
            raise DeployError("reload_command must be a list of arguments, e.g. [nginx, -s, reload].")

    def deploy(self, ctx: DeployContext) -> DeployResult:
        root = self._root(ctx)
        stamp = time.strftime("%Y%m%d%H%M%S")
        staging = root.with_name(f".{root.name}.wg-new-{stamp}")
        previous = root.with_name(f"{root.name}.previous")
        reload_command = ctx.setting("reload_command")

        if not ctx.dry_run:
            root.parent.mkdir(parents=True, exist_ok=True)
            if staging.exists():
                shutil.rmtree(staging)
            shutil.copytree(ctx.output_dir, staging)
            if previous.exists():
                shutil.rmtree(previous)
            if root.exists():
                root.rename(previous)
            try:
                staging.rename(root)
            except OSError:
                if previous.exists() and not root.exists():
                    previous.rename(root)  # put the old site back
                raise
            if previous.exists() and not ctx.setting("keep_previous", False):
                shutil.rmtree(previous, ignore_errors=True)
        if reload_command:
            ctx.run([str(part) for part in reload_command])

        files = sum(1 for p in ctx.output_dir.rglob("*") if p.is_file())
        return DeployResult(
            target=ctx.target_name,
            adapter=self.name,
            ok=True,
            url=str(ctx.config.get("site.base_url", "") or ""),
            message=f"Copied {files} files to {root}" + (" (dry run)" if ctx.dry_run else ""),
            details={"root": str(root), "files": files, "reloaded": bool(reload_command)},
        )
