import json
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.urls import reverse

from septicdue.accounts.models import User
from septicdue.core.utils import today
from septicdue.registry.models import Document, Property, Requirement, System
from septicdue.registry.tokens import make_status_token, read_status_token, status_path
from septicdue.service.models import Visit

pytestmark = pytest.mark.django_db


def test_landing_for_anonymous(client, jurisdiction):
    response = client.get("/")
    assert response.status_code == 200
    assert "Check my system" in response.content.decode()


def test_home_redirects_by_role(client, county_user, provider_user):
    client.force_login(county_user)
    assert client.get("/").url == reverse("dashboard")
    client.force_login(provider_user)
    assert client.get("/").url == reverse("provider:home")


def test_county_pages_require_login(client):
    response = client.get(reverse("dashboard"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_login_flow(client, county_user):
    response = client.post(reverse("login"), {"username": "inspector", "password": "pw-county-123"})
    assert response.url == reverse("home")


def test_dashboard(county_client, system, provider):
    Visit.objects.create(
        system=system, provider=provider, visit_date=today(), sampled=True, has_exceedance=True
    )
    Requirement.objects.filter(system=system, kind="pumping").update(
        next_due_on=today() - timedelta(days=90)
    )
    response = county_client.get(reverse("dashboard"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "Most overdue" in html
    assert system.property.street_address in html
    assert "Provider reports per month" in html
    assert response.context["overdue_count"] == 1
    assert response.context["escalated_count"] == 1
    assert len(response.context["chart"]["bars"]) == 12
    assert response.context["chart_total"] == 1


def test_system_list_filters(county_client, system, make_system):
    other = make_system()
    other.status = System.Status.INACTIVE
    other.save()
    html = county_client.get(reverse("registry:system_list")).content.decode()
    assert system.permit_number in html and other.permit_number not in html
    html = county_client.get(reverse("registry:system_list"), {"status": "inactive"}).content
    assert other.permit_number in html.decode()
    for stage in ["overdue", "due_soon", "current"]:
        response = county_client.get(
            reverse("registry:system_list"),
            {"stage": stage, "q": "Shore", "type": system.system_type_id, "status": "all"},
        )
        assert response.status_code == 200


def test_system_detail_timeline(county_client, system, provider):
    system.permit_issued_on = today() - timedelta(days=500)
    system.design_approved_on = today() - timedelta(days=450)
    system.designer = "M. Rivera, P.E."
    system.save()
    Visit.objects.create(
        system=system,
        provider=provider,
        visit_date=today(),
        pumped=True,
        gallons_pumped=1250,
        condition="attention",
        findings="Riser cracked",
    )
    html = county_client.get(system.get_absolute_url()).content.decode()
    for text in [
        "Permit issued",
        "Design approved",
        "System installed",
        "1,250 gal pumped",
        "Needs attention",
        "Riser cracked",
        "Next: Sampling",
    ]:
        assert text in html
    assert "/h/" in html


def test_register_system_on_new_parcel(county_client, ia_type):
    response = county_client.post(
        reverse("registry:system_create"),
        {
            "parcel_id": "NEW-1",
            "street_address": "9 Heron Way",
            "city": "Saltmarsh",
            "owner_name": "Robin Okafor",
            "permit_number": "SEP-9",
            "system_type": ia_type.pk,
            "installed_on": (today() - timedelta(days=30)).isoformat(),
        },
    )
    system = System.objects.get(permit_number="SEP-9")
    assert response.url == system.get_absolute_url()
    assert system.property.owner.name == "Robin Okafor"
    assert system.requirements.count() == 3


def test_register_system_on_existing_parcel(county_client, system, ia_type):
    response = county_client.post(
        reverse("registry:system_create"),
        {
            "parcel_id": system.property.parcel_id,
            "permit_number": "SEP-NEW",
            "system_type": ia_type.pk,
        },
    )
    assert response.status_code == 302
    assert Property.objects.count() == 1
    assert System.objects.get(permit_number="SEP-NEW").property == system.property


def test_register_needs_address_for_new_parcel(county_client, ia_type):
    response = county_client.post(
        reverse("registry:system_create"),
        {"parcel_id": "NOPE", "permit_number": "SEP-X", "system_type": ia_type.pk},
    )
    assert response.status_code == 200
    assert "Enter its address" in response.content.decode()


def _edit_payload(system, **overrides):
    owner = system.property.owner
    data = {
        "system-permit_number": system.permit_number,
        "system-system_type": system.system_type_id,
        "system-status": "active",
        "system-installed_on": system.installed_on.isoformat(),
        "owner-name": owner.name if owner else "",
        "owner-phone": owner.phone if owner else "",
        "owner-sms_opt_in": "on",
        "owner-mailing_line1": "1 New St",
    }
    reqs = list(system.requirements.order_by("pk"))
    data.update(
        {
            "req-TOTAL_FORMS": len(reqs) + 1,
            "req-INITIAL_FORMS": len(reqs),
            "req-MIN_NUM_FORMS": 0,
            "req-MAX_NUM_FORMS": 1000,
        }
    )
    for i, r in enumerate(reqs):
        data.update(
            {
                f"req-{i}-id": r.pk,
                f"req-{i}-system": system.pk,
                f"req-{i}-kind": r.kind,
                f"req-{i}-interval_months": r.interval_months,
                f"req-{i}-starts_on": r.starts_on.isoformat(),
            }
        )
    limits = list(system.limits.order_by("pk"))
    data.update(
        {
            "limit-TOTAL_FORMS": len(limits) + 1,
            "limit-INITIAL_FORMS": len(limits),
            "limit-MIN_NUM_FORMS": 0,
            "limit-MAX_NUM_FORMS": 1000,
        }
    )
    for i, lim in enumerate(limits):
        data.update(
            {
                f"limit-{i}-id": lim.pk,
                f"limit-{i}-system": system.pk,
                f"limit-{i}-parameter": lim.parameter_id,
                f"limit-{i}-max_value": lim.max_value or "",
            }
        )
    data.update(overrides)
    return data


def test_edit_system_changes_interval(county_client, system):
    assert county_client.get(reverse("registry:system_edit", args=[system.pk])).status_code == 200
    req_index = [r.kind for r in system.requirements.order_by("pk")].index("pumping")
    response = county_client.post(
        reverse("registry:system_edit", args=[system.pk]),
        _edit_payload(system, **{f"req-{req_index}-interval_months": 24}),
    )
    assert response.status_code == 302
    pump = system.requirements.get(kind="pumping")
    assert pump.interval_months == 24
    system.property.owner.refresh_from_db()
    assert system.property.owner.mailing_line1 == "1 New St"


def test_edit_system_creates_owner(county_client, make_system):
    system = make_system(owner=None)
    response = county_client.post(
        reverse("registry:system_edit", args=[system.pk]),
        _edit_payload(system, **{"owner-name": "New Owner", "owner-phone": "5085550111"}),
    )
    assert response.status_code == 302
    system.property.refresh_from_db()
    assert system.property.owner.name == "New Owner"


def test_edit_system_validation(county_client, system):
    response = county_client.post(
        reverse("registry:system_edit", args=[system.pk]),
        _edit_payload(system, **{"owner-phone": ""}),
    )
    assert response.status_code == 200
    assert "Add a mobile number" in response.content.decode()


def test_document_upload_and_download(county_client, system):
    upload = SimpleUploadedFile("permit.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    response = county_client.post(
        reverse("registry:document_upload", args=[system.pk]),
        {"kind": "permit", "title": "Permit", "file": upload},
    )
    assert response.status_code == 302
    doc = Document.objects.get()
    download = county_client.get(reverse("registry:document", args=[doc.pk]))
    assert b"".join(download.streaming_content) == b"%PDF-1.4 test"
    html = county_client.get(system.get_absolute_url()).content.decode()
    assert "Permit" in html
    bad = county_client.post(reverse("registry:document_upload", args=[system.pk]), {}, follow=True)
    assert "Document not added" in bad.content.decode()


def test_homeowner_status_page(client, system, provider):
    Visit.objects.create(system=system, provider=provider, visit_date=today(), inspected=True)
    response = client.get(status_path(system.pk))
    html = response.content.decode()
    assert response.status_code == 200
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert "Your maintenance schedule" in html
    assert system.property.owner.phone not in html  # no contact details leak
    assert "Recent service" in html


def test_homeowner_status_states(client, system):
    Requirement.objects.filter(system=system).update(next_due_on=today() - timedelta(days=3))
    assert "overdue" in client.get(status_path(system.pk)).content.decode()
    Requirement.objects.filter(system=system).update(next_due_on=today() + timedelta(days=200))
    assert "You're all set" in client.get(status_path(system.pk)).content.decode()
    system.status = System.Status.INACTIVE
    system.save()
    assert "no longer active" in client.get(status_path(system.pk)).content.decode()


def test_homeowner_token_validation(client):
    assert read_status_token(make_status_token(5)) == 5
    assert read_status_token("garbage") is None
    assert client.get(reverse("homeowner_status", args=["garbage"])).status_code == 404
    from django.core import signing

    other = signing.dumps("x", salt="septicdue.homeowner-status")
    assert read_status_token(other) is None


def test_homeowner_lookup(client, system):
    response = client.get(
        reverse("homeowner_lookup"), {"permit": system.permit_number.lower(), "zip": "02991"}
    )
    assert response.status_code == 302
    assert response.url.startswith("/h/")
    miss = client.get(reverse("homeowner_lookup"), {"permit": system.permit_number, "zip": "1"})
    assert "with that permit number and ZIP code" in miss.content.decode()


def test_healthz_and_version(client):
    response = client.get(reverse("healthz"))
    assert response.json()["status"] == "ok"
    assert response["Cache-Control"].startswith("max-age=0")
    data = client.get(reverse("version")).json()
    assert data["version"] == __import__("septicdue").__version__
    assert "build_number" in data


def test_healthz_reports_database_failure(client, monkeypatch):
    def broken():
        raise RuntimeError("db down")

    monkeypatch.setattr(connection, "cursor", broken)
    response = client.get(reverse("healthz"))
    assert response.status_code == 503


def test_pwa_files(client, jurisdiction):
    manifest = json.loads(client.get(reverse("manifest")).content)
    assert manifest["start_url"].startswith("/provider/")
    assert {i["sizes"] for i in manifest["icons"]} == {"192x192", "512x512"}
    sw = client.get(reverse("service_worker"))
    assert sw["Content-Type"].startswith("application/javascript")
    assert sw["Service-Worker-Allowed"] == "/"
    assert b"/offline/" in sw.content
    assert client.get(reverse("offline")).status_code == 200


def test_security_headers(client, jurisdiction):
    response = client.get("/")
    csp = response["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert "geolocation=(self)" in response["Permissions-Policy"]
    assert response["X-Frame-Options"] == "DENY"


def test_csrf_failure_page(client, county_user):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.force_login(county_user)
    response = strict.post(reverse("compliance:write_letters"))
    assert response.status_code == 403
    assert "Please try again" in response.content.decode()


def test_admin_pages_render(client, system, provider):
    admin = User.objects.create_superuser("root", "root@example.gov", "pw-root-12345")
    client.force_login(admin)
    Visit.objects.create(system=system, provider=provider, visit_date=today(), inspected=True)
    for url in [
        "/admin/",
        "/admin/registry/system/",
        f"/admin/registry/system/{system.pk}/change/",
        "/admin/registry/systemtype/1/change/",
        "/admin/service/visit/",
        "/admin/compliance/lettertemplate/1/change/",
        "/admin/accounts/provider/",
        f"/admin/accounts/provider/{provider.pk}/change/",
        "/admin/core/jurisdiction/",
        "/admin/notify/message/",
        "/admin/imports/importrun/",
    ]:
        assert client.get(url).status_code == 200, url
    # The superuser is treated as county staff in the app too.
    assert client.get(reverse("dashboard")).status_code == 200


def test_user_role_validation(provider):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        User(username="a", role=User.Role.PROVIDER).clean()
    with pytest.raises(ValidationError):
        User(username="b", role=User.Role.COUNTY, provider=provider).clean()
    user = User(username="c", first_name="Casey", last_name="B", role=User.Role.COUNTY)
    assert user.display_name == "Casey B"
    assert provider.license_current


def test_password_change_page(provider_client):
    assert provider_client.get(reverse("password_change")).status_code == 200


def test_seed_demo(settings, capsys):
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("seed_demo")
    call_command("seed_demo", "--force", "--systems", "12")
    assert System.objects.count() == 12
    assert User.objects.filter(username="pumper").exists()
    assert Visit.objects.exists()
    with pytest.raises(CommandError, match="already has systems"):
        call_command("seed_demo", "--force")


def test_edit_system_without_owner_keeps_working(county_client, make_system):
    system = make_system(owner=None)
    response = county_client.post(
        reverse("registry:system_edit", args=[system.pk]),
        _edit_payload(system, **{"owner-name": "", "owner-phone": "", "owner-sms_opt_in": ""}),
    )
    assert response.status_code == 302
    system.property.refresh_from_db()
    assert system.property.owner is None


def test_edit_system_with_owner_still_requires_name(county_client, system):
    response = county_client.post(
        reverse("registry:system_edit", args=[system.pk]),
        _edit_payload(system, **{"owner-name": ""}),
    )
    assert response.status_code == 200
