from django.core.management.base import BaseCommand

from wallets.services import backfill_earnings


class Command(BaseCommand):
    help = (
        "Credit wallet earnings for paid orders made before the wallet existed. "
        "Safe to run twice. Use --dry-run first to see what it would do."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be credited and write nothing.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        result = backfill_earnings(dry_run=dry_run)
        verb = "DRY RUN: would credit" if dry_run else "Credited"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb} {result['credited']} vendor order(s): "
                f"{result['available']} available, {result['pending']} pending. "
                f"Gross {result['gross']}, commission {result['commission']}, "
                f"net {result['net']}."
            )
        )
