"""Card-to-card details in ``config.yaml`` (the studio's "Card-to-card" page).

The runtime shows these to the shopper on the order status page (they are
public: a card number, the account holder, the bank and a short note), so
they live in the site config, not in a secret. Only the seller confirms a
payment, in the studio's order page; nothing here changes an order.
"""

from __future__ import annotations

from typing import Any

from . import yamledit
from .sitefiles import SiteInfo
from .theme import write_yaml

MANUAL_ADAPTER = "commerce.payment.manual"
DEFAULT_PROVIDER = "card_to_card"
FIELDS = ("card_number", "account_holder", "bank_name", "instructions")


def _payments(data: dict[str, Any]) -> dict[str, Any]:
    integrations = data.get("integrations")
    payments = integrations.get("payments") if isinstance(integrations, dict) else None
    return payments if isinstance(payments, dict) else {}


def manual_provider(site: SiteInfo) -> tuple[str, dict[str, Any], bool]:
    """``(name, settings, is_default)`` of the first card-to-card provider.

    When there is none yet the name is ``card_to_card`` and the settings are empty.
    """
    payments = _payments(site.data)
    providers = payments.get("providers") if isinstance(payments.get("providers"), dict) else {}
    for name, provider in (providers or {}).items():
        if isinstance(provider, dict) and provider.get("adapter") == MANUAL_ADAPTER:
            return str(name), dict(provider), str(payments.get("default", "")) == str(name)
    return DEFAULT_PROVIDER, {}, False


def save_manual_provider(site: SiteInfo, values: dict[str, Any], *, make_default: bool) -> str:
    """Write the card-to-card details (comments and formatting kept); returns the provider name."""
    name, _settings, _is_default = manual_provider(site)
    handler, data = yamledit.load_for_edit(site.config_file)
    payments = yamledit.section(yamledit.section(data, "integrations"), "payments")
    providers = yamledit.section(payments, "providers")
    provider = yamledit.section(providers, name)
    if provider.get("adapter") != MANUAL_ADAPTER:
        yamledit.set_value(provider, "adapter", MANUAL_ADAPTER)
    for key in FIELDS:
        value = str(values.get(key) or "").strip()
        if value:
            yamledit.set_value(provider, key, value)
        else:
            provider.pop(key, None)
    if make_default or not payments.get("default"):
        yamledit.set_value(payments, "default", name)
    write_yaml(site.config_file, handler, data)
    return name
