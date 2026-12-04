# Release Checklist

[فارسی](RELEASE_CHECKLIST.fa.md)

Steps for cutting a release of the seven packages (`website-generator`,
`wg-contracts`, `wg-themes`, `wg-core`, `wg-commerce`, `wg-runtime`,
`wg-studio`). They always share one version number.

## Version and changelog

- [ ] Pick the version: one minor version per finished roadmap phase
      (`0.x.0`), a patch version (`0.x.y`) for fixes only.
- [ ] Bump every package to it in one commit with
      `python scripts/bump_version.py x.y.z`. It rewrites `version` in the
      root `pyproject.toml` and in `packages/*/pyproject.toml`, the exact
      pins between the packages (`wg-core==`, `wg-contracts==`, the root
      extras), `wg_studio.__version__`, the `website-generator==` pins in
      `.github/workflows/tests.yml`, the default of
      `.github/workflows/testpypi-trial.yml` and the README install example
      (`--check` lists the files first). `tests/test_ci_and_packaging.py`
      fails if the versions disagree.
- [ ] `rg -n "0\.OLD\.0" --glob '!CHANGELOG*.md'` finds nothing (replace
      `OLD` with the previous minor version).
- [ ] Move the `[Unreleased]` entries of `CHANGELOG.md` and
      `CHANGELOG.fa.md` under `## [x.y.z] - YYYY-MM-DD` (the same headings
      in both files).

## Checks

All of these run in CI (`tests.yml`, `pylint.yml`); run them locally
before tagging:

```bash
python scripts/install_editable.py
python -m pytest --cov --cov-report=term-missing:skip-covered --cov-report=xml
ruff check .
mypy
pylint --rcfile=.pylintrc --fail-under=8.0 --fail-on=E,F $(git ls-files '*.py')
python scripts/audit_dependencies.py
python scripts/compile_messages.py --check
python scripts/studio_messages.py --check
```

- [ ] Tests pass on Ubuntu and Windows with Python 3.12 and 3.14, and
      coverage stays at or above the floor in `[tool.coverage.report]`.
- [ ] The 1,000-post benchmark (`tests/test_build_benchmark.py`) passes.
- [ ] `docker compose config -q` passes, and `docker compose up -d --build`
      serves the site, `/admin/` and `/studio/`.

## Documentation

- [ ] Every chapter in `docs/en` has its translation in `docs/fa`, and
      every reference document (`CHANGELOG`, `CONTRIBUTING`,
      `ARCHITECTURE`, `docs/user`, `docs/developer`, `docs/api`,
      `docs/examples`) has its `.fa.md` twin; `tests/test_docs_parity.py`
      checks both.
- [ ] New settings are in the tables of `docs/en/docker.md`,
      `docs/en/studio.md` or `docs/en/configuration.md` and their Persian
      versions.

## Packages

- [ ] The `package-core` and `package-shop` CI jobs built the wheels and
      smoke-tested the `core`, `studio` and `shop` profiles
      (`scripts/smoke_install.py`) on Ubuntu and Windows.
- [ ] Optional: upload the wheels from the `wheels` artifact to TestPyPI by
      hand, then run the **TestPyPI trial install** workflow with the new
      version.

## Publishing (not set up yet)

Nothing publishes to the real PyPI yet, and there are no git tags or
GitHub Releases. When that is set up:

- [ ] Tag the release commit `vX.Y.Z` and push the tag.
- [ ] Create the GitHub Release from the changelog section.
- [ ] Upload the wheels to PyPI.
