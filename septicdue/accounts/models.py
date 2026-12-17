from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Provider(models.Model):
    """A licensed company that pumps, inspects or samples septic systems."""

    name = models.CharField(max_length=200)
    license_number = models.CharField(max_length=60, unique=True)
    license_expires_on = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    active = models.BooleanField(
        default=True, help_text="Inactive providers cannot sign in or submit reports."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @property
    def license_current(self) -> bool:
        return self.license_expires_on is None or self.license_expires_on >= timezone.localdate()


class User(AbstractUser):
    class Role(models.TextChoices):
        COUNTY = "county", "County staff"
        PROVIDER = "provider", "Service provider"

    # Least privilege by default: a provider-role user with no provider sees nothing.
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PROVIDER)
    provider = models.ForeignKey(
        Provider,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="users",
        help_text="Required for service provider accounts.",
    )
    phone = models.CharField(max_length=40, blank=True)

    def clean(self):
        super().clean()
        if self.role == self.Role.PROVIDER and not self.provider_id and not self.is_superuser:
            raise ValidationError({"provider": "Service provider accounts need a provider."})
        if self.role == self.Role.COUNTY and self.provider_id:
            raise ValidationError({"provider": "County staff accounts are not tied to a provider."})

    @property
    def is_county(self) -> bool:
        return self.is_active and (self.is_superuser or self.role == self.Role.COUNTY)

    @property
    def is_provider_user(self) -> bool:
        return (
            self.is_active
            and self.role == self.Role.PROVIDER
            and self.provider_id is not None
            and self.provider.active
        )

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.username
