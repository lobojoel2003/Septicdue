import json
from datetime import timedelta

from django.db import connection
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control, never_cache

from septicdue.compliance.queue import build_queue
from septicdue.core.models import Jurisdiction
from septicdue.core.permissions import county_required, is_county, is_provider
from septicdue.core.utils import add_months, today
from septicdue.registry.models import System
from septicdue.service.models import Visit
from septicdue.version import get_build_info


def home(request):
    if is_county(request.user):
        return redirect("dashboard")
    if is_provider(request.user):
        return redirect("provider:home")
    return render(request, "core/landing.html")


def monthly_reports(months: int = 12) -> list[dict]:
    """Reports per month, oldest first, including empty months."""
    first = add_months(today().replace(day=1), -(months - 1))
    rows = (
        Visit.objects.filter(visit_date__gte=first)
        .annotate(month=TruncMonth("visit_date"))
        .values("month")
        .annotate(total=Count("id"), flagged=Count("id", filter=Q(has_exceedance=True)))
    )
    by_month = {r["month"]: r for r in rows}
    out = []
    for i in range(months):
        month = add_months(first, i)
        row = by_month.get(month, {"total": 0, "flagged": 0})
        out.append(
            {
                "month": month,
                "total": row["total"],
                "flagged": row["flagged"],
            }
        )
    return out


CHART_W, CHART_H, CHART_PAD_B, CHART_PAD_T = 640, 200, 24, 18


def bar_chart(rows: list[dict]) -> dict:
    """SVG geometry for a single-series column chart with rounded data ends."""
    n = len(rows) or 1
    slot = CHART_W / n
    width = max(6.0, slot - 10)
    plot_h = CHART_H - CHART_PAD_B - CHART_PAD_T
    peak = max((r["total"] for r in rows), default=0) or 1
    baseline = CHART_H - CHART_PAD_B
    bars = []
    for i, row in enumerate(rows):
        h = plot_h * row["total"] / peak
        x = i * slot + (slot - width) / 2
        y = baseline - h
        r = min(4.0, h / 2, width / 2)
        if h > 0:
            path = (
                f"M{x:.1f},{baseline:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
                f"H{x + width - r:.1f} Q{x + width:.1f},{y:.1f} {x + width:.1f},{y + r:.1f} "
                f"V{baseline:.1f} Z"
            )
        else:
            path = ""
        bars.append(
            {
                **row,
                "path": path,
                "cx": round(x + width / 2, 1),
                "top": round(y, 1),
                "hit_x": round(i * slot + 1, 1),
                "hit_w": round(slot - 2, 1),
            }
        )
    return {
        "bars": bars,
        "width": CHART_W,
        "height": CHART_H,
        "baseline": baseline,
        "label_y": CHART_H - 6,
        "peak": peak,
        "peak_y": CHART_PAD_T,
    }


@county_required
def dashboard(request):
    on = today()
    queue = build_queue(on=on)
    overdue = [i for i in queue if i.days_until < 0]
    due_soon = [i for i in queue if i.days_until >= 0]
    month_start = on.replace(day=1)
    since = on - timedelta(days=90)
    chart = monthly_reports()
    context = {
        "active_systems": System.objects.filter(status=System.Status.ACTIVE).count(),
        "overdue_count": len(overdue),
        "escalated_count": sum(1 for i in overdue if i.stage == "escalated"),
        "due_soon_count": len(due_soon),
        "awaiting_review": Visit.objects.needs_review().count(),
        "reports_this_month": Visit.objects.filter(visit_date__gte=month_start).count(),
        "exceedances_90": Visit.objects.counted()
        .filter(visit_date__gte=since, has_exceedance=True)
        .count(),
        "failing_90": Visit.objects.counted()
        .filter(visit_date__gte=since, condition=Visit.Condition.FAILING)
        .count(),
        "top_overdue": overdue[:8],
        "upcoming": due_soon[:6],
        "recent_reports": Visit.objects.select_related("system__property", "provider").order_by(
            "-submitted_at"
        )[:8],
        "chart": bar_chart(chart),
        "chart_rows": chart,
        "chart_total": sum(m["total"] for m in chart),
    }
    return render(request, "core/dashboard.html", context)


@never_cache
def healthz(request):
    """Liveness and database check for load balancers and container health checks."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_ok = True
    except Exception:
        db_ok = False
    build = get_build_info()
    return JsonResponse(
        {"status": "ok" if db_ok else "error", "database": db_ok, "version": build.full_version},
        status=200 if db_ok else 503,
    )


@cache_control(max_age=300)
def version(request):
    return JsonResponse(get_build_info().as_dict())


@cache_control(max_age=3600)
def manifest(request):
    jurisdiction = Jurisdiction.load()
    data = {
        "name": f"Septicdue · {jurisdiction.name}",
        "short_name": "Septicdue",
        "description": "Submit septic inspections, pump-outs and lab results from the field.",
        "start_url": reverse("provider:home") + "?source=pwa",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#f6f4ef",
        "theme_color": "#1f4d3a",
        "icons": [
            {
                "src": static("septicdue/icons/icon-192.png"),
                "sizes": "192x192",
                "type": "image/png",
            },
            {
                "src": static("septicdue/icons/icon-512.png"),
                "sizes": "512x512",
                "type": "image/png",
            },
            {
                "src": static("septicdue/icons/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    return HttpResponse(json.dumps(data, indent=2), content_type="application/manifest+json")


@never_cache
def service_worker(request):
    """Serve the service worker from the site root so it can control every page."""
    build = get_build_info()
    shell = [
        reverse("offline"),
        static("septicdue/css/app.css"),
        static("septicdue/js/app.js"),
        static("septicdue/js/outbox.js"),
        static("septicdue/js/visit-form.js"),
        static("septicdue/img/logo.svg"),
        static("septicdue/icons/icon-192.png"),
    ]
    body = render(
        request,
        "core/sw.js",
        {"cache_name": f"septicdue-{build.full_version}", "shell": json.dumps(shell)},
        content_type="application/javascript",
    )
    body.headers["Service-Worker-Allowed"] = "/"
    return body


def offline(request):
    return render(request, "core/offline.html")


def csrf_failure(request, reason=""):
    return render(request, "403_csrf.html", status=403)
