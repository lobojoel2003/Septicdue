"""Import properties and owners from county parcel data (CSV or GeoJSON).

Column names are matched case-insensitively against common assessor and GIS
field names, and any field can be mapped explicitly, e.g.
``{"parcel_id": "MAP_PAR_ID", "street_address": "SITE_ADDR"}``.
"""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction

from septicdue.imports.models import ImportRun
from septicdue.registry.models import Owner, Property

FIELDS = [
    "parcel_id",
    "street_address",
    "city",
    "state",
    "postal_code",
    "latitude",
    "longitude",
    "owner_name",
    "mailing_line1",
    "mailing_line2",
    "mailing_city",
    "mailing_state",
    "mailing_postal_code",
]

ALIASES: dict[str, list[str]] = {
    "parcel_id": ["parcel_id", "parcelid", "parcel", "pid", "pin", "apn", "map_par_id", "loc_id"],
    "street_address": [
        "street_address",
        "site_addr",
        "site_address",
        "siteaddress",
        "situs_address",
        "address",
        "location",
        "full_str",
    ],
    "city": ["city", "site_city", "situs_city", "town", "municipality"],
    "state": ["state", "site_state", "situs_state"],
    "postal_code": ["postal_code", "zip", "zipcode", "zip_code", "site_zip", "situs_zip"],
    "latitude": ["latitude", "lat", "y"],
    "longitude": ["longitude", "lon", "lng", "long", "x"],
    "owner_name": ["owner_name", "owner", "owner1", "own_name", "owner_1"],
    "mailing_line1": ["mailing_line1", "mailing_address", "mail_addr", "own_addr", "owner_addr"],
    "mailing_line2": ["mailing_line2", "mail_addr2", "own_addr2"],
    "mailing_city": ["mailing_city", "mail_city", "own_city", "owner_city"],
    "mailing_state": ["mailing_state", "mail_state", "own_state", "owner_state"],
    "mailing_postal_code": ["mailing_postal_code", "mail_zip", "own_zip", "owner_zip"],
}

MAX_ERRORS = 100


class ImportFormatError(ValueError):
    """The file could not be read as CSV or GeoJSON."""


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = False
    run: ImportRun | None = None

    @property
    def total(self) -> int:
        return self.created + self.updated + self.skipped

    def error(self, message: str) -> None:
        self.skipped += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(message)


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def parse_mapping(text: str) -> dict[str, str]:
    """Parse ``field=COLUMN, field=COLUMN`` into a mapping, validating field names."""
    mapping = {}
    for part in re.split(r"[,\n]", text or ""):
        if not part.strip():
            continue
        if "=" not in part:
            raise ValueError(f"'{part.strip()}' should look like field=COLUMN.")
        target, column = (p.strip() for p in part.split("=", 1))
        if target not in FIELDS:
            raise ValueError(f"Unknown field '{target}'. Use one of: {', '.join(FIELDS)}.")
        mapping[target] = column
    return mapping


def resolve_columns(columns: list[str], mapping: dict[str, str] | None = None) -> dict[str, str]:
    """Map each Septicdue field to a source column name."""
    mapping = mapping or {}
    by_key = {_key(c): c for c in columns}
    resolved = {}
    for target in FIELDS:
        if target in mapping:
            wanted = _key(mapping[target])
            if wanted not in by_key:
                raise ValueError(f"Column '{mapping[target]}' (for {target}) is not in the file.")
            resolved[target] = by_key[wanted]
            continue
        for alias in ALIASES[target]:
            if alias in by_key:
                resolved[target] = by_key[alias]
                break
    if "parcel_id" not in resolved:
        raise ValueError("No parcel ID column found. Map one with parcel_id=COLUMN.")
    return resolved


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def read_csv(raw: bytes) -> tuple[list[str], list[dict]]:
    text = _decode(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = list(reader)
    if not reader.fieldnames:
        raise ImportFormatError("The CSV file has no header row.")
    return list(reader.fieldnames), rows


def _centroid(geometry: dict | None) -> tuple[float, float] | None:
    if not geometry:
        return None
    kind = geometry.get("type")
    coords = geometry.get("coordinates")
    try:
        if kind == "Point":
            return float(coords[0]), float(coords[1])
        if kind == "Polygon":
            ring = coords[0]
        elif kind == "MultiPolygon":
            ring = max((poly[0] for poly in coords), key=len)
        else:
            return None
        points = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
        return sum(xs) / len(xs), sum(ys) / len(ys)
    except (TypeError, ValueError, IndexError, ZeroDivisionError):
        return None


def read_geojson(raw: bytes) -> tuple[list[str], list[dict]]:
    try:
        data = json.loads(_decode(raw))
    except json.JSONDecodeError as exc:
        raise ImportFormatError(f"Not valid GeoJSON: {exc}") from exc
    features = data.get("features") if isinstance(data, dict) else None
    if not isinstance(features, list):
        raise ImportFormatError("GeoJSON must be a FeatureCollection.")
    rows, columns = [], []
    for feature in features:
        props = dict(feature.get("properties") or {})
        center = _centroid(feature.get("geometry"))
        if center:
            props.setdefault("__lon", center[0])
            props.setdefault("__lat", center[1])
        for key in props:
            if key not in columns:
                columns.append(key)
        rows.append(props)
    return columns, rows


def _clean(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _coordinate(value, low: float, high: float) -> Decimal | None:
    text = _clean(value)
    if not text:
        return None
    try:
        number = Decimal(text).quantize(Decimal("0.000001"))
    except InvalidOperation:
        return None
    return number if Decimal(low) <= number <= Decimal(high) else None


def _upsert_owner(prop: Property, row: dict) -> Owner | None:
    name = row.get("owner_name", "")
    if not name:
        return prop.owner
    mailing = {
        "mailing_line1": row.get("mailing_line1", ""),
        "mailing_line2": row.get("mailing_line2", ""),
        "mailing_city": row.get("mailing_city", ""),
        "mailing_state": row.get("mailing_state", ""),
        "mailing_postal_code": row.get("mailing_postal_code", ""),
    }
    owner = prop.owner
    if owner and owner.name.casefold() == name.casefold():
        changed = False
        for attr, value in mailing.items():
            if value and getattr(owner, attr) != value:
                setattr(owner, attr, value)
                changed = True
        if changed:
            owner.save()
        return owner
    # New owner (or a sale): reuse an owner with the same name and mailing address.
    # Without an address a shared name proves nothing, so create a new record.
    existing = None
    if mailing["mailing_line1"]:
        existing = Owner.objects.filter(
            name__iexact=name,
            mailing_line1__iexact=mailing["mailing_line1"],
            mailing_postal_code=mailing["mailing_postal_code"],
        ).first()
    return existing or Owner.objects.create(name=name, **mailing)


def import_rows(
    columns: list[str],
    rows: list[dict],
    mapping: dict[str, str] | None = None,
    dry_run: bool = False,
    first_row: int = 2,
) -> ImportResult:
    """Upsert properties by parcel ID. ``first_row`` numbers rows in error messages."""
    result = ImportResult(dry_run=dry_run)
    resolved = resolve_columns(columns, mapping)
    lat_col = resolved.get("latitude") or ("__lat" if "__lat" in columns else None)
    lon_col = resolved.get("longitude") or ("__lon" if "__lon" in columns else None)
    seen: set[str] = set()
    bad_coordinates = 0

    with transaction.atomic():
        for number, source in enumerate(rows, start=first_row):
            row = {target: _clean(source.get(column)) for target, column in resolved.items()}
            parcel_id = row.get("parcel_id", "")
            if not parcel_id:
                result.error(f"Row {number}: missing parcel ID.")
                continue
            if parcel_id in seen:
                result.error(f"Row {number}: parcel {parcel_id} appears more than once.")
                continue
            seen.add(parcel_id)

            prop = Property.objects.filter(parcel_id=parcel_id).select_related("owner").first()
            created = prop is None
            if created:
                if not row.get("street_address"):
                    result.error(f"Row {number}: parcel {parcel_id} has no street address.")
                    continue
                prop = Property(parcel_id=parcel_id)

            for attr in ("street_address", "city", "state", "postal_code"):
                if row.get(attr):
                    setattr(prop, attr, row[attr][:200])
            lat = _coordinate(source.get(lat_col), -90, 90) if lat_col else None
            lon = _coordinate(source.get(lon_col), -180, 180) if lon_col else None
            if lat is not None and lon is not None:
                prop.latitude, prop.longitude = lat, lon
            elif (
                lat_col and lon_col and (_clean(source.get(lat_col)) or _clean(source.get(lon_col)))
            ):
                bad_coordinates += 1

            prop.owner = _upsert_owner(prop, row)
            prop.save()
            if created:
                result.created += 1
            else:
                result.updated += 1

        if bad_coordinates:
            result.warnings.append(
                f"{bad_coordinates} rows had coordinates outside latitude/longitude range and "
                "kept no location. Reproject the file to WGS 84 (EPSG:4326) to import them."
            )
        if dry_run:
            transaction.set_rollback(True)
    return result


def import_file(
    raw: bytes,
    filename: str,
    file_format: str | None = None,
    mapping: dict[str, str] | None = None,
    dry_run: bool = False,
    user=None,
) -> ImportResult:
    file_format = (file_format or "").lower() or (
        "geojson" if filename.lower().endswith((".geojson", ".json")) else "csv"
    )
    if file_format == "geojson":
        columns, rows = read_geojson(raw)
    elif file_format == "csv":
        columns, rows = read_csv(raw)
    else:
        raise ImportFormatError(f"Unsupported format '{file_format}'. Use csv or geojson.")
    result = import_rows(
        columns,
        rows,
        mapping=mapping,
        dry_run=dry_run,
        first_row=1 if file_format == "geojson" else 2,
    )
    result.run = ImportRun.objects.create(
        created_by=user if getattr(user, "is_authenticated", False) else None,
        filename=filename[:255],
        file_format=file_format,
        dry_run=dry_run,
        created=result.created,
        updated=result.updated,
        skipped=result.skipped,
        errors=result.errors + result.warnings,
    )
    return result
