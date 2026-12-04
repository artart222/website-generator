from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from utils.fs_manager import FileSystemManager

from .i18n import translator_from_config
from .l10n import (
    CURRENCY_LABELS,
    GREGORIAN_MONTHS_EN,
    GREGORIAN_MONTHS_FA,
    JALALI_MONTHS_EN,
    JALALI_MONTHS_FA,
    locale_settings_from_config,
)
from .output_guard import check_subdirectory
from .urls import base_path_from_config

FrontendTargetBuilder = Callable[..., dict[str, Any]]


def islands_settings(config) -> dict[str, Any]:
    """Settings the islands script needs: base path and number/money format."""
    settings = locale_settings_from_config(config)
    language = "fa" if settings.language.split("-")[0].lower() == "fa" else "en"
    nu = "arabext" if settings.digits == "persian" else "latn"
    return {
        "basePath": base_path_from_config(config),
        "language": settings.language,
        "direction": settings.direction,
        "numberLocale": f"{settings.locale}-u-nu-{nu}",
        # Dates as core.l10n.format_date writes them: "day month year" in the
        # site's calendar (Jalali on Persian sites) and digits.
        "calendar": settings.calendar,
        "digits": settings.digits,
        "monthNames": (
            (JALALI_MONTHS_FA if language == "fa" else JALALI_MONTHS_EN)
            if settings.calendar == "jalali"
            else (GREGORIAN_MONTHS_FA if language == "fa" else GREGORIAN_MONTHS_EN)
        ),
        "currencyDisplay": settings.currency_display,
        "currencyLabels": {key: labels[language] for key, labels in CURRENCY_LABELS.items()},
        "messages": translator_from_config(config).messages("islands."),
    }


def wrap_island_scripts(scripts: list[str]) -> str:
    """Extension island scripts, each in its own scope with the ``wg`` API."""
    return "".join(
        "  (function (wg) {\n" + script.rstrip() + "\n  })(wgIslands);\n" for script in scripts
    )


def build_static_islands_bundle(
    *,
    target: dict[str, Any],
    config,
    fs_manager: FileSystemManager,
    output_dir: Path,
    logger: logging.Logger,
    runtime_public_config: dict[str, Any],
    island_scripts: list[str] | None = None,
) -> dict[str, Any]:
    mount_base = str(target.get("mount_base", "/assets/frontend")).rstrip("/")
    asset_dir = output_dir / mount_base.lstrip("/")
    fs_manager.create_directory(asset_dir)

    target_name = str(target.get("name", "frontend"))
    manifest_filename = str(target.get("manifest_filename", f"{target_name}.manifest.json"))
    manifest_path = asset_dir / manifest_filename

    frontend_cfg = config.get("frontend", {})
    islands = frontend_cfg.get("islands", []) if isinstance(frontend_cfg, dict) else []
    manifest = {
        "target": target_name,
        "type": "static_islands_bundle",
        "mount_base": mount_base,
        "islands": islands if isinstance(islands, list) else [],
        "runtime": runtime_public_config,
    }
    fs_manager.write_file(
        manifest_path,
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
    )

    bootstrap_js_path = asset_dir / "wg-islands.js"
    bootstrap_script = """(function () {
  var WG_SETTINGS = __WG_SETTINGS__;
  var WG_BASE_PATH = WG_SETTINGS.basePath || '';
  var WG_MESSAGES = WG_SETTINGS.messages || {};

  // UI strings come from the core/theme/site translation catalogs
  // (keys "islands.*"); the English fallback keeps old bundles working.
  function t(key, fallback) {
    return WG_MESSAGES[key] || fallback;
  }
  var runtimeConfigPromise = null;

  function toProps(element) {
    var props = {};
    Object.keys(element.dataset).forEach(function (key) {
      if (!key.startsWith('wg')) {
        props[key] = element.dataset[key];
      }
    });
    return props;
  }

  function resolveUrl(path) {
    if (!path) {
      return '';
    }
    if (/^https?:\\/\\//i.test(path)) {
      return path;
    }
    return new URL(path, window.location.origin).toString();
  }

  function formatNumber(value) {
    var number = Number(value || 0);
    if (!Number.isFinite(number)) {
      return String(value || '');
    }
    try {
      return new Intl.NumberFormat(WG_SETTINGS.numberLocale, {
        maximumFractionDigits: 0
      }).format(number);
    } catch (error) {
      return String(number);
    }
  }

  function localizeDigits(text) {
    if (WG_SETTINGS.digits !== 'persian') {
      return String(text);
    }
    return String(text).replace(/[0-9]/g, function (digit) {
      return '۰۱۲۳۴۵۶۷۸۹'.charAt(Number(digit));
    });
  }

  // Mirrors core.l10n.gregorian_to_jalali.
  function gregorianToJalali(gy, gm, gd) {
    var monthDays = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
    var gy2 = gm > 2 ? gy + 1 : gy;
    var days = 355666 + 365 * gy + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100) +
      Math.floor((gy2 + 399) / 400) + gd + monthDays[gm - 1];
    var jy = -1595 + 33 * Math.floor(days / 12053);
    days %= 12053;
    jy += 4 * Math.floor(days / 1461);
    days %= 1461;
    if (days > 365) {
      jy += Math.floor((days - 1) / 365);
      days = (days - 1) % 365;
    }
    if (days < 186) {
      return [jy, 1 + Math.floor(days / 31), 1 + (days % 31)];
    }
    return [jy, 7 + Math.floor((days - 186) / 30), 1 + ((days - 186) % 30)];
  }

  // "day month year" (Jalali with Persian digits on Persian sites), in the
  // visitor's time zone; withTime adds HH:MM. Mirrors core.l10n.format_date.
  function formatDate(value, withTime) {
    var date = value instanceof Date ? value : new Date(value);
    if (!value || isNaN(date.getTime())) {
      return String(value || '');
    }
    var parts = [date.getFullYear(), date.getMonth() + 1, date.getDate()];
    if (WG_SETTINGS.calendar === 'jalali') {
      parts = gregorianToJalali(parts[0], parts[1], parts[2]);
    }
    var months = WG_SETTINGS.monthNames || [];
    var text = parts[2] + ' ' + (months[parts[1] - 1] || parts[1]) + ' ' + parts[0];
    if (withTime) {
      var clock = ('0' + date.getHours()).slice(-2) + ':' + ('0' + date.getMinutes()).slice(-2);
      text += (WG_SETTINGS.language.split('-')[0] === 'fa' ? '، ' : ', ') + clock;
    }
    return localizeDigits(text);
  }

  // Mirrors core.l10n.format_money: IRR amounts are shown in rial on
  // Persian sites (default currency_display: rial). Toman is opt-in.
  function formatMoney(value, currency) {
    var number = Number(value || 0);
    if (!Number.isFinite(number)) {
      return String(value || '');
    }
    var code = String(currency || '').toUpperCase();
    var display = WG_SETTINGS.currencyDisplay;
    if ((code === 'IRR' || code === 'IRT') && (display === 'toman' || display === 'rial')) {
      if (code === 'IRR' && display === 'toman') {
        number = number / 10;
      } else if (code === 'IRT' && display === 'rial') {
        number = number * 10;
      }
      return formatNumber(number) + ' ' + (WG_SETTINGS.currencyLabels[display] || display);
    }
    var amount = formatNumber(number);
    if (!code) {
      return amount;
    }
    return WG_SETTINGS.direction === 'rtl' ? amount + ' ' + code : code + ' ' + amount;
  }

  function getRuntimeConfig() {
    if (!runtimeConfigPromise) {
      runtimeConfigPromise = fetch(WG_BASE_PATH + '/runtime/public-config.json', {
        credentials: 'same-origin'
      }).then(function (response) {
        if (!response.ok) {
          throw new Error(t('runtime_config_failed', 'Unable to load runtime config'));
        }
        return response.json();
      }).catch(function () {
        return { targets: [], integrations: {} };
      });
    }
    return runtimeConfigPromise;
  }

  function findRuntimeTarget(config, targetName) {
    var targets = Array.isArray(config.targets) ? config.targets : [];
    if (targetName) {
      for (var index = 0; index < targets.length; index += 1) {
        if (targets[index] && targets[index].name === targetName) {
          return targets[index];
        }
      }
    }
    return targets.length ? targets[0] : null;
  }

  // Extensions add island components with wg.register(name, mount) and
  // page setup with wg.onReady(fn); see the islands/*.js of an extension.
  var components = {};
  var readyCallbacks = [];
  var wgIslands = {
    settings: WG_SETTINGS,
    basePath: WG_BASE_PATH,
    t: t,
    toProps: toProps,
    resolveUrl: resolveUrl,
    formatNumber: formatNumber,
    formatMoney: formatMoney,
    formatDate: formatDate,
    localizeDigits: localizeDigits,
    getRuntimeConfig: getRuntimeConfig,
    findRuntimeTarget: findRuntimeTarget,
    register: function (name, mount) {
      components[name] = mount;
    },
    onReady: function (callback) {
      readyCallbacks.push(callback);
    }
  };
  wgIslands.components = components;
  window.wgIslands = wgIslands;

  function mountIsland(element) {
    if (element.dataset.wgIslandMounted === 'true') {
      return;
    }
    var detail = {
      component: element.dataset.wgComponent || '',
      target: element.dataset.wgTarget || '',
      props: toProps(element)
    };
    element.dataset.wgIslandMounted = 'true';
    var mount = components[detail.component];
    if (mount) {
      mount(element);
    }
    element.dispatchEvent(new CustomEvent('wg:island-mount', {
      bubbles: true,
      detail: detail
    }));
  }

__WG_EXTENSION_ISLANDS__
  document.addEventListener('DOMContentLoaded', function () {
    readyCallbacks.forEach(function (callback) {
      callback();
    });
    document.querySelectorAll('[data-wg-island]').forEach(mountIsland);
  });
})();"""
    bootstrap_script = bootstrap_script.replace(
        "__WG_EXTENSION_ISLANDS__\n", wrap_island_scripts(island_scripts or [])
    )
    bootstrap_script = bootstrap_script.replace(
        "__WG_SETTINGS__", json.dumps(islands_settings(config), ensure_ascii=False, sort_keys=True)
    )
    fs_manager.write_file(bootstrap_js_path, bootstrap_script)

    return {
        "name": target_name,
        "type": "static_islands_bundle",
        "mount_base": mount_base,
        "manifest_path": f"{mount_base}/{manifest_filename}",
        "bootstrap_script": f"{mount_base}/wg-islands.js",
    }


def build_spa_subtree(
    *,
    target: dict[str, Any],
    config,
    fs_manager: FileSystemManager,
    output_dir: Path,
    logger: logging.Logger,
    runtime_public_config: dict[str, Any],
) -> dict[str, Any]:
    framework = str(target.get("framework", "next_static_export"))
    app_dir = Path(target.get("app_dir", "./react-app"))
    export_subdir = str(target.get("export_subdir") or target.get("name") or "app").strip("/\\")
    dest_dir = check_subdirectory(output_dir, export_subdir)

    export_data = config.get("experimental.export_data", {})
    if not isinstance(export_data, dict):
        export_data = {}
    data_dir = Path(export_data.get("output_dir", "./output/data"))

    if framework == "next_static_export":
        if not app_dir.exists():
            raise FileNotFoundError(f"Frontend app directory not found: {app_dir}")

        public_data_dir = app_dir / "public" / "data"
        if data_dir.exists():
            if public_data_dir.exists():
                shutil.rmtree(public_data_dir)
            fs_manager.copy_directory(data_dir, public_data_dir, exist_ok=True)

        if not target.get("skip_build", False):
            npm = shutil.which("npm")
            if npm is None:
                raise RuntimeError("npm not found. Please install Node.js.")

            env = os.environ.copy()
            env["NEXT_PUBLIC_BASE_PATH"] = str(target.get("base_path", f"/{export_subdir}"))
            env["NEXT_PUBLIC_ASSET_PREFIX"] = str(
                target.get("asset_prefix", target.get("base_path", f"/{export_subdir}"))
            )
            env["NEXT_PUBLIC_COLLECTION"] = str(target.get("collection", ""))
            env["NEXT_PUBLIC_DATA_URL"] = str(target.get("data_url", "/data"))
            env["NEXT_PUBLIC_RUNTIME_CONFIG"] = json.dumps(runtime_public_config)
            subprocess.run([npm, "run", "build"], cwd=str(app_dir), env=env, check=True)

        export_dir = app_dir / "out"
        if not export_dir.exists():
            raise FileNotFoundError(f"Frontend export directory not found: {export_dir}")
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        fs_manager.copy_directory(export_dir, dest_dir, exist_ok=True)

    return {
        "name": str(target.get("name", export_subdir)),
        "type": "spa_subtree",
        "framework": framework,
        "output_subdir": export_subdir,
    }


def build_custom_framework_target(
    *,
    target: dict[str, Any],
    config,
    fs_manager: FileSystemManager,
    output_dir: Path,
    logger: logging.Logger,
    runtime_public_config: dict[str, Any],
) -> dict[str, Any]:
    target_name = str(target.get("name", "custom-framework"))
    # Path("") is truthy and means the current directory, so an unset
    # source_dir used to copy the whole project into the output.
    source_value = str(target.get("source_dir") or "").strip()
    export_subdir = str(target.get("export_subdir", target_name)).strip("/\\")
    dest_dir = check_subdirectory(output_dir, export_subdir)

    if not source_value:
        logger.warning(
            "Frontend target '%s' has no source_dir; nothing to copy.", target_name
        )
    source_dir = Path(source_value) if source_value else None
    if source_dir is not None and source_dir.exists():
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        fs_manager.copy_directory(source_dir, dest_dir, exist_ok=True)

    return {
        "name": target_name,
        "type": "custom_framework_target",
        "output_subdir": export_subdir,
    }


BUILTIN_TARGET_BUILDERS: dict[str, FrontendTargetBuilder] = {
    "static_islands_bundle": build_static_islands_bundle,
    "spa_subtree": build_spa_subtree,
    "custom_framework_target": build_custom_framework_target,
}


class FrontendManager:
    """Builds frontend targets and exposes frontend context to templates."""

    def __init__(self, config, fs_manager: FileSystemManager, extension_manager) -> None:
        self.logger = logging.getLogger(__name__)
        self.config = config
        self.fs_manager = fs_manager
        self.extension_manager = extension_manager
        self.built_targets: list[dict[str, Any]] = []

    def build_targets(self, runtime_public_config: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        frontend_cfg = self.config.get("frontend", {})
        if not isinstance(frontend_cfg, dict):
            frontend_cfg = {}

        targets = frontend_cfg.get("targets", [])
        if not isinstance(targets, list):
            targets = []

        output_dir = Path(
            self.config.get("build.output_directory", self.config.get("output_directory"))
        )
        runtime_public_config = runtime_public_config or {}
        self.built_targets = []

        for raw_target in targets:
            if not isinstance(raw_target, dict):
                continue

            target_type = str(raw_target.get("type", "")).strip()
            if not target_type:
                continue

            builder = self.extension_manager.frontend_target_registry.get(target_type)
            if builder is None:
                builder = BUILTIN_TARGET_BUILDERS.get(target_type)
            if builder is None:
                self.logger.warning("Unknown frontend target type: %s", target_type)
                continue

            extra: dict[str, Any] = {}
            if builder is build_static_islands_bundle:
                extra["island_scripts"] = self.island_scripts()
            result = builder(
                **extra,
                target=raw_target,
                config=self.config,
                fs_manager=self.fs_manager,
                output_dir=output_dir,
                logger=self.logger,
                runtime_public_config=runtime_public_config,
            )
            self.built_targets.append(result)

        return self.built_targets

    def island_scripts(self) -> list[str]:
        """The ``islands/*.js`` of every enabled extension, in load order."""
        getter = getattr(self.extension_manager, "get_island_scripts", None)
        paths: list[Path] = list(getter()) if callable(getter) else []
        return [Path(path).read_text(encoding="utf-8") for path in paths]

    def get_context(self) -> dict[str, Any]:
        frontend_cfg = self.config.get("frontend", {})
        if not isinstance(frontend_cfg, dict):
            frontend_cfg = {}
        configured_targets = frontend_cfg.get("targets", [])
        if not isinstance(configured_targets, list):
            configured_targets = []
        static_target = next(
            (
                target
                for target in configured_targets
                if isinstance(target, dict) and target.get("type") == "static_islands_bundle"
            ),
            None,
        )
        has_static_bundle = any(
            isinstance(target, dict) and target.get("type") == "static_islands_bundle"
            for target in configured_targets
        ) or any(target.get("type") == "static_islands_bundle" for target in self.built_targets)
        bootstrap_script = "/assets/frontend/wg-islands.js"
        if isinstance(static_target, dict):
            bootstrap_script = str(static_target.get("mount_base", "/assets/frontend")).rstrip("/") + "/wg-islands.js"
        return {
            "frontend": {
                "targets": json.loads(json.dumps(self.built_targets or configured_targets)),
                "islands": json.loads(json.dumps(frontend_cfg.get("islands", [])))
                if isinstance(frontend_cfg.get("islands", []), list)
                else [],
                "bootstrap_script": bootstrap_script if has_static_bundle else "",
            }
        }
