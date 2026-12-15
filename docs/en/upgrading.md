# Upgrading & deprecation policy

[فارسی](../fa/upgrading.md)

This page describes how website-generator handles versions, deprecated
settings and breaking changes today. It only states what the project does
now; where no rule has been set yet, it says so.

## Versions before 1.0

The project uses [Semantic Versioning](https://semver.org/). Before 1.0,
minor versions may break compatibility, as the
[changelog](../../CHANGELOG.md) says in its introduction. Read the changelog
before you upgrade to a new minor version.

## Deprecated settings

Deprecated settings keep working for now and print a warning when the
config is loaded. For example:

- `version: 1` configs: "Config version 1 is deprecated. Please migrate to
  version 2 for new projects." New sites should use `version: 2`; the
  [Migration Guide](../user/MIGRATION_GUIDE.md) shows how.
- The top-level `plugins:` list still works; move the names into
  `extensions.enabled`.
- `runtime.targets[].type: fastapi_service`: "use 'django_service' instead."
- A collection's `url_prefix` is renamed to `route.prefix` with a warning.

A setting that has been removed is ignored with a warning that names the
replacement. `experimental.react` is ignored with a warning, and a
`frontend.targets` entry of type `spa_subtree` is skipped with a warning;
both point to the JSON export (`experimental.export_data`) and a
`custom_framework_target` entry.

## Breaking changes in the changelog

Breaking changes are marked in the changelog text. Some entries start with
**Breaking:**, and a release that contains breaking changes says so at the
top of its section (for example 0.3.0) and may add "Upgrade notes". The
[Migration Guide](../user/MIGRATION_GUIDE.md) collects the config changes.

## What is not promised yet

The project has not set a fixed period during which a deprecated setting
keeps working, or a rule for when deprecation warnings appear. The intent is
to warn first and remove later, and to describe every removal in the
changelog. If you rely on a deprecated setting, move to its replacement.
