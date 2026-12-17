"""The registry: owners, properties, septic systems, permits and schedules."""

import builtins
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from septicdue.core.utils import add_months, normalize_phone, today


class ServiceKind(models.TextChoices):
    INSPECTION = "inspection", "Inspection"
    SAMPLING = "sampling", "Sampling"
    PUMPING = "pumping", "Pump-out"


# Plain-language phrases for letters and texts ("due for a pump-out").
KIND_PHRASES = {
    ServiceKind.INSPECTION: "an inspection",
    ServiceKind.SAMPLING: "effluent sampling",
    ServiceKind.PUMPING: "a pump-out",
}


class Owner(models.Model):
    name = models.CharField(max_length=200)
    mailing_line1 = models.CharField("mailing address", max_length=200, blank=True)
    mailing_line2 = models.CharField("mailing address line 2", max_length=200, blank=True)
    mailing_city = models.CharField("city", max_length=100, blank=True)
    mailing_state = models.CharField("state", max_length=50, blank=True)
    mailing_postal_code = models.CharField("ZIP code", max_length=20, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField("mobile phone", max_length=40, blank=True)
    phone_e164 = models.CharField(max_length=20, blank=True, editable=False, db_index=True)
    sms_opt_in = models.BooleanField(
        "text reminders", default=False, help_text="The owner agreed to receive text reminders."
    )
    sms_opt_in_at = models.DateTimeField(null=True, blank=True)
    sms_opt_out_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        self.phone_e164 = normalize_phone(self.phone) or ""
        now = timezone.now()
        opted_in_last = self.sms_opt_in_at and (
            not self.sms_opt_out_at or self.sms_opt_in_at > self.sms_opt_out_at
        )
        if self.sms_opt_in and not opted_in_last:
            self.sms_opt_in_at = now
        elif not self.sms_opt_in and opted_in_last:
            self.sms_opt_out_at = now
        super().save(*args, **kwargs)

    @property
    def can_text(self) -> bool:
        return self.sms_opt_in and bool(self.phone_e164)

    @property
    def mailing_lines(self) -> list[str]:
        city_line = " ".join(
            p
            for p in (
                f"{self.mailing_city}," if self.mailing_city else "",
                self.mailing_state,
                self.mailing_postal_code,
            )
            if p
        )
        return [line for line in (self.mailing_line1, self.mailing_line2, city_line) if line]


class Property(models.Model):
    parcel_id = models.CharField("parcel ID", max_length=60, unique=True)
    street_address = models.CharField(max_length=200)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=50, blank=True)
    postal_code = models.CharField("ZIP code", max_length=20, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    owner = models.ForeignKey(
        Owner, null=True, blank=True, on_delete=models.SET_NULL, related_name="properties"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["street_address"]
        verbose_name_plural = "properties"

    def __str__(self) -> str:
        return self.address

    @property
    def address(self) -> str:
        return ", ".join(p for p in (self.street_address, self.city) if p)

    @property
    def full_address(self) -> str:
        tail = " ".join(p for p in (self.state, self.postal_code) if p)
        return ", ".join(p for p in (self.street_address, self.city, tail) if p)


class LabParameter(models.Model):
    """A lab analyte such as BOD5, TSS or total nitrogen."""

    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=120)
    unit = models.CharField(max_length=30)
    sort_order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.unit})"


class SystemType(models.Model):
    """A technology class, e.g. aerobic treatment unit, with its default schedule."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    advanced = models.BooleanField(
        default=True, help_text="Innovative or alternative systems that need routine O&M."
    )

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ScheduleRule(models.Model):
    """Default service interval for every system of a type."""

    system_type = models.ForeignKey(SystemType, on_delete=models.CASCADE, related_name="rules")
    kind = models.CharField(max_length=20, choices=ServiceKind.choices)
    interval_months = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["system_type", "kind"]
        constraints = [
            models.UniqueConstraint(fields=["system_type", "kind"], name="unique_rule_per_kind"),
            models.CheckConstraint(
                condition=models.Q(interval_months__gte=1), name="rule_interval_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} every {self.interval_months} months"


class DefaultLimit(models.Model):
    """Default permit limit for a lab parameter, copied onto new permits of a type."""

    system_type = models.ForeignKey(SystemType, on_delete=models.CASCADE, related_name="limits")
    parameter = models.ForeignKey(LabParameter, on_delete=models.PROTECT, related_name="+")
    min_value = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    max_value = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["system_type", "parameter"], name="unique_default_limit"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.parameter.name} limit for {self.system_type}"


class System(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="systems")
    system_type = models.ForeignKey(SystemType, on_delete=models.PROTECT, related_name="systems")
    permit_number = models.CharField(max_length=60, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        help_text="Inactive systems (abandoned, connected to sewer) leave every queue.",
    )
    permit_issued_on = models.DateField(null=True, blank=True)
    design_approved_on = models.DateField(null=True, blank=True)
    installed_on = models.DateField(null=True, blank=True)
    designer = models.CharField(max_length=200, blank=True)
    installer = models.CharField(max_length=200, blank=True)
    design_flow_gpd = models.PositiveIntegerField("design flow (gal/day)", null=True, blank=True)
    tank_capacity_gallons = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["permit_number"]

    def __str__(self) -> str:
        return f"{self.permit_number} · {self.property.street_address}"

    def get_absolute_url(self) -> str:
        return reverse("registry:system_detail", args=[self.pk])

    @builtins.property
    def is_active(self) -> bool:
        return self.status == self.Status.ACTIVE

    def schedule_anchor(self):
        """Date the first service interval runs from when nothing is on record."""
        return self.installed_on or self.permit_issued_on

    def apply_type_defaults(self) -> None:
        """Create requirements and permit limits from the system type's defaults."""
        anchor = self.schedule_anchor() or today()
        for rule in self.system_type.rules.all():
            req, created = Requirement.objects.get_or_create(
                system=self,
                kind=rule.kind,
                defaults={"interval_months": rule.interval_months, "starts_on": anchor},
            )
            if created:
                req.recompute()
        for default in self.system_type.limits.all():
            PermitLimit.objects.get_or_create(
                system=self,
                parameter=default.parameter,
                defaults={"min_value": default.min_value, "max_value": default.max_value},
            )

    def recompute_schedule(self) -> None:
        for req in self.requirements.all():
            req.recompute()

    @builtins.property
    def next_requirement(self):
        """The soonest-due requirement, or ``None``."""
        reqs = [r for r in self.requirements.all() if r.next_due_on]
        return min(reqs, key=lambda r: r.next_due_on) if reqs else None


class Requirement(models.Model):
    """One recurring obligation for a system, e.g. pump every 36 months."""

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name="requirements")
    kind = models.CharField(max_length=20, choices=ServiceKind.choices)
    interval_months = models.PositiveSmallIntegerField()
    starts_on = models.DateField(
        default=today,
        help_text="The first interval runs from this date when no service is on record.",
    )
    last_done_on = models.DateField(null=True, blank=True, editable=False)
    next_due_on = models.DateField(null=True, blank=True, editable=False, db_index=True)

    class Meta:
        ordering = ["next_due_on", "kind"]
        constraints = [
            models.UniqueConstraint(fields=["system", "kind"], name="unique_requirement_per_kind"),
            models.CheckConstraint(
                condition=models.Q(interval_months__gte=1), name="requirement_interval_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} every {self.interval_months} months"

    def save(self, *args, **kwargs):
        self.recompute(save=False)
        super().save(*args, **kwargs)

    @property
    def phrase(self) -> str:
        return KIND_PHRASES[self.kind]

    def last_service_date(self):
        from septicdue.service.models import Visit

        flag = {
            ServiceKind.INSPECTION: "inspected",
            ServiceKind.SAMPLING: "sampled",
            ServiceKind.PUMPING: "pumped",
        }[self.kind]
        return (
            Visit.objects.counted()
            .filter(system_id=self.system_id, **{flag: True})
            .aggregate(last=models.Max("visit_date"))["last"]
        )

    def recompute(self, save: bool = True) -> None:
        self.last_done_on = self.last_service_date()
        self.next_due_on = add_months(self.last_done_on or self.starts_on, self.interval_months)
        if save and self.pk:
            Requirement.objects.filter(pk=self.pk).update(
                last_done_on=self.last_done_on, next_due_on=self.next_due_on
            )

    def days_until_due(self, on=None) -> int | None:
        if not self.next_due_on:
            return None
        return (self.next_due_on - (on or today())).days

    @property
    def stage(self) -> str:
        return stage_for_days(self.days_until_due())


def stage_for_days(days: int | None) -> str:
    """Bucket a signed day count into ``ok``, ``due_soon``, ``overdue`` or ``escalated``."""
    if days is None:
        return "ok"
    if days < -settings.SEPTICDUE_ESCALATE_AFTER_DAYS:
        return "escalated"
    if days < 0:
        return "overdue"
    if days <= settings.SEPTICDUE_DUE_SOON_DAYS:
        return "due_soon"
    return "ok"


class PermitLimit(models.Model):
    class Outcome(models.TextChoices):
        OK = "ok", "Within limit"
        HIGH = "high", "Above limit"
        LOW = "low", "Below limit"

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name="limits")
    parameter = models.ForeignKey(LabParameter, on_delete=models.PROTECT, related_name="+")
    min_value = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    max_value = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    class Meta:
        ordering = ["parameter__sort_order", "parameter__name"]
        constraints = [
            models.UniqueConstraint(fields=["system", "parameter"], name="unique_permit_limit"),
        ]

    def __str__(self) -> str:
        return f"{self.parameter.name}: {self.describe()}"

    def describe(self) -> str:
        unit = self.parameter.unit
        if self.min_value is not None and self.max_value is not None:
            return f"{_fmt(self.min_value)}–{_fmt(self.max_value)} {unit}"
        if self.max_value is not None:
            return f"≤ {_fmt(self.max_value)} {unit}"
        if self.min_value is not None:
            return f"≥ {_fmt(self.min_value)} {unit}"
        return "report only"

    def evaluate(self, value: Decimal) -> str:
        return evaluate_limit(value, self.min_value, self.max_value)


def evaluate_limit(value, min_value, max_value) -> str:
    if value is None:
        return PermitLimit.Outcome.OK
    value = Decimal(value)
    if max_value is not None and value > max_value:
        return PermitLimit.Outcome.HIGH
    if min_value is not None and value < min_value:
        return PermitLimit.Outcome.LOW
    return PermitLimit.Outcome.OK


def _fmt(value: Decimal) -> str:
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


class Document(models.Model):
    class Kind(models.TextChoices):
        PERMIT = "permit", "Permit"
        DESIGN = "design", "Design plan"
        AS_BUILT = "as_built", "As-built"
        CORRESPONDENCE = "correspondence", "Correspondence"
        OTHER = "other", "Other"

    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name="documents")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.OTHER)
    title = models.CharField(max_length=200)
    file = models.FileField(upload_to="documents/%Y/")
    dated_on = models.DateField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-dated_on", "-uploaded_at"]

    def __str__(self) -> str:
        return self.title
