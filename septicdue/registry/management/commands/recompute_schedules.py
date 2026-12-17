from django.core.management.base import BaseCommand

from septicdue.registry.models import Requirement


class Command(BaseCommand):
    help = "Recalculate every due date from the service history (safe to run any time)."

    def handle(self, *args, **options):
        count = 0
        for req in Requirement.objects.iterator():
            req.recompute()
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Recomputed {count} requirements."))
