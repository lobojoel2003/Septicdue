import csv

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from septicdue.compliance.letters import create_batch, render_pdf
from septicdue.compliance.models import Letter, LetterBatch, LetterTemplate, Stage
from septicdue.compliance.queue import build_queue
from septicdue.core.permissions import county_required
from septicdue.core.utils import today
from septicdue.registry.models import ServiceKind, SystemType


def _queue_from_request(params):
    stage = params.get("stage", "")
    stages = {stage} if stage in Stage.values else None
    if stage == "overdue_all":
        stages = {Stage.OVERDUE, Stage.ESCALATED}
    kind = params.get("kind", "")
    type_id = params.get("type", "")
    return build_queue(
        stages=stages,
        kind=kind if kind in ServiceKind.values else None,
        system_type_id=int(type_id) if type_id.isdigit() else None,
        search=params.get("q", "").strip() or None,
    )


@county_required
def queue(request):
    items = _queue_from_request(request.GET)
    if request.GET.get("format") == "csv":
        return _queue_csv(items)
    ready = [i for i in items if i.letter_due and i.can_mail]
    missing_templates = [
        Stage(s).label for s in Stage.values if LetterTemplate.for_stage(s) is None
    ]
    page = Paginator(items, 100).get_page(request.GET.get("page"))
    return render(
        request,
        "compliance/queue.html",
        {
            "page": page,
            "items_total": len(items),
            "ready_count": len(ready),
            "stage": request.GET.get("stage", ""),
            "kind": request.GET.get("kind", ""),
            "type_id": request.GET.get("type", ""),
            "q": request.GET.get("q", ""),
            "stages": Stage.choices,
            "kinds": ServiceKind.choices,
            "system_types": SystemType.objects.all(),
            "missing_templates": missing_templates,
            "querystring": request.GET.urlencode(),
        },
    )


def _cell(value) -> str:
    """Neutralize spreadsheet formulas in exported text (CSV injection)."""
    text = str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _queue_csv(items) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="septic-queue-{today()}.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "permit_number",
            "parcel_id",
            "address",
            "owner",
            "system_type",
            "stage",
            "days_overdue",
            "items_due",
            "earliest_due",
            "last_letter",
        ]
    )
    for item in items:
        system = item.system
        row = [
            system.permit_number,
            system.property.parcel_id,
            system.property.full_address,
            item.owner.name if item.owner else "",
            system.system_type.name,
            item.stage_label,
            item.days_overdue,
            "; ".join(r.get_kind_display() for r in item.requirements),
            min(r.next_due_on for r in item.requirements).isoformat(),
            timezone.localdate(item.last_letter.created_at).isoformat() if item.last_letter else "",
        ]
        writer.writerow([_cell(value) for value in row])
    return response


@county_required
@require_POST
def write_letters(request):
    items = _queue_from_request(request.POST)
    selected = request.POST.getlist("system")
    if selected:
        chosen = {int(s) for s in selected if s.isdigit()}
        items = [i for i in items if i.system.pk in chosen]
    else:
        items = [i for i in items if i.letter_due]
    batch = create_batch(items, user=request.user)
    if batch is None:
        messages.warning(
            request,
            "No letters written. Systems need an owner with a mailing address and an active "
            "letter template for their stage.",
        )
        return redirect("compliance:queue")
    count = batch.letters.count()
    messages.success(request, f"Wrote {count} letter{'s' if count != 1 else ''}. Ready to print.")
    return redirect(batch)


@county_required
def batch_list(request):
    batches = (
        LetterBatch.objects.select_related("created_by")
        .annotate(count=Count("letters"))
        .order_by("-created_at")
    )
    page = Paginator(batches, 30).get_page(request.GET.get("page"))
    return render(request, "compliance/batch_list.html", {"page": page})


@county_required
def batch_detail(request, pk: int):
    batch = get_object_or_404(LetterBatch.objects.select_related("created_by"), pk=pk)
    letters = batch.letters.select_related("system__property").order_by("recipient_name")
    return render(request, "compliance/batch_detail.html", {"batch": batch, "letters": letters})


@county_required
def batch_pdf(request, pk: int):
    batch = get_object_or_404(LetterBatch, pk=pk)
    letters = batch.letters.select_related("system__property").order_by("recipient_name")
    response = HttpResponse(render_pdf(letters), content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="septic-letters-{batch.pk}.pdf"'
    return response


@county_required
def letter_pdf(request, pk: int):
    letter = get_object_or_404(Letter.objects.select_related("system__property"), pk=pk)
    response = HttpResponse(render_pdf([letter]), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="septic-letter-{letter.pk}.pdf"'
    return response


@county_required
@require_POST
def batch_mark_mailed(request, pk: int):
    batch = get_object_or_404(LetterBatch, pk=pk)
    batch.mailed_on = today()
    batch.save(update_fields=["mailed_on"])
    messages.success(request, "Marked as mailed.")
    return redirect(batch)
