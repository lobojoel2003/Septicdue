from django.conf import settings

from septicdue.core.models import Jurisdiction
from septicdue.core.permissions import is_county, is_provider
from septicdue.core.utils import today
from septicdue.version import get_build_info


def _nav_counts() -> dict:
    from septicdue.registry.models import Requirement, System
    from septicdue.service.models import Visit

    overdue = (
        Requirement.objects.filter(system__status=System.Status.ACTIVE, next_due_on__lt=today())
        .values("system_id")
        .distinct()
        .count()
    )
    return {"nav_overdue": overdue, "nav_review": Visit.objects.needs_review().count()}


def septicdue(request):
    user = getattr(request, "user", None)
    county = bool(user and is_county(user))
    context = {
        "jurisdiction": Jurisdiction.load(),
        "build": get_build_info(),
        "user_is_county": county,
        "user_is_provider": bool(user and is_provider(user)),
        "due_soon_days": settings.SEPTICDUE_DUE_SOON_DAYS,
    }
    if county:
        context.update(_nav_counts())
    return context
