from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Min, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from septicdue.core.permissions import county_required
from septicdue.core.utils import today
from septicdue.registry.forms import (
    DocumentForm,
    LimitFormSet,
    NewSystemForm,
    OwnerForm,
    RequirementFormSet,
    SystemForm,
)
from septicdue.registry.models import Document, Owner, Requirement, System, SystemType
from septicdue.registry.timeline import build_timeline
from septicdue.registry.tokens import read_status_token, status_path, status_url

STAGE_FILTERS = {
    "overdue": lambda qs, on: qs.filter(next_due__lt=on),
    "due_soon": lambda qs, on: qs.filter(
        next_due__gte=on, next_due__lte=on + timedelta(days=settings.SEPTICDUE_DUE_SOON_DAYS)
    ),
    "current": lambda qs, on: qs.filter(
        next_due__gt=on + timedelta(days=settings.SEPTICDUE_DUE_SOON_DAYS)
    ),
}


def search_systems(q: str):
    qs = System.objects.all()
    if q:
        qs = qs.filter(
            Q(permit_number__icontains=q)
            | Q(property__parcel_id__icontains=q)
            | Q(property__street_address__icontains=q)
            | Q(property__city__icontains=q)
            | Q(property__owner__name__icontains=q)
        )
    return qs


@county_required
def system_list(request):
    q = request.GET.get("q", "").strip()
    stage = request.GET.get("stage", "")
    type_id = request.GET.get("type", "")
    status = request.GET.get("status", "active")
    on = today()
    qs = (
        search_systems(q)
        .select_related("property__owner", "system_type")
        .annotate(next_due=Min("requirements__next_due_on"))
    )
    if status in ("active", "inactive"):
        qs = qs.filter(status=status)
    if type_id.isdigit():
        qs = qs.filter(system_type_id=int(type_id))
    if stage in STAGE_FILTERS:
        qs = STAGE_FILTERS[stage](qs, on)
    qs = qs.order_by("next_due", "permit_number")
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    for system in page:
        system.days_until = (system.next_due - on).days if system.next_due else None
    return render(
        request,
        "registry/system_list.html",
        {
            "page": page,
            "q": q,
            "stage": stage,
            "type_id": type_id,
            "status": status,
            "system_types": SystemType.objects.all(),
        },
    )


def _system_queryset():
    return System.objects.select_related("property__owner", "system_type").prefetch_related(
        Prefetch("requirements", queryset=Requirement.objects.order_by("next_due_on")),
        "limits__parameter",
    )


@county_required
def system_detail(request, pk: int):
    system = get_object_or_404(_system_queryset(), pk=pk)
    next_req = system.next_requirement
    return render(
        request,
        "registry/system_detail.html",
        {
            "system": system,
            "next_req": next_req,
            "next_days": next_req.days_until_due() if next_req else None,
            "requirements": list(system.requirements.all()),
            "timeline": build_timeline(system),
            "documents": system.documents.all(),
            "document_form": DocumentForm(),
            "homeowner_url": status_url(system.pk),
        },
    )


@county_required
def system_create(request):
    form = NewSystemForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        system = form.save()
        messages.success(request, f"Registered permit {system.permit_number}.")
        return redirect(system)
    return render(request, "registry/system_create.html", {"form": form})


@county_required
def system_edit(request, pk: int):
    system = get_object_or_404(System.objects.select_related("property__owner"), pk=pk)
    owner = system.property.owner or Owner(name="")
    data = request.POST if request.method == "POST" else None
    form = SystemForm(data, instance=system, prefix="system")
    owner_form = OwnerForm(
        data, instance=owner, prefix="owner", optional=system.property.owner_id is None
    )
    requirements = RequirementFormSet(data, instance=system, prefix="req")
    limits = LimitFormSet(data, instance=system, prefix="limit")
    if request.method == "POST" and all(
        f.is_valid() for f in (form, owner_form, requirements, limits)
    ):
        with transaction.atomic():
            form.save()
            if owner_form.cleaned_data.get("name"):
                saved_owner = owner_form.save()
                if system.property.owner_id != saved_owner.pk:
                    system.property.owner = saved_owner
                    system.property.save(update_fields=["owner"])
            requirements.save()
            limits.save()
            system.recompute_schedule()
        messages.success(request, "Saved.")
        return redirect(system)
    return render(
        request,
        "registry/system_edit.html",
        {
            "system": system,
            "form": form,
            "owner_form": owner_form,
            "requirements": requirements,
            "limits": limits,
        },
    )


@county_required
@require_POST
def document_upload(request, pk: int):
    system = get_object_or_404(System, pk=pk)
    form = DocumentForm(request.POST, request.FILES)
    if form.is_valid():
        doc = form.save(commit=False)
        doc.system = system
        doc.uploaded_by = request.user
        doc.save()
        messages.success(request, f"Added {doc.title}.")
    else:
        errors = "; ".join(e for errs in form.errors.values() for e in errs)
        messages.error(request, f"Document not added: {errors}")
    return redirect(system)


@county_required
def document_download(request, pk: int):
    doc = get_object_or_404(Document, pk=pk)
    try:
        handle = doc.file.open("rb")
    except FileNotFoundError as exc:
        raise Http404("File missing from storage.") from exc
    return FileResponse(handle, as_attachment=False, filename=doc.file.name.rsplit("/", 1)[-1])


def homeowner_status(request, token: str):
    """Public, plain-language status page reached from a letter or text."""
    system_id = read_status_token(token)
    if system_id is None:
        raise Http404("This link is not valid.")
    system = get_object_or_404(_system_queryset(), pk=system_id)
    reqs = [r for r in system.requirements.all() if r.next_due_on]
    on = today()
    for req in reqs:
        req.days = req.days_until_due(on)
    upcoming = sorted(reqs, key=lambda r: r.next_due_on)
    recent = system.visits.counted().select_related("provider").order_by("-visit_date")[:6]
    response = render(
        request,
        "registry/homeowner_status.html",
        {
            "system": system,
            "upcoming": upcoming,
            "next_req": upcoming[0] if upcoming else None,
            "recent": recent,
        },
    )
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def homeowner_lookup(request):
    """Find your status page with the permit number and ZIP code from a letter."""
    error = None
    permit = request.GET.get("permit", "").strip()
    zip_code = request.GET.get("zip", "").strip()
    if permit or zip_code:
        system = (
            System.objects.filter(
                permit_number__iexact=permit, property__postal_code__iexact=zip_code
            )
            .only("pk")
            .first()
            if permit and zip_code
            else None
        )
        if system:
            return redirect(status_path(system.pk))
        error = "We couldn't find a system with that permit number and ZIP code."
    return render(
        request,
        "registry/homeowner_lookup.html",
        {"error": error, "permit": permit, "zip": zip_code},
    )
