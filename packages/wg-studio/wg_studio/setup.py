"""First run: the owner chooses their own password with a one-time setup code.

When ``WG_STUDIO_SETUP_CODE`` (or ``WG_STUDIO_SETUP_CODE_FILE``) is set and
no studio owner exists yet, ``/studio/setup/`` asks for that code, a user
name and a new password (Django's password validators apply), creates the
owner and signs them in. As soon as an owner exists the page is closed for
good, so the code is useless afterwards. Docker Compose generates the code
into the secrets volume (``studio_setup_code``); read it with

    docker compose exec runtime cat /var/lib/wg-secrets/studio_setup_code

Wrong codes count as failed sign-ins (``throttle``), so the code cannot be
guessed. Superusers can still sign in, but they do not close the setup:
only a member of the ``studio_owner`` group does.
"""

from __future__ import annotations

import hmac

from django.contrib.auth import get_user_model
from wg_contracts.envconfig import env_secret

from .auth import OWNER_GROUP

# The account name the sign-in limit counts wrong setup codes under.
THROTTLE_KEY = "studio-setup"


def setup_code() -> str:
    return str(env_secret("WG_STUDIO_SETUP_CODE")).strip()


def owner_exists() -> bool:
    return bool(get_user_model().objects.filter(groups__name=OWNER_GROUP, is_active=True).exists())


def needs_setup() -> bool:
    """A setup code is configured and nobody owns the studio yet."""
    return bool(setup_code()) and not owner_exists()


def code_matches(given: str) -> bool:
    expected = setup_code()
    return bool(expected) and hmac.compare_digest(given.strip().encode(), expected.encode())
