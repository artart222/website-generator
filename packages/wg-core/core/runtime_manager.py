from __future__ import annotations

import json
import logging
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin

from utils.fs_manager import FileSystemManager
from wg_contracts.ports import CatalogSourcePort

from .catalog_source import HttpCatalogSource
from .errors import IntegrationError
from .urls import base_path_from_config, with_base_path


def _default_catalog_source_factory(url: str) -> CatalogSourcePort:
    return HttpCatalogSource(url, timeout=30)


# Keys safe to publish in runtime/public-config.json (allowlist, not denylist).
_PUBLIC_PROVIDER_KEYS = frozenset(
    {
        "adapter",
        "runtime_target",
        "currency",
        "callback_url",
        "gateway_url",
        "destination",
        "flat_rate",
        "supported_currencies",
    }
)


class RuntimeManager:
    """Serializes runtime target configuration into public build artifacts."""

    def __init__(
        self,
        config,
        fs_manager: FileSystemManager,
        extension_manager,
        *,
        strict: bool = True,
        catalog_source_factory: Callable[[str], CatalogSourcePort] | None = None,
    ) -> None:
        self.logger = logging.getLogger(__name__)
        self.config = config
        self.fs_manager = fs_manager
        self.extension_manager = extension_manager
        self.strict = strict
        self.catalog_source_factory = (
            catalog_source_factory or _default_catalog_source_factory
        )
        self.public_manifest: dict[str, Any] = {"targets": [], "integrations": {}}

    def build_public_config(self) -> dict[str, Any]:
        runtime_cfg = self.config.get("runtime", {})
        integrations_cfg = self.config.get("integrations", {})
        targets = runtime_cfg.get("targets", []) if isinstance(runtime_cfg, dict) else []
        if not isinstance(targets, list):
            targets = []

        public_targets: list[dict[str, Any]] = []
        for raw_target in targets:
            if not isinstance(raw_target, dict):
                continue
            public_target = {
                "name": str(raw_target.get("name", "")),
                "type": str(raw_target.get("type", "")),
                "public_base_url": str(raw_target.get("public_base_url", "")),
                "capabilities": deepcopy(raw_target.get("capabilities", []))
                if isinstance(raw_target.get("capabilities", []), list)
                else [],
            }
            public_targets.append(public_target)

        public_integrations = self._build_public_integrations(
            integrations_cfg if isinstance(integrations_cfg, dict) else {}
        )

        self.public_manifest = {
            "targets": public_targets,
            "integrations": public_integrations,
        }
        return self.public_manifest

    def _build_public_integrations(self, integrations_cfg: dict[str, Any]) -> dict[str, Any]:
        """Publish only allowlisted provider fields (never copy secrets by omission)."""
        public: dict[str, Any] = {}
        for domain, domain_cfg in integrations_cfg.items():
            if not isinstance(domain_cfg, dict):
                continue
            public_domain: dict[str, Any] = {}
            if "default" in domain_cfg:
                public_domain["default"] = domain_cfg["default"]
            providers = domain_cfg.get("providers", {})
            if not isinstance(providers, dict):
                public[domain] = public_domain
                continue
            public_providers: dict[str, Any] = {}
            for provider_name, provider_cfg in providers.items():
                if not isinstance(provider_cfg, dict):
                    continue
                public_provider = {
                    key: deepcopy(provider_cfg[key])
                    for key in _PUBLIC_PROVIDER_KEYS
                    if key in provider_cfg
                }
                adapter_name = str(provider_cfg.get("adapter", "")).strip()
                if adapter_name:
                    adapter_metadata = self.extension_manager.runtime_adapter_registry.describe(
                        adapter_name
                    )
                    if adapter_metadata:
                        public_provider["adapter_metadata"] = deepcopy(adapter_metadata)
                public_providers[str(provider_name)] = public_provider
            public_domain["providers"] = public_providers
            public[str(domain)] = public_domain
        return public

    def fetch_catalog_snapshot(self) -> tuple[dict[str, Any] | None, Path | None]:
        runtime_cfg = self.config.get("runtime", {})
        if not isinstance(runtime_cfg, dict):
            return None, None

        snapshot_cfg = runtime_cfg.get("catalog_snapshot", {})
        if not isinstance(snapshot_cfg, dict) or not snapshot_cfg.get("enabled", False):
            return None, None

        targets = runtime_cfg.get("targets", [])
        if not isinstance(targets, list):
            targets = []

        target_name = str(snapshot_cfg.get("target", "")).strip()
        target = None
        if target_name:
            for raw_target in targets:
                if isinstance(raw_target, dict) and str(raw_target.get("name", "")).strip() == target_name:
                    target = raw_target
                    break
        if target is None and targets:
            first_target = targets[0]
            if isinstance(first_target, dict):
                target = first_target

        if not isinstance(target, dict):
            return None, None

        public_base_url = str(target.get("public_base_url", "")).strip()
        if not public_base_url:
            return None, None

        url_path = str(snapshot_cfg.get("url_path", "/catalog/snapshot")).strip()
        if not url_path.startswith("/"):
            url_path = "/" + url_path

        snapshot_url = urljoin(public_base_url.rstrip("/") + "/", url_path.lstrip("/"))
        catalog_source = self.catalog_source_factory(snapshot_url)

        try:
            snapshot_data = catalog_source.fetch_snapshot()
        except (HTTPError, URLError, ValueError, json.JSONDecodeError, OSError) as exc:
            message = (
                f"Failed to fetch runtime catalog snapshot from '{snapshot_url}': {exc}"
            )
            if self.strict:
                raise IntegrationError(message) from exc
            self.logger.warning("%s (continuing in lenient mode)", message)
            return None, None

        if snapshot_data is None:
            return None, None

        output_dir = Path(snapshot_cfg.get("output_dir", "./output/data/runtime"))
        self.fs_manager.create_directory(output_dir)
        output_path = output_dir / "catalog.json"
        self.fs_manager.write_file(
            output_path,
            json.dumps(snapshot_data, ensure_ascii=False, indent=2, sort_keys=True),
        )
        return snapshot_data, output_path

    def get_context(self) -> dict[str, Any]:
        """Template context for the runtime. Pure: writes nothing.

        ``runtime/manifest.json`` is written once per build by
        :meth:`emit_manifest`, not once per rendered page.
        """
        configured_targets = self.config.get("runtime.targets", [])
        if not isinstance(configured_targets, list):
            configured_targets = []
        public_manifest = self.build_public_config()
        has_targets = bool(public_manifest.get("targets")) or bool(configured_targets)
        return {
            "runtime": {
                "targets": deepcopy(
                    public_manifest.get("targets", [])
                    or configured_targets
                ),
                "manifest_url": with_base_path(
                    "/runtime/manifest.json", base_path_from_config(self.config)
                )
                if has_targets
                else "",
            }
        }

    def emit_manifest(self) -> dict[str, Any]:
        """Write ``runtime/manifest.json`` and ``public-config.json`` (once per build)."""
        public_manifest = self.build_public_config()
        output_dir = Path(
            self.config.get("build.output_directory", self.config.get("output_directory"))
        )
        runtime_output_dir = output_dir / "runtime"
        self.fs_manager.create_directory(runtime_output_dir)
        manifest_json = json.dumps(
            public_manifest,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        self.fs_manager.write_file(runtime_output_dir / "manifest.json", manifest_json)
        self.fs_manager.write_file(runtime_output_dir / "public-config.json", manifest_json)
        return self.get_context()
