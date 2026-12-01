#!/usr/bin/env bash
# Native Python Render build: install Node, build SPA, collectstatic.
set -euo pipefail

cd "$(dirname "$0")/../.."

export NVM_DIR="${HOME}/.nvm"
if [ ! -s "${NVM_DIR}/nvm.sh" ]; then
  curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
fi
# shellcheck disable=SC1091
. "${NVM_DIR}/nvm.sh"
nvm install 20
nvm use 20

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
python manage.py collectstatic --noinput
