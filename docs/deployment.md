# Deploying Septicdue

Septicdue is one web process, one daily job, a PostgreSQL database and a folder
of uploaded files. Any host that runs containers will do; so will a plain Linux
server with Python 3.12+.

## With Docker Compose (single server)

1. Install Docker and the Compose plugin.
2. Download the Compose file and the settings template for the version you
   want (here 1.0.0):

   ```bash
   curl -fLO https://raw.githubusercontent.com/lobojoel2003/Septicdue/v1.0.0/docker-compose.yml
   curl -fLO https://raw.githubusercontent.com/lobojoel2003/Septicdue/v1.0.0/.env.example
   ```

3. `cp .env.example .env` and set at least:

   ```dotenv
   SEPTICDUE_SECRET_KEY=<long random string>
   SEPTICDUE_ALLOWED_HOSTS=septic.example.gov
   SEPTICDUE_CSRF_TRUSTED_ORIGINS=https://septic.example.gov
   SEPTICDUE_PUBLIC_URL=https://septic.example.gov
   SEPTICDUE_HTTPS=1
   SEPTICDUE_BEHIND_PROXY=1
   POSTGRES_PASSWORD=<another long random string>
   SEPTICDUE_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
   SEPTICDUE_EMAIL_HOST=smtp.example.gov
   ```

4. Pin a version so upgrades are deliberate: `SEPTICDUE_VERSION=1.0.0`.
5. `docker compose up -d`, then
   `docker compose exec web septicdue-entrypoint createsuperuser`.
6. Put a TLS-terminating reverse proxy in front (Caddy, nginx, a cloud load
   balancer) that forwards to port 8000 and sets `X-Forwarded-Proto`. When the
   proxy runs on another host, set `FORWARDED_ALLOW_IPS` to its address.

The `scheduler` service sends reminders once a day.

### Caddy example

```caddy
septic.example.gov {
    reverse_proxy 127.0.0.1:8000
}
```

## Without containers

```bash
python3 -m venv /opt/septicdue && . /opt/septicdue/bin/activate
pip install https://github.com/lobojoel2003/Septicdue/releases/download/v1.0.0/septicdue-1.0.0-py3-none-any.whl
export DJANGO_SETTINGS_MODULE=septicdue.settings  # plus the variables above
septicdue migrate
septicdue collectstatic --noinput
gunicorn septicdue.wsgi:application --bind 127.0.0.1:8000 --workers 3
```

Schedule the reminder job, e.g. in cron:

```cron
15 9 * * * /opt/septicdue/bin/septicdue send_reminders
```

## Health and version

- `GET /healthz` returns `200 {"status": "ok"}` when the database answers, `503` otherwise.
- `GET /version.json` returns the version, build number and commit.

## Backups

Back up two things, on a schedule, and test a restore:

- the PostgreSQL database: `docker compose exec db pg_dump -U septicdue septicdue > septicdue.sql`
- the media volume (photos and permit documents): `/data/media` in the container.

## Upgrading

1. Read the [changelog](../CHANGELOG.md) for the new version.
2. Back up.
3. Change `SEPTICDUE_VERSION`, then `docker compose pull && docker compose up -d`.
   Migrations run on start when `SEPTICDUE_MIGRATE_ON_START=1` (the Compose
   default); otherwise run `septicdue-entrypoint migrate`.

Patch and minor releases never need manual data changes. A major release says
in its notes what to do.

## First-day checklist

- [ ] **Administration → Jurisdiction**: county name, department, address,
      phone, letter signatory, text sender name.
- [ ] **System types**: adjust maintenance intervals and default permit limits
      to your code.
- [ ] **Letter templates**: read all three and adapt the wording.
- [ ] Import parcels ([data-import.md](data-import.md)), then register systems.
- [ ] Create provider companies and their users.
- [ ] Configure SMS and email, then send yourself a test by registering a test
      system with your own number and running `send_reminders --dry-run`.
