"""Assemble a property's life story: permit, design, install, every visit and notice."""

from dataclasses import dataclass, field
from datetime import date

from django.urls import reverse
from django.utils import timezone

from septicdue.registry.models import System


@dataclass
class Event:
    on: date
    kind: str  # permit, design, install, visit, letter, message, document
    title: str
    detail: str = ""
    tone: str = "neutral"  # neutral, ok, warn, alert
    url: str = ""
    visit: object = None
    tags: list[str] = field(default_factory=list)


def build_timeline(system: System, include_internal: bool = True) -> list[Event]:
    events: list[Event] = []
    if system.permit_issued_on:
        events.append(
            Event(
                system.permit_issued_on, "permit", "Permit issued", f"Permit {system.permit_number}"
            )
        )
    if system.design_approved_on:
        detail = f"Designed by {system.designer}" if system.designer else ""
        events.append(Event(system.design_approved_on, "design", "Design approved", detail))
    if system.installed_on:
        detail = f"Installed by {system.installer}" if system.installer else system.system_type.name
        events.append(Event(system.installed_on, "install", "System installed", detail))

    visits = (
        system.visits.select_related("provider")
        .prefetch_related("results__parameter", "photos")
        .order_by("-visit_date")
    )
    for visit in visits:
        if visit.status == visit.Status.REJECTED:
            tone = "neutral"
        elif visit.condition == visit.Condition.FAILING or visit.has_exceedance:
            tone = "alert"
        elif visit.condition == visit.Condition.ATTENTION:
            tone = "warn"
        else:
            tone = "ok"
        detail_parts = [visit.provider.name]
        if visit.pumped and visit.gallons_pumped:
            detail_parts.append(f"{visit.gallons_pumped:,} gal pumped")
        events.append(
            Event(
                visit.visit_date,
                "visit",
                visit.services_label,
                " · ".join(detail_parts),
                tone=tone,
                url=visit.get_absolute_url() if include_internal else "",
                visit=visit,
                tags=[t.lower() for t in visit.services],
            )
        )

    if include_internal:
        for letter in system.letters.all():
            events.append(
                Event(
                    timezone.localdate(letter.created_at),
                    "letter",
                    f"Letter: {letter.heading}",
                    f"Mailed to {letter.recipient_name}",
                    tone="warn" if letter.stage != "due_soon" else "neutral",
                    url=letter.batch.get_absolute_url(),
                )
            )
        for message in system.messages.all():
            events.append(
                Event(
                    timezone.localdate(message.created_at),
                    "message",
                    f"{message.get_channel_display()} reminder "
                    f"{message.get_status_display().lower()}",
                    message.body,
                    tone="alert" if message.status == "failed" else "neutral",
                )
            )
        for doc in system.documents.all():
            events.append(
                Event(
                    doc.dated_on or timezone.localdate(doc.uploaded_at),
                    "document",
                    doc.title,
                    doc.get_kind_display(),
                    url=reverse("registry:document", args=[doc.pk]),
                )
            )

    events.sort(key=lambda e: e.on, reverse=True)
    return events
