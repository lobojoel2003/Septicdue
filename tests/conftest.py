import io
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from septicdue.accounts.models import Provider, User
from septicdue.core.models import Jurisdiction
from septicdue.core.utils import today
from septicdue.notify.sms import LocmemBackend
from septicdue.registry.models import Owner, Property, System, SystemType


@pytest.fixture(autouse=True)
def _clear_sms_outbox():
    LocmemBackend.outbox.clear()
    yield
    LocmemBackend.outbox.clear()


@pytest.fixture
def jurisdiction(db):
    j = Jurisdiction.load()
    j.name = "Test County"
    j.phone = "(508) 555-0100"
    j.email = "septic@example.gov"
    j.sms_sender_name = "Test County Health"
    j.save()
    return j


@pytest.fixture
def ia_type(db):
    # Seeded by registry.0002: inspection 6, sampling 3, pumping 36; BOD5/TSS/TN/pH limits.
    return SystemType.objects.get(name="Nitrogen-reducing I/A system")


@pytest.fixture
def provider(db):
    return Provider.objects.create(name="Bayside Septic", license_number="SP-1")


@pytest.fixture
def other_provider(db):
    return Provider.objects.create(name="Other Pumping", license_number="SP-2")


@pytest.fixture
def county_user(db):
    return User.objects.create_user(
        "inspector", "inspector@example.gov", "pw-county-123", role=User.Role.COUNTY
    )


@pytest.fixture
def provider_user(provider):
    return User.objects.create_user(
        "pumper",
        "pumper@example.com",
        "pw-provider-123",
        role=User.Role.PROVIDER,
        provider=provider,
    )


@pytest.fixture
def county_client(client, county_user):
    client.force_login(county_user)
    return client


@pytest.fixture
def provider_client(client, provider_user):
    client.force_login(provider_user)
    return client


@pytest.fixture
def owner(db):
    return Owner.objects.create(
        name="Pat Morgan",
        mailing_line1="12 Shore Road",
        mailing_city="Cedar Hollow",
        mailing_state="MA",
        mailing_postal_code="02991",
        email="pat@example.com",
        phone="508-555-0199",
        sms_opt_in=True,
    )


@pytest.fixture
def make_system(db, ia_type, owner, jurisdiction):
    counter = {"n": 0}

    def make(installed_days_ago=400, system_type=None, owner=owner, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        prop = Property.objects.create(
            parcel_id=f"P-{n:03d}",
            street_address=f"{n} Shore Road",
            city="Cedar Hollow",
            state="MA",
            postal_code="02991",
            owner=owner,
        )
        system = System.objects.create(
            property=prop,
            system_type=system_type or ia_type,
            permit_number=f"SEP-{n:04d}",
            installed_on=today() - timedelta(days=installed_days_ago),
            **kwargs,
        )
        system.apply_type_defaults()
        return system

    return make


@pytest.fixture
def system(make_system):
    return make_system()


def make_image(name="photo.jpg", size=(1200, 800), fmt="JPEG") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, (80, 120, 90)).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


@pytest.fixture
def image():
    return make_image
