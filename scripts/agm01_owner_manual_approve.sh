#!/usr/bin/env bash
# Start isolated AGM-01 dashboard for Owner manual Approve.
# Allowed only from a clean isolated copy: no real .env files and no real tokens.
# Does not touch production. Telegram / GitHub write / Cursor stay off.
set -euo pipefail

AGM01_BASE="$(cd "$(dirname "$0")/.." && pwd)"
CONTOUR_DIR="${AGM01_CONTOUR_DIR:-/tmp/agm01-contour}"
GUARD_ONLY=0
if [[ "${1:-}" == "--guard-only" ]]; then
  GUARD_ONLY=1
fi

refuse() {
  echo "REFUSE: $*" >&2
  echo "scripts/agm01_owner_manual_approve.sh can run only from a clean isolated copy without a real .env or tokens." >&2
  exit 2
}

check_isolated_copy() {
  local env_file
  local base
  local key
  local owner_key
  local app_env
  local db_url
  local -a env_files=(
    "$AGM01_BASE/.env"
    "$AGM01_BASE/.env.local"
    "$AGM01_BASE/.env.server.local"
    "$AGM01_BASE/.env.production"
  )

  shopt -s nullglob
  env_files+=("$AGM01_BASE"/.env.*)
  shopt -u nullglob

  for env_file in "${env_files[@]}"; do
    base="$(basename "$env_file")"
    [[ "$base" == ".env.example" ]] && continue
    if [[ -f "$env_file" ]]; then
      refuse "found ${base} in ${AGM01_BASE}"
    fi
  done

  for key in \
    TELEGRAM_BOT_TOKEN \
    TELEGRAM_PROXY_URL \
    GH_TOKEN \
    GITHUB_TOKEN \
    CURSOR_API_KEY \
    OPENAI_API_KEY \
    LLM_CLOUD_API_KEY \
    LLM_LOCAL_API_KEY \
    DASHBOARD_LINK_SECRET \
    DASHBOARD_API_KEY
  do
    if [[ -n "${!key:-}" ]]; then
      refuse "environment variable ${key} is set"
    fi
  done

  owner_key="${OWNER_API_KEY:-}"
  if [[ -n "$owner_key" && "$owner_key" != "agm01-local-only" ]]; then
    refuse "OWNER_API_KEY is set to a non-isolated value"
  fi

  app_env="$(printf '%s' "${APP_ENVIRONMENT:-}" | tr '[:upper:]' '[:lower:]')"
  if [[ "$app_env" == "production" || "$app_env" == "prod" ]]; then
    refuse "APP_ENVIRONMENT=${APP_ENVIRONMENT} looks like production"
  fi

  db_url="${DATABASE_URL:-}"
  if [[ -n "$db_url" && "$db_url" != sqlite:///* ]]; then
    refuse "DATABASE_URL is not an isolated sqlite URL"
  fi
}

check_isolated_copy

if [[ "$GUARD_ONLY" -eq 1 ]]; then
  echo "PASS: isolated copy guard"
  exit 0
fi

mkdir -p "$CONTOUR_DIR/artifacts"

export DATABASE_URL="sqlite:///${CONTOUR_DIR}/agm01-manual.db"
export ARTIFACTS_DIR="${CONTOUR_DIR}/artifacts"
export OWNER_API_KEY="agm01-local-only"
export APP_ENVIRONMENT="agm01-isolated"
export APP_VERSION="agm01-local"
export APP_COMMIT_SHA="$(git -C "$AGM01_BASE" rev-parse HEAD)"
export TELEGRAM_POLLING_ENABLED="false"
export TELEGRAM_PROACTIVE_NOTIFY_ENABLED="false"
export TELEGRAM_STAGE_NOTIFY="false"
export TELEGRAM_BOT_TOKEN=""
export OWNER_CHAT_ID=""
export ORCHESTRATION_ENGINE="rule_based"
export ORCHESTRATION_ALLOW_FALLBACK="true"
unset GH_TOKEN GITHUB_TOKEN CURSOR_API_KEY OPENAI_API_KEY LLM_CLOUD_API_KEY LLM_LOCAL_API_KEY || true

cd "$AGM01_BASE"
python3 - <<'PY'
from app.storage.repositories import init_db
init_db()
print("isolated sqlite schema ready")
PY

echo "Open http://127.0.0.1:18080/login"
echo "Password: agm01-local-only"
echo "Then create the synthetic task and press Approve yourself."
exec python3 -m uvicorn app.dashboard.app:app --host 127.0.0.1 --port 18080
