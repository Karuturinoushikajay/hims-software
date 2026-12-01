#!/usr/bin/env bash
# Render rootDir is backend/. Frontend lives at ../frontend.
set -euxo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$BACKEND_DIR/.." && pwd)"
FRONTEND_DIR="$REPO_ROOT/frontend"

echo "BACKEND_DIR=$BACKEND_DIR"
echo "REPO_ROOT=$REPO_ROOT"
echo "FRONTEND_DIR=$FRONTEND_DIR"
ls -la "$REPO_ROOT"
ls -la "$FRONTEND_DIR" | head

# Prefer Render-provided Node; otherwise install a portable Node 20.
if ! command -v node >/dev/null 2>&1; then
  echo "node missing — installing portable Node 20"
  NODE_VERSION="20.18.1"
  curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz" -o /tmp/node.tar.xz
  mkdir -p "$HOME/.local"
  tar -xJf /tmp/node.tar.xz -C "$HOME/.local"
  export PATH="$HOME/.local/node-v${NODE_VERSION}-linux-x64/bin:$PATH"
fi

echo "node=$(node -v) npm=$(npm -v)"

cd "$FRONTEND_DIR"
# Render often sets NODE_ENV=production; that skips vite/typescript (devDeps).
export NPM_CONFIG_PRODUCTION=false
export NODE_ENV=development
if [ -f package-lock.json ]; then
  npm ci
else
  npm install
fi
npx vite build
unset NODE_ENV

mkdir -p "$BACKEND_DIR/frontend_dist"
rm -rf "$BACKEND_DIR/frontend_dist"/*
cp -R "$FRONTEND_DIR/dist/." "$BACKEND_DIR/frontend_dist/"

cd "$BACKEND_DIR"
# Render does not always pip-install before a custom buildCommand.
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
export FRONTEND_DIST="$BACKEND_DIR/frontend_dist"
python manage.py collectstatic --noinput
echo "build ok"
