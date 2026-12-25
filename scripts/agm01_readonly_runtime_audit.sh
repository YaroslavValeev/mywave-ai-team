#!/usr/bin/env bash
# AGM-01 read-only production/runtime audit. Does not restart, rebuild, or print secrets.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/mywave/ai-team}"
CONTAINER="${CONTAINER:-ai-team-app-1}"

echo "== AGM-01 read-only runtime audit =="
echo "utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "host=$(hostname)"

if [[ -d "$APP_DIR/.git" ]]; then
  echo "deploy_git_head=$(git -C "$APP_DIR" rev-parse HEAD)"
  echo "deploy_git_describe=$(git -C "$APP_DIR" describe --tags --always --dirty)"
else
  echo "deploy_git_head=UNKNOWN"
fi

if command -v docker >/dev/null 2>&1; then
  docker ps --filter "name=${CONTAINER}" --format 'container={{.Names}} status={{.Status}} image={{.Image}}'
  if docker inspect "$CONTAINER" >/dev/null 2>&1; then
    docker inspect "$CONTAINER" --format 'image_id={{.Image}} created={{.Created}} started={{.State.StartedAt}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}'
    docker inspect "$CONTAINER" --format 'revision_label={{index .Config.Labels "org.opencontainers.image.revision"}} version_label={{index .Config.Labels "org.opencontainers.image.version"}} created_label={{index .Config.Labels "org.opencontainers.image.created"}}'
    echo "-- non-secret runtime env --"
    docker exec "$CONTAINER" python -c 'import os
keys=["APP_VERSION","APP_COMMIT_SHA","APP_BUILD_TIMESTAMP","APP_ENVIRONMENT","ORCHESTRATION_ENGINE","ORCHESTRATION_ALLOW_FALLBACK","DOCKER_BUILD_TARGET","LLM_TIER_DEFAULT","CREWAI_MODEL","TELEGRAM_POLLING_ENABLED","TELEGRAM_PROACTIVE_NOTIFY_ENABLED"]
for k in keys:
    print(f"{k}={os.getenv(k,\"\")}")
print("crewai_import="+("yes" if __import__("importlib").util.find_spec("crewai") else "no"))
print("openai_api_key_set="+("yes" if (os.getenv("OPENAI_API_KEY") or "").strip() else "no"))
print("openai_base_url_set="+("yes" if (os.getenv("OPENAI_BASE_URL") or "").strip() else "no"))
print("llm_local_base_url_set="+("yes" if (os.getenv("LLM_LOCAL_BASE_URL") or "").strip() else "no"))
print("llm_cloud_base_url_set="+("yes" if (os.getenv("LLM_CLOUD_BASE_URL") or "").strip() else "no"))
'
  else
    echo "container_inspect=UNKNOWN container ${CONTAINER} not found"
  fi
else
  echo "docker=UNAVAILABLE"
fi

echo "-- public health --"
curl -fsS "${PUBLIC_HEALTH_URL:-https://agm.mywavewake.ru/health}" || echo "public_health=UNAVAILABLE"
echo
echo "NOTE: /api/system/health requires owner session or X-API-Key. Do not disable auth."
