from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from septicdue.imports.parcels import ImportFormatError, import_file, parse_mapping


class Command(BaseCommand):
    help = "Create or update properties and owners from a county parcel CSV or GeoJSON file."

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path)
        parser.add_argument("--format", choices=["csv", "geojson"])
        parser.add_argument(
            "--map",
            action="append",
            default=[],
            metavar="FIELD=COLUMN",
            help="Map a Septicdue field to a column, e.g. --map parcel_id=MAP_PAR_ID",
        )
        parser.add_argument("--dry-run", action="store_true", help="Validate without saving.")

    def handle(self, *args, **options):
        path: Path = options["path"]
        if not path.exists():
            raise CommandError(f"{path} not found")
        try:
            mapping = parse_mapping(",".join(options["map"]))
            result = import_file(
                path.read_bytes(),
                path.name,
                file_format=options["format"],
                mapping=mapping,
                dry_run=options["dry_run"],
            )
        except (ImportFormatError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        for line in result.errors + result.warnings:
            self.stderr.write(line)
        verb = "Would create" if result.dry_run else "Created"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb} {result.created}, updated {result.updated}, skipped {result.skipped}."
            )
        )
