# Contributing to Website Generator

[فارسی](CONTRIBUTING.fa.md)

Thank you for wanting to help. Small fixes, docs, translations and tests are
as welcome as new features. If this is your first contribution, look for
issues labelled
[good first issue](https://github.com/artart222/website-generator/labels/good%20first%20issue)
and say in the issue that you are taking it, so two people don't do the same
work. Questions are fine in the issue before you start.

## Ways to Contribute

- **Bug reports and feature requests:** open an issue with the form that
  fits. Please search first.
- **Code, tests and docs:** open a pull request.
- **Security problems:** do not open a public issue. Use the repository's
  **Security** tab > **Report a vulnerability** (see [SECURITY.md](SECURITY.md)).

## Development setup

You need Python 3.12 or newer (CI runs 3.12 and 3.14) and Git.

1. Fork and clone the repository.
2. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Activate: source .venv/bin/activate  (Windows: .venv\Scripts\Activate.ps1)
   ```
3. Install the packages in editable mode, in dependency order, together with
   the development tools:
   ```bash
   python scripts/install_editable.py
   ```
4. Try it:
   ```bash
   wg --help
   ```

The code lives in `packages/` (`wg-core` is the generator; `wg-themes`,
`wg-contracts`, and the optional `wg-commerce`, `wg-runtime` and `wg-studio`),
the CLI is `cli.py`, and tests are in `tests/`. `ARCHITECTURE.md` explains how
they fit together. `tests/site_factory.py` builds small throwaway sites and is
the easiest way to write an end-to-end test.

## Run the checks CI runs

Run these from the repository root before you push. CI runs the same
commands on Ubuntu and Windows.

```bash
python -m pytest --cov --cov-report=term-missing:skip-covered
ruff check .
mypy
pylint --rcfile=.pylintrc --fail-under=8.0 --fail-on=E,F $(git ls-files '*.py')
python scripts/audit_dependencies.py
python scripts/studio_messages.py --check
python scripts/compile_messages.py
```

- Coverage must stay at or above 80% (it is configured in `pyproject.toml`).
- Pylint needs `DJANGO_DEBUG=True` in the environment, as in CI. On Windows,
  pass the file list in a way your shell supports.
- Do not run `ruff format` on existing files: it would rewrite lines you did
  not change. `ruff check` (with `--fix` for import order) is enough.
- After a demo build, `python scripts/check_accessibility.py output/` checks
  the accessibility of the generated pages, and `wg check` finds broken links,
  missing images and images without alt text (see
  [Checking your site](docs/en/checking.md)).
- Tests must pass on Windows too: build paths with `pathlib`, write files with
  `encoding="utf-8"`, and compare paths with `as_posix()`.

## Documentation in two languages

Every document exists in English and Persian. The user guides live in
`docs/en/` and `docs/fa/` with the same file names. The reference
documents (`CHANGELOG`, `CONTRIBUTING`, `ARCHITECTURE` and everything in
`docs/user/`, `docs/developer/`, `docs/api/` and `docs/examples/`) have a
Persian twin next to them: `NAME.fa.md` beside `NAME.md`. When you change a
document, change it in both languages (code examples stay identical; only
the prose is translated). `tests/test_docs_parity.py` fails when the two
drift apart: a missing translation, a different number of `##` sections or
code blocks, or a missing link to the other language.

If you do not write Persian, do the English text and say so in the pull
request. A maintainer or another contributor will help with the translation
before it is merged. Please do not paste machine translation without saying so.

## Code style

- Follow PEP 8 and use type hints (`mypy` runs in CI).
- Write docstrings for public functions and classes.
- Keep functions focused and small, and names descriptive.
- Keep the default install light: `wg --help` must not import the whole build
  pipeline, so import heavy modules inside the command that needs them.

## Tests

- Add tests for new behaviour and for the bug you fix. A good regression test
  fails on `main` and passes on your branch.
- Test edge cases and error messages, and use descriptive test names.
- Persian (right-to-left) content is a first-class case: when a change touches
  text, dates, numbers or layout, test it with a Persian page too.

## Commits and pull requests

1. Create a branch from `main` (`feat/short-name`, `fix/short-name`).
2. Keep each pull request focused on one change.
3. Write clear commit messages, for example `feat: add llms.txt output`,
   `fix: resolve template loading issue`, `docs: update the user guide`.
4. Add or update tests and documentation (in both languages).
5. Add a line to `CHANGELOG.md` and `CHANGELOG.fa.md` under the unreleased
   version if the change is visible to users.
6. Open the pull request with the template, link the issue (`Closes #123`) and
   describe what you tested.
7. Wait for CI. The first run from a new contributor needs a maintainer to
   approve it; this is normal.

Reviews are meant to help. Expect questions and requests for changes; answer
them in the pull request, push updates to the same branch, and mark
conversations as resolved when you have addressed them.

## AI-assisted contributions

AI tools (coding assistants, chat models, agents) are fine to use. These rules
keep the project healthy:

- **Say so.** Tick the AI box in the pull request template and name the tool
  and what it did (for example "drafted the tests", "wrote the first version").
  Disclosure is never held against you; hidden use is.
- **You are the author.** The person who opens the pull request must read and
  understand every line, be able to explain it in review, and have run the
  tests and checks above on their own machine. "The tool said it works" is not
  enough, and an AI-written pull request is not a way to hand maintainers a
  to-do list.
- **No invented facts.** Check that every API, flag, file path and link in your
  code, docs and PR description exists. Do not paste large generated text that
  you have not edited.
- **Stay responsive.** Answer review comments yourself. A pull request that has
  been silent for about two weeks after a review may be closed; you can always
  reopen it or open a new one when you are back.
- **Licence and secrets.** Do not paste code you do not have the right to
  contribute, and never include tokens or other secrets in prompts, code or
  logs.

## Code review

- Be open to feedback and explain complex changes.
- Reference related issues.
- Keep pull requests small enough to review in one sitting.

## Questions?

- Read the documentation in `docs/en/` or `docs/fa/`.
- Search the GitHub issues, or open one.
- Ask in the issue you are working on.

## Licence

By contributing, you agree that your work is licensed under the same licence
as the project (see `LICENSE`).
