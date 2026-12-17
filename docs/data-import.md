# Importing parcel data

Septicdue keeps properties and owners in step with the county's parcel data.
Import from **Import parcels** in the sidebar (files up to 50 MB) or from the
command line.

## Formats

- **CSV** with a header row (comma, semicolon, tab or pipe delimited; UTF-8 or Latin-1).
- **GeoJSON** FeatureCollection in WGS 84 (EPSG:4326). Point features keep their
  coordinates; polygons are reduced to the average of their outer ring. Files in
  a state plane projection import without locations, with a warning. Reproject
  them first, e.g. `ogr2ogr -t_srs EPSG:4326 out.geojson in.shp`.

## Columns

Common assessor and GIS names are recognized automatically (case and spacing
don't matter):

| Field | Recognized column names |
|---|---|
| `parcel_id` (required) | `parcel_id`, `parcel`, `pid`, `pin`, `apn`, `map_par_id`, `loc_id` |
| `street_address` | `site_addr`, `site_address`, `situs_address`, `address`, `location`, `full_str` |
| `city` | `city`, `site_city`, `town`, `municipality` |
| `state`, `postal_code` | `state`, `site_state`, `zip`, `zipcode`, `site_zip` |
| `latitude`, `longitude` | `lat`, `latitude`, `y` / `lon`, `lng`, `longitude`, `x` |
| `owner_name` | `owner`, `owner_name`, `owner1`, `own_name` |
| `mailing_line1`, `mailing_line2` | `mail_addr`, `own_addr`, `mailing_address` / `mail_addr2` |
| `mailing_city`, `mailing_state`, `mailing_postal_code` | `mail_city`, `own_city` / `mail_state` / `mail_zip`, `own_zip` |

Anything else can be mapped explicitly: `parcel_id=GIS_PIN, street_address=SITUS`.

## What happens to each row

- Matched to an existing property by parcel ID and updated; otherwise created
  (a new parcel needs a street address).
- Same owner name: mailing address updated, consent to texts kept.
- Different owner name (a sale): a new owner record is attached; the previous
  owner's record and history are kept, and the new owner is **not** opted in to
  texts.
- Rows without a parcel ID, or repeating one, are skipped and reported.
- Every import, including previews, is logged under **Administration → Import runs**.

Always run a preview first (the checkbox is on by default).

## Command line

```bash
septicdue import_parcels parcels.csv --dry-run
septicdue import_parcels parcels.csv --map parcel_id=MAP_PAR_ID --map street_address=SITE_ADDR
septicdue import_parcels parcels.geojson
```

In the container: `docker compose exec web septicdue-entrypoint import_parcels /data/parcels.csv`.
