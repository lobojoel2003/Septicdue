"""Plain-language homeowner reminders, sent before anything is due."""

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from septicdue.compliance.letters import format_date
from septicdue.core.models import Jurisdiction
from septicdue.core.utils import join_words, normalize_phone, today
from septicdue.notify.models import InboundMessage, Message, ReminderLog
from septicdue.notify.sms import SmsError, send_sms
from septicdue.registry.models import Owner, Requirement, System
from septicdue.registry.tokens import status_url

logger = logging.getLogger("septicdue.reminders")

STOP_WORDS = {"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "OPTOUT", "REVOKE"}
START_WORDS = {"START", "UNSTOP", "YES", "OPTIN"}
HELP_WORDS = {"HELP", "INFO"}


@dataclass
class PlannedReminder:
    system: System
    owner: Owner | None
    requirements: list[tuple[Requirement, int]] = field(default_factory=list)

    @property
    def first_due(self) -> date:
        return min(req.next_due_on for req, _ in self.requirements)

    @property
    def channel(self) -> str | None:
        if self.owner is None:
            return None
        if self.owner.can_text:
            return Message.Channel.SMS
        if self.owner.email:
            return Message.Channel.EMAIL
        return None


@dataclass
class ReminderRun:
    sent: int = 0
    failed: int = 0
    no_contact: int = 0
    planned: list[PlannedReminder] = field(default_factory=list)


def lead_for(req: Requirement, on: date) -> int | None:
    """The reminder lead time that applies today, or ``None``."""
    days = (req.next_due_on - on).days
    if days < 0:
        return None  # overdue systems get letters, not cheerful texts
    applicable = [lead for lead in settings.SEPTICDUE_REMINDER_DAYS if days <= lead]
    return min(applicable) if applicable else None


def plan_reminders(on: date | None = None) -> list[PlannedReminder]:
    on = on or today()
    leads = settings.SEPTICDUE_REMINDER_DAYS
    if not leads:
        return []
    reqs = Requirement.objects.filter(
        system__status=System.Status.ACTIVE,
        next_due_on__gte=on,
        next_due_on__lte=on + timedelta(days=max(leads)),
    ).select_related("system__property__owner")
    done = set(
        ReminderLog.objects.filter(requirement__in=reqs).values_list(
            "requirement_id", "due_on", "lead_days"
        )
    )
    plans: dict[int, PlannedReminder] = {}
    for req in reqs:
        lead = lead_for(req, on)
        if lead is None or (req.pk, req.next_due_on, lead) in done:
            continue
        plan = plans.get(req.system_id)
        if plan is None:
            plan = PlannedReminder(system=req.system, owner=req.system.property.owner)
            plans[req.system_id] = plan
        plan.requirements.append((req, lead))
    return sorted(plans.values(), key=lambda p: (p.first_due, p.system.permit_number))


def compose_sms(plan: PlannedReminder) -> str:
    jurisdiction = Jurisdiction.load()
    services = join_words([req.phrase for req, _ in plan.requirements])
    due = plan.first_due
    parts = [
        f"{jurisdiction.sms_sender_name}: the septic system at "
        f"{plan.system.property.street_address} is due for {services} by {due:%b} {due.day}.",
        "Any licensed provider can do it and will report it to us.",
        f"Details: {status_url(plan.system.pk)}",
        "Reply STOP to opt out.",
    ]
    return " ".join(parts)


def compose_email(plan: PlannedReminder) -> tuple[str, str]:
    jurisdiction = Jurisdiction.load()
    services = join_words([req.phrase for req, _ in plan.requirements])
    due = format_date(plan.first_due)
    owner_name = plan.owner.name if plan.owner else "Property owner"
    subject = f"Septic maintenance due by {due}"
    lines = [
        f"Hello {owner_name},",
        "",
        f"This is a friendly reminder from the {jurisdiction.full_name}. The septic system at "
        f"{plan.system.property.full_address} (permit {plan.system.permit_number}) is due for "
        f"{services} by {due}.",
        "",
        "Any licensed septic service provider can do the work. They report it to us directly, "
        "so there is nothing for you to send in.",
        "",
        f"See your system's schedule: {status_url(plan.system.pk)}",
    ]
    if jurisdiction.phone:
        lines += ["", f"Questions? Call {jurisdiction.phone}."]
    lines += ["", jurisdiction.full_name]
    return subject, "\n".join(lines)


def _deliver(plan: PlannedReminder) -> Message:
    channel = plan.channel
    owner = plan.owner
    if channel == Message.Channel.SMS:
        body = compose_sms(plan)
        message = Message(
            owner=owner, system=plan.system, channel=channel, to=owner.phone_e164, body=body
        )
        try:
            result = send_sms(owner.phone_e164, body)
            message.status = Message.Status.SENT
            message.gateway_id = result.gateway_id
        except SmsError as exc:
            message.status = Message.Status.FAILED
            message.error = str(exc)
    else:
        subject, body = compose_email(plan)
        message = Message(
            owner=owner, system=plan.system, channel=channel, to=owner.email, body=body
        )
        try:
            send_mail(subject, body, None, [owner.email])
            message.status = Message.Status.SENT
        except Exception as exc:  # SMTP errors vary by backend
            message.status = Message.Status.FAILED
            message.error = str(exc)
    message.save()
    return message


def send_reminders(on: date | None = None, dry_run: bool = False) -> ReminderRun:
    run = ReminderRun()
    run.planned = plan_reminders(on)
    if dry_run:
        return run
    for plan in run.planned:
        if plan.channel is None:
            run.no_contact += 1
            continue
        with transaction.atomic():
            message = _deliver(plan)
            if message.status == Message.Status.SENT:
                run.sent += 1
                for req, lead in plan.requirements:
                    ReminderLog.objects.get_or_create(
                        requirement=req,
                        due_on=req.next_due_on,
                        lead_days=lead,
                        defaults={"message": message},
                    )
            else:
                run.failed += 1
                logger.warning("Reminder for %s failed: %s", plan.system, message.error)
    return run


def handle_inbound(from_number: str, body: str) -> InboundMessage:
    """Apply STOP / START / HELP keywords from a homeowner's reply."""
    phone = normalize_phone(from_number) or from_number.strip()
    keyword = (body or "").strip().split(maxsplit=1)[0].upper() if (body or "").strip() else ""
    owners = Owner.objects.filter(phone_e164=phone) if phone else Owner.objects.none()
    action = InboundMessage.Action.NONE
    updated = 0
    if keyword in STOP_WORDS:
        action = InboundMessage.Action.OPT_OUT
        for owner in owners.filter(sms_opt_in=True):
            owner.sms_opt_in = False
            owner.save()
            updated += 1
    elif keyword in START_WORDS:
        action = InboundMessage.Action.OPT_IN
        for owner in owners.filter(sms_opt_in=False):
            owner.sms_opt_in = True
            owner.save()
            updated += 1
    elif keyword in HELP_WORDS:
        action = InboundMessage.Action.HELP
    return InboundMessage.objects.create(
        from_number=phone[:40], body=(body or "")[:1000], action=action, owners_updated=updated
    )


def help_text() -> str:
    j = Jurisdiction.load()
    contact = f" Call {j.phone}." if j.phone else ""
    return f"{j.sms_sender_name}: septic maintenance reminders.{contact} Reply STOP to opt out."
