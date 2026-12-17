# Contributing to Septicdue

Thanks for helping counties keep septic systems working.

## Getting set up

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
export SEPTICDUE_DEBUG=1
python manage.py migrate && python manage.py seed_demo
python manage.py runserver
```

Sign in as `admin` (county) or `pumper` (provider) with password `septicdue-demo`.

## Before opening a pull request

```bash
ruff check . && ruff format --check .
pytest --cov
python manage.py makemigrations --check --dry-run
```

CI runs the same checks on Python 3.12–3.14 against PostgreSQL, plus a
container build and CodeQL.

## Guidelines

- **Plain language.** Homeowners read our letters and texts. Short sentences,
  no jargon, say what to do.
- **Works on a cheap phone with one bar of signal.** Keep pages light; anything
  JavaScript adds must also work without it.
- **No inline scripts or styles.** The Content Security Policy forbids them.
- **Every county is different.** Prefer settings and editable defaults to
  hard-coded rules.
- **Tests with every change**, and a line in `CHANGELOG.md` under
  `[Unreleased]`.
- Migrations must be safe to run on a live database.

## Reporting bugs and requesting features

Use the issue templates. For security problems, follow [SECURITY.md](SECURITY.md)
instead of opening a public issue.
