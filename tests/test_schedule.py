from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command

from septicdue.core.utils import add_months, today
from septicdue.registry.models import (
    PermitLimit,
    Requirement,
    ServiceKind,
    System,
    evaluate_limit,
    stage_for_days,
)
from septicdue.service.models import Visit

pytestmark = pytest.mark.django_db


def test_type_defaults_create_requirements_and_limits(system):
    kinds = {r.kind: r.interval_months for r in system.requirements.all()}
    assert kinds == {"inspection": 6, "sampling": 3, "pumping": 36}
    codes = set(system.limits.values_list("parameter__code", flat=True))
    assert codes == {"bod5", "tss", "tn", "ph"}


def test_apply_type_defaults_is_idempotent(system):
    system.apply_type_defaults()
    assert system.requirements.count() == 3
    assert system.limits.count() == 4


def test_first_due_date_counts_from_installation(system):
    pump = system.requirements.get(kind=ServiceKind.PUMPING)
    assert pump.last_done_on is None
    assert pump.next_due_on == add_months(system.installed_on, 36)


def test_visit_moves_due_date(system, provider):
    visit_day = today() - timedelta(days=10)
    Visit.objects.create(
        system=system, provider=provider, visit_date=visit_day, pumped=True, gallons_pumped=1000
    )
    pump = system.requirements.get(kind=ServiceKind.PUMPING)
    assert pump.last_done_on == visit_day
    assert pump.next_due_on == add_months(visit_day, 36)
    # Other services are untouched.
    inspection = system.requirements.get(kind=ServiceKind.INSPECTION)
    assert inspection.last_done_on is None


def test_rejected_visit_does_not_count(system, provider):
    visit = Visit.objects.create(
        system=system, provider=provider, visit_date=today(), inspected=True
    )
    assert system.requirements.get(kind="inspection").last_done_on == today()
    visit.status = Visit.Status.REJECTED
    visit.save()
    assert system.requirements.get(kind="inspection").last_done_on is None


def test_deleting_visit_recomputes(system, provider):
    visit = Visit.objects.create(system=system, provider=provider, visit_date=today(), sampled=True)
    visit.delete()
    assert system.requirements.get(kind="sampling").last_done_on is None


def test_most_recent_visit_wins(system, provider):
    older = today() - timedelta(days=200)
    newer = today() - timedelta(days=20)
    Visit.objects.create(system=system, provider=provider, visit_date=newer, inspected=True)
    Visit.objects.create(system=system, provider=provider, visit_date=older, inspected=True)
    assert system.requirements.get(kind="inspection").last_done_on == newer


def test_next_requirement_is_soonest(system):
    soonest = min(system.requirements.all(), key=lambda r: r.next_due_on)
    assert system.next_requirement == soonest


def test_requirement_without_schedule(system):
    req = Requirement(system=system, kind="inspection", interval_months=6)
    req.next_due_on = None
    assert req.days_until_due() is None
    assert req.stage == "ok"


@pytest.mark.parametrize(
    ("days", "stage"),
    [
        (None, "ok"),
        (90, "ok"),
        (31, "ok"),
        (30, "due_soon"),
        (0, "due_soon"),
        (-1, "overdue"),
        (-60, "overdue"),
        (-61, "escalated"),
    ],
)
def test_stage_for_days(days, stage):
    assert stage_for_days(days) == stage


def test_evaluate_limit():
    assert evaluate_limit(Decimal("31"), None, Decimal("30")) == "high"
    assert evaluate_limit(Decimal("30"), None, Decimal("30")) == "ok"
    assert evaluate_limit(Decimal("5.9"), Decimal("6"), Decimal("9")) == "low"
    assert evaluate_limit(None, Decimal("6"), Decimal("9")) == "ok"


def test_limit_describe(system):
    limits = {lim.parameter.code: lim for lim in system.limits.all()}
    assert limits["bod5"].describe() == "≤ 30 mg/L"
    assert limits["ph"].describe() == "6–9 s.u."
    only_min = PermitLimit(parameter=limits["ph"].parameter, min_value=Decimal("6.5"))
    assert only_min.describe() == "≥ 6.5 s.u."
    assert PermitLimit(parameter=limits["ph"].parameter).describe() == "report only"
    assert str(limits["bod5"]).startswith("BOD5")


def test_recompute_command(system, capsys):
    Requirement.objects.filter(system=system).update(next_due_on=None)
    call_command("recompute_schedules")
    assert "Recomputed 3" in capsys.readouterr().out
    assert not Requirement.objects.filter(next_due_on__isnull=True).exists()


def test_inactive_system_property(system):
    system.status = System.Status.INACTIVE
    assert not system.is_active


def test_owner_opt_in_timestamps(owner):
    assert owner.sms_opt_in_at is not None
    assert owner.phone_e164 == "+15085550199"
    assert owner.can_text
    owner.sms_opt_in = False
    owner.save()
    assert owner.sms_opt_out_at is not None
    assert not owner.can_text
    owner.sms_opt_in = True
    owner.save()
    assert owner.sms_opt_in_at > owner.sms_opt_out_at
    assert owner.mailing_lines == ["12 Shore Road", "Cedar Hollow, MA 02991"]
