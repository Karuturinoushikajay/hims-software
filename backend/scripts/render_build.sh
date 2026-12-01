#!/usr/bin/env bash
# Native Python Render build. Node/npm are already on Render's native runtime.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

echo "node=$(node -v) npm=$(npm -v) root=$ROOT"

cd frontend
if [ -f package-lock.json ]; then
  npm ci
else
  npm install
fi
npm run build

mkdir -p ../backend/frontend_dist
rm -rf ../backend/frontend_dist/*
cp -R dist/. ../backend/frontend_dist/

cd ../backend
export FRONTEND_DIST="$(pwd)/frontend_dist"
# collectstatic needs Django; SECRET_KEY is present from env or settings default.
python manage.py collectstatic --noinput
