"""Lift a studio sign-in lockout: ``manage.py studio_unlock --user owner`` (or ``--ip``, ``--all``)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from wg_studio.throttle import unlock


class Command(BaseCommand):
    help = "Clear failed studio sign-ins and lockouts for an account, an IP address, or everyone."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--user", default="", help="Account (username) to unlock.")
        parser.add_argument("--ip", default="", help="IP address to unlock.")
        parser.add_argument("--all", action="store_true", help="Clear every lockout.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not (options["user"] or options["ip"] or options["all"]):
            raise CommandError("Give --user, --ip or --all.")
        count = unlock(username=options["user"], ip=options["ip"], everything=options["all"])
        self.stdout.write(f"Cleared {count} sign-in record(s).")
