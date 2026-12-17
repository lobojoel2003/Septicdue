"""Outbound homeowner messages and inbound replies."""

from django.db import models

from septicdue.registry.models import Owner, Requirement, System


class Message(models.Model):
    class Channel(models.TextChoices):
        SMS = "sms", "Text message"
        EMAIL = "email", "Email"

    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    owner = models.ForeignKey(
        Owner, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages"
    )
    system = models.ForeignKey(
        System, null=True, blank=True, on_delete=models.SET_NULL, related_name="messages"
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    to = models.CharField(max_length=254)
    body = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices)
    gateway_id = models.CharField(max_length=120, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_channel_display()} to {self.to} ({self.status})"


class ReminderLog(models.Model):
    """Records that the reminder for one due date and lead time was handled."""

    requirement = models.ForeignKey(Requirement, on_delete=models.CASCADE, related_name="reminders")
    due_on = models.DateField()
    lead_days = models.SmallIntegerField()
    message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["requirement", "due_on", "lead_days"], name="unique_reminder"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.requirement} due {self.due_on} (−{self.lead_days}d)"


class InboundMessage(models.Model):
    class Action(models.TextChoices):
        OPT_OUT = "opt_out", "Opted out"
        OPT_IN = "opt_in", "Opted back in"
        HELP = "help", "Asked for help"
        NONE = "none", "No action"

    from_number = models.CharField(max_length=40)
    body = models.TextField(blank=True)
    action = models.CharField(max_length=10, choices=Action.choices, default=Action.NONE)
    owners_updated = models.PositiveIntegerField(default=0)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self) -> str:
        return f"From {self.from_number}: {self.body[:40]}"
