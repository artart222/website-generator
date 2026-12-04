"""Give the rows made before several sites were set up to one site.

    manage.py assign_site_data tea            # what would move (nothing changes)
    manage.py assign_site_data tea --apply    # move them, in one transaction

Back up the database first. Products, orders, coupons, audit entries,
studio runs ... with no site (``site_key`` "") get ``tea``; rows that
already belong to a site are not touched, so running it again is harmless.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from wg_contracts.django_sites import assign_unassigned, unassigned_counts
from wg_contracts.sites import SitesConfigError, get_site, multi_site_enabled


class Command(BaseCommand):
    help = "Give rows without a site (single-site data) to one site of WG_SITES_FILE."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("site")
        parser.add_argument("--apply", action="store_true", help="Move the rows (default: only report).")

    def handle(self, *args: Any, **options: Any) -> None:
        key = str(options["site"]).strip()
        if not multi_site_enabled():
            raise CommandError("WG_SITES_FILE is not set: there is only one site.")
        try:
            if get_site(key) is None:
                raise CommandError(f"Unknown site {key!r}: it is not in WG_SITES_FILE.")
            counts = unassigned_counts()
            if not counts:
                self.stdout.write("Every row already belongs to a site.")
                return
            for label, count in sorted(counts.items()):
                self.stdout.write(f"{label}: {count}")
            if not options["apply"]:
                self.stdout.write(f"Nothing changed. Back up the database, then add --apply to give these rows to {key!r}.")
                return
            moved = assign_unassigned(key)
        except SitesConfigError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Moved {sum(moved.values())} rows to {key!r}.")
