import json
from datetime import timedelta

import pytest
from django.urls import reverse

from septicdue.core.utils import today
from septicdue.registry.models import System
from septicdue.service.models import Visit, VisitPhoto

pytestmark = pytest.mark.django_db


def lab_payload(system, **values):
    data = {f"lab_{code}": value for code, value in values.items()}
    return data


def test_provider_home_search(provider_client, system):
    response = provider_client.get(reverse("provider:home"), {"q": system.permit_number})
    assert response.status_code == 200
    assert system.property.street_address in response.content.decode()


def test_provider_home_short_query(provider_client, system):
    response = provider_client.get(reverse("provider:home"), {"q": "S"})
    assert "Type at least two characters" in response.content.decode()


def test_provider_search_hides_inactive_systems(provider_client, system):
    system.status = System.Status.INACTIVE
    system.save()
    response = provider_client.get(reverse("provider:home"), {"q": system.permit_number})
    assert "No active system matches" in response.content.decode()


def test_visit_form_shows_permit_limits(provider_client, system):
    response = provider_client.get(reverse("provider:visit_new", args=[system.pk]))
    html = response.content.decode()
    assert 'data-max="30.000"' in html
    assert "permit limit ≤ 19 mg/L" in html


def test_submit_visit_with_lab_results_and_photo(provider_client, provider_user, system, image):
    url = reverse("provider:visit_new", args=[system.pk])
    data = {
        "visit_date": today().isoformat(),
        "inspected": "on",
        "sampled": "on",
        "condition": "ok",
        "findings": "Blower OK",
        "lab_name": "Barrier Beach Analytical",
        "photos": [image("a.jpg", (3000, 2000)), image("b.png", (400, 400), "PNG")],
        **lab_payload(system, bod5="12", tss="41.5", tn="9", ph="7.1"),
    }
    response = provider_client.post(url, data)
    visit = Visit.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("provider:visit_done", args=[visit.pk])
    assert visit.provider == provider_user.provider
    assert visit.submitted_by == provider_user
    assert visit.status == Visit.Status.SUBMITTED
    assert visit.has_exceedance is True
    outcomes = {r.parameter.code: r.outcome for r in visit.results.all()}
    assert outcomes == {"bod5": "ok", "tss": "high", "tn": "ok", "ph": "ok"}
    tss = visit.results.get(parameter__code="tss")
    assert tss.max_limit == 30
    assert tss.is_exceedance and tss.limit_label == "≤ 30 mg/L"
    photos = list(visit.photos.all())
    assert len(photos) == 2
    assert max(photos[0].image.width, photos[0].image.height) == 2048
    assert photos[0].image.name.endswith(".jpg")
    # The schedule moved.
    assert system.requirements.get(kind="sampling").last_done_on == today()
    done = provider_client.get(response.url)
    assert "Report sent" in done.content.decode()
    assert "outside the permit limits" in done.content.decode()


def test_submit_visit_json_mode(provider_client, system):
    url = reverse("provider:visit_new", args=[system.pk])
    response = provider_client.post(
        url,
        {
            "visit_date": today().isoformat(),
            "pumped": "on",
            "gallons_pumped": "1250",
            "condition": "ok",
            "client_ref": "abc-123",
        },
        headers={"X-Septicdue-Async": "1"},
    )
    payload = response.json()
    assert payload["ok"] is True
    assert payload["reference"].startswith("R-")
    # Retrying the same report (offline outbox) does not create a duplicate.
    again = provider_client.post(
        url,
        {
            "visit_date": today().isoformat(),
            "pumped": "on",
            "gallons_pumped": "1250",
            "condition": "ok",
            "client_ref": "abc-123",
        },
        headers={"X-Septicdue-Async": "1"},
    )
    assert again.json()["redirect"] == payload["redirect"]
    assert Visit.objects.count() == 1
    # Also without JSON.
    third = provider_client.post(
        url,
        {
            "visit_date": today().isoformat(),
            "pumped": "on",
            "gallons_pumped": "1",
            "client_ref": "abc-123",
        },
    )
    assert third.status_code == 302
    assert Visit.objects.count() == 1


def test_submit_visit_validation_errors_json(provider_client, system):
    url = reverse("provider:visit_new", args=[system.pk])
    response = provider_client.post(
        url,
        {"visit_date": today().isoformat(), "condition": "ok"},
        headers={"X-Septicdue-Async": "1"},
    )
    assert response.status_code == 400
    errors = response.json()["errors"]
    assert errors["__all__"] == ["Choose at least one service you performed."]


@pytest.mark.parametrize(
    ("extra", "field", "message"),
    [
        ({"pumped": "on"}, "gallons_pumped", "Enter how many gallons"),
        ({"inspected": "on", "lab_bod5": "10"}, "sampled", "Tick Sampling"),
        ({"sampled": "on"}, "__all__", "Enter at least one lab result"),
        ({"inspected": "on", "visit_date": "2999-01-01"}, "visit_date", "can't be in the future"),
    ],
)
def test_submit_visit_rules(provider_client, system, extra, field, message):
    data = {"visit_date": today().isoformat(), "condition": "ok", **extra}
    response = provider_client.post(
        reverse("provider:visit_new", args=[system.pk]), data, headers={"X-Septicdue-Async": "1"}
    )
    assert response.status_code == 400
    assert message in " ".join(response.json()["errors"][field])
    assert not Visit.objects.exists()


def test_too_many_photos(provider_client, system, image, settings):
    settings.SEPTICDUE_MAX_PHOTOS_PER_VISIT = 1
    response = provider_client.post(
        reverse("provider:visit_new", args=[system.pk]),
        {
            "visit_date": today().isoformat(),
            "inspected": "on",
            "condition": "ok",
            "photos": [image("a.jpg"), image("b.jpg")],
        },
    )
    assert response.status_code == 200
    assert "Attach at most 1 photos" in response.content.decode()


def test_non_image_upload_rejected(provider_client, system):
    from django.core.files.uploadedfile import SimpleUploadedFile

    response = provider_client.post(
        reverse("provider:visit_new", args=[system.pk]),
        {
            "visit_date": today().isoformat(),
            "inspected": "on",
            "condition": "ok",
            "photos": [SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")],
        },
    )
    assert response.status_code == 200
    assert not Visit.objects.exists()


def test_cannot_report_on_inactive_system(provider_client, system):
    system.status = System.Status.INACTIVE
    system.save()
    response = provider_client.get(reverse("provider:visit_new", args=[system.pk]))
    assert response.status_code == 404


def test_provider_sees_only_own_reports(provider_client, provider, system, other_provider):
    mine = Visit.objects.create(
        system=system, provider=provider, visit_date=today(), inspected=True
    )
    theirs = Visit.objects.create(
        system=system, provider=other_provider, visit_date=today(), inspected=True
    )
    assert provider_client.get(reverse("provider:report_detail", args=[mine.pk])).status_code == 200
    assert (
        provider_client.get(reverse("provider:report_detail", args=[theirs.pk])).status_code == 404
    )
    assert provider_client.get(reverse("provider:visit_done", args=[theirs.pk])).status_code == 404


def test_returned_report_banner(provider_client, provider, system):
    Visit.objects.create(
        system=system,
        provider=provider,
        visit_date=today(),
        inspected=True,
        status=Visit.Status.REJECTED,
        review_note="Wrong permit",
    )
    html = provider_client.get(reverse("provider:home")).content.decode()
    assert "1 report returned by the county" in html


def test_photo_access_rules(
    client, provider_client, provider, other_provider, county_user, system, image
):
    visit = Visit.objects.create(
        system=system, provider=provider, visit_date=today(), inspected=True
    )
    photo = VisitPhoto.objects.create(visit=visit, image=image())
    url = reverse("service:photo", args=[photo.pk])
    assert provider_client.get(url).status_code == 200
    provider_client.logout()
    assert client.get(url).status_code == 404
    from septicdue.accounts.models import User

    stranger = User.objects.create_user("x", role=User.Role.PROVIDER, provider=other_provider)
    client.force_login(stranger)
    assert client.get(url).status_code == 403
    client.force_login(county_user)
    response = client.get(url)
    assert response.status_code == 200
    assert response["Content-Type"] == "image/jpeg"


def test_county_pages_forbidden_to_providers(provider_client):
    for name in [
        "dashboard",
        "registry:system_list",
        "compliance:queue",
        "service:report_list",
        "notify:log",
        "imports:parcels",
    ]:
        assert provider_client.get(reverse(name)).status_code == 403


def test_provider_portal_forbidden_to_county(county_client):
    assert county_client.get(reverse("provider:home")).status_code == 403


def test_inactive_provider_locked_out(provider_client, provider):
    provider.active = False
    provider.save()
    assert provider_client.get(reverse("provider:home")).status_code == 403


def test_reference_format(system, provider):
    visit = Visit.objects.create(
        system=system,
        provider=provider,
        visit_date=today() - timedelta(days=1),
        inspected=True,
        sampled=True,
        pumped=True,
    )
    assert visit.reference == f"R-{visit.visit_date.year}-{visit.pk:06d}"
    assert visit.services_label == "Inspection · Sampling · Pump-out"
    assert str(visit).startswith("R-")
    assert json.dumps(visit.services)


def test_integrity_error_without_client_ref_is_not_swallowed(provider_client, system, monkeypatch):
    from django.db import IntegrityError

    from septicdue.service import views

    def boom(*args, **kwargs):
        raise IntegrityError("unrelated")

    monkeypatch.setattr(views, "submit_visit", boom)
    with pytest.raises(IntegrityError):
        provider_client.post(
            reverse("provider:visit_new", args=[system.pk]),
            {"visit_date": today().isoformat(), "inspected": "on", "condition": "ok"},
        )


def test_integrity_error_race_returns_existing_visit(
    provider_client, provider, system, monkeypatch
):
    from django.db import IntegrityError

    from septicdue.service import views

    existing = Visit.objects.create(
        system=system, provider=provider, visit_date=today(), inspected=True, client_ref="r-1"
    )

    def raced(*args, **kwargs):
        raise IntegrityError("duplicate client_ref")

    # Pretend the duplicate arrives between the lookup and the insert.
    real_filter = Visit.objects.filter
    calls = {"n": 0}

    def first_lookup_misses(*args, **kwargs):
        calls["n"] += 1
        qs = real_filter(*args, **kwargs)
        return qs.none() if calls["n"] == 1 else qs

    monkeypatch.setattr(views, "submit_visit", raced)
    monkeypatch.setattr(Visit.objects, "filter", first_lookup_misses)
    response = provider_client.post(
        reverse("provider:visit_new", args=[system.pk]),
        {
            "visit_date": today().isoformat(),
            "inspected": "on",
            "condition": "ok",
            "client_ref": "r-1",
        },
        headers={"X-Septicdue-Async": "1"},
    )
    assert response.json()["redirect"] == reverse("provider:visit_done", args=[existing.pk])
