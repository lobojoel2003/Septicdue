"""The overdue queue: every active system with something due, worst first."""

from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone

from septicdue.compliance.models import Letter, Stage
from septicdue.core.utils import today
from septicdue.registry.models import Requirement, System, stage_for_days

STAGE_RANK = {Stage.ESCALATED: 3, Stage.OVERDUE: 2, Stage.DUE_SOON: 1}


@dataclass
class QueueItem:
    system: System
    requirements: list[Requirement] = field(default_factory=list)
    days_until: int = 0
    stage: str = Stage.DUE_SOON
    last_letter: Letter | None = None

    @property
    def days_overdue(self) -> int:
        return max(0, -self.days_until)

    @property
    def stage_label(self) -> str:
        return Stage(self.stage).label

    @property
    def owner(self):
        return self.system.property.owner

    @property
    def letter_due(self) -> bool:
        """True when this stage hasn't had a letter inside the cooldown window."""
        if self.last_letter is None:
            return True
        if STAGE_RANK.get(self.last_letter.stage, 0) < STAGE_RANK[self.stage]:
            return True
        cooldown = timedelta(days=settings.SEPTICDUE_LETTER_COOLDOWN_DAYS)
        return timezone.localdate(self.last_letter.created_at) + cooldown <= today()

    @property
    def can_mail(self) -> bool:
        owner = self.owner
        return bool(owner and owner.mailing_lines)


def build_queue(
    on: date | None = None,
    stages: set[str] | None = None,
    kind: str | None = None,
    system_type_id: int | None = None,
    search: str | None = None,
) -> list[QueueItem]:
    on = on or today()
    horizon = on + timedelta(days=settings.SEPTICDUE_DUE_SOON_DAYS)
    reqs = (
        Requirement.objects.filter(
            system__status=System.Status.ACTIVE, next_due_on__isnull=False, next_due_on__lte=horizon
        )
        .select_related("system__property__owner", "system__system_type")
        .order_by("next_due_on")
    )
    if kind:
        reqs = reqs.filter(kind=kind)
    if system_type_id:
        reqs = reqs.filter(system__system_type_id=system_type_id)
    if search:
        from django.db.models import Q

        reqs = reqs.filter(
            Q(system__permit_number__icontains=search)
            | Q(system__property__street_address__icontains=search)
            | Q(system__property__parcel_id__icontains=search)
            | Q(system__property__owner__name__icontains=search)
        )

    items: dict[int, QueueItem] = {}
    for req in reqs:
        item = items.get(req.system_id)
        days = (req.next_due_on - on).days
        if item is None:
            item = QueueItem(system=req.system, days_until=days)
            items[req.system_id] = item
        item.requirements.append(req)
        item.days_until = min(item.days_until, days)

    for item in items.values():
        item.stage = stage_for_days(item.days_until)

    if stages:
        items = {k: v for k, v in items.items() if v.stage in stages}

    latest: dict[int, Letter] = {}
    for letter in Letter.objects.filter(system_id__in=items.keys()).order_by("created_at"):
        latest[letter.system_id] = letter
    for system_id, item in items.items():
        item.last_letter = latest.get(system_id)

    return sorted(items.values(), key=lambda i: (i.days_until, i.system.permit_number))


def queue_counts(on: date | None = None) -> dict[str, int]:
    counts = {stage.value: 0 for stage in Stage}
    for item in build_queue(on=on):
        counts[item.stage] += 1
    counts["overdue_total"] = counts[Stage.OVERDUE] + counts[Stage.ESCALATED]
    return counts
