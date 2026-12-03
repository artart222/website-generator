"""Phase 2.3: deploy adapters and the deploy API (fakes for anything external)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from core.bootstrap import bootstrap
from core.deploy import (
    CommandResult,
    DeployError,
    deploy,
    list_targets,
    subprocess_runner,
)

from tests.site_factory import make_site, read

TOKEN = "cf-secret-token-123456"


class FakeRunner:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.calls: list[dict] = []
        self.stdout = stdout
        self.returncode = returncode

    def __call__(self, args, *, cwd=None, env=None):
        self.calls.append({"args": list(args), "cwd": cwd, "env": dict(env or {})})
        if args[:3] == ["git", "remote", "get-url"]:
            return CommandResult(0, "git@github.com:you/demo-site.git\n")
        return CommandResult(self.returncode, self.stdout)


def _site(tmp_path, monkeypatch, deploy_cfg, site=None, name="site"):
    overrides = {"deploy": deploy_cfg}
    if site:
        overrides["site"] = site
    root = make_site(tmp_path / name, overrides)
    monkeypatch.chdir(root)
    return root, bootstrap(str(root / "config.yaml"))


# -- same server -------------------------------------------------------------------


def test_same_server_builds_copies_swaps_and_reloads(tmp_path, monkeypatch):
    web_root = tmp_path / "www" / "site"
    reload_cmd = ["nginx", "-s", "reload"]
    _root, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"prod": {"adapter": "same_server", "root": str(web_root), "reload_command": reload_cmd}}},
    )
    runner = FakeRunner()
    result = deploy(config, runner=runner)  # the only target is the default

    assert result.ok and result.adapter == "same_server"
    assert (web_root / "index.html").exists()
    assert (web_root / "about" / "index.html").exists()
    assert [call["args"] for call in runner.calls] == [reload_cmd]
    assert result.commands == [reload_cmd]

    # A second deploy replaces the site: files that disappeared are gone.
    (web_root / "stale.html").write_text("old", encoding="utf-8")
    deploy(config, "prod", runner=runner, build=False)
    assert not (web_root / "stale.html").exists()
    assert not web_root.with_name("site.previous").exists()


@pytest.mark.parametrize("bad_root", ["project", "output"])
def test_same_server_refuses_dangerous_roots(tmp_path, monkeypatch, bad_root):
    root, config = _site(tmp_path, monkeypatch, {"targets": {"p": {"adapter": "same_server", "root": "."}}})
    target = root if bad_root == "project" else root / "output"
    config.settings["deploy"]["targets"]["p"]["root"] = str(target)
    with pytest.raises(DeployError, match="Refusing to deploy"):
        deploy(config, "p", runner=FakeRunner(), build=False)


# -- GitHub Pages ------------------------------------------------------------------


def test_github_pages_checks_base_path_for_project_sites(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"pages": {"adapter": "github_pages", "repository": "git@github.com:you/demo-site.git"}}},
        site={"base_url": "https://you.github.io"},
    )
    with pytest.raises(DeployError, match="serves this project site under /demo-site/"):
        deploy(config, "pages", runner=FakeRunner(), dry_run=True)


def test_github_pages_dry_run_uses_origin_and_reports_the_pages_url(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"pages": {"adapter": "github_pages"}}},
        site={"base_url": "https://you.github.io/demo-site"},
    )
    runner = FakeRunner()
    result = deploy(config, "pages", runner=runner, dry_run=True)
    assert result.dry_run and result.url == "https://you.github.io/demo-site/"
    pushed = result.commands[-1]
    assert pushed[-3:] == ["--force", "git@github.com:you/demo-site.git", "gh-pages:gh-pages"]
    # Only the read-only origin lookup really ran.
    assert [call["args"][:3] for call in runner.calls] == [["git", "remote", "get-url"]]


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_github_pages_pushes_a_base_path_site_to_a_real_repository(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    root, config = _site(
        tmp_path,
        monkeypatch,
        {
            "targets": {
                "pages": {
                    "adapter": "github_pages",
                    "repository": str(remote),
                    "cname": "",
                }
            }
        },
        site={"base_url": "https://you.github.io/demo-site"},
    )
    result = deploy(config, "pages", runner=subprocess_runner)
    assert result.ok

    files = subprocess.run(
        ["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "gh-pages"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert {".nojekyll", "index.html", "about/index.html", "sitemap.xml"} <= set(files)
    about = subprocess.run(
        ["git", "--git-dir", str(remote), "show", "gh-pages:about/index.html"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    assert 'href="/demo-site/' in about
    assert about == read(root, "output/about/index.html")


def test_token_env_is_used_but_never_shown(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {
            "targets": {
                "pages": {
                    "adapter": "github_pages",
                    "repository": "https://github.com/you/you.github.io.git",
                    "token_env": "GH_DEPLOY_TOKEN",
                }
            }
        },
    )
    runner = FakeRunner()
    result = deploy(config, "pages", runner=runner, env={"GH_DEPLOY_TOKEN": TOKEN})
    push = next(call["args"] for call in runner.calls if "push" in call["args"])
    assert any(TOKEN in arg for arg in push)  # git gets the real URL
    assert TOKEN not in json.dumps(result.as_dict())
    assert "x-access-token:***@github.com" in " ".join(result.commands[-1])
    assert result.url == "https://you.github.io/"


def test_missing_token_variable_is_a_clear_error(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"p": {"adapter": "github_pages", "repository": "https://github.com/you/you.github.io.git", "token_env": "NOPE"}}},
    )
    with pytest.raises(DeployError, match="NOPE environment variable"):
        deploy(config, "p", runner=FakeRunner(), env={})


# -- Cloudflare Pages --------------------------------------------------------------


def test_cloudflare_wrangler_needs_the_token_from_the_environment(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path, monkeypatch, {"targets": {"cf": {"adapter": "cloudflare_pages", "project": "my-site"}}}
    )
    with pytest.raises(DeployError, match="CLOUDFLARE_API_TOKEN"):
        deploy(config, "cf", runner=FakeRunner(), env={})


def test_cloudflare_wrangler_deploy(tmp_path, monkeypatch):
    root, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"cf": {"adapter": "cloudflare_pages", "project": "my-site", "branch": "main"}}},
    )
    runner = FakeRunner(stdout=f"Uploading... token {TOKEN}\n✨ Deployment complete! https://abc123.my-site.pages.dev\n")
    result = deploy(config, "cf", runner=runner, env={"CLOUDFLARE_API_TOKEN": TOKEN, "PATH": "x"})

    (call,) = runner.calls
    assert call["args"][:3] == ["wrangler", "pages", "deploy"]
    assert Path(call["args"][3]).resolve() == (root / "output").resolve()
    assert call["args"][4:8] == ["--project-name", "my-site", "--branch", "main"]
    assert call["env"]["CLOUDFLARE_API_TOKEN"] == TOKEN  # passed through the environment only
    assert TOKEN not in " ".join(call["args"])
    assert result.url == "https://abc123.my-site.pages.dev"
    assert TOKEN not in json.dumps(result.as_dict())


def test_cloudflare_refuses_on_the_fly_npx_downloads(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"cf": {"adapter": "cloudflare_pages", "project": "p", "wrangler": ["npx", "wrangler"]}}},
    )
    with pytest.raises(DeployError, match="--no-install"):
        deploy(config, "cf", runner=FakeRunner(), env={"CLOUDFLARE_API_TOKEN": TOKEN})


def test_cloudflare_git_mode_pushes_to_the_connected_repository(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {
            "targets": {
                "cf": {
                    "adapter": "cloudflare_pages",
                    "mode": "git",
                    "project": "my-site",
                    "repository": "git@github.com:you/site-pages.git",
                }
            }
        },
    )
    result = deploy(config, "cf", runner=FakeRunner(), dry_run=True)
    assert result.commands[-1][-2:] == ["git@github.com:you/site-pages.git", "main:main"]
    assert result.url == "https://my-site.pages.dev/"


# -- configuration -----------------------------------------------------------------


def test_secrets_in_config_are_rejected(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"cf": {"adapter": "cloudflare_pages", "project": "p", "api_token": "x"}}},
    )
    with pytest.raises(DeployError, match="looks like a secret"):
        deploy(config, "cf", runner=FakeRunner())


def test_target_selection_errors(tmp_path, monkeypatch):
    _, config = _site(
        tmp_path,
        monkeypatch,
        {"targets": {"a": {"adapter": "same_server", "root": "/x"}, "b": {"adapter": "ftp"}}},
    )
    assert sorted(list_targets(config)) == ["a", "b"]
    with pytest.raises(DeployError, match="Several deploy targets"):
        deploy(config, runner=FakeRunner())
    with pytest.raises(DeployError, match="Unknown deploy target 'c'"):
        deploy(config, "c", runner=FakeRunner())
    with pytest.raises(DeployError, match="unknown adapter 'ftp'"):
        deploy(config, "b", runner=FakeRunner())
    config.settings["deploy"] = {}
    with pytest.raises(DeployError, match="No deploy targets"):
        deploy(config, runner=FakeRunner())


def test_cli_deploy_dry_run_json(tmp_path, monkeypatch, capsys):
    from cli import main

    _site(
        tmp_path,
        monkeypatch,
        {"default": "pages", "targets": {"pages": {"adapter": "github_pages", "repository": "git@github.com:you/you.github.io.git"}}},
    )
    assert main(["deploy", "--dry-run", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["target"] == "pages" and payload["dry_run"] is True
    assert payload["url"] == "https://you.github.io/"

    assert main(["deploy", "--list"]) == 0
    assert "pages: github_pages" in capsys.readouterr().out
    assert main(["deploy", "missing"]) == 1
