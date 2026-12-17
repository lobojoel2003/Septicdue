# Configuration

Septicdue reads every setting from environment variables, so the same
container image runs anywhere. Booleans accept `1/0`, `true/false`, `yes/no`.

## Core

| Variable | Default | Notes |
|---|---|---|
| `SEPTICDUE_SECRET_KEY` | — | **Required** unless `SEPTICDUE_DEBUG=1`. Long and random; keep it secret. |
| `SEPTICDUE_DEBUG` | `0` | Development only. Shows error pages and relaxes security. |
| `SEPTICDUE_ALLOWED_HOSTS` | `localhost` | Comma separated. `localhost` and `127.0.0.1` are always added for the health check. |
| `SEPTICDUE_CSRF_TRUSTED_ORIGINS` | — | Full origins, e.g. `https://septic.example.gov`, when behind a proxy. |
| `SEPTICDUE_PUBLIC_URL` | `http://localhost:8000` | Absolute base URL used in letters, QR codes and texts. |
| `SEPTICDUE_TIME_ZONE` | `America/New_York` | Due dates and "today" are computed in this zone. |
| `DATABASE_URL` | SQLite file | `postgres://user:password@host:5432/septicdue` recommended. |
| `SEPTICDUE_DB_CONN_MAX_AGE` | `60` | Seconds to keep database connections open. |
| `SEPTICDUE_LOG_LEVEL` | `INFO` | Logs go to standard output. |

## HTTPS and security

| Variable | Default | Notes |
|---|---|---|
| `SEPTICDUE_HTTPS` | `1` (`0` in debug) | Secure cookies, HTTPS redirect and HSTS. Set `0` only for a local trial over plain http. |
| `SEPTICDUE_SSL_REDIRECT` | `1` | Turn off if your proxy already redirects. |
| `SEPTICDUE_BEHIND_PROXY` | `0` | Trust `X-Forwarded-Proto` and `X-Forwarded-Host` from your reverse proxy. |
| `SEPTICDUE_HSTS_SECONDS` | `31536000` | `0` disables HSTS. |
| `SEPTICDUE_HSTS_INCLUDE_SUBDOMAINS` | `0` | Only if every subdomain is HTTPS. |
| `SEPTICDUE_HSTS_PRELOAD` | `0` | Only if you will submit the domain to the preload list. |
| `SEPTICDUE_SESSION_SECONDS` | `1209600` | Sign-in lifetime (two weeks; providers stay signed in on their phones). |
| `SEPTICDUE_SILENCED_SYSTEM_CHECKS` | — | Comma-separated Django check IDs to silence. |

The app sends a strict Content Security Policy (`script-src 'self'`, no inline
scripts or styles), `Permissions-Policy`, `X-Frame-Options: DENY` and
`Referrer-Policy: same-origin`.

## Files

| Variable | Default | Notes |
|---|---|---|
| `SEPTICDUE_MEDIA_ROOT` | `./media` (`/data/media` in the image) | Visit photos and permit documents. Back it up. |
| `SEPTICDUE_STATIC_ROOT` | `./staticfiles` (`/app/static` in the image) | Collected static files, served by WhiteNoise. |
| `SEPTICDUE_MAX_PHOTOS_PER_VISIT` | `12` | |
| `SEPTICDUE_PHOTO_MAX_PIXELS` | `2048` | Longest edge kept after upload; EXIF data is stripped. |
| `SEPTICDUE_MAX_REQUEST_BYTES` | `41943040` | Ceiling for one upload request. |

Photos and documents are never served from a public URL: they go through a view
that checks the user may see them.

## Email

| Variable | Default | Notes |
|---|---|---|
| `SEPTICDUE_EMAIL_BACKEND` | SMTP (console in debug) | `django.core.mail.backends.console.EmailBackend` prints instead of sending. |
| `SEPTICDUE_EMAIL_HOST` | `localhost` | SMTP only. |
| `SEPTICDUE_EMAIL_PORT` | `587` | |
| `SEPTICDUE_EMAIL_HOST_USER` / `_PASSWORD` | — | |
| `SEPTICDUE_EMAIL_USE_TLS` | `1` | |
| `SEPTICDUE_EMAIL_TIMEOUT` | `20` | Seconds. |
| `SEPTICDUE_DEFAULT_FROM_EMAIL` | `septic@localhost` | Sender of reminder emails. |

## Text messages

| Variable | Notes |
|---|---|
| `SEPTICDUE_SMS_BACKEND` | `septicdue.notify.sms.ConsoleBackend` (default, logs only), `TwilioBackend`, `WebhookBackend`, `DisabledBackend`, or the dotted path of your own class. |
| `SEPTICDUE_SMS_FROM` | The sending number, in E.164 (`+15085550000`). |
| `SEPTICDUE_TWILIO_ACCOUNT_SID`, `SEPTICDUE_TWILIO_AUTH_TOKEN` | For `TwilioBackend`. |
| `SEPTICDUE_SMS_WEBHOOK_URL`, `SEPTICDUE_SMS_WEBHOOK_TOKEN` | For `WebhookBackend`: Septicdue POSTs `{"to", "from", "body"}` as JSON with `Authorization: Bearer <token>`, and stores an `id` from the JSON reply. |
| `SEPTICDUE_SMS_INBOUND_SECRET` | Random string. Point your gateway's inbound webhook at `https://<host>/messages/inbound/<secret>/`. Twilio's form fields (`From`, `Body`) and JSON (`{"from", "body"}`) both work. |
| `SEPTICDUE_SMS_TIMEOUT` | Seconds, default `10`. |

Only owners with **Text reminders** ticked (their consent recorded with a
timestamp) and a valid mobile number get texts. Everyone else with an email
address gets an email. A reply of STOP, UNSUBSCRIBE, CANCEL, END or QUIT turns
texts off; START turns them back on; HELP replies with the program's phone
number.

### Writing your own gateway

```python
from septicdue.notify.sms import BaseBackend, SmsError, SmsResult


class CountyGateway(BaseBackend):
    def send(self, to: str, body: str) -> SmsResult:
        ...  # call your gateway; raise SmsError on failure
        return SmsResult(gateway_id="...")
```

Set `SEPTICDUE_SMS_BACKEND=yourpackage.module.CountyGateway`.

## Schedules, letters and reminders

| Variable | Default | Meaning |
|---|---|---|
| `SEPTICDUE_DUE_SOON_DAYS` | `30` | A requirement within this many days is *due soon* and enters the queue. |
| `SEPTICDUE_ESCALATE_AFTER_DAYS` | `60` | Overdue by more than this is *seriously overdue* (final notice). |
| `SEPTICDUE_LETTER_COOLDOWN_DAYS` | `30` | No second letter of the same stage within this window. A worse stage always gets a letter. |
| `SEPTICDUE_REMINDER_DAYS` | `30,7` | Days before a due date to text or email owners. If a run is missed, only the most urgent applicable reminder is sent. |

Letter text lives in **Administration → Letter templates**, one active template
per stage. Templates use Django template syntax with these fields:
`owner_name`, `property_address`, `parcel_id`, `permit_number`, `system_type`,
`services` (e.g. "a pump-out and an inspection"), `first_due`, `days_overdue`,
`items` (each with `label`, `phrase`, `due_on`, `days_overdue`), `status_url`,
`letter_date` and `jurisdiction` (e.g. `{{ jurisdiction.phone }}`).

## Container-only variables

| Variable | Default | Notes |
|---|---|---|
| `PORT` | `8000` | gunicorn bind port. |
| `WEB_CONCURRENCY` | `3` | gunicorn workers. |
| `GUNICORN_TIMEOUT` | `60` | Seconds. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | IPs whose `X-Forwarded-*` headers gunicorn trusts. |
| `SEPTICDUE_MIGRATE_ON_START` | `0` | Run migrations before starting the web server. |
| `SEPTICDUE_SCHEDULER_INTERVAL` | `86400` | Seconds between reminder runs in the `scheduler` process. |
