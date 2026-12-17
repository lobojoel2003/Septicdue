from django.db import models


class Jurisdiction(models.Model):
    """The county or district running this instance. There is exactly one row."""

    name = models.CharField("county or district", max_length=120, default="Example County")
    department = models.CharField(max_length=120, default="Health Department")
    program_name = models.CharField(
        max_length=120,
        default="Septic System Maintenance Program",
        help_text="Shown on letters and the homeowner page.",
    )
    address_line1 = models.CharField(max_length=200, blank=True)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=50, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    signatory_name = models.CharField(max_length=120, blank=True)
    signatory_title = models.CharField(max_length=120, blank=True)
    sms_sender_name = models.CharField(
        max_length=40,
        default="County Health",
        help_text="Short name that starts every text message, e.g. 'Barnstable Health'.",
    )

    class Meta:
        verbose_name = "jurisdiction"
        verbose_name_plural = "jurisdiction"

    def __str__(self) -> str:
        return f"{self.name} {self.department}"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # pragma: no cover - the singleton is never deleted
        return (0, {})

    @classmethod
    def load(cls) -> "Jurisdiction":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def full_name(self) -> str:
        return f"{self.name} {self.department}"

    @property
    def address_lines(self) -> list[str]:
        city_line = " ".join(
            p for p in (f"{self.city}," if self.city else "", self.state, self.postal_code) if p
        )
        return [line for line in (self.address_line1, self.address_line2, city_line) if line]
