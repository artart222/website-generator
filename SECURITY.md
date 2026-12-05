# Security policy

## Supported versions

Security fixes go into the latest release (currently 0.10.x). Older minor versions are not patched; upgrade to the latest release first.

## Reporting a vulnerability

Please do not open a public issue, pull request or discussion for a security problem.

Report it privately with GitHub's private vulnerability reporting: open the repository's **Security** tab and choose **Report a vulnerability**
(<https://github.com/artart222/website-generator/security/advisories/new>).

Include what you found, the version or commit, the steps to reproduce it and what an attacker could do with it. A minimal proof of concept helps.

You can expect an acknowledgement within a few days and a status update once the report has been looked at. Fixes are released first, and the report is
credited in the changelog afterwards if you wish.

## What is in scope

- The generator and its CLI (`wg`), including path handling, template and Markdown rendering that could write or read outside the project, or inject
  script into generated pages.
- The studio web panel (`wg studio`): authentication, roles, uploads and publishing.
- The optional commerce runtime (orders, coupons, payment callbacks, admin) and its API.
- The bundled themes and the files the build writes.

Out of scope: problems that need an already-compromised machine, issues in a site's own content or custom templates, and findings in third-party
dependencies that have no effect here (report those upstream).

## Deploying safely

The generated site is static files. If you run the studio or the commerce runtime, put them behind HTTPS, set a strong `SECRET_KEY`, keep
`DEBUG` off in production and keep the dependencies up to date (the project's CI runs `pip-audit`).
