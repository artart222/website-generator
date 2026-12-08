"""CI hardening and packaging checks (item 2.5)."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml

from tests.site_factory import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"
VERSION = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
HEAVY_MODULES = (
    "django",
    "celery",
    "yaml",
    "markdown",
    "wg_runtime",
    "core.project",
    "core.composition",
    "core.config",
    "engines",
)


def _workflow(name: str) -> dict:
    # PyYAML reads the bare `on:` key as True.
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def test_every_workflow_has_a_read_only_token():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        data = _workflow(path.name)
        assert data.get("permissions") == {"contents": "read"}, path.name
        for job_name, job in data["jobs"].items():
            assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}, (
                f"{path.name}:{job_name} widens the token"
            )


def test_every_action_is_pinned_to_a_full_commit_sha_with_a_version_comment():
    """A moved tag cannot change what runs, least of all in the deploy workflow."""
    pinned = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^\s*(?:- )?uses:\s*(\S.*)$", line)
            if match and not match.group(1).startswith("./"):
                assert pinned.match(match.group(1)), f"{path.name}: {line.strip()}"


def test_checkouts_do_not_keep_the_token_in_git_config():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job_name, job in _workflow(path.name)["jobs"].items():
            for step in job["steps"]:
                if str(step.get("uses", "")).startswith("actions/checkout@"):
                    assert step.get("with", {}).get("persist-credentials") is False, (
                        f"{path.name}:{job_name}"
                    )


def test_dependabot_keeps_the_pinned_actions_current():
    config = yaml.safe_load(
        (REPO_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    )
    ecosystems = {update["package-ecosystem"] for update in config["updates"]}
    assert "github-actions" in ecosystems


# The artart.dev deploy workflow is the one place that reads repository
# secrets: the key of a server user that can only rsync into the web root, the
# server address and its pinned host key. Nothing else may use any secret.
DEPLOY_SECRETS = {
    "deploy-artart.yml": {"ARTART_DEPLOY_KEY", "ARTART_DEPLOY_HOST", "ARTART_KNOWN_HOSTS"},
}


def test_workflows_never_publish_or_use_secrets():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        used = set(re.findall(r"secrets\.([A-Za-z0-9_]+)", text))
        assert used <= DEPLOY_SECRETS.get(path.name, set()), f"{path.name} uses {sorted(used)}"
        for forbidden in ("twine upload", "pypa/gh-action-pypi-publish", "id-token: write"):
            assert forbidden not in text, f"{path.name}: {forbidden}"


def test_deploy_workflow_is_narrow_and_pins_the_host():
    data = _workflow("deploy-artart.yml")
    triggers = data[True]  # the bare `on:` key
    assert set(triggers) == {"push", "workflow_dispatch"}  # never pull_request
    assert triggers["push"]["branches"] == ["main"]
    assert set(triggers["push"]["paths"]) == {
        "examples/artart-dev/**",
        "packages/wg-core/**",
        "packages/wg-themes/**",
        ".github/workflows/deploy-artart.yml",
    }
    assert data["concurrency"]["cancel-in-progress"] is False
    text = (WORKFLOWS / "deploy-artart.yml").read_text(encoding="utf-8")
    assert "StrictHostKeyChecking=yes" in text and "UserKnownHostsFile=" in text
    assert "StrictHostKeyChecking=no" not in text and "ssh-keyscan" not in text
    assert "--delete" in text and "wgdeploy@" in text
    # The server address is a secret, never written into the public repo.
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)
    # A broken link must stop the deploy: `wg check` runs before the upload.
    runs = [str(step.get("run", "")) for step in data["jobs"]["deploy"]["steps"]]
    check = next(i for i, run in enumerate(runs) if "wg check" in run)
    upload = next(i for i, run in enumerate(runs) if "rsync " in run)
    assert check < upload
    assert "--strict" in runs[check]


def test_tests_workflow_measures_coverage_and_installs_built_wheels():
    jobs = _workflow("tests.yml")["jobs"]
    test_steps = " ".join(str(step.get("run", "")) for step in jobs["test"]["steps"])
    assert "--cov" in test_steps
    for job in ("package-core", "package-shop"):
        package_steps = " ".join(str(step.get("run", "")) for step in jobs[job]["steps"])
        assert "pip wheel --no-deps" in package_steps
        assert "smoke_install.py" in package_steps
        assert set(jobs[job]["strategy"]["matrix"]["os"]) == {"ubuntu-latest", "windows-latest"}


def test_core_job_installs_without_commerce_and_proves_it():
    jobs = _workflow("tests.yml")["jobs"]
    core = " ".join(str(step.get("run", "")) for step in jobs["package-core"]["steps"])
    assert f'"website-generator=={VERSION}"' in core
    assert "[commerce" not in core
    assert 'python" -c "import wg_commerce"' in core
    assert "--profile core" in core
    shop = " ".join(str(step.get("run", "")) for step in jobs["package-shop"]["steps"])
    assert f"website-generator[all]=={VERSION}" in shop
    assert "--profile shop" in shop


def test_default_install_is_core_only_with_optional_extras():
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = pyproject["project"]["dependencies"]
    assert not any(dep.startswith(("wg-commerce", "wg-runtime")) for dep in deps)
    extras = pyproject["project"]["optional-dependencies"]
    assert extras["commerce"] == [f"wg-commerce=={VERSION}"]
    assert f"wg-runtime=={VERSION}" in extras["runtime"] and f"wg-commerce=={VERSION}" in extras["runtime"]
    runtime = tomllib.loads(
        (REPO_ROOT / "packages" / "wg-runtime" / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert f"wg-commerce=={VERSION}" in runtime["project"]["dependencies"]


def test_testpypi_trial_is_manual_and_install_only():
    data = _workflow("testpypi-trial.yml")
    triggers = data.get("on", data.get(True))
    assert list(triggers) == ["workflow_dispatch"]
    steps = " ".join(str(step.get("run", "")) for step in data["jobs"]["trial-install"]["steps"])
    assert "--index-url https://test.pypi.org/simple/" in steps
    assert "smoke_install.py" in steps


def test_coverage_threshold_is_configured():
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["coverage"]["report"]["fail_under"] >= 80
    dev = pyproject["project"]["optional-dependencies"]["dev"]
    assert any(dep.startswith("pytest-cov==") for dep in dev)


def test_runtime_package_declares_pyyaml():
    runtime = tomllib.loads(
        (REPO_ROOT / "packages" / "wg-runtime" / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert any(dep.lower().startswith("pyyaml==") for dep in runtime["project"]["dependencies"])


def test_importing_the_cli_stays_light():
    code = (
        "import sys, cli;"
        f"heavy = [m for m in sys.modules if m.split('.')[0] in {HEAVY_MODULES!r} or m in {HEAVY_MODULES!r}];"
        "print(','.join(sorted(heavy)))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def test_help_works_without_loading_the_build_pipeline():
    result = subprocess.run(
        [sys.executable, "-c", "import sys, cli; sys.argv=['wg','--help']; cli.main()"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "deploy" in result.stdout


def test_legacy_cli_names_still_import_lazily():
    from core.devserver import BasePathRequestHandler

    import cli

    assert cli.BasePathRequestHandler is BasePathRequestHandler
    try:
        cli.no_such_name  # noqa: B018
    except AttributeError as exc:
        assert "no_such_name" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected AttributeError")


def _load_smoke():
    spec = importlib.util.spec_from_file_location(
        "smoke_install", REPO_ROOT / "scripts" / "smoke_install.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_smoke_install_runs_help_init_and_build(tmp_path):
    smoke = _load_smoke()
    calls: list[list[str]] = []

    def fake_run(argv, cwd: Path) -> None:
        calls.append(list(argv))
        if "build" in argv:
            out = Path(cwd) / "output"
            out.mkdir(parents=True)
            (out / "index.html").write_text("ok", encoding="utf-8")

    work = tmp_path / "work"
    work.mkdir()
    found = smoke.smoke(
        work, fake_run, versions=lambda name: VERSION, profile="core", find_spec=lambda name: None
    )
    assert set(found.values()) == {VERSION}
    assert "wg-themes" in found and "wg-commerce" not in found
    assert ["blog"] == [call[call.index("--starter") + 1] for call in calls if "init" in call]
    assert calls[0][-1] == "--help"
    assert any("init" in call for call in calls)
    assert any("build" in call for call in calls)


def test_smoke_core_profile_fails_when_commerce_is_importable(tmp_path):
    smoke = _load_smoke()
    try:
        smoke.smoke(
            tmp_path,
            lambda argv, cwd: None,
            versions=lambda name: VERSION,
            profile="core",
            find_spec=lambda name: object() if name == "wg_commerce" else None,
        )
    except SystemExit as exc:
        assert "wg_commerce" in str(exc)
    else:
        raise AssertionError("the core profile accepted an installed wg_commerce")


def test_smoke_shop_profile_needs_a_product_page(tmp_path):
    smoke = _load_smoke()
    calls: list[list[str]] = []

    def fake_run(argv, cwd: Path) -> None:
        calls.append(list(argv))
        if "build" in argv:
            out = Path(cwd) / "output"
            (out / "shop" / "tray").mkdir(parents=True)
            (out / "index.html").write_text("ok", encoding="utf-8")
            (out / "shop" / "tray" / "index.html").write_text("<div id=\"purchase-panel\">", encoding="utf-8")

    found = smoke.smoke(tmp_path, fake_run, versions=lambda name: VERSION, profile="shop")
    assert "wg-commerce" in found and "wg-runtime" in found
    assert ["store"] == [call[call.index("--starter") + 1] for call in calls if "init" in call]


def test_smoke_studio_profile_checks_the_panel_without_commerce(tmp_path):
    smoke = _load_smoke()
    calls: list[list[str]] = []

    def fake_run(argv, cwd: Path) -> None:
        calls.append(list(argv))
        if "build" in argv:
            (Path(cwd) / "output").mkdir(parents=True)
            (Path(cwd) / "output" / "index.html").write_text("ok", encoding="utf-8")

    found = smoke.smoke(
        tmp_path, fake_run, versions=lambda name: VERSION, profile="studio", find_spec=lambda name: None
    )
    assert "wg-studio" in found and "wg-commerce" not in found
    assert any(call[-3:] == ["--site", str(tmp_path / "site"), "check"] for call in calls)


def test_core_job_adds_the_studio_without_commerce():
    jobs = _workflow("tests.yml")["jobs"]
    core = " ".join(str(step.get("run", "")) for step in jobs["package-core"]["steps"])
    assert "./packages/wg-studio" in core
    assert f'"website-generator[studio]=={VERSION}"' in core
    assert "--profile studio" in core


def test_cli_explains_missing_optional_packages(monkeypatch, capsys):
    from importlib import util

    import cli

    real = util.find_spec
    monkeypatch.setattr(util, "find_spec", lambda name, *a: None if name == "wg_runtime" else real(name, *a))
    assert cli.optional_package_missing("wg_runtime") is not None
    assert cli.main(["runtime", "django"]) == 2
    assert 'pip install "website-generator[runtime]"' in capsys.readouterr().err


def _workspace_deps(package_dir: Path) -> set[str]:
    data = tomllib.loads((package_dir / "pyproject.toml").read_text(encoding="utf-8"))
    names = {dep.split("==")[0].strip().lower() for dep in data["project"].get("dependencies", [])}
    return {name for name in names if name.startswith("wg-")}


def test_editable_installs_follow_the_dependency_order():
    """Workspace packages are not on the index: each one must be installed after what it needs."""
    import re

    spec = importlib.util.spec_from_file_location("install_editable", REPO_ROOT / "scripts" / "install_editable.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    installed: set[str] = set()
    for package_dir in module.PACKAGES:
        assert _workspace_deps(package_dir) <= installed, package_dir.name
        installed.add(package_dir.name)
    pylint = (REPO_ROOT / ".github" / "workflows" / "pylint.yml").read_text(encoding="utf-8")
    order = re.findall(r"pip install -e \./packages/(wg-[a-z-]+)", pylint)
    seen: set[str] = set()
    for name in order:
        assert _workspace_deps(REPO_ROOT / "packages" / name) <= seen, f"pylint.yml installs {name} too early"
        seen.add(name)
    assert seen == installed


def test_all_packages_share_one_version():
    """Every package, every pin between them, the CI pins and wg_studio agree."""
    spec = importlib.util.spec_from_file_location("bump_version", REPO_ROOT / "scripts" / "bump_version.py")
    bump = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bump)
    assert bump.current_version() == VERSION
    for path in REPO_ROOT.glob("packages/*/pyproject.toml"):
        project = tomllib.loads(path.read_text(encoding="utf-8"))["project"]
        assert project["version"] == VERSION, path
        for dep in project.get("dependencies", []):
            if dep.startswith("wg-"):
                assert dep.endswith(f"=={VERSION}"), (path, dep)
    root = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    for dep in [*root["dependencies"], *(d for extra in root["optional-dependencies"].values() for d in extra)]:
        if dep.startswith("wg-"):
            assert dep.endswith(f"=={VERSION}"), dep
    studio = (REPO_ROOT / "packages/wg-studio/wg_studio/__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{VERSION}"' in studio
    assert f'default: "{VERSION}"' in (WORKFLOWS / "testpypi-trial.yml").read_text(encoding="utf-8")
    # Rewriting to the current version changes nothing.
    for path in bump.files():
        text = path.read_text(encoding="utf-8")
        assert bump.rewrite(text, VERSION, VERSION) == text


def test_bump_version_rewrites_versions_and_pins_only():
    spec = importlib.util.spec_from_file_location("bump_version", REPO_ROOT / "scripts" / "bump_version.py")
    bump = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bump)
    text = (
        'version = "1.2.3"\n'
        'deps = ["wg-core==1.2.3", "Django==1.2.3", "website-generator[all]==1.2.3"]\n'
        'default: "1.2.3"\n'
        '__version__ = "1.2.3"\n'
    )
    out = bump.rewrite(text, "1.2.3", "1.3.0")
    assert 'version = "1.3.0"' in out and "wg-core==1.3.0" in out
    assert "website-generator[all]==1.3.0" in out and 'default: "1.3.0"' in out
    assert '__version__ = "1.3.0"' in out
    assert "Django==1.2.3" in out  # third-party pins are left alone
