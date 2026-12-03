"""Cloudflare Pages, with wrangler (Direct Upload) or a git push.

    deploy:
      targets:
        cloudflare:
          adapter: cloudflare_pages
          mode: wrangler              # or: git
          project: my-site            # the Pages project name
          branch: main                # production branch (others are previews)
          # wrangler mode: CLOUDFLARE_API_TOKEN (and CLOUDFLARE_ACCOUNT_ID when
          # the token can see several accounts) come from the environment.
          wrangler: [wrangler]        # or [npx, --no-install, wrangler]
          # git mode: push the output to a repository connected to the project
          repository: git@github.com:you/site-pages.git

Wrangler is never downloaded on the fly (no ``npx`` without
``--no-install``); install it once (``npm i -g wrangler``) or vendor it.
"""

from __future__ import annotations

import re
from typing import Any

from .base import DeployAdapter, DeployContext, DeployError, DeployResult
from .git_push import GitPushAdapter

_PAGES_URL = re.compile(r"https://[A-Za-z0-9.-]+\.pages\.dev\S*")


class _CloudflareGit(GitPushAdapter):
    name = "cloudflare_pages"
    default_branch = "main"

    def public_url(self, ctx: DeployContext, repository: str) -> str:
        project = str(ctx.setting("project", "") or "")
        if project:
            return f"https://{project}.pages.dev/"
        return super().public_url(ctx, repository)


class CloudflarePagesAdapter(DeployAdapter):
    name = "cloudflare_pages"

    def _mode(self, ctx: DeployContext) -> str:
        mode = str(ctx.setting("mode", "wrangler")).lower()
        if mode not in {"wrangler", "git"}:
            raise DeployError("cloudflare_pages mode must be 'wrangler' or 'git'.")
        return mode

    def validate(self, ctx: DeployContext) -> None:
        mode = self._mode(ctx)
        if mode == "wrangler":
            if not ctx.setting("project"):
                raise DeployError(f"Deploy target '{ctx.target_name}' needs 'project' (the Pages project name).")
            wrangler = ctx.setting("wrangler", ["wrangler"])
            if not isinstance(wrangler, list) or not wrangler:
                raise DeployError("wrangler must be a command list, e.g. [wrangler].")
            if wrangler[0] == "npx" and "--no-install" not in wrangler:
                raise DeployError(
                    "Use [npx, --no-install, wrangler]: deploys must not download packages."
                )

    def deploy(self, ctx: DeployContext) -> DeployResult:
        if self._mode(ctx) == "git":
            return _CloudflareGit().deploy(ctx)
        ctx.secret_from_env("CLOUDFLARE_API_TOKEN")
        ctx.secret_from_env("CLOUDFLARE_ACCOUNT_ID", required=False)
        project = str(ctx.setting("project"))
        branch = str(ctx.setting("branch", "main"))
        wrangler: list[Any] = list(ctx.setting("wrangler", ["wrangler"]))
        args = [
            *(str(part) for part in wrangler),
            "pages",
            "deploy",
            str(ctx.output_dir),
            "--project-name",
            project,
            "--branch",
            branch,
            "--commit-dirty=true",
        ]
        result = ctx.run(args, cwd=ctx.project_root)
        output = ctx.redactor.text(f"{result.stdout}\n{result.stderr}")
        urls = _PAGES_URL.findall(output)
        url = urls[-1] if urls else f"https://{project}.pages.dev/"
        return DeployResult(
            target=ctx.target_name,
            adapter=self.name,
            ok=True,
            url=url,
            message=f"Uploaded the site to Cloudflare Pages project '{project}' ({branch})"
            + (" (dry run)" if ctx.dry_run else ""),
            details={"project": project, "branch": branch, "mode": "wrangler"},
        )
