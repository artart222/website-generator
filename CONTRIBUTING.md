# Contributing to Website Generator

[فارسی](CONTRIBUTING.fa.md)

Thank you for your interest in contributing to the Website Generator! This document provides guidelines for contributors.

## Ways to Contribute

- **Bug Reports:** Use GitHub issues to report bugs
- **Feature Requests:** Suggest new features via issues
- **Code Contributions:** Submit pull requests
- **Documentation:** Improve docs or add examples
- **Testing:** Add or improve tests

## Development Setup

1. Fork and clone the repository
2. Create a virtual environment:
   ```bash
   python -m venv .venv
   # Activate (.venv\Scripts\Activate.ps1 on Windows)
   ```
3. Install the seven packages in editable mode, in dependency order:
   ```bash
   python scripts/install_editable.py
   ```
4. Run tests:
   ```bash
   pytest
   ```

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

## Code Style

- Follow PEP 8
- Use type hints
- Write docstrings for public methods
- Use descriptive variable names
- Keep functions focused and small

## Testing

- Write unit tests for new features
- Ensure all tests pass: `pytest` (CI also runs `ruff check .`, `mypy`,
  pylint and `python scripts/audit_dependencies.py`)
- Test edge cases and error conditions
- Use descriptive test names

## Documentation

- Update docs for any API changes
- Add examples for new features
- Keep README and guides current
- Document configuration options

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes
3. Add tests if applicable
4. Update documentation
5. Ensure CI passes
6. Submit PR with clear description

## Commit Messages

Use clear, descriptive commit messages:
- `feat: add new plugin hook`
- `fix: resolve template loading issue`
- `docs: update API reference`

## Code Review

- Be open to feedback
- Explain complex changes
- Reference related issues
- Keep PRs focused on single concerns

## Questions?

- Check existing documentation
- Search GitHub issues
- Ask in discussions

## License

By contributing, you agree to license your work under the same license as the project.