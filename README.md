<p align="center">
  <img src="docs/images/logo.svg" alt="" width="84" height="84">
</p>

<h1 align="center">Septicdue</h1>

<p align="center">
  <strong>Septic maintenance tracking a county can run itself.</strong><br>
  Registry, schedules, provider reports, overdue letters and homeowner reminders — open source, on your own server.
</p>

<p align="center">
  <a href="https://github.com/lobojoel2003/Septicdue/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/lobojoel2003/Septicdue/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/lobojoel2003/Septicdue/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/lobojoel2003/Septicdue?sort=semver&color=1e8a5a"></a>
  <a href="https://github.com/lobojoel2003/Septicdue/pkgs/container/septicdue"><img alt="Container image" src="https://img.shields.io/badge/ghcr.io-septicdue-1f4d3a?logo=docker&logoColor=white"></a>
  <img alt="Python 3.12 to 3.14" src="https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-1f4d3a">
  <img alt="Django 6.1" src="https://img.shields.io/badge/django-6.1-1f4d3a">
  <a href="LICENSE"><img alt="License: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-1f4d3a"></a>
</p>

<p align="center">
  <img src="docs/images/timeline.png" alt="A property's timeline in Septicdue: the next sampling date in large type, followed by every visit, lab result and reminder" width="900">
</p>

---

## Why

Many counties require advanced septic systems to be inspected, sampled and
pumped on a schedule, and service providers must report every visit. Health
departments need to know which systems are overdue; homeowners tend to forget
until a system fails.

- More than one in five U.S. households depend on individual septic or small
  cluster systems ([EPA](https://www.epa.gov/septic/learn-about-septic-systems)).
- Barnstable County, Massachusetts built its own tracking database with an EPA
  grant; it grew to about 2,000 systems and 17,000 sample reports
  ([Onsite Installer](https://www.onsiteinstaller.com/editorial/2016/03/o_m_tracking_database_gains_a_foothold)).
- Virginia runs a state portal where an alternative system report is not
  complete until its fee is paid
  ([VDH](https://www.vdh.virginia.gov/environmental-health/environmental-health-services/onsite-sewage-water-services/onsite-system-operation-and-maintenance-reports/)).
- OnlineRME, a vendor several counties use, charges the service provider $3.50
  per report, rising to $3.75 on January 1, 2027
  ([fee schedule](https://onlinerme.atlassian.net/wiki/spaces/OLSO/pages/5144604/Fee+Schedule)).

Counties either pay a vendor per report or build their own. Septicdue is the
open alternative: a county hosts it, owns its data, and pays nobody per report.

## What it does

### One timeline per property

Permit, design, installation, every pump-out, inspection and lab result,
letters and texts — with the next due date in large type. Due dates recalculate
from the service history the moment a report arrives, is returned or deleted.

### Providers report from a phone

<p align="center">
  <img src="docs/images/provider-and-homeowner.png" alt="Three phone screens: a provider searching for a system, the lab results form flagging total nitrogen above the permit limit, and the homeowner's plain-language status page" width="900">
</p>

The provider portal is an installable web app. A provider finds the system by
permit number or address, ticks what they did, attaches photos (downscaled on
the phone before upload) and enters lab values, each **checked against that
permit's limits as they type**. No signal at the site? The report is saved on
the phone and sent automatically when it reconnects — exactly once.

County staff review each report, accept it or return it with a note, and see
exceedances and failing systems flagged on the dashboard.

### Overdue systems rise up a queue that writes its own letters

<p align="center">
  <img src="docs/images/queue.png" alt="The overdue queue, worst first, with severity bars, what is due, last letter sent and days overdue" width="900">
</p>

The queue sorts every active system that is due soon or overdue, worst first,
and escalates through three stages: *due soon*, *overdue*, *seriously overdue*.
One click writes a letter for every system that needs one — skipping owners
written to recently, and sending a stronger letter when a system slips to a
worse stage. Templates are editable mail-merge text.

<p align="center">
  <img src="docs/images/letter.png" alt="A printed final-notice letter with a table of overdue items and a QR code to the owner's schedule page" width="520">
</p>

Letters print as one PDF, laid out for #10 window envelopes, each with a QR
code to the owner's schedule page.

### Homeowners hear about it before anything is due

Owners who opt in get a plain-language text 30 days and 7 days before a due
date; others get an email. Replies of STOP, START and HELP are handled. The text
gateway is pluggable: Twilio, any HTTP gateway via a webhook, or your own class.

> Example County Health: the septic system at 189 Cranberry Bog Road is due for
> effluent sampling by Dec 22. Any licensed provider can do it and will report
> it to us. Details: https://septic.example.gov/h/… Reply STOP to opt out.

### And the rest

- **Dashboard** with program numbers, the most overdue systems, latest reports
  and a 12-month report chart. Light and dark themes.
- **Parcel import** from the assessor's CSV or a GIS GeoJSON export, with
  automatic column detection, dry runs and ownership-change handling.
- **System types** carry default intervals and permit limits; six starter types
  (aerobic treatment units, nitrogen-reducing I/A, sand filters, mounds, drip,
  conventional) and eight lab parameters ship as editable defaults.
- **Homeowner page** by signed link or permit number + ZIP — shows the
  schedule, never contact details.
- **Audit-friendly**: every letter, text, reply and import is recorded.

<details>
<summary><strong>Dark mode</strong></summary>
<p align="center"><img src="docs/images/dashboard-dark.png" alt="The dashboard in dark mode" width="900"></p>
</details>

<p align="center">
  <img src="docs/images/dashboard.png" alt="The county dashboard with key numbers, most overdue systems, latest reports and coming-due lists" width="900">
</p>

## Quick start

You need Docker with Compose.

```bash
git clone https://github.com/lobojoel2003/Septicdue.git
cd Septicdue
cp .env.example .env
```

Put a secret key in `.env`:

```bash
echo "SEPTICDUE_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')" >> .env
```

Start PostgreSQL, the web app and the reminder scheduler:

```bash
docker compose up -d
```

Either load a fictional demo county (sign in as `admin` or `pumper`, password `septicdue-demo`):

```bash
docker compose exec web septicdue-entrypoint seed_demo --force
```

…or create your own administrator:

```bash
docker compose exec web septicdue-entrypoint createsuperuser
```

Open <http://localhost:8000>. Set your county's name, address and letter
signature under **Administration → Jurisdiction**, review the system types and
lab limits, then [import your parcels](docs/data-import.md).

For a real deployment (TLS, backups, email, texts) see
[docs/deployment.md](docs/deployment.md).

## Who uses what

| Role | Signs in? | Sees |
|---|---|---|
| County staff | Yes (`role = county staff`) | Dashboard, registry, queue, letters, reports, messages, imports, admin |
| Service provider | Yes (`role = service provider`, tied to a provider company) | Provider portal: search systems, submit visits, their own reports |
| Homeowner | No | Their system's schedule, by signed link or permit number + ZIP |

Accounts are created in **Administration → Users**. New accounts default to the
least-privileged role.

## Daily jobs

Two management commands drive the program. The Compose file runs the first one
for you; on other hosts, schedule them with cron or a systemd timer.

| Command | When | Does |
|---|---|---|
| `send_reminders` | Daily | Texts or emails owners whose maintenance is coming due |
| `write_letters --pdf letters.pdf` | Weekly, optional | Writes letters for the whole queue without opening the browser |
| `import_parcels parcels.csv` | Whenever the assessor publishes | Keeps addresses and owners current |
| `recompute_schedules` | After bulk edits | Rebuilds every due date from history |

Run any of them in the container with `septicdue-entrypoint <command>`, or with
`python -m septicdue <command>` where the package is installed.

## Configuration

Everything is an environment variable; [`.env.example`](.env.example) lists
them and [docs/configuration.md](docs/configuration.md) explains each one. The
ones you'll touch first:

| Variable | Default | Purpose |
|---|---|---|
| `SEPTICDUE_SECRET_KEY` | — (required) | Django secret key |
| `DATABASE_URL` | SQLite file | `postgres://user:pass@host:5432/db` |
| `SEPTICDUE_ALLOWED_HOSTS` | `localhost` | Host names the site answers to |
| `SEPTICDUE_PUBLIC_URL` | `http://localhost:8000` | Base URL printed on letters, QR codes and texts |
| `SEPTICDUE_HTTPS` | on (off in debug) | Secure cookies, HTTPS redirect, HSTS |
| `SEPTICDUE_SMS_BACKEND` | console | `TwilioBackend`, `WebhookBackend`, `DisabledBackend` |
| `SEPTICDUE_REMINDER_DAYS` | `30,7` | Days before a due date to remind owners |
| `SEPTICDUE_DUE_SOON_DAYS` | `30` | Window for the *due soon* stage |
| `SEPTICDUE_ESCALATE_AFTER_DAYS` | `60` | Days overdue before a final notice |

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export SEPTICDUE_DEBUG=1
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

```bash
pytest --cov                    # 145 tests, SQLite by default
DATABASE_URL=postgres://… pytest  # the same suite on PostgreSQL
ruff check . && ruff format --check .
```

### How it's built

- **Django 6.1** and **PostgreSQL** (SQLite works for trials), server-rendered
  pages, one stylesheet, a few small scripts, no build step and no inline
  JavaScript or CSS — the app runs under a strict Content Security Policy.
- **ReportLab** for letters (no system libraries needed), **Pillow** for photos.
- **WhiteNoise + gunicorn** in a non-root container with a health check.

```
septicdue/
  core/        county settings, dashboard, PWA files, health and version endpoints
  accounts/    users (county staff, provider staff) and provider companies
  registry/    owners, properties, systems, permit limits, schedules, timeline
  service/     provider visits, lab results, photos, provider portal, review
  compliance/  overdue queue, letter templates, letter batches and PDFs
  notify/      SMS gateways, reminders, inbound STOP/START/HELP
  imports/     parcel CSV/GeoJSON importer
```

## Versions, builds and releases

Septicdue follows [Semantic Versioning](https://semver.org). The version lives
in [`septicdue/__init__.py`](septicdue/__init__.py); every build adds a build
number and commit, so a running server always says exactly what it is — in
the footer and at `/version.json`:

```json
{"version": "1.0.0", "build_number": "42", "git_sha": "1a2b3c4…", "full_version": "1.0.0+42.1a2b3c4"}
```

| Event | What CI does |
|---|---|
| Pull request | Lint, tests on Python 3.12–3.14 against PostgreSQL, deploy checklist, package and container build with a smoke test, CodeQL |
| Push to `main` | The same, then publishes `ghcr.io/lobojoel2003/septicdue:edge` and `:1.0.0-build.<run>` |
| Tag `vX.Y.Z` | Verifies the tag matches the code and changelog, tests, publishes multi-arch images `X.Y.Z`, `X.Y`, `X` and `latest` with SBOM and provenance, and creates the GitHub release with the wheel, sdist and checksums |

Cutting a release is three commands — see [docs/releasing.md](docs/releasing.md).
Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
Provider photos and permit documents are served only to signed-in users with
access; homeowner links are signed and show no personal contact details.

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
If your county runs Septicdue, opening an issue to say so helps others decide.

## License

[GNU Affero General Public License v3.0 or later](LICENSE). If you run a
modified version for others over a network, you must offer them its source.
