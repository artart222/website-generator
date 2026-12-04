# Core Config Module

[فارسی](core-config.fa.md)

## Language settings

`site.language` (default `en`) drives `site.direction`, `site.locale`,
`site.digits`, `site.calendar` and `site.currency_display`; each defaults to
`auto` and is resolved by `core.l10n.locale_settings_from_config`
(`fa` -> `rtl`, `fa-IR`, `persian`, `jalali`, `rial`; other right-to-left
languages such as `ar` and `he` -> `rtl`; anything else -> `ltr`,
`latin`, `gregorian`, `code`; `locale` is `en-US` for `en`, else the language).
`content.slug_style` (`auto`, `unicode`, `ascii`) controls `core.l10n.make_slug`.

## Overview

The `core/config.py` module defines the `Config` class, responsible for loading, validating, and providing access to project configuration settings. It uses a single nested v2 mapping (`config.settings`), read with dotted `config.get(...)`.

The Config class uses YAML files for configuration, provides dotted-notation access to nested settings, and includes comprehensive defaults for all features.

## Architecture

Configuration is loaded from `config.yaml` and merged with defaults. The class provides:

- Dotted access: `config.get("site.name")`
- Project root: `config.project_root` (the config file's folder); relative paths in the file are relative to it
- `config.resolve_path(value)` resolves a project-relative path
- Fail-loud loading: missing files and invalid YAML raise `ConfigError`

## Key Classes

### Config

Configuration management class.

#### Attributes

- `settings: dict[str, Any]` - Nested configuration dictionary (single source of truth)
- `config_path: Path | None` - The loaded file
- `project_root: Path` - Folder of the config file (the working directory before `load`)
- `fs_manager: FileSystemPort` - File system operations

#### Key Methods

- `__init__(fs_manager: FileSystemPort | None = None)` - Initializes with defaults
- `load(filepath: str | Path)` - Loads YAML config; when the working directory is not the config folder, relative paths are anchored to the config folder
- `get(key: str, default: Any = None) -> Any` - Dotted-notation access

## Configuration Structure

Nested v2 sections:

- `site`: Site metadata and navigation; `site.base_path` (e.g. `/repo`) serves the site under a sub-path, defaulting to the path of `site.base_url`
- `content`: Collections, models, source directories
- `theme`: Theme settings and overrides
- `build`: Output, templates, engines, `strict`, `incremental`
- `extensions`: Extension packages
- `frontend`: Frontend targets
- `runtime`: Runtime integration
- `integrations`: Payment/notification/shipping providers
- `plugins`: Deprecated plugin list (use `extensions.enabled`)
- `experimental`: React, Tailwind, data export

## Validation

- Root `version` should be `2`
- Invalid YAML or missing config file raises `ConfigError`
- `build.strict` defaults to `true` (use CLI `--lenient` to relax plugin/runtime errors)

## Usage Examples

```python
from core.config import Config

config = Config()
config.load("config.yaml")
print(config.get("site.name"))
print(config.get("build.output_directory"))
```
