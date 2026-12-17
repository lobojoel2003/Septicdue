"""Fill an empty database with a fictional county so people can try Septicdue."""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from septicdue.accounts.models import Provider, User
from septicdue.compliance.letters import create_batch
from septicdue.compliance.queue import build_queue
from septicdue.core.models import Jurisdiction
from septicdue.core.utils import add_months, today
from septicdue.notify.reminders import send_reminders
from septicdue.registry.models import Owner, Property, System, SystemType
from septicdue.service.models import LabResult, Visit

TOWNS = [("Cedar Hollow", "02991"), ("North Reach", "02992"), ("Saltmarsh", "02993")]
STREETS = [
    "Shore Road",
    "Pond View Lane",
    "Old County Road",
    "Heron Way",
    "Bayberry Circle",
    "Quarry Hill Road",
    "Cranberry Bog Road",
    "Lighthouse Lane",
    "Marsh Hawk Drive",
    "Sandpiper Court",
    "Kettle Pond Road",
    "Beach Plum Way",
]
FIRST = [
    "Pat",
    "Jordan",
    "Alex",
    "Morgan",
    "Riley",
    "Casey",
    "Taylor",
    "Jamie",
    "Quinn",
    "Avery",
    "Robin",
    "Drew",
    "Sam",
    "Reese",
    "Dana",
    "Lee",
    "Kai",
    "Rowan",
    "Emerson",
    "Hayden",
]
LAST = [
    "Alvarez",
    "Brennan",
    "Chen",
    "Delgado",
    "Ellison",
    "Fontaine",
    "Gallagher",
    "Haddad",
    "Ishikawa",
    "Jablonski",
    "Kowalski",
    "Lindqvist",
    "Mbeki",
    "Nakamura",
    "O'Rourke",
    "Petrakis",
    "Quintero",
    "Rasmussen",
    "Silva",
    "Thibodeau",
    "Underwood",
    "Vasquez",
]
PROVIDERS = [
    ("Bayside Septic Service", "SP-1042"),
    ("Kettle Pond Wastewater", "SP-1188"),
    ("Cape Clear Onsite", "SP-1301"),
    ("Two Rivers Pumping", "SP-0977"),
]
FINDINGS_OK = [
    "Alarm and float tested OK. Effluent clear. Filter cleaned and reinstalled.",
    "Blower running, air lines clear. Sludge at 18 inches. No odors.",
    "Media checked, recirculation pump cycling normally. Lid secured.",
    "Pumped tank and cleaned effluent filter. Baffles intact.",
]
FINDINGS_WARN = [
    "Blower diaphragm worn; replacement ordered. Effluent slightly turbid.",
    "High-water alarm tripped last week per owner. Float adjusted, monitor.",
    "Riser lid cracked; temporary cover placed. Replace within 30 days.",
]
FINDINGS_FAIL = [
    "Effluent surfacing near the dispersal field. Owner advised to limit water use.",
]


class Command(BaseCommand):
    help = "Create a fictional county with systems, visits, letters and texts for demos."

    def add_arguments(self, parser):
        parser.add_argument("--systems", type=int, default=64)
        parser.add_argument("--password", default="septicdue-demo")
        parser.add_argument("--seed", type=int, default=2026)
        parser.add_argument(
            "--force", action="store_true", help="Allow seeding when SEPTICDUE_DEBUG is off."
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "Refusing to add demo data outside DEBUG. Use --force if you mean it."
            )
        if System.objects.exists():
            raise CommandError(
                "The registry already has systems; seed_demo only fills an empty one."
            )
        rng = random.Random(options["seed"])
        with transaction.atomic():
            self._seed(rng, options["systems"], options["password"])
        self.stdout.write(self.style.SUCCESS("Demo county ready."))
        self.stdout.write(f"  County staff:  admin / {options['password']}")
        self.stdout.write(f"  Provider:      pumper / {options['password']}")

    def _seed(self, rng: random.Random, count: int, password: str) -> None:
        on = today()
        j = Jurisdiction.load()
        j.name = "Example County"
        j.department = "Health Department"
        j.address_line1 = "100 Courthouse Square"
        j.city = "Cedar Hollow"
        j.state = "MA"
        j.postal_code = "02991"
        j.phone = "(508) 555-0142"
        j.email = "septic@example.gov"
        j.website = "https://example.gov/septic"
        j.signatory_name = "Morgan Ellis, R.S."
        j.signatory_title = "Director of Environmental Health"
        j.sms_sender_name = "Example County Health"
        j.save()

        admin = User.objects.create_superuser(
            "admin", "admin@example.gov", password, first_name="Morgan", last_name="Ellis"
        )
        admin.role = User.Role.COUNTY
        admin.save()
        User.objects.create_user(
            "inspector",
            "inspector@example.gov",
            password,
            first_name="Robin",
            last_name="Okafor",
            role=User.Role.COUNTY,
        )
        providers = []
        for name, license_number in PROVIDERS:
            providers.append(
                Provider.objects.create(
                    name=name,
                    license_number=license_number,
                    license_expires_on=add_months(on, rng.randint(3, 20)),
                    phone=f"(508) 555-01{rng.randint(10, 99)}",
                    email=f"office@{name.split()[0].lower()}.example",
                )
            )
        User.objects.create_user(
            "pumper",
            "dispatch@bayside.example",
            password,
            first_name="Casey",
            last_name="Brennan",
            role=User.Role.PROVIDER,
            provider=providers[0],
        )

        types = {t.name: t for t in SystemType.objects.all()}
        weighted = [
            ("Nitrogen-reducing I/A system", 5),
            ("Aerobic treatment unit", 4),
            ("Recirculating sand filter", 2),
            ("Drip dispersal system", 1),
            ("Mound system", 1),
            ("Conventional septic system", 1),
        ]
        names = [n for n, w in weighted for _ in range(w) if n in types]
        used_addresses = set()
        for i in range(count):
            town, zip_code = TOWNS[i % len(TOWNS)]
            while True:
                address = f"{rng.randint(4, 380)} {rng.choice(STREETS)}"
                if address not in used_addresses:
                    used_addresses.add(address)
                    break
            first, last = rng.choice(FIRST), rng.choice(LAST)
            texts = rng.random() < 0.55
            owner = Owner.objects.create(
                name=f"{first} {last}",
                mailing_line1=address if rng.random() < 0.8 else f"PO Box {rng.randint(100, 999)}",
                mailing_city=town,
                mailing_state="MA",
                mailing_postal_code=zip_code,
                email=f"{first.lower()}.{last.lower().replace("'", '')}@example.com"
                if rng.random() < 0.6
                else "",
                phone=f"508-555-{rng.randint(1000, 1999)}" if texts or rng.random() < 0.3 else "",
                sms_opt_in=texts,
            )
            prop = Property.objects.create(
                parcel_id=f"{rng.randint(10, 99)}-{rng.randint(100, 999)}-{i:03d}",
                street_address=address,
                city=town,
                state="MA",
                postal_code=zip_code,
                latitude=Decimal("41.70") + Decimal(rng.randint(0, 9999)) / 100000,
                longitude=Decimal("-70.30") + Decimal(rng.randint(0, 9999)) / 100000,
                owner=owner,
            )
            installed = on - timedelta(days=rng.randint(400, 3650))
            system_type = types[rng.choice(names)]
            system = System.objects.create(
                property=prop,
                system_type=system_type,
                permit_number=f"SEP-{installed.year}-{1000 + i:04d}",
                permit_issued_on=installed - timedelta(days=rng.randint(60, 200)),
                design_approved_on=installed - timedelta(days=rng.randint(20, 59)),
                installed_on=installed,
                designer=rng.choice(
                    ["Coastal Engineering Co.", "Hollow Brook Design", "M. Rivera, P.E."]
                ),
                installer=rng.choice(
                    ["Saltmarsh Excavation", "North Reach Site Work", "Cedar Contracting"]
                ),
                design_flow_gpd=rng.choice([330, 440, 550, 660]),
                tank_capacity_gallons=rng.choice([1000, 1500, 2000]),
            )
            system.apply_type_defaults()
            self._history(rng, system, providers, on)

        # A couple of inactive systems so filters have something to show.
        for system in System.objects.order_by("?")[:2]:
            system.status = System.Status.INACTIVE
            system.notes = "Connected to municipal sewer."
            system.save()

        overdue = [i for i in build_queue(on=on) if i.days_until < -45]
        batch = create_batch(
            overdue[: max(1, len(overdue) // 2)], user=admin, on=on - timedelta(days=21)
        )
        if batch is not None:
            written = timezone.make_aware(datetime.combine(on - timedelta(days=21), time(10, 15)))
            batch.letters.update(created_at=written)
            type(batch).objects.filter(pk=batch.pk).update(
                created_at=written, mailed_on=on - timedelta(days=20)
            )
        send_reminders(on=on)

    def _history(self, rng, system: System, providers, on) -> None:
        """Create visits so each requirement lands somewhere realistic in its cycle."""
        provider = rng.choice(providers)
        limits = list(system.limits.select_related("parameter"))
        # Most systems are current; some are due soon or overdue.
        lag = rng.choices(["current", "soon", "overdue", "late"], weights=[60, 15, 15, 10])[0]
        for req in system.requirements.all():
            interval_days = req.interval_months * 30
            if lag == "current":
                last = on - timedelta(days=rng.randint(10, max(11, interval_days - 45)))
            elif lag == "soon":
                last = on - timedelta(days=interval_days - rng.randint(3, 25))
            elif lag == "overdue":
                last = on - timedelta(days=interval_days + rng.randint(5, 55))
            else:
                last = on - timedelta(days=interval_days + rng.randint(70, 240))
            last = max(last, system.installed_on + timedelta(days=30))
            # Walk backward to build a history of earlier visits too.
            history_dates = [last]
            cursor = last
            while len(history_dates) < 4:
                cursor = cursor - timedelta(days=interval_days + rng.randint(-10, 20))
                if cursor <= system.installed_on:
                    break
                history_dates.append(cursor)
            for visit_date in history_dates:
                self._visit(rng, system, req.kind, visit_date, provider, providers, limits, on)

    def _visit(self, rng, system, kind, visit_date, provider, providers, limits, on) -> None:
        if rng.random() < 0.15:
            provider = rng.choice(providers)
        roll = rng.random()
        condition = (
            Visit.Condition.FAILING
            if roll < 0.03
            else Visit.Condition.ATTENTION
            if roll < 0.15
            else Visit.Condition.OK
        )
        findings = {
            Visit.Condition.OK: FINDINGS_OK,
            Visit.Condition.ATTENTION: FINDINGS_WARN,
            Visit.Condition.FAILING: FINDINGS_FAIL,
        }[condition]
        recent = (on - visit_date).days < 30
        visit = Visit.objects.create(
            system=system,
            provider=provider,
            visit_date=visit_date,
            inspected=kind == "inspection" or rng.random() < 0.3,
            sampled=kind == "sampling",
            pumped=kind == "pumping",
            gallons_pumped=rng.choice([900, 1000, 1250, 1500]) if kind == "pumping" else None,
            condition=condition,
            findings=rng.choice(findings),
            lab_name="Barrier Beach Analytical" if kind == "sampling" else "",
            status=Visit.Status.SUBMITTED if recent else Visit.Status.ACCEPTED,
        )
        submitted = datetime.combine(visit_date, time(rng.randint(9, 17), rng.randint(0, 59)))
        Visit.objects.filter(pk=visit.pk).update(submitted_at=timezone.make_aware(submitted))
        if kind == "sampling":
            for limit in limits:
                value = self._lab_value(rng, limit)
                LabResult.objects.create(
                    visit=visit,
                    parameter=limit.parameter,
                    value=value,
                    min_limit=limit.min_value,
                    max_limit=limit.max_value,
                    outcome=limit.evaluate(value),
                )
            visit.refresh_exceedance()

    @staticmethod
    def _lab_value(rng, limit) -> Decimal:
        if limit.parameter.code == "ph":
            return Decimal(str(round(rng.uniform(6.4, 8.1), 1)))
        ceiling = limit.max_value or Decimal("30")
        factor = rng.uniform(1.05, 1.9) if rng.random() < 0.07 else rng.uniform(0.2, 0.9)
        return (ceiling * Decimal(str(factor))).quantize(Decimal("0.1"))
