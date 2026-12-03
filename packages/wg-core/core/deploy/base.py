"""Deploy adapter contract, command runner and result type.

Adapters never store secrets. Credentials come from the environment of the
process that runs the deploy (``CLOUDFLARE_API_TOKEN``, a git credential
helper, an SSH key, or a token variable *named* in the config) and are
redacted from every command line, log line and result.
"""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger("core.deploy")


class DeployError(RuntimeError):
    """A deploy could not be configured or did not complete."""


@dataclass
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CommandRunner(Protocol):
    def __call__(
        self,
        args: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> CommandResult: ...


def subprocess_runner(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> CommandResult:
    """Run a command without a shell and capture its output."""
    completed = subprocess.run(
        list(args),
        cwd=str(cwd) if cwd else None,
        env=dict(env) if env is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return CommandResult(completed.returncode, completed.stdout or "", completed.stderr or "")


@dataclass
class DeployResult:
    """What a deploy did; safe to show in the CLI or return from the panel API."""

    target: str
    adapter: str
    ok: bool
    url: str = ""
    message: str = ""
    dry_run: bool = False
    commands: list[list[str]] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class Redactor:
    """Replaces secret values with ``***`` in text and command lines."""

    def __init__(self, secrets: Sequence[str] = ()) -> None:
        self.secrets = [s for s in secrets if s and len(s) >= 4]

    def add(self, secret: str | None) -> None:
        if secret and len(secret) >= 4:
            self.secrets.append(secret)

    def text(self, value: str) -> str:
        for secret in self.secrets:
            value = value.replace(secret, "***")
        return value

    def command(self, args: Sequence[str]) -> list[str]:
        return [self.text(str(arg)) for arg in args]


class DeployContext:
    """Everything an adapter needs, injected so tests can use fakes."""

    def __init__(
        self,
        *,
        config: Any,
        target_name: str,
        target: Mapping[str, Any],
        output_dir: Path,
        project_root: Path,
        runner: CommandRunner = subprocess_runner,
        env: Mapping[str, str] | None = None,
        dry_run: bool = False,
    ) -> None:
        self.config = config
        self.target_name = target_name
        self.target = dict(target)
        self.output_dir = output_dir
        self.project_root = project_root
        self.runner = runner
        self.env = dict(os.environ if env is None else env)
        self.dry_run = dry_run
        self.redactor = Redactor()
        self.commands: list[list[str]] = []
        # Values adapters look up once per deploy (e.g. the origin URL).
        self.cache: dict[str, Any] = {}

    def setting(self, key: str, default: Any = None) -> Any:
        value = self.target.get(key, default)
        return default if value is None else value

    def secret_from_env(self, variable: str, *, required: bool = True) -> str | None:
        """Read a secret from the environment by *name*; it is redacted from then on."""
        value = self.env.get(variable)
        if not value:
            if required:
                raise DeployError(
                    f"Deploy target '{self.target_name}' needs the {variable} environment "
                    "variable. Set it in the shell or CI secret store; it is never read "
                    "from config.yaml."
                )
            return None
        self.redactor.add(value)
        return value

    def run(
        self,
        args: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        check: bool = True,
        always: bool = False,
    ) -> CommandResult:
        """Run (or, in a dry run, record) a command; secrets are redacted in the record.

        ``always`` runs the command even in a dry run (read-only lookups).
        """
        shown = self.redactor.command(args)
        self.commands.append(shown)
        if self.dry_run and not always:
            logger.info("[dry run] %s", " ".join(shown))
            return CommandResult(0)
        logger.info("$ %s", " ".join(shown))
        result = self.runner(list(args), cwd=cwd, env=env if env is not None else self.env)
        if check and result.returncode != 0:
            output = self.redactor.text((result.stderr or result.stdout or "").strip())
            raise DeployError(f"Command failed ({result.returncode}): {' '.join(shown)}\n{output}")
        return result


class DeployAdapter:
    """Base class: ``deploy`` publishes ``ctx.output_dir`` and returns a result."""

    name = ""

    def validate(self, ctx: DeployContext) -> None:
        return None

    def deploy(self, ctx: DeployContext) -> DeployResult:
        raise NotImplementedError
