# Changelog

All notable changes to Septicdue are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Every container
image also carries a build number and commit (`1.0.0+42.1a2b3c4`), shown in the
app footer and at `/version.json`.

## [Unreleased]

### Fixed

- Releases attach `.env.example` alongside `docker-compose.yml`.

## [1.0.0] - 2026-12-17

The first release: everything a county needs to run an advanced septic
operation-and-maintenance program on its own server.

### Added

- **Registry** of owners, properties (by parcel ID) and septic systems, with
  permit, design and installation records, documents, and per-permit lab limits.
- **System types** with default maintenance intervals and permit limits; six
  starter types and eight common lab parameters ship as editable defaults.
- **Property timeline**: permit, design, installation, every pump-out,
  inspection and lab result, letters and texts, with the next due date in
  large type.
- **Schedules** that recalculate from the service history whenever a report is
  added, edited, returned or deleted.
- **Provider portal** (installable PWA) for licensed providers: find a system,
  report inspections, sampling and pump-outs from a phone, attach photos
  (downscaled on the device), and see lab values checked against the permit's
  limits as they type.
- **Offline outbox**: reports submitted without signal are kept on the phone
  and sent automatically on reconnect, with an idempotency key so retries are
  saved exactly once.
- **County review** of provider reports (accept or return with a note), with
  exceedance and failing-system flags.
- **Overdue queue**, worst first, with stage escalation (due soon, overdue,
  seriously overdue), filters and CSV export.
- **Mail-merge letters**: editable templates per stage, a cooldown so owners
  aren't written to twice, and a print-ready PDF laid out for #10 window
  envelopes with a QR code to the owner's status page.
- **Homeowner reminders** by text (opted-in owners) or email, 30 and 7 days
  before anything is due, in plain language; STOP/START/HELP replies handled.
- **Pluggable SMS gateway**: console, Twilio, generic webhook, or your own class.
- **Homeowner status page** reached by signed link or permit number + ZIP code,
  showing the schedule without any contact details.
- **Parcel import** from assessor CSV or GIS GeoJSON, with automatic column
  detection, explicit mapping, dry runs, ownership-change handling and an
  audit log; available in the browser and as `import_parcels`.
- **Dashboard** with program KPIs, most-overdue systems, latest reports and a
  12-month report chart.
- Strict Content Security Policy, permissions policy, HSTS, secure cookies and
  role-based access (county staff, service providers, homeowners by link).
- Production container image (non-root, health check, gunicorn + WhiteNoise),
  `docker-compose.yml` with a reminder scheduler, CI on Python 3.12–3.14 with
  PostgreSQL, CodeQL, Dependabot, and a tag-driven release pipeline that
  publishes multi-arch images with SBOM and provenance.

[Unreleased]: https://github.com/lobojoel2003/Septicdue/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/lobojoel2003/Septicdue/releases/tag/v1.0.0
