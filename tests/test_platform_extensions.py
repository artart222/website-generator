import json
import logging
import tempfile
from pathlib import Path
from unittest.mock import Mock

import pytest
from core.config import Config
from core.extension_manager import ExtensionManager
from core.frontend_manager import BUILTIN_TARGET_BUILDERS, FrontendManager
from core.project import Project
from utils.fs_manager import FileSystemManager

from cli import cmd_init


def _write_markdown(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _supports_python_dir_creation() -> bool:
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            (Path(temp_dir) / "probe").mkdir(parents=True, exist_ok=True)
        return True
    except PermissionError:
        return False


def test_v2_config_loads_platform_sections():
    mock_fs = Mock()
    mock_fs.read_file.return_value = """
version: 2
content:
  collections:
    shop:
      path: ./source/shop
      type: product
"""

    config = Config(fs_manager=mock_fs)
    config.load(Path("config.yaml"))

    assert config.get("content.collections.shop.model") == "product"
    assert config.get("frontend.targets") == []


def test_removed_react_export_key_is_accepted_with_a_warning():
    mock_fs = Mock()
    mock_fs.read_file.return_value = """
version: 2
experimental:
  react:
    enabled: true
    collection: shop
    app_dir: ./react-app
"""

    config = Config(fs_manager=mock_fs)
    config.load(Path("config.yaml"))  # no error: old configs keep loading

    # The key is kept as written, but no React target is synthesized.
    assert config.get("experimental.react.collection") == "shop"
    assert config.get("frontend.targets") == []
    react_warnings = [w for w in config.warnings if "experimental.react" in w]
    assert len(react_warnings) == 1
    assert "removed" in react_warnings[0]
    assert "experimental.export_data" in react_warnings[0]
    assert "custom_framework_target" in react_warnings[0]


def test_disabled_removed_react_export_key_still_warns():
    mock_fs = Mock()
    mock_fs.read_file.return_value = """
version: 2
experimental:
  react:
    enabled: false
"""

    config = Config(fs_manager=mock_fs)
    config.load(Path("config.yaml"))

    assert any("experimental.react has been removed" in w for w in config.warnings)


def test_config_without_react_key_has_no_react_warning():
    mock_fs = Mock()
    mock_fs.read_file.return_value = """
version: 2
experimental:
  export_data:
    enabled: true
"""

    config = Config(fs_manager=mock_fs)
    config.load(Path("config.yaml"))

    assert "react" not in config.get("experimental")
    assert not any("react" in w.lower() for w in config.warnings)


def test_extension_manager_loads_builtin_commerce_extension():
    config = Config()
    config.settings["extensions"]["enabled"] = ["wg-commerce"]

    manager = ExtensionManager(config, FileSystemManager())
    manager.detect_and_load_extensions()

    assert manager.model_registry.get("product") is not None
    assert manager.runtime_adapter_registry.describe(
        "commerce.payment.ir.shaparak_like"
    )["checkout_flow"] == "redirect_with_callback"
    assert any("wg_commerce" in template_dir for template_dir in manager.get_template_dirs())


def test_project_build_outputs_platform_artifacts():
    if not _supports_python_dir_creation():
        pytest.skip("Current interpreter cannot create directories in this environment.")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        shop_dir = temp_path / "shop"
        pages_dir = temp_path / "pages"
        site_theme_dir = temp_path / "site-theme"
        site_theme_dir.mkdir(parents=True, exist_ok=True)

        _write_markdown(
            shop_dir / "sample-product.md",
            """---
title: Sample Product
sku: SKU-001
price: 490000
currency: IRR
type: product
layout: product
highlights:
  - First-class commerce layout
variants:
  - id: default
    label: Default option
    price: 490000
blocks:
  - type: rich_text
    content:
      title: Sample
      html: |
        <p>Sample product body.</p>
---

# Sample Product
""",
        )
        _write_markdown(
            pages_dir / "home.md",
            """---
title: Home
type: index
layout: document
---

# Home
""",
        )

        output_dir = temp_path / "output"
        data_dir = output_dir / "data"

        config = Config()
        config.settings["site"]["navigation"] = []
        config.settings["build"]["output_directory"] = str(output_dir)
        config.settings["theme"]["site_theme_dir"] = str(site_theme_dir)
        config.settings["extensions"]["enabled"] = ["wg-commerce"]
        config.settings["frontend"]["targets"] = [
            {
                "type": "static_islands_bundle",
                "name": "store-ui",
                "mount_base": "/assets/frontend",
            }
        ]
        config.settings["frontend"]["islands"] = [
            {"name": "checkout_button", "component": "commerce/checkout_button"}
        ]
        config.settings["runtime"]["targets"] = [
            {
                "name": "commerce-api",
                "type": "fastapi_service",
                "public_base_url": "https://api.example.com",
                "capabilities": ["checkout", "payment_callback", "order_status"],
            }
        ]
        config.settings["integrations"] = {
            "payments": {
                "default": "iran_gateway",
                "providers": {
                    "iran_gateway": {
                        "adapter": "commerce.payment.ir.shaparak_like",
                        "runtime_target": "commerce-api",
                        "currency": "IRR",
                        "callback_url": "https://api.example.com/payments/callback",
                    }
                },
            }
        }
        config.settings["experimental"]["export_data"]["enabled"] = True
        config.settings["experimental"]["export_data"]["output_dir"] = str(data_dir)
        config.settings["content"]["collections"] = {
            "shop": {
                "path": str(shop_dir),
                "type": "product",
                "model": "product",
                "route": {"prefix": "shop"},
                "layout": "document",
            },
            "pages": {
                "path": str(pages_dir),
                "type": "page",
                "model": "page",
                "route": {"prefix": ""},
                "layout": "document",
            },
        }

        project = Project(config, allow_output_outside_project=True)
        project.build()

        html_path = output_dir / "shop" / "sample-product" / "index.html"
        runtime_manifest_path = output_dir / "runtime" / "manifest.json"
        frontend_script_path = output_dir / "assets" / "frontend" / "wg-islands.js"
        page_json_path = data_dir / "shop" / "sample-product" / "page.json"

        assert html_path.exists()
        assert runtime_manifest_path.exists()
        assert frontend_script_path.exists()
        assert page_json_path.exists()

        html = html_path.read_text(encoding="utf-8")
        assert 'data-wg-component="commerce/checkout_button"' in html
        assert 'id="purchase-panel"' in html

        page_payload = json.loads(page_json_path.read_text(encoding="utf-8"))
        assert page_payload["model"] == "product"
        assert page_payload["model_data"]["currency"] == "IRR"
        assert page_payload["model_data"]["price"] == 490000.0

        runtime_manifest = json.loads(runtime_manifest_path.read_text(encoding="utf-8"))
        provider_cfg = runtime_manifest["integrations"]["payments"]["providers"]["iran_gateway"]
        assert provider_cfg["adapter"] == "commerce.payment.ir.shaparak_like"
        assert provider_cfg["adapter_metadata"]["kind"] == "payment_provider"


def test_runtime_manifest_is_deterministic_across_rebuilds():
    if not _supports_python_dir_creation():
        pytest.skip("Current interpreter cannot create directories in this environment.")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        shop_dir = temp_path / "shop"
        pages_dir = temp_path / "pages"
        site_theme_dir = temp_path / "site-theme"
        site_theme_dir.mkdir(parents=True, exist_ok=True)

        _write_markdown(
            shop_dir / "sample-product.md",
            """---
    title: Sample Product
    sku: SKU-001
    price: 490000
    currency: IRR
    type: product
    layout: product
    blocks:
      - type: rich_text
        content:
          title: Sample
          html: |
            <p>Sample product body.</p>
    ---

    # Sample Product
    """,
        )
        _write_markdown(
            pages_dir / "home.md",
            """---
    title: Home
    type: index
    layout: document
    ---

    # Home
    """,
        )

        output_dir = temp_path / "output"
        data_dir = output_dir / "data"

        config = Config()
        config.settings["site"]["navigation"] = []
        config.settings["build"]["output_directory"] = str(output_dir)
        config.settings["theme"]["site_theme_dir"] = str(site_theme_dir)
        config.settings["extensions"]["enabled"] = ["wg-commerce"]
        config.settings["frontend"]["targets"] = [
            {
                "type": "static_islands_bundle",
                "name": "store-ui",
                "mount_base": "/assets/frontend",
            }
        ]
        config.settings["frontend"]["islands"] = [
            {"name": "checkout_button", "component": "commerce/checkout_button"}
        ]
        config.settings["runtime"]["targets"] = [
            {
                "name": "commerce-api",
                "type": "fastapi_service",
                "public_base_url": "https://api.example.com",
                "capabilities": ["checkout", "payment_callback", "order_status"],
            }
        ]
        config.settings["integrations"] = {
            "payments": {
                "default": "iran_gateway",
                "providers": {
                    "iran_gateway": {
                        "adapter": "commerce.payment.ir.shaparak_like",
                        "runtime_target": "commerce-api",
                        "currency": "IRR",
                        "callback_url": "https://api.example.com/payments/callback",
                    }
                },
            }
        }
        config.settings["experimental"]["export_data"]["enabled"] = True
        config.settings["experimental"]["export_data"]["output_dir"] = str(data_dir)
        config.settings["content"]["collections"] = {
            "shop": {
                "path": str(shop_dir),
                "type": "product",
                "model": "product",
                "route": {"prefix": "shop"},
                "layout": "document",
            },
            "pages": {
                "path": str(pages_dir),
                "type": "page",
                "model": "page",
                "route": {"prefix": ""},
                "layout": "document",
            },
        }

        project = Project(config, allow_output_outside_project=True)
        project.build()
        first_manifest = (output_dir / "runtime" / "manifest.json").read_text(
            encoding="utf-8"
        )

        project.build()
        second_manifest = (output_dir / "runtime" / "manifest.json").read_text(
            encoding="utf-8"
        )

        assert first_manifest == second_manifest


def test_init_store_ir_payments_scaffolds_platform_project():
    if not _supports_python_dir_creation():
        pytest.skip("Current interpreter cannot create directories in this environment.")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        target = temp_path / "store"

        cmd_init(
            type(
                "Args",
                (),
                {"directory": str(target), "starter": "store-ir-payments"},
            )()
        )

        config_text = (target / "config.yaml").read_text(encoding="utf-8")
        assert "commerce.payment.ir.shaparak_like" in config_text
        assert "store-ui" in config_text
        assert (target / "source" / "shop" / "sample-product.md").exists()
        assert (target / "source" / "pages" / "order-status.md").exists()


def test_removed_spa_subtree_target_warns_and_is_skipped(caplog):
    assert "spa_subtree" not in BUILTIN_TARGET_BUILDERS
    assert {"static_islands_bundle", "custom_framework_target"} <= set(BUILTIN_TARGET_BUILDERS)

    config = Config()
    config.settings["frontend"]["targets"] = [
        {"type": "spa_subtree", "name": "react-section", "framework": "next_static_export"}
    ]
    extension_manager = Mock()
    extension_manager.frontend_target_registry.get.return_value = None
    manager = FrontendManager(config, FileSystemManager(), extension_manager)

    with caplog.at_level(logging.WARNING):
        built = manager.build_targets()

    assert built == []
    assert "spa_subtree" in caplog.text
    assert "custom_framework_target" in caplog.text
