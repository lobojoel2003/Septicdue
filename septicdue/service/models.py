"""Provider visits: inspections, pump-outs, samples, photos and lab results."""

from django.conf import settings
from django.db import models
from django.urls import reverse

from septicdue.accounts.models import Provider
from septicdue.registry.models import LabParameter, PermitLimit, System


class VisitQuerySet(models.QuerySet):
    def counted(self):
        """Visits that satisfy schedule requirements (anything not rejected)."""
        return self.exclude(status=Visit.Status.REJECTED)

    def needs_review(self):
        return self.filter(status=Visit.Status.SUBMITTED)


class Visit(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Awaiting review"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Returned"

    class Condition(models.TextChoices):
        OK = "ok", "Working properly"
        ATTENTION = "attention", "Needs attention"
        FAILING = "failing", "Failing"

    system = models.ForeignKey(System, on_delete=models.PROTECT, related_name="visits")
    provider = models.ForeignKey(Provider, on_delete=models.PROTECT, related_name="visits")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="submitted_visits",
    )
    visit_date = models.DateField(db_index=True)
    inspected = models.BooleanField("inspection", default=False)
    sampled = models.BooleanField("sampling", default=False)
    pumped = models.BooleanField("pump-out", default=False)
    gallons_pumped = models.PositiveIntegerField(null=True, blank=True)
    condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.OK)
    findings = models.TextField(blank=True)
    lab_name = models.CharField(max_length=200, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SUBMITTED, db_index=True
    )
    has_exceedance = models.BooleanField(default=False, editable=False)
    review_note = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_visits",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    # Random key from the phone so a report retried from the offline outbox is saved once.
    client_ref = models.CharField(max_length=64, blank=True, editable=False)

    objects = VisitQuerySet.as_manager()

    class Meta:
        ordering = ["-visit_date", "-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(inspected=True) | models.Q(sampled=True) | models.Q(pumped=True),
                name="visit_has_service",
                violation_error_message="Choose at least one service you performed.",
            ),
            models.UniqueConstraint(
                fields=["provider", "client_ref"],
                condition=~models.Q(client_ref=""),
                name="unique_client_ref_per_provider",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.reference} · {self.system.permit_number}"

    def get_absolute_url(self) -> str:
        return reverse("service:report_detail", args=[self.pk])

    @property
    def reference(self) -> str:
        year = self.visit_date.year if self.visit_date else ""
        return f"R-{year}-{self.pk or 0:06d}"

    @property
    def services(self) -> list[str]:
        out = []
        if self.inspected:
            out.append("Inspection")
        if self.sampled:
            out.append("Sampling")
        if self.pumped:
            out.append("Pump-out")
        return out

    @property
    def services_label(self) -> str:
        return " · ".join(self.services)

    def refresh_exceedance(self) -> None:
        self.has_exceedance = self.results.exclude(outcome=PermitLimit.Outcome.OK).exists()
        Visit.objects.filter(pk=self.pk).update(has_exceedance=self.has_exceedance)


def photo_upload_to(instance, filename: str) -> str:
    return f"visits/{instance.visit.visit_date:%Y/%m}/{instance.visit_id}-{filename}"


class VisitPhoto(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=photo_upload_to)
    caption = models.CharField(max_length=200, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self) -> str:
        return self.caption or f"Photo {self.pk}"

    def get_absolute_url(self) -> str:
        return reverse("service:photo", args=[self.pk])


class LabResult(models.Model):
    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="results")
    parameter = models.ForeignKey(LabParameter, on_delete=models.PROTECT, related_name="+")
    value = models.DecimalField(max_digits=12, decimal_places=3)
    # Limits are copied at submission so later permit changes don't rewrite history.
    min_limit = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    max_limit = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    outcome = models.CharField(
        max_length=10, choices=PermitLimit.Outcome.choices, default=PermitLimit.Outcome.OK
    )

    class Meta:
        ordering = ["parameter__sort_order", "parameter__name"]
        constraints = [
            models.UniqueConstraint(fields=["visit", "parameter"], name="unique_result_per_visit"),
        ]

    def __str__(self) -> str:
        return f"{self.parameter.code} = {self.value}"

    @property
    def is_exceedance(self) -> bool:
        return self.outcome != PermitLimit.Outcome.OK

    @property
    def limit_label(self) -> str:
        return PermitLimit(
            parameter=self.parameter, min_value=self.min_limit, max_value=self.max_limit
        ).describe()
