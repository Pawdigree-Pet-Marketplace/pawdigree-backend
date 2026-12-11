from django.core.management.base import BaseCommand

from wallets.services import release_due_earnings


class Command(BaseCommand):
    help = "Make delivered earnings available once their hold period has passed."

    def handle(self, *args, **options):
        released = release_due_earnings()
        self.stdout.write(self.style.SUCCESS(f"Released {released} earning(s)."))
