"""CI hardening and packaging checks (item 2.5)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml

from tests.site_factory import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"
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


def test_workflows_never_publish_or_use_secrets():
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        assert "secrets." not in text, path.name
        for forbidden in ("twine upload", "pypa/gh-action-pypi-publish", "id-token: write"):
            assert forbidden not in text, f"{path.name}: {forbidden}"


def test_tests_workflow_measures_coverage_and_installs_built_wheels():
    jobs = _workflow("tests.yml")["jobs"]
    test_steps = " ".join(str(step.get("run", "")) for step in jobs["test"]["steps"])
    assert "--cov" in test_steps
    package_steps = " ".join(str(step.get("run", "")) for step in jobs["package"]["steps"])
    assert "pip wheel --no-deps" in package_steps
    assert "smoke_install.py" in package_steps
    assert set(jobs["package"]["strategy"]["matrix"]["os"]) == {"ubuntu-latest", "windows-latest"}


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

    themes = tmp_path / "themes"
    (themes / "minimal-blog").mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    found = smoke.smoke(work, fake_run, versions=lambda name: "0.3.0", themes_from=themes)
    assert set(found.values()) == {"0.3.0"}
    assert calls[0][-1] == "--help"
    assert any("init" in call for call in calls)
    assert (work / "site" / "themes" / "minimal-blog").is_dir()
