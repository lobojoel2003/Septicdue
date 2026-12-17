from pathlib import Path

from django.core.management.base import BaseCommand

from septicdue.compliance.letters import create_batch, render_pdf
from septicdue.compliance.models import Stage
from septicdue.compliance.queue import build_queue


class Command(BaseCommand):
    help = "Write reminder letters for every queued system that is due one."

    def add_arguments(self, parser):
        parser.add_argument(
            "--stage", choices=Stage.values, action="append", help="Limit to a stage (repeatable)."
        )
        parser.add_argument("--pdf", type=Path, help="Also save the batch as a PDF here.")

    def handle(self, *args, **options):
        stages = set(options["stage"]) if options["stage"] else None
        items = [i for i in build_queue(stages=stages) if i.letter_due]
        batch = create_batch(items)
        if batch is None:
            self.stdout.write("No letters to write.")
            return
        count = batch.letters.count()
        self.stdout.write(self.style.SUCCESS(f"Batch {batch.pk}: {count} letters."))
        if options["pdf"]:
            options["pdf"].write_bytes(render_pdf(batch.letters.order_by("recipient_name")))
            self.stdout.write(f"Saved {options['pdf']}")
