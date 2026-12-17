import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from septicdue.imports.models import ImportRun
from septicdue.imports.parcels import (
    ImportFormatError,
    import_file,
    parse_mapping,
    resolve_columns,
)
from septicdue.registry.models import Owner, Property

pytestmark = pytest.mark.django_db

CSV = (
    "MAP_PAR_ID,SITE_ADDR,TOWN,ZIP,OWNER1,OWN_ADDR,OWN_CITY,OWN_STATE,OWN_ZIP,LAT,LON\n"
    "11-001,12 Shore Rd,Cedar Hollow,02991,Pat Morgan,PO Box 5,Cedar Hollow,MA,02991,41.7,-70.3\n"
    "11-002,14 Shore Rd,Cedar Hollow,02991,Lee Silva,14 Shore Rd,Cedar Hollow,MA,02991,,\n"
    ",16 Shore Rd,Cedar Hollow,02991,No Id,,,,,,\n"
    "11-001,12 Shore Rd,Cedar Hollow,02991,Dup,,,,,,\n"
    "11-003,,Cedar Hollow,02991,Missing Address,,,,,,\n"
)


def test_csv_import_with_detected_columns():
    result = import_file(CSV.encode(), "parcels.csv")
    assert (result.created, result.updated, result.skipped) == (2, 0, 3)
    assert any("missing parcel ID" in e for e in result.errors)
    assert any("more than once" in e for e in result.errors)
    assert any("no street address" in e for e in result.errors)
    prop = Property.objects.get(parcel_id="11-001")
    assert prop.street_address == "12 Shore Rd"
    assert str(prop.latitude) == "41.700000"
    assert prop.owner.name == "Pat Morgan"
    assert prop.owner.mailing_line1 == "PO Box 5"
    assert ImportRun.objects.get().created == 2


def test_reimport_updates_and_handles_sale():
    import_file(CSV.encode(), "parcels.csv")
    pat = Owner.objects.get(name="Pat Morgan")
    pat.sms_opt_in = True
    pat.phone = "5085550199"
    pat.save()
    again = (
        "MAP_PAR_ID,SITE_ADDR,OWNER1,OWN_ADDR\n"
        "11-001,12 Shore Road,Pat Morgan,PO Box 9\n"
        "11-002,14 Shore Rd,New Buyer,1 Elm St\n"
    )
    result = import_file(again.encode(), "parcels.csv")
    assert (result.created, result.updated) == (0, 2)
    pat.refresh_from_db()
    assert pat.mailing_line1 == "PO Box 9"
    assert pat.sms_opt_in  # same owner keeps their consent
    sold = Property.objects.get(parcel_id="11-002")
    assert sold.owner.name == "New Buyer"
    assert not sold.owner.sms_opt_in
    assert Owner.objects.filter(name="Lee Silva").exists()  # old owner kept for history


def test_existing_owner_reused():
    Owner.objects.create(name="Pat Morgan", mailing_line1="PO Box 5", mailing_postal_code="02991")
    import_file(CSV.encode(), "parcels.csv")
    assert Owner.objects.filter(name="Pat Morgan").count() == 1


def test_dry_run_saves_nothing():
    result = import_file(CSV.encode(), "parcels.csv", dry_run=True)
    assert result.created == 2
    assert not Property.objects.exists()
    assert ImportRun.objects.get().dry_run


def test_explicit_mapping_and_semicolons():
    data = "pin;where\nA-1;1 Main St\n".encode("latin-1")
    with pytest.raises(ValueError, match="No parcel ID"):
        import_file(b"foo,bar\n1,2\n", "x.csv")
    result = import_file(
        data, "x.csv", mapping=parse_mapping("parcel_id=pin, street_address=where")
    )
    assert result.created == 1
    assert Property.objects.get().street_address == "1 Main St"


def test_mapping_errors():
    with pytest.raises(ValueError, match="should look like"):
        parse_mapping("parcel_id")
    with pytest.raises(ValueError, match="Unknown field"):
        parse_mapping("nope=X")
    with pytest.raises(ValueError, match="not in the file"):
        resolve_columns(["A"], {"parcel_id": "B"})


def test_geojson_import_with_polygon_centroids():
    features = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"LOC_ID": "G-1", "SITE_ADDR": "1 Pond Rd", "OWNER1": "Ana"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[-70.0, 41.0], [-70.0, 41.2], [-70.2, 41.2], [-70.2, 41.0], [-70.0, 41.0]]
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {"LOC_ID": "G-2", "SITE_ADDR": "2 Pond Rd"},
                "geometry": {"type": "Point", "coordinates": [-70.5, 41.5]},
            },
            {
                "type": "Feature",
                "properties": {"LOC_ID": "G-3", "SITE_ADDR": "3 Pond Rd"},
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [
                            [
                                [950000, 2700000],
                                [950010, 2700000],
                                [950010, 2700010],
                                [950000, 2700000],
                            ]
                        ]
                    ],
                },
            },
            {
                "type": "Feature",
                "properties": {"LOC_ID": "G-4", "SITE_ADDR": "4 Pond Rd"},
                "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
            },
        ],
    }
    result = import_file(json.dumps(features).encode(), "parcels.geojson")
    assert result.created == 4
    g1 = Property.objects.get(parcel_id="G-1")
    assert float(g1.latitude) == pytest.approx(41.1)
    assert float(g1.longitude) == pytest.approx(-70.1)
    assert float(Property.objects.get(parcel_id="G-2").latitude) == 41.5
    assert Property.objects.get(parcel_id="G-3").latitude is None
    assert result.warnings and "EPSG:4326" in result.warnings[0]


def test_bad_files():
    with pytest.raises(ImportFormatError):
        import_file(b"{not json", "x.geojson")
    with pytest.raises(ImportFormatError):
        import_file(b'{"type": "Feature"}', "x.json")
    with pytest.raises(ImportFormatError):
        import_file(b"", "x.csv")
    with pytest.raises(ImportFormatError):
        import_file(b"a", "x.shp", file_format="shp")


def test_import_view(county_client):
    upload = SimpleUploadedFile("parcels.csv", CSV.encode(), content_type="text/csv")
    response = county_client.post(
        reverse("imports:parcels"), {"file": upload, "dry_run": "on", "mapping": ""}
    )
    assert response.status_code == 200
    assert "Preview — nothing was saved." in response.content.decode()
    assert not Property.objects.exists()
    upload = SimpleUploadedFile("parcels.csv", CSV.encode(), content_type="text/csv")
    county_client.post(reverse("imports:parcels"), {"file": upload})
    assert Property.objects.count() == 2


def test_import_view_errors(county_client):
    bad = SimpleUploadedFile("x.csv", b"a,b\n1,2\n", content_type="text/csv")
    response = county_client.post(reverse("imports:parcels"), {"file": bad})
    assert "No parcel ID column" in response.content.decode()
    bad_map = SimpleUploadedFile("x.csv", b"a,b\n1,2\n", content_type="text/csv")
    response = county_client.post(reverse("imports:parcels"), {"file": bad_map, "mapping": "zz"})
    assert "should look like" in response.content.decode()


def test_import_command(tmp_path, capsys):
    path = tmp_path / "parcels.csv"
    path.write_text(CSV)
    call_command("import_parcels", str(path), "--map", "parcel_id=MAP_PAR_ID", "--dry-run")
    assert "Would create 2" in capsys.readouterr().out
    call_command("import_parcels", str(path))
    assert Property.objects.count() == 2
    with pytest.raises(CommandError):
        call_command("import_parcels", str(tmp_path / "missing.csv"))
    with pytest.raises(CommandError):
        call_command("import_parcels", str(path), "--map", "bogus=1")


def test_same_name_without_address_is_not_merged():
    first = Owner.objects.create(name="Pat Morgan")
    import_file(b"PIN,SITE_ADDR,OWNER1\nX-1,1 Elm St,Pat Morgan\n", "x.csv")
    prop = Property.objects.get(parcel_id="X-1")
    assert prop.owner.pk != first.pk
