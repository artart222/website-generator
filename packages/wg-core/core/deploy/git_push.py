"""Publish the output folder as the only content of a git branch.

Used by GitHub Pages (``gh-pages`` branch) and by Cloudflare Pages in git mode
(a branch of a repository connected to a Pages project). The output is
committed in a fresh temporary repository and pushed with ``--force`` to the
deploy branch only: the branch holds build output, not history.

Authentication is whatever git already uses on this machine (SSH key or
credential helper). For HTTPS in CI, name an environment variable that holds
a token with ``token_env: GITHUB_TOKEN``; the token is added to the URL at
run time and redacted everywhere.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

from .base import DeployAdapter, DeployContext, DeployError, DeployResult

DEFAULT_AUTHOR = "wg deploy <deploy@localhost>"


def _author(value: str) -> tuple[str, str]:
    text = str(value or DEFAULT_AUTHOR).strip()
    if "<" in text and text.endswith(">"):
        name, _, email = text[:-1].partition("<")
        return name.strip() or "wg deploy", email.strip()
    return text, "deploy@localhost"


class GitPushAdapter(DeployAdapter):
    name = "git_push"
    default_branch = "main"

    def extra_files(self, ctx: DeployContext) -> dict[str, str]:
        """Files added next to the output (``.nojekyll``, ``CNAME``)."""
        return {}

    def public_url(self, ctx: DeployContext, repository: str) -> str:
        return str(ctx.config.get("site.base_url", "") or "")

    def repository(self, ctx: DeployContext) -> str:
        repository = str(ctx.setting("repository", "") or "").strip()
        if repository and repository != "origin":
            return repository
        if "repository" in ctx.cache:
            return str(ctx.cache["repository"])
        result = ctx.run(
            ["git", "remote", "get-url", "origin"], cwd=ctx.project_root, check=False, always=True
        )
        url = (result.stdout or "").strip()
        if result.returncode != 0 or not url:
            raise DeployError(
                f"Deploy target '{ctx.target_name}' needs 'repository' (a git URL), or run it "
                "inside a git checkout with an 'origin' remote."
            )
        ctx.cache["repository"] = url
        return url

    def _push_url(self, ctx: DeployContext, repository: str) -> str:
        token_env = str(ctx.setting("token_env", "") or "")
        if not token_env:
            return repository
        token = ctx.secret_from_env(token_env)
        parts = urlsplit(repository)
        if parts.scheme != "https":
            raise DeployError("token_env only works with an https:// repository URL.")
        netloc = f"x-access-token:{quote(token or '', safe='')}@{parts.hostname}"
        if parts.port:
            netloc += f":{parts.port}"
        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))

    def deploy(self, ctx: DeployContext) -> DeployResult:
        repository = self.repository(ctx)
        branch = str(ctx.setting("branch", self.default_branch))
        push_url = self._push_url(ctx, repository)
        name, email = _author(str(ctx.setting("commit_author", DEFAULT_AUTHOR)))
        message = str(
            ctx.setting("message", "") or f"Deploy {time.strftime('%Y-%m-%d %H:%M:%S %z')}"
        )
        git = ["git", "-c", "core.autocrlf=false", "-c", f"user.name={name}", "-c", f"user.email={email}"]

        workdir = Path(tempfile.mkdtemp(prefix="wg-deploy-"))
        try:
            if not ctx.dry_run:
                shutil.copytree(ctx.output_dir, workdir, dirs_exist_ok=True)
                for relative, content in self.extra_files(ctx).items():
                    (workdir / relative).write_text(content, encoding="utf-8", newline="\n")
            ctx.run([*git, "init", "-q"], cwd=workdir)
            ctx.run([*git, "checkout", "-q", "-B", branch], cwd=workdir)
            ctx.run([*git, "add", "-A"], cwd=workdir)
            ctx.run([*git, "commit", "-q", "-m", message], cwd=workdir)
            ctx.run([*git, "push", "--force", push_url, f"{branch}:{branch}"], cwd=workdir)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

        safe_repository = ctx.redactor.text(repository)
        return DeployResult(
            target=ctx.target_name,
            adapter=self.name,
            ok=True,
            url=self.public_url(ctx, repository),
            message=f"Pushed the site to {safe_repository} ({branch})"
            + (" (dry run)" if ctx.dry_run else ""),
            details={"repository": safe_repository, "branch": branch},
        )
