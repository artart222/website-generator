"""Entrypoint for the runtime Docker image (``python -m wg_runtime.container``).

Commands:

``init-secrets``
    Create any missing secret files (Django key, payment callback secret,
    Postgres and admin passwords, the studio's one-time setup code) in
    ``$WG_SECRETS_DIR`` with random values.
    Nothing is hard-coded; existing files are never overwritten.
``serve``
    Wait for the database, migrate, collect static files, create the role
    groups and the first admin user, then ``exec`` gunicorn. With the studio
    on and no owner yet, the log says where the first-run setup code is
    (the owner chooses their own password at ``/studio/setup/``); setting
    ``WG_STUDIO_OWNER_PASSWORD(_FILE)`` creates the owner directly instead.
``worker`` / ``beat``
    ``exec`` a Celery worker or the beat scheduler (the ``worker`` profile).
``manage <args>``
    Run a Django management command (``createsuperuser``, ``shell``, ...).
"""

from __future__ import annotations

import logging
import os
import secrets
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from wg_runtime.envconfig import env_secret

logger = logging.getLogger("wg_runtime.container")

DEFAULT_SECRETS_DIR = "/var/lib/wg-secrets"
# file name -> mode. The Postgres password is world-readable inside the
# secrets volume because the postgres image reads it as its own user; the
# volume is only mounted into this stack's containers.
SECRET_FILES: dict[str, int] = {
    "django_secret_key": 0o600,
    "payment_callback_secret": 0o600,
    "postgres_password": 0o644,
    "admin_password": 0o600,
    # One-time code for the studio's first-run setup page (wg_studio.setup).
    "studio_setup_code": 0o600,
}


def _token() -> str:
    return secrets.token_urlsafe(48)


def ensure_secrets(
    directory: str | Path,
    files: Mapping[str, int] = SECRET_FILES,
    token: Callable[[], str] = _token,
) -> list[str]:
    """Create missing secret files; return the names that were created."""
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for name, mode in files.items():
        path = root / name
        if path.exists() and path.read_text(encoding="utf-8").strip():
            continue
        # Open with the final mode so the secret is never briefly readable.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(token() + "\n")
        try:
            os.chmod(path, mode)
        except OSError:  # pragma: no cover - e.g. filesystems without modes
            pass
        created.append(name)
    return created


def wait_for_database(
    check: Callable[[], None],
    *,
    attempts: int = 30,
    delay: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Call ``check`` until it stops raising; return the attempts used."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            check()
            return attempt
        except Exception as exc:  # noqa: BLE001 - any connection error means "retry"
            last_error = exc
            logger.info("Database not ready (attempt %s/%s): %s", attempt, attempts, exc)
            if attempt < attempts:
                sleep(delay)
    raise RuntimeError(f"Database did not become ready: {last_error}")


def gunicorn_argv(environ: Mapping[str, str]) -> list[str]:
    bind = environ.get("WG_GUNICORN_BIND", "0.0.0.0:8000")
    workers = environ.get("WG_GUNICORN_WORKERS", "2")
    timeout = environ.get("WG_GUNICORN_TIMEOUT", "60")
    return [
        "gunicorn",
        "wg_runtime.wsgi:application",
        "--bind",
        bind,
        "--workers",
        workers,
        "--timeout",
        timeout,
        "--access-logfile",
        "-",
        # nginx in front of the runtime sets X-Forwarded-*.
        "--forwarded-allow-ips",
        environ.get("WG_GUNICORN_FORWARDED_ALLOW_IPS", "*"),
    ]


def celery_argv(command: str, environ: Mapping[str, str]) -> list[str]:
    argv = ["celery", "-A", "wg_runtime.celery_worker", command, "--loglevel", "INFO"]
    if command == "beat":
        state = environ.get("WG_CELERY_BEAT_SCHEDULE", "/var/lib/wg/celerybeat-schedule")
        argv += ["--schedule", state]
    return argv


def ensure_admin(username: str, password: str, email: str = "") -> bool:
    """Create the first superuser when the database has none. Needs Django set up."""
    from django.contrib.auth import get_user_model

    if not username or not password:
        return False
    user_model = get_user_model()
    if user_model.objects.filter(is_superuser=True).exists():
        return False
    user_model.objects.create_superuser(username=username, email=email, password=password)
    return True


def ensure_studio_owner(username: str, password: str) -> bool:
    """Create the studio owner once (when the studio is installed and enabled)."""
    from django.conf import settings

    if not username or not password or not getattr(settings, "WG_STUDIO_ENABLED", False):
        return False
    from django.contrib.auth import get_user_model
    from wg_studio.auth import make_owner

    if get_user_model().objects.filter(username=username).exists():
        return False
    make_owner(username, password)
    return True


def studio_needs_setup() -> bool:
    """The studio is on, has a setup code and no owner yet. Needs Django set up."""
    from django.conf import settings

    if not getattr(settings, "WG_STUDIO_ENABLED", False):
        return False
    from wg_studio.setup import needs_setup

    return needs_setup()


def _django_setup() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "wg_runtime.settings")
    import django

    django.setup()


def _check_database() -> None:
    from django.db import connection

    connection.ensure_connection()


def prepare(environ: Mapping[str, str]) -> None:
    """Everything ``serve`` does before starting gunicorn."""
    from django.conf import settings
    from django.core.management import call_command

    _django_setup()
    wait_for_database(
        _check_database,
        attempts=int(environ.get("WG_DB_WAIT_ATTEMPTS", "30")),
    )
    call_command("migrate", interactive=False, verbosity=1)
    if getattr(settings, "STATIC_ROOT", None):
        call_command("collectstatic", interactive=False, verbosity=0)
    call_command("bootstrap_runtime_roles", verbosity=0)
    username = environ.get("WG_ADMIN_USERNAME", "")
    if ensure_admin(username, env_secret("WG_ADMIN_PASSWORD", environ), environ.get("WG_ADMIN_EMAIL", "")):
        hint = environ.get("WG_ADMIN_PASSWORD_FILE", "")
        logger.warning(
            "Created the admin user '%s'. Read its password with: "
            "docker compose exec runtime cat %s",
            username,
            hint or "<WG_ADMIN_PASSWORD_FILE>",
        )
    owner = environ.get("WG_STUDIO_OWNER_USERNAME", "")
    if ensure_studio_owner(owner, env_secret("WG_STUDIO_OWNER_PASSWORD", environ)):
        logger.warning(
            "Created the studio owner '%s' (/studio/). Read its password with: "
            "docker compose exec runtime cat %s",
            owner,
            environ.get("WG_STUDIO_OWNER_PASSWORD_FILE", "") or "<WG_STUDIO_OWNER_PASSWORD_FILE>",
        )
    elif studio_needs_setup():
        logger.warning(
            "The studio has no owner yet. Open /studio/setup/ and enter the setup code from: "
            "docker compose exec runtime cat %s",
            environ.get("WG_STUDIO_SETUP_CODE_FILE", "") or "<WG_STUDIO_SETUP_CODE_FILE>",
        )


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    execvp: Callable[[str, list[str]], object] = os.execvp,
    prepare_fn: Callable[[Mapping[str, str]], None] = prepare,
) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = list(sys.argv[1:] if argv is None else argv)
    env = os.environ if environ is None else environ
    command = args[0] if args else "serve"

    if command == "init-secrets":
        directory = env.get("WG_SECRETS_DIR", DEFAULT_SECRETS_DIR)
        created = ensure_secrets(directory)
        logger.info(
            "Secrets in %s: created %s", directory, ", ".join(created) if created else "none (all present)"
        )
        return 0
    if command == "serve":
        prepare_fn(env)
        cmd = gunicorn_argv(env)
        execvp(cmd[0], cmd)
        return 0
    if command in {"worker", "beat"}:
        cmd = celery_argv(command, env)
        execvp(cmd[0], cmd)
        return 0
    if command == "manage":
        from django.core.management import execute_from_command_line

        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "wg_runtime.settings")
        execute_from_command_line(["wg-runtime", *args[1:]])
        return 0
    print(f"Unknown command '{command}'. Use init-secrets, serve, worker, beat or manage.", file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
