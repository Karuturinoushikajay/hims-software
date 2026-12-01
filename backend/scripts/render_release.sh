#!/usr/bin/env bash
set -euo pipefail
cd /app
python manage.py migrate --noinput
python manage.py collectstatic --noinput
# Demo-only: seed sample users/data when DEMO_MODE is on.
if [ "${DEMO_MODE:-true}" = "true" ] || [ "${DEMO_MODE:-true}" = "1" ]; then
  python manage.py seed_demo --force
fi
