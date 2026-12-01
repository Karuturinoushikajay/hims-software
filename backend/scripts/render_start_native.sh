#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export FRONTEND_DIST="${FRONTEND_DIST:-$(pwd)/frontend_dist}"
python manage.py migrate --noinput
if [ "${DEMO_SEED_ON_BOOT:-false}" = "true" ] || [ "${DEMO_SEED_ON_BOOT:-false}" = "1" ]; then
  python manage.py seed_demo --force
fi
exec gunicorn hims.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers "${WEB_CONCURRENCY:-1}" --timeout 120
