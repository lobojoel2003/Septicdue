import pytest
from django.urls import reverse

from septicdue.core.utils import today
from septicdue.service.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def visit(system, provider):
    return Visit.objects.create(
        system=system, provider=provider, visit_date=today(), inspected=True, findings="All good"
    )


def test_report_list_defaults_to_awaiting(county_client, visit):
    response = county_client.get(reverse("service:report_list"))
    assert visit.reference in response.content.decode()
    accepted = county_client.get(reverse("service:report_list"), {"status": "accepted"})
    assert visit.reference not in accepted.content.decode()


def test_report_list_filters(county_client, visit, provider):
    response = county_client.get(
        reverse("service:report_list"), {"status": "", "provider": provider.pk, "flagged": "1"}
    )
    assert response.status_code == 200
    assert visit.reference not in response.content.decode()


def test_accept_report(county_client, county_user, visit):
    response = county_client.post(
        reverse("service:report_detail", args=[visit.pk]), {"decision": "accept", "note": ""}
    )
    assert response.status_code == 302
    visit.refresh_from_db()
    assert visit.status == Visit.Status.ACCEPTED
    assert visit.reviewed_by == county_user
    assert visit.reviewed_at is not None


def test_reject_requires_note(county_client, visit):
    response = county_client.post(
        reverse("service:report_detail", args=[visit.pk]), {"decision": "reject", "note": ""}
    )
    assert response.status_code == 200
    assert "Say what needs to change" in response.content.decode()
    visit.refresh_from_db()
    assert visit.status == Visit.Status.SUBMITTED


def test_reject_report_reopens_schedule(county_client, visit, system):
    assert system.requirements.get(kind="inspection").last_done_on == today()
    county_client.post(
        reverse("service:report_detail", args=[visit.pk]),
        {"decision": "reject", "note": "Wrong system"},
    )
    visit.refresh_from_db()
    assert visit.status == Visit.Status.REJECTED
    assert system.requirements.get(kind="inspection").last_done_on is None


def test_review_moves_to_next_report(county_client, visit, system, provider):
    second = Visit.objects.create(
        system=system, provider=provider, visit_date=today(), pumped=True, gallons_pumped=900
    )
    response = county_client.post(
        reverse("service:report_detail", args=[visit.pk]), {"decision": "accept"}
    )
    assert response.url == reverse("service:report_detail", args=[second.pk])


def test_quick_accept_with_safe_next(county_client, visit):
    response = county_client.post(
        reverse("service:report_accept", args=[visit.pk]), {"next": "https://evil.example/"}
    )
    assert response.url == reverse("service:report_list")
    visit.refresh_from_db()
    assert visit.status == Visit.Status.ACCEPTED


def test_report_detail_renders_results_and_photos(county_client, visit, image):
    from septicdue.service.models import VisitPhoto

    VisitPhoto.objects.create(visit=visit, image=image())
    html = county_client.get(reverse("service:report_detail", args=[visit.pk])).content.decode()
    assert "All good" in html
    assert reverse("service:photo", args=[visit.photos.get().pk]) in html
