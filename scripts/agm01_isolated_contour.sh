#!/usr/bin/env bash
# AGM-01 isolated acceptance contour.
# Disposable SQLite + artifacts. Production Telegram / GitHub write / Cursor / deploy stay off.
set -euo pipefail

AGM01_BASE="$(cd "$(dirname "$0")/.." && pwd)"
CONTOUR_DIR="${AGM01_CONTOUR_DIR:-/tmp/agm01-contour}"
mkdir -p "$CONTOUR_DIR/artifacts" "$CONTOUR_DIR/logs"

export DATABASE_URL="sqlite:///${CONTOUR_DIR}/agm01.db"
export ARTIFACTS_DIR="${CONTOUR_DIR}/artifacts"
export OWNER_API_KEY="${OWNER_API_KEY:-agm01-local-only}"
export APP_ENVIRONMENT="agm01-isolated"
export APP_VERSION="agm01-local"
export APP_COMMIT_SHA="$(git -C "$AGM01_BASE" rev-parse HEAD)"
export APP_BUILD_TIMESTAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
export TELEGRAM_POLLING_ENABLED="false"
export TELEGRAM_PROACTIVE_NOTIFY_ENABLED="false"
export TELEGRAM_STAGE_NOTIFY="false"
export TELEGRAM_BOT_TOKEN=""
export OWNER_CHAT_ID=""
export ORCHESTRATION_ENGINE="${ORCHESTRATION_ENGINE:-rule_based}"
export ORCHESTRATION_ALLOW_FALLBACK="${ORCHESTRATION_ALLOW_FALLBACK:-true}"
export CANONICAL_PATH_ENABLED="0"
export MOLT_RUN_OWNER="0"
unset GH_TOKEN || true
unset GITHUB_TOKEN || true
unset CURSOR_API_KEY || true
unset OPENAI_API_KEY || true

cd "$AGM01_BASE"
PYTHON="${PYTHON:-python3}"

echo "== AGM-01 isolated contour =="
echo "db=$DATABASE_URL"
echo "artifacts=$ARTIFACTS_DIR"
echo "engine=$ORCHESTRATION_ENGINE"
echo "commit=$APP_COMMIT_SHA"

bash "$AGM01_BASE/scripts/agm01_check_scripts.sh" | tee "$CONTOUR_DIR/logs/script-syntax.txt"

"$PYTHON" -m pytest \
  tests/test_agm01_acceptance.py \
  tests/test_agm01_scripts.py \
  tests/test_e2e_api_flow.py \
  tests/test_gate_wait_owner.py \
  tests/test_crewai_bridge_config.py \
  tests/test_crewai_no_fallback.py \
  tests/test_api_auth.py \
  tests/test_dashboard_session_login.py \
  tests/test_release_info.py \
  -q --tb=short | tee "$CONTOUR_DIR/logs/pytest.txt"

echo "PASS: automated AGM-01 contour"
echo "Human Approve is a separate Owner step. See docs/audits/AGM-01_REPORT.md"
