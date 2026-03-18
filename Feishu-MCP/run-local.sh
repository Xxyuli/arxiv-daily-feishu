#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -d node_modules ]]; then
  echo "Missing dependencies. Run: npm install --ignore-scripts"
  exit 1
fi

if [[ ! -f .env ]]; then
  echo "Missing .env. Fill tools/Feishu-MCP/.env first."
  exit 1
fi

set -a
source .env
set +a

if [[ -z "${FEISHU_APP_ID:-}" || "${FEISHU_APP_ID}" == "replace_with_your_feishu_app_id" ]]; then
  echo "Fill FEISHU_APP_ID in .env first."
  exit 1
fi

if [[ -z "${FEISHU_APP_SECRET:-}" || "${FEISHU_APP_SECRET}" == "replace_with_your_feishu_app_secret" ]]; then
  echo "Fill FEISHU_APP_SECRET in .env first."
  exit 1
fi

# Keep token caches inside the project so the service runs cleanly in this workspace.
export HOME="$PWD/.runtime-home"
mkdir -p "$HOME"

exec node --import tsx ./src/index.ts "$@"
