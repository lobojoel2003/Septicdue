#!/bin/sh
# Septicdue container entrypoint.
#   web        run migrations (if SEPTICDUE_MIGRATE_ON_START=1) and serve with gunicorn
#   scheduler  send homeowner reminders once a day
#   <command>  any management command, e.g. `createsuperuser` or `import_parcels file.csv`
set -e

case "${1:-web}" in
  web)
    if [ "${SEPTICDUE_MIGRATE_ON_START:-0}" = "1" ]; then
      python -m septicdue migrate --noinput
    fi
    exec gunicorn septicdue.wsgi:application \
      --bind "0.0.0.0:${PORT:-8000}" \
      --workers "${WEB_CONCURRENCY:-3}" \
      --timeout "${GUNICORN_TIMEOUT:-60}" \
      --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" \
      --access-logfile - \
      --error-logfile -
    ;;
  scheduler)
    interval="${SEPTICDUE_SCHEDULER_INTERVAL:-86400}"
    echo "Sending reminders every ${interval}s"
    while true; do
      python -m septicdue send_reminders || echo "send_reminders failed; retrying next cycle"
      sleep "$interval"
    done
    ;;
  *)
    exec python -m septicdue "$@"
    ;;
esac
