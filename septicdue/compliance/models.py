"""Reminder letters generated from the overdue queue."""

from django.conf import settings
from django.db import models
from django.urls import reverse

from septicdue.registry.models import System


class Stage(models.TextChoices):
    DUE_SOON = "due_soon", "Due soon"
    OVERDUE = "overdue", "Overdue"
    ESCALATED = "escalated", "Seriously overdue"


class LetterTemplate(models.Model):
    """A mail-merge letter. The body uses Django template syntax.

    Available fields: ``owner_name``, ``property_address``, ``parcel_id``,
    ``permit_number``, ``system_type``, ``items`` (each with ``label``,
    ``phrase``, ``due_on`` and ``days_overdue``), ``services``, ``status_url``,
    ``jurisdiction`` and ``letter_date``.
    """

    name = models.CharField(max_length=120)
    stage = models.CharField(max_length=20, choices=Stage.choices)
    heading = models.CharField(max_length=200)
    body = models.TextField(
        help_text="Blank lines separate paragraphs. Use {{ owner_name }}, {{ services }}, "
        "{{ property_address }}, {{ status_url }} and other fields listed in the docs."
    )
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["stage", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_stage_display()})"

    @classmethod
    def for_stage(cls, stage: str) -> "LetterTemplate | None":
        return cls.objects.filter(stage=stage, active=True).order_by("-updated_at").first()


class LetterBatch(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    mailed_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "letter batches"

    def __str__(self) -> str:
        return f"Batch {self.pk} · {self.created_at:%Y-%m-%d}"

    def get_absolute_url(self) -> str:
        return reverse("compliance:batch_detail", args=[self.pk])


class Letter(models.Model):
    batch = models.ForeignKey(LetterBatch, on_delete=models.CASCADE, related_name="letters")
    system = models.ForeignKey(System, on_delete=models.CASCADE, related_name="letters")
    template = models.ForeignKey(
        LetterTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="letters"
    )
    stage = models.CharField(max_length=20, choices=Stage.choices)
    heading = models.CharField(max_length=200)
    body = models.TextField()
    recipient_name = models.CharField(max_length=200)
    recipient_address = models.TextField()
    items = models.JSONField(default=list)
    status_url = models.URLField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["batch", "recipient_name"]

    def __str__(self) -> str:
        return f"{self.heading} · {self.system.permit_number}"
