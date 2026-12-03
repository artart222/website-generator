"""Safe construction of shopper-facing redirects (success/failure/status URLs).

Storefronts pass ``success_url``/``failure_url``/``status_url`` at checkout.
Accepting arbitrary values would turn the payment callback into an open
redirect (send the shopper to a phishing page right after paying), so every
URL must point to a host in ``settings.WG_ALLOWED_REDIRECT_HOSTS``.

Allow-list entries are host names (``shop.example.com``). An entry starting
with a dot (``.example.com``) also allows every subdomain.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings


def allowed_redirect_hosts() -> set[str]:
    return {
        str(host).strip().lower()
        for host in getattr(settings, "WG_ALLOWED_REDIRECT_HOSTS", [])
        if str(host).strip()
    }


def is_allowed_redirect_url(url: str, hosts: set[str] | None = None) -> bool:
    """True for an absolute http(s) URL whose host is allow-listed.

    ``hosts`` overrides ``settings.WG_ALLOWED_REDIRECT_HOSTS`` (used by the
    stand-alone mock runtime, which runs without Django settings).
    """
    if not url:
        return False
    try:
        parts = urlsplit(url)
        hostname = (parts.hostname or "").lower()
    except ValueError:
        return False
    if parts.scheme not in {"http", "https"} or not hostname:
        return False
    if parts.username or parts.password:
        return False
    for allowed in hosts if hosts is not None else allowed_redirect_hosts():
        if allowed.startswith("."):
            if hostname == allowed[1:] or hostname.endswith(allowed):
                return True
        elif hostname == allowed:
            return True
    return False


def with_query(url: str, params: dict[str, str]) -> str:
    """Append ``params`` to ``url`` (URL-encoded), keeping its existing query."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend((key, str(value)) for key, value in params.items() if value != "")
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
    )
