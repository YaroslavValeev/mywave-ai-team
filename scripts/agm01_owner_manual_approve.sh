#!/usr/bin/env bash
# Start isolated AGM-01 dashboard for Owner manual Approve.
# Does not touch production. Telegram / GitHub write / Cursor stay off.
set -euo pipefail

AGM01_BASE="$(cd "$(dirname "$0")/.." && pwd)"
CONTOUR_DIR="${AGM01_CONTOUR_DIR:-/tmp/agm01-contour}"
mkdir -p "$CONTOUR_DIR/artifacts"

export DATABASE_URL="sqlite:///${CONTOUR_DIR}/agm01-manual.db"
export ARTIFACTS_DIR="${CONTOUR_DIR}/artifacts"
export OWNER_API_KEY="${OWNER_API_KEY:-agm01-local-only}"
export APP_ENVIRONMENT="agm01-isolated"
export APP_VERSION="agm01-local"
export APP_COMMIT_SHA="$(git -C "$AGM01_BASE" rev-parse HEAD)"
export TELEGRAM_POLLING_ENABLED="false"
export TELEGRAM_PROACTIVE_NOTIFY_ENABLED="false"
export TELEGRAM_STAGE_NOTIFY="false"
export ORCHESTRATION_ENGINE="rule_based"
export ORCHESTRATION_ALLOW_FALLBACK="true"
unset GH_TOKEN GITHUB_TOKEN CURSOR_API_KEY OPENAI_API_KEY || true

cd "$AGM01_BASE"
python3 - <<'PY'
from app.storage.repositories import init_db
init_db()
print("isolated sqlite schema ready")
PY

echo "Open http://127.0.0.1:18080/login"
echo "Password: value of OWNER_API_KEY (default printed only if you used the isolated default)"
echo "Then create the synthetic task and press Approve yourself."
exec python3 -m uvicorn app.dashboard.app:app --host 127.0.0.1 --port 18080
