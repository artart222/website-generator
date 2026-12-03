"""Create the studio owner: ``create_studio_owner <username>``.

The password comes from ``WG_STUDIO_OWNER_PASSWORD`` /
``WG_STUDIO_OWNER_PASSWORD_FILE`` or is asked for; it is never an argument,
so it does not end up in shell history.
"""

from __future__ import annotations

import getpass
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from wg_contracts.envconfig import env_secret

from ...auth import make_owner


class Command(BaseCommand):
    help = "Create or update the studio owner account."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("username")
        parser.add_argument("--email", default="")

    def handle(self, *args: Any, **options: Any) -> None:
        username = str(options["username"]).strip()
        if not username:
            raise CommandError("A username is required.")
        password = env_secret("WG_STUDIO_OWNER_PASSWORD")
        if not password:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Password (again): "):
                raise CommandError("The passwords do not match.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        _, created = make_owner(username, password, options["email"])
        self.stdout.write(f"Owner '{username}' {'created' if created else 'updated'}.")
