from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from septicdue.service.models import Visit


@receiver(post_save, sender=Visit)
@receiver(post_delete, sender=Visit)
def recompute_schedule_after_visit_change(sender, instance: Visit, **kwargs):
    """Any added, edited, returned or deleted visit can move a due date."""
    instance.system.recompute_schedule()
