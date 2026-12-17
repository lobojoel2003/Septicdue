"""Submitting and reviewing provider visits."""

from django.db import transaction
from django.utils import timezone

from septicdue.registry.models import System
from septicdue.service.forms import VisitForm
from septicdue.service.images import normalize_photo
from septicdue.service.models import LabResult, Visit, VisitPhoto


@transaction.atomic
def submit_visit(form: VisitForm, system: System, user, client_ref: str = "") -> Visit:
    visit: Visit = form.save(commit=False)
    visit.client_ref = client_ref[:64]
    visit.system = system
    visit.provider = user.provider
    visit.submitted_by = user
    visit.status = Visit.Status.SUBMITTED
    visit.save()
    for limit, value in form.lab_values().items():
        LabResult.objects.create(
            visit=visit,
            parameter=limit.parameter,
            value=value,
            min_limit=limit.min_value,
            max_limit=limit.max_value,
            outcome=limit.evaluate(value),
        )
    visit.refresh_exceedance()
    for upload in form.cleaned_data.get("photos") or []:
        VisitPhoto.objects.create(visit=visit, image=normalize_photo(upload))
    return visit


@transaction.atomic
def review_visit(visit: Visit, user, accept: bool, note: str = "") -> Visit:
    visit.status = Visit.Status.ACCEPTED if accept else Visit.Status.REJECTED
    visit.review_note = note
    visit.reviewed_by = user
    visit.reviewed_at = timezone.now()
    visit.save()  # the post_save signal recomputes due dates
    return visit
