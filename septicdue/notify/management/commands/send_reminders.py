from datetime import date

from django.core.management.base import BaseCommand, CommandError

from septicdue.notify.reminders import send_reminders


class Command(BaseCommand):
    help = "Text or email homeowners whose septic maintenance is coming due. Run daily."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Pretend today is YYYY-MM-DD.")
        parser.add_argument("--dry-run", action="store_true", help="List reminders, send nothing.")

    def handle(self, *args, **options):
        on = None
        if options["date"]:
            try:
                on = date.fromisoformat(options["date"])
            except ValueError as exc:
                raise CommandError("--date must be YYYY-MM-DD") from exc
        run = send_reminders(on=on, dry_run=options["dry_run"])
        for plan in run.planned:
            services = ", ".join(req.get_kind_display() for req, _ in plan.requirements)
            channel = plan.channel or "no contact"
            self.stdout.write(
                f"{plan.system.permit_number:<16} {plan.first_due}  {channel:<10} {services}"
            )
        if options["dry_run"]:
            self.stdout.write(self.style.NOTICE(f"Dry run: {len(run.planned)} reminders planned."))
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Sent {run.sent}, failed {run.failed}, no contact on file {run.no_contact}."
                )
            )
