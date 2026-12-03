"""GitHub Pages: push the output to the ``gh-pages`` branch.

    deploy:
      targets:
        pages:
          adapter: github_pages
          repository: git@github.com:you/your-site.git   # default: this checkout's origin
          branch: gh-pages
          cname: www.example.com      # optional custom domain
          token_env: GITHUB_TOKEN     # optional, for HTTPS pushes in CI

For a project site (``https://you.github.io/your-site/``) set
``site.base_url: https://you.github.io/your-site`` so ``site.base_path`` is
``/your-site``; the deploy checks this. ``.nojekyll`` is added so folders
starting with ``_`` are served.
"""

from __future__ import annotations

import re

from core.urls import base_path_from_config

from .base import DeployContext, DeployError
from .git_push import GitPushAdapter

_GITHUB = re.compile(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")


class GitHubPagesAdapter(GitPushAdapter):
    name = "github_pages"
    default_branch = "gh-pages"

    def extra_files(self, ctx: DeployContext) -> dict[str, str]:
        files = {".nojekyll": ""}
        cname = str(ctx.setting("cname", "") or "").strip()
        if cname:
            files["CNAME"] = cname + "\n"
        return files

    def validate(self, ctx: DeployContext) -> None:
        repository = self.repository(ctx)
        match = _GITHUB.search(repository)
        if not match or ctx.setting("cname"):
            return
        owner, repo = match.group("owner"), match.group("repo")
        if repo.lower() == f"{owner.lower()}.github.io":
            return  # user/organization site, served at the domain root
        expected = f"/{repo}"
        actual = base_path_from_config(ctx.config)
        if actual != expected and not ctx.setting("skip_base_path_check", False):
            raise DeployError(
                f"GitHub Pages serves this project site under {expected}/, but "
                f"site.base_path is '{actual or '/'}'. Set site.base_url to "
                f"https://{owner}.github.io{expected} (or site.base_path: {expected}), "
                "or set skip_base_path_check: true."
            )

    def public_url(self, ctx: DeployContext, repository: str) -> str:
        cname = str(ctx.setting("cname", "") or "").strip()
        if cname:
            return f"https://{cname}/"
        match = _GITHUB.search(repository)
        if not match:
            return str(ctx.config.get("site.base_url", "") or "")
        owner, repo = match.group("owner"), match.group("repo")
        if repo.lower() == f"{owner.lower()}.github.io":
            return f"https://{owner.lower()}.github.io/"
        return f"https://{owner.lower()}.github.io/{repo}/"
