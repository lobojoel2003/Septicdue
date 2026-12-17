from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from septicdue.accounts.models import Provider
from septicdue.core.permissions import county_required, is_county, is_provider, provider_required
from septicdue.core.utils import safe_next
from septicdue.registry.models import Requirement, System
from septicdue.registry.views import search_systems
from septicdue.service.forms import ReviewForm, VisitForm
from septicdue.service.models import Visit, VisitPhoto
from septicdue.service.services import review_visit, submit_visit

# --- County review ----------------------------------------------------------


@county_required
def report_list(request):
    status = request.GET.get("status", Visit.Status.SUBMITTED)
    provider_id = request.GET.get("provider", "")
    flagged = request.GET.get("flagged") == "1"
    qs = Visit.objects.select_related("system__property", "provider").annotate(
        photo_count=Count("photos")
    )
    if status in Visit.Status.values:
        qs = qs.filter(status=status)
    if provider_id.isdigit():
        qs = qs.filter(provider_id=int(provider_id))
    if flagged:
        qs = qs.filter(Q(has_exceedance=True) | ~Q(condition=Visit.Condition.OK))
    page = Paginator(qs.order_by("-submitted_at"), 50).get_page(request.GET.get("page"))
    return render(
        request,
        "service/report_list.html",
        {
            "page": page,
            "status": status,
            "provider_id": provider_id,
            "flagged": flagged,
            "providers": Provider.objects.all(),
            "statuses": Visit.Status.choices,
            "awaiting": Visit.objects.needs_review().count(),
        },
    )


def _visit_queryset():
    return Visit.objects.select_related(
        "system__property__owner", "system__system_type", "provider", "submitted_by", "reviewed_by"
    ).prefetch_related("results__parameter", "photos")


@county_required
def report_detail(request, pk: int):
    visit = get_object_or_404(_visit_queryset(), pk=pk)
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        accept = form.cleaned_data["decision"] == "accept"
        review_visit(visit, request.user, accept=accept, note=form.cleaned_data["note"])
        messages.success(
            request, f"{visit.reference} {'accepted' if accept else 'returned to the provider'}."
        )
        next_visit = Visit.objects.needs_review().order_by("submitted_at").first()
        return redirect(next_visit or "service:report_list")
    return render(request, "service/report_detail.html", {"visit": visit, "form": form})


def visit_photo(request, pk: int):
    """Serve a visit photo to county staff or the provider that took it."""
    if not request.user.is_authenticated:
        raise Http404
    photo = get_object_or_404(VisitPhoto.objects.select_related("visit"), pk=pk)
    allowed = is_county(request.user) or (
        is_provider(request.user) and photo.visit.provider_id == request.user.provider_id
    )
    if not allowed:
        raise PermissionDenied
    try:
        handle = photo.image.open("rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    response = FileResponse(handle, content_type="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response


# --- Provider portal ----------------------------------------------------------


@provider_required
def provider_home(request):
    q = request.GET.get("q", "").strip()
    results = []
    if len(q) >= 2:
        results = (
            search_systems(q)
            .filter(status=System.Status.ACTIVE)
            .select_related("property", "system_type")
            .prefetch_related("requirements")[:25]
        )
    recent = (
        Visit.objects.filter(provider=request.user.provider)
        .select_related("system__property")
        .order_by("-submitted_at")[:15]
    )
    returned = Visit.objects.filter(
        provider=request.user.provider, status=Visit.Status.REJECTED
    ).count()
    return render(
        request,
        "service/provider_home.html",
        {"q": q, "results": results, "recent": recent, "returned": returned},
    )


def _wants_json(request) -> bool:
    return request.headers.get("X-Septicdue-Async") == "1"


@provider_required
def provider_visit_new(request, system_pk: int):
    system = get_object_or_404(
        System.objects.select_related("property", "system_type").filter(
            status=System.Status.ACTIVE
        ),
        pk=system_pk,
    )
    if request.method == "POST":
        client_ref = request.POST.get("client_ref", "").strip()[:64]
        if client_ref:
            existing = Visit.objects.filter(
                provider=request.user.provider, client_ref=client_ref
            ).first()
            if existing:  # a retried submission: answer as if it just succeeded
                done = reverse("provider:visit_done", args=[existing.pk])
                if _wants_json(request):
                    return JsonResponse(
                        {"ok": True, "reference": existing.reference, "redirect": done}
                    )
                return redirect(done)
        form = VisitForm(request.POST, request.FILES, system=system)
        if form.is_valid():
            try:
                visit = submit_visit(form, system, request.user, client_ref=client_ref)
            except IntegrityError:
                if not client_ref:
                    raise
                # The same report raced in on another connection: answer with that one.
                visit = Visit.objects.get(provider=request.user.provider, client_ref=client_ref)
            done = reverse("provider:visit_done", args=[visit.pk])
            if _wants_json(request):
                return JsonResponse({"ok": True, "reference": visit.reference, "redirect": done})
            return redirect(done)
        if _wants_json(request):
            errors = {
                field: [e["message"] for e in errs]
                for field, errs in form.errors.get_json_data().items()
            }
            return JsonResponse({"ok": False, "errors": errors}, status=400)
    else:
        form = VisitForm(system=system)
    requirements = Requirement.objects.filter(system=system).order_by("next_due_on")
    return render(
        request,
        "service/provider_visit_form.html",
        {"system": system, "form": form, "requirements": requirements},
    )


@provider_required
def provider_visit_done(request, pk: int):
    visit = get_object_or_404(_visit_queryset(), pk=pk, provider=request.user.provider)
    return render(request, "service/provider_visit_done.html", {"visit": visit})


@provider_required
def provider_report_detail(request, pk: int):
    visit = get_object_or_404(_visit_queryset(), pk=pk, provider=request.user.provider)
    return render(request, "service/provider_report_detail.html", {"visit": visit})


@county_required
@require_POST
def report_quick_review(request, pk: int):
    """Accept straight from the review list."""
    visit = get_object_or_404(Visit, pk=pk, status=Visit.Status.SUBMITTED)
    review_visit(visit, request.user, accept=True)
    messages.success(request, f"{visit.reference} accepted.")
    return redirect(safe_next(request, reverse("service:report_list")))
