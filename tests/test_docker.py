"""Docker / Compose setup (item 2.2): static checks plus the helpers.

The images themselves are built and started outside the test-suite (see
docs/en/docker.md); these tests keep the files consistent and free of
secrets, CDN/npm downloads and drift from the package pins.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
import tomllib
from pathlib import Path

import pytest
import yaml
from wg_runtime import container
from wg_runtime.envconfig import database_from_url, env_secret

from tests.site_factory import REPO_ROOT, build_site, make_site

COMPOSE = REPO_ROOT / "compose.yaml"
DOCKERFILE = REPO_ROOT / "Dockerfile"
NGINX = REPO_ROOT / "docker" / "nginx" / "default.conf.template"
DOCKER_REQUIREMENTS = REPO_ROOT / "docker" / "requirements.txt"


def _load_script(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


def _pins(path: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].split(";", 1)[0].strip()
        if not line:
            continue
        name, _, version = line.partition("==")
        pins[re.sub(r"[-_.]+", "-", name.lower())] = version
    return pins


# --------------------------------------------------------------------------
# compose.yaml
# --------------------------------------------------------------------------


def test_compose_brings_up_site_runtime_and_postgres_by_default():
    services = _compose()["services"]
    default = {name for name, svc in services.items() if not svc.get("profiles")}
    assert default == {"init", "postgres", "runtime", "web"}
    assert services["runtime"]["environment"]["RUNTIME_DATABASE_URL"].endswith(
        "postgres://wg@postgres:5432/wg}"
    )
    assert services["runtime"]["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert services["postgres"]["depends_on"]["init"]["condition"] == "service_completed_successfully"
    ports = services["web"]["ports"]
    assert any(port.endswith(":80") for port in ports)
    assert any(port.endswith(":8787") for port in ports)


def test_compose_worker_profile_adds_redis_and_celery():
    services = _compose()["services"]
    worker = {name for name, svc in services.items() if "worker" in svc.get("profiles", [])}
    assert worker == {"redis", "worker", "beat"}
    assert services["worker"]["command"] == ["worker"]
    assert services["beat"]["command"] == ["beat"]


def test_compose_has_no_hard_coded_secrets():
    text = COMPOSE.read_text(encoding="utf-8")
    data = _compose()
    for name, service in data["services"].items():
        env = service.get("environment") or {}
        for key, value in env.items():
            if re.search(r"SECRET|PASSWORD|TOKEN", key) and not key.endswith("_FILE"):
                pytest.fail(f"{name}: {key} should come from a *_FILE secret, got {value!r}")
    assert "POSTGRES_HOST_AUTH_METHOD" not in text


def test_compose_images_are_configurable_for_registry_mirrors():
    services = _compose()["services"]
    for name in ("postgres", "redis"):
        assert services[name]["image"].startswith("${WG_"), name
    args = services["web"]["build"]["args"]
    assert args["PIP_INDEX_URL"].startswith("${PIP_INDEX_URL")
    assert args["PYTHON_IMAGE"].startswith("${WG_PYTHON_IMAGE")


# --------------------------------------------------------------------------
# Dockerfile / nginx: no npm, no CDN, wheels only
# --------------------------------------------------------------------------


def test_dockerfile_installs_pinned_wheels_without_npm_or_downloads():
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert "--only-binary=:all:" in text
    assert "-r docker/requirements.txt" in text
    assert "--no-index --find-links docker/wheelhouse" in text
    instructions = "\n".join(
        line for line in text.lower().splitlines() if not line.lstrip().startswith("#")
    )
    for forbidden in ("npm ", "npx ", "yarn ", "curl ", "wget ", "git clone", "cdn"):
        assert forbidden not in instructions, forbidden
    for target in ("AS site", "AS web", "AS runtime"):
        assert target in text
    assert "USER wg" in text


def test_nginx_config_serves_the_site_and_proxies_the_runtime_without_external_urls():
    text = NGINX.read_text(encoding="utf-8")
    assert "listen 80;" in text and "listen 8787;" in text
    assert "proxy_pass http://$runtime_upstream" in text
    assert "${NGINX_LOCAL_RESOLVERS}" in text
    assert not re.search(r"https?://(?!\$)", text.split("\n", 6)[-1].replace("http://localhost", "")), (
        "nginx config must not reference external hosts"
    )


def test_docker_requirements_are_exact_and_match_the_package_pins():
    docker_pins = _pins(DOCKER_REQUIREMENTS)
    assert all(docker_pins.values()), "every Docker requirement needs an exact == pin"
    for pyproject in sorted((REPO_ROOT / "packages").glob("*/pyproject.toml")):
        deps = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["dependencies"]
        for dep in deps:
            name, _, version = dep.partition("==")
            key = re.sub(r"[-_.]+", "-", name.lower())
            if key.startswith("wg-"):
                continue
            assert docker_pins.get(key) == version, f"{pyproject.parent.name}: {dep}"
    shared = _pins(REPO_ROOT / "requirements.txt")
    for name, version in docker_pins.items():
        if name in shared:
            assert shared[name] == version, f"{name}: requirements.txt has {shared[name]}"
    runtime_extras = tomllib.loads(
        (REPO_ROOT / "packages" / "wg-runtime" / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]["optional-dependencies"]
    for extra in runtime_extras.values():
        for dep in extra:
            name, _, version = dep.partition("==")
            key = re.sub(r"[-_.]+", "-", re.sub(r"\[.*\]", "", name).lower())
            assert docker_pins.get(key) == version, dep


def test_download_wheelhouse_builds_a_platform_specific_pip_download(tmp_path):
    script = _load_script("download_wheelhouse", REPO_ROOT / "scripts" / "download_wheelhouse.py")
    argv = script.pip_download_argv("arm64", index_url="https://mirror.example/simple", dest=tmp_path)
    assert argv[1:4] == ["-m", "pip", "download"]
    assert "--only-binary=:all:" in argv and "--no-deps" in argv
    assert "manylinux_2_28_aarch64" in argv
    assert argv[argv.index("--index-url") + 1] == "https://mirror.example/simple"
    calls: list[list[str]] = []
    assert script.main(["--arch", "amd64", "--dest", str(tmp_path / "w")], run=calls.append) == 0
    assert "manylinux_2_28_x86_64" in calls[0]
    with pytest.raises(ValueError):
        script.pip_download_argv("riscv")


# --------------------------------------------------------------------------
# Site staging under base_path
# --------------------------------------------------------------------------


def test_stage_site_places_output_under_base_path_with_a_root_redirect(tmp_path):
    root = make_site(tmp_path / "site", {"site": {"base_url": "https://example.com/shop"}})
    build_site(root)
    (root / "output" / "runtime").mkdir(exist_ok=True)
    (root / "output" / "runtime" / "accounting-export.jsonl").write_text("{}\n", encoding="utf-8")
    stage = _load_script("stage_site", REPO_ROOT / "docker" / "stage_site.py")
    www = tmp_path / "www"
    target = stage.stage(root / "config.yaml", www)
    assert target == www / "shop"
    assert (www / "shop" / "index.html").exists()
    assert not (www / "shop" / "runtime").exists(), "server-side exports must not be published"
    redirect = (www / "index.html").read_text(encoding="utf-8")
    assert 'url=/shop/"' in redirect


def test_stage_site_without_base_path_copies_into_the_root(tmp_path):
    root = make_site(tmp_path / "site")
    build_site(root)
    stage = _load_script("stage_site", REPO_ROOT / "docker" / "stage_site.py")
    assert stage.stage(root / "config.yaml", tmp_path / "www") == tmp_path / "www"
    assert (tmp_path / "www" / "index.html").exists()


# --------------------------------------------------------------------------
# Runtime settings helpers
# --------------------------------------------------------------------------


def test_env_secret_prefers_the_variable_then_the_file(tmp_path):
    secret = tmp_path / "key"
    secret.write_text("from-file\n", encoding="utf-8")
    assert env_secret("K", {"K_FILE": str(secret)}) == "from-file"
    assert env_secret("K", {"K": "direct", "K_FILE": str(secret)}) == "direct"
    assert env_secret("K", {"K_FILE": str(tmp_path / "missing")}) == ""
    assert env_secret("K", {}) == ""


def test_database_from_url_postgres_and_sqlite(tmp_path):
    pg = database_from_url("postgres://wg@postgres:5432/wg?sslmode=require", password="pw")
    assert pg["ENGINE"] == "django.db.backends.postgresql"
    assert (pg["NAME"], pg["USER"], pg["PASSWORD"], pg["HOST"], pg["PORT"]) == (
        "wg",
        "wg",
        "pw",
        "postgres",
        "5432",
    )
    assert pg["OPTIONS"] == {"sslmode": "require"}
    assert database_from_url("postgresql://u:inline@h/db", password="file")["PASSWORD"] == "inline"
    absolute = database_from_url("sqlite:////var/lib/wg/data/db.sqlite3")
    assert absolute == {"ENGINE": "django.db.backends.sqlite3", "NAME": "/var/lib/wg/data/db.sqlite3"}
    relative = database_from_url("sqlite:///db.sqlite3", base_dir=tmp_path)
    assert Path(relative["NAME"]) == tmp_path / "db.sqlite3"
    for bad in ("mysql://x/y", "sqlite://", "postgres://h/"):
        with pytest.raises(ValueError):
            database_from_url(bad)


def _settings_env(**overrides: str) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "WG_", "PYTEST_", "RUNTIME_"))
    }
    env.update(overrides)
    return env


def test_production_settings_read_secrets_and_database_from_files(tmp_path):
    import json
    import subprocess

    (tmp_path / "key").write_text("k" * 50 + "\n", encoding="utf-8")
    (tmp_path / "cb").write_text("s" * 48 + "\n", encoding="utf-8")
    (tmp_path / "pg").write_text("pg-secret\n", encoding="utf-8")
    env = _settings_env(
        DJANGO_DEBUG="False",
        DJANGO_SECRET_KEY_FILE=str(tmp_path / "key"),
        WG_PAYMENT_CALLBACK_SECRET_FILE=str(tmp_path / "cb"),
        RUNTIME_DATABASE_URL="postgres://wg@postgres:5432/wg",
        RUNTIME_DATABASE_PASSWORD_FILE=str(tmp_path / "pg"),
        RUNTIME_STATIC_ROOT=str(tmp_path / "static"),
    )
    code = (
        "import json, wg_runtime.settings as s;"
        "db = s.DATABASES['default'];"
        "print(json.dumps([len(s.SECRET_KEY), db['ENGINE'], db['PASSWORD'], db['HOST'], s.STATIC_ROOT]))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [
        50,
        "django.db.backends.postgresql",
        "pg-secret",
        "postgres",
        str(tmp_path / "static"),
    ]


# --------------------------------------------------------------------------
# Container entrypoint (no Docker needed)
# --------------------------------------------------------------------------


def test_ensure_secrets_creates_missing_files_once(tmp_path):
    values = iter(["a" * 10, "b" * 10, "c" * 10, "d" * 10, "e" * 10])
    created = container.ensure_secrets(tmp_path / "s", token=lambda: next(values))
    assert created == list(container.SECRET_FILES)
    assert (tmp_path / "s" / "django_secret_key").read_text(encoding="utf-8") == "a" * 10 + "\n"
    assert container.ensure_secrets(tmp_path / "s", token=lambda: "x") == []
    if os.name == "posix":
        assert (tmp_path / "s" / "django_secret_key").stat().st_mode & 0o777 == 0o600
        assert (tmp_path / "s" / "postgres_password").stat().st_mode & 0o777 == 0o644


def test_wait_for_database_retries_then_gives_up():
    attempts = {"n": 0}
    sleeps: list[float] = []

    def flaky() -> None:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ConnectionError("not yet")

    assert container.wait_for_database(flaky, attempts=5, delay=0.1, sleep=sleeps.append) == 3
    assert sleeps == [0.1, 0.1]

    def never() -> None:
        raise ConnectionError("down")

    with pytest.raises(RuntimeError, match="down"):
        container.wait_for_database(never, attempts=2, delay=0, sleep=lambda _s: None)


def test_container_main_dispatches_without_running_anything(tmp_path):
    execs: list[tuple[str, list[str]]] = []
    prepared: list[object] = []
    env = {"WG_SECRETS_DIR": str(tmp_path / "secrets"), "WG_GUNICORN_WORKERS": "3"}

    def fake_exec(file: str, argv: list[str]) -> None:
        execs.append((file, argv))

    assert container.main(["init-secrets"], environ=env, execvp=fake_exec) == 0
    assert (tmp_path / "secrets" / "admin_password").exists()
    assert container.main(["serve"], environ=env, execvp=fake_exec, prepare_fn=prepared.append) == 0
    assert prepared == [env]
    assert execs[-1][1][:2] == ["gunicorn", "wg_runtime.wsgi:application"]
    assert execs[-1][1][execs[-1][1].index("--workers") + 1] == "3"
    container.main(["beat"], environ=env, execvp=fake_exec)
    assert execs[-1][1][:4] == ["celery", "-A", "wg_runtime.celery_worker", "beat"]
    assert container.main(["nope"], environ=env, execvp=fake_exec) == 2


@pytest.mark.django_db
def test_ensure_admin_creates_only_the_first_superuser():
    assert container.ensure_admin("admin", "correct-horse-battery-staple") is True
    assert container.ensure_admin("other", "correct-horse-battery-staple") is False
    assert container.ensure_admin("", "x") is False


def test_plain_compose_up_runs_the_studio_and_shares_the_site_and_web_root():
    assert not (REPO_ROOT / "compose.studio.yaml").exists()
    services = _compose()["services"]
    runtime = services["runtime"]
    env = runtime["environment"]
    assert env["WG_STUDIO_ENABLED"] == "${WG_STUDIO_ENABLED:-True}"
    assert env["WG_STUDIO_SITE_DIR"] == "/srv/site"
    assert env["WG_STUDIO_PUBLISH_DIR"] == "/var/lib/wg/www/current"
    # The owner picks a password on the first-run page; no generated password.
    assert env["WG_STUDIO_SETUP_CODE_FILE"] == "/var/lib/wg-secrets/studio_setup_code"
    assert "WG_STUDIO_OWNER_PASSWORD_FILE" not in env
    assert "studio_setup_code" in container.SECRET_FILES
    assert "studio_owner_password" not in container.SECRET_FILES
    assert "site-source:/srv/site" in runtime["volumes"]
    assert "site-www:/var/lib/wg/www" in runtime["volumes"]
    assert "site-www:/usr/share/nginx/html:ro" in services["web"]["volumes"]
    assert {"site-source", "site-www"} <= set(_compose()["volumes"])
    assert "root /usr/share/nginx/html/current;" in NGINX.read_text(encoding="utf-8")
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "./packages/wg-studio" in dockerfile and "compose.studio" not in dockerfile
    assert "/srv/www /var/lib/wg/www/current" in dockerfile and "/srv/www /usr/share/nginx/html/current" in dockerfile


@pytest.mark.django_db
def test_container_points_at_the_setup_code_until_an_owner_exists(settings, monkeypatch, tmp_path, caplog):
    from wg_studio.auth import make_owner

    code = tmp_path / "studio_setup_code"
    code.write_text("one-time-code\n", encoding="utf-8")
    monkeypatch.setenv("WG_STUDIO_SETUP_CODE_FILE", str(code))
    monkeypatch.delenv("WG_STUDIO_SETUP_CODE", raising=False)
    settings.WG_STUDIO_ENABLED = True
    assert container.studio_needs_setup() is True
    make_owner("owner", "correct-horse-battery-staple")
    assert container.studio_needs_setup() is False
    settings.WG_STUDIO_ENABLED = False
    assert container.studio_needs_setup() is False


@pytest.mark.django_db
def test_container_creates_the_studio_owner_once(settings):
    from django.contrib.auth import get_user_model

    settings.WG_STUDIO_ENABLED = True
    assert container.ensure_studio_owner("owner", "correct-horse-battery-staple") is True
    assert container.ensure_studio_owner("owner", "another-long-password-1") is False
    user = get_user_model().objects.get(username="owner")
    assert user.check_password("correct-horse-battery-staple")
    settings.WG_STUDIO_ENABLED = False
    assert container.ensure_studio_owner("second", "correct-horse-battery-staple") is False
