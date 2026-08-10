#!/usr/bin/env bash
# Build and serve the frontend (production mode).
# Run from the project root on the host.
set -euo pipefail

cd "$(dirname "$0")/../frontend"

if [ ! -d "node_modules" ]; then
  npm install --cache .npm-cache
fi

# Build static assets.
npm run build

# Serve the built dist/ — use any static file server you like.
# `npx serve` is a zero-config option; replace with nginx for production.
exec npx serve dist -l 5173
