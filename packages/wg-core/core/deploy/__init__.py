"""Publishing a built site: ``wg deploy`` and the Python API the panel uses.

    from core.deploy import deploy, list_targets

    result = deploy(config, "pages")           # builds, then publishes
    result.ok, result.url, result.as_dict()

Adapters: ``same_server`` (copy into a web root and reload the web server),
``github_pages`` and ``cloudflare_pages`` (wrangler or git). Extensions can add
more with :func:`register_deploy_adapter`. Secrets only ever come from
environment variables and are redacted from commands, logs and results.
"""

from .api import (
    available_adapters,
    deploy,
    list_targets,
    register_deploy_adapter,
    resolve_target,
)
from .base import (
    CommandResult,
    CommandRunner,
    DeployAdapter,
    DeployContext,
    DeployError,
    DeployResult,
    subprocess_runner,
)

__all__ = [
    "CommandResult",
    "CommandRunner",
    "DeployAdapter",
    "DeployContext",
    "DeployError",
    "DeployResult",
    "available_adapters",
    "deploy",
    "list_targets",
    "register_deploy_adapter",
    "resolve_target",
    "subprocess_runner",
]
