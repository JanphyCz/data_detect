#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

APP_CONTAINER="data_detection_app"
PG_CONTAINER="data_detection_postgres"
ENV_FILE=".env"
START_TS="$(date '+%Y-%m-%d %H:%M:%S')"

log() {
  printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

fatal() {
  printf '[%s] ERROR: %s\n' "$(date '+%H:%M:%S')" "$*" >&2
  exit 1
}

if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    COMPOSE_CMD=(docker compose)
  elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE_CMD=(docker-compose)
  else
    fatal "Neither 'docker compose' nor 'docker-compose' is available."
  fi
else
  fatal "Docker is not installed or not in PATH."
fi

if [[ ! -f "$ENV_FILE" ]]; then
  fatal "Missing $ENV_FILE. Please copy from .env.example and fill production values."
fi

# Hard gate: block deploy when mojibake/JS syntax checks fail.
run_text_guard() {
  local pybin=""
  if command -v python3 >/dev/null 2>&1; then
    if python3 - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 6) else 1)
PY
    then
      pybin="python3"
    fi
  fi

  if [[ -z "$pybin" ]] && command -v python >/dev/null 2>&1; then
    if python - <<'PY' >/dev/null 2>&1
import sys
raise SystemExit(0 if sys.version_info >= (3, 6) else 1)
PY
    then
      pybin="python"
    fi
  fi

  if [[ -z "$pybin" ]]; then
    fatal "Python >= 3.6 is required for text guard: tools/check_mojibake_guard.py"
  fi

  "$pybin" tools/check_mojibake_guard.py --root .
}

run_js_syntax_guard() {
  if ! command -v node >/dev/null 2>&1; then
    fatal "Node.js is required for JS syntax gate (node --check static/js/app.js)."
  fi
  node --check static/js/app.js
}

log "Running pre-deploy guards (mojibake + JS syntax)..."
run_text_guard
run_js_syntax_guard
log "Pre-deploy guards passed."

read_env() {
  local key="$1"
  local value
  value="$(grep -E "^${key}=" "$ENV_FILE" | tail -n 1 | cut -d'=' -f2- || true)"
  value="${value%$'\r'}"
  echo "$value"
}

is_true() {
  local v="${1:-}"
  [[ "$(echo "$v" | tr '[:upper:]' '[:lower:]')" == "1" || "$(echo "$v" | tr '[:upper:]' '[:lower:]')" == "true" || "$(echo "$v" | tr '[:upper:]' '[:lower:]')" == "yes" || "$(echo "$v" | tr '[:upper:]' '[:lower:]')" == "on" ]]
}

normalize_cidr() {
  local raw="${1:-}"
  local token
  token="$(echo "$raw" | tr -d '[:space:]')"
  if [[ -z "$token" ]]; then
    echo ""
    return 0
  fi
  if [[ "$token" != */* ]]; then
    token="${token}/32"
  fi
  echo "$token"
}

split_cidr_tokens() {
  local raw="${1:-}"
  # Accept comma/semicolon/whitespace separated items.
  # Also tolerate leading/trailing separators such as ",1.2.3.4/32".
  echo "$raw" \
    | tr ';' ',' \
    | tr '[:space:]' ',' \
    | tr -s ',' '\n'
}

is_valid_cidr() {
  local token="${1:-}"
  if [[ ! "$token" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]|[12][0-9]|3[0-2])$ ]]; then
    return 1
  fi
  IFS='/.' read -r o1 o2 o3 o4 mask <<< "$token"
  for oct in "$o1" "$o2" "$o3" "$o4"; do
    if (( oct < 0 || oct > 255 )); then
      return 1
    fi
  done
  if (( mask < 0 || mask > 32 )); then
    return 1
  fi
  return 0
}

require_env() {
  local key="$1"
  local val
  val="$(read_env "$key")"
  if [[ -z "$val" ]]; then
    fatal "Required env var '$key' is empty in $ENV_FILE."
  fi
}

POSTGRES_USER="$(read_env POSTGRES_USER)"
POSTGRES_PASSWORD="$(read_env POSTGRES_PASSWORD)"
POSTGRES_DB="$(read_env POSTGRES_DB)"
POSTGRES_HOST_BIND_IP="$(read_env POSTGRES_HOST_BIND_IP)"
POSTGRES_HOST_PORT="$(read_env POSTGRES_HOST_PORT)"
POSTGRES_REMOTE_ACCESS_ENABLED="$(read_env POSTGRES_REMOTE_ACCESS_ENABLED)"
POSTGRES_ALLOWED_CLIENT_CIDRS="$(read_env POSTGRES_ALLOWED_CLIENT_CIDRS)"
ALLOW_WIDE_OPEN_PG="$(read_env ALLOW_WIDE_OPEN_PG)"
DEPLOY_FORCE_BUILD="$(read_env DEPLOY_FORCE_BUILD)"
DB_ACCOUNT="$(read_env DB_ACCOUNT)"
DB_PASSWORD="$(read_env DB_PASSWORD)"
DB_NAME="$(read_env DB_NAME)"
FLASK_PORT="$(read_env FLASK_PORT)"

require_env POSTGRES_USER
require_env POSTGRES_PASSWORD
require_env POSTGRES_DB
require_env DB_ACCOUNT
require_env DB_PASSWORD
require_env DB_NAME

if [[ -z "$POSTGRES_HOST_BIND_IP" ]]; then
  POSTGRES_HOST_BIND_IP="127.0.0.1"
fi

if [[ -z "$POSTGRES_HOST_PORT" ]]; then
  POSTGRES_HOST_PORT="15432"
fi

if [[ -z "$POSTGRES_REMOTE_ACCESS_ENABLED" ]]; then
  POSTGRES_REMOTE_ACCESS_ENABLED="false"
fi

if [[ -z "$ALLOW_WIDE_OPEN_PG" ]]; then
  ALLOW_WIDE_OPEN_PG="false"
fi

if [[ -z "$DEPLOY_FORCE_BUILD" ]]; then
  DEPLOY_FORCE_BUILD="true"
fi

if [[ "$POSTGRES_PASSWORD" != "$DB_PASSWORD" ]]; then
  fatal "POSTGRES_PASSWORD and DB_PASSWORD must be identical for stable upgrades."
fi

if [[ "$POSTGRES_USER" != "$DB_ACCOUNT" ]]; then
  fatal "POSTGRES_USER and DB_ACCOUNT must be identical for stable upgrades."
fi

if [[ "$POSTGRES_DB" != "$DB_NAME" ]]; then
  fatal "POSTGRES_DB and DB_NAME must be identical for stable upgrades."
fi

if [[ "$POSTGRES_HOST_BIND_IP" == "0.0.0.0" ]]; then
  log "WARNING: POSTGRES_HOST_BIND_IP=0.0.0.0 exposes DB port to all interfaces."
  log "         Recommended for safety: POSTGRES_HOST_BIND_IP=127.0.0.1"
fi

if [[ "$POSTGRES_HOST_PORT" == "5432" ]]; then
  log "WARNING: POSTGRES_HOST_PORT=5432 is easy to confuse with host PostgreSQL."
  log "         Recommended for safety: POSTGRES_HOST_PORT=15432"
fi

normalized_allowed_cidrs=()
if is_true "$POSTGRES_REMOTE_ACCESS_ENABLED"; then
  if [[ "$POSTGRES_HOST_BIND_IP" == "127.0.0.1" ]]; then
    fatal "POSTGRES_REMOTE_ACCESS_ENABLED=true but POSTGRES_HOST_BIND_IP=127.0.0.1. Set bind IP to 0.0.0.0 for remote access."
  fi

  declare -A _cidr_seen=()
  while IFS= read -r raw_cidr; do
    # Ignore inline comments in list items.
    raw_cidr="${raw_cidr%%#*}"
    cidr="$(normalize_cidr "$raw_cidr")"
    if [[ -z "$cidr" ]]; then
      continue
    fi
    if ! is_valid_cidr "$cidr"; then
      fatal "Invalid CIDR in POSTGRES_ALLOWED_CLIENT_CIDRS: $raw_cidr"
    fi
    if [[ -n "${_cidr_seen[$cidr]+x}" ]]; then
      continue
    fi
    _cidr_seen["$cidr"]=1
    normalized_allowed_cidrs+=("$cidr")
  done < <(split_cidr_tokens "${POSTGRES_ALLOWED_CLIENT_CIDRS:-}")

  if [[ "${#normalized_allowed_cidrs[@]}" -eq 0 ]]; then
    if ! is_true "$ALLOW_WIDE_OPEN_PG"; then
      fatal "Remote PG access enabled but no whitelist CIDRs found. Set POSTGRES_ALLOWED_CLIENT_CIDRS or ALLOW_WIDE_OPEN_PG=true (not recommended)."
    fi
    log "WARNING: ALLOW_WIDE_OPEN_PG=true. Database port may be reachable from any source."
  fi
else
  if [[ "$POSTGRES_HOST_BIND_IP" != "127.0.0.1" ]]; then
    fatal "POSTGRES_HOST_BIND_IP is not loopback while POSTGRES_REMOTE_ACCESS_ENABLED=false. For safety set POSTGRES_HOST_BIND_IP=127.0.0.1 or enable remote mode."
  fi
fi

if [[ -z "$FLASK_PORT" ]]; then
  FLASK_PORT="16897"
fi

log "Deploy started at $START_TS"
log "Compose command: ${COMPOSE_CMD[*]}"
log "Note: This script performs in-place upgrade and keeps DB volume."

export DOCKER_BUILDKIT=1
export COMPOSE_DOCKER_CLI_BUILD=1
if is_true "$DEPLOY_FORCE_BUILD"; then
  log "Build mode: FORCE_BUILD=true (docker compose up -d --build)"
  "${COMPOSE_CMD[@]}" up -d --build
else
  log "Build mode: FORCE_BUILD=false (docker compose up -d)"
  "${COMPOSE_CMD[@]}" up -d
fi

log "Waiting for containers to become healthy..."
max_wait_sec=240
elapsed=0
sleep_step=4

while (( elapsed < max_wait_sec )); do
  app_running="$(docker inspect -f '{{.State.Running}}' "$APP_CONTAINER" 2>/dev/null || echo false)"
  pg_running="$(docker inspect -f '{{.State.Running}}' "$PG_CONTAINER" 2>/dev/null || echo false)"
  pg_health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$PG_CONTAINER" 2>/dev/null || echo none)"
  app_restart_count="$(docker inspect -f '{{.RestartCount}}' "$APP_CONTAINER" 2>/dev/null || echo 0)"
  log "Health wait ${elapsed}s/${max_wait_sec}s | app_running=${app_running} app_restart=${app_restart_count} pg_running=${pg_running} pg_health=${pg_health}"

  if [[ "$app_running" == "true" && "$pg_running" == "true" && ( "$pg_health" == "healthy" || "$pg_health" == "none" ) ]]; then
    if [[ "$app_restart_count" =~ ^[0-9]+$ && "$app_restart_count" -gt 0 ]]; then
      log "App has restarted $app_restart_count times; checking for stable state..."
      sleep 6
      app_restart_count2="$(docker inspect -f '{{.RestartCount}}' "$APP_CONTAINER" 2>/dev/null || echo "$app_restart_count")"
      if [[ "$app_restart_count2" != "$app_restart_count" ]]; then
        elapsed=$((elapsed + sleep_step + 6))
        continue
      fi
    fi
    break
  fi

  sleep "$sleep_step"
  elapsed=$((elapsed + sleep_step))
done

app_running="$(docker inspect -f '{{.State.Running}}' "$APP_CONTAINER" 2>/dev/null || echo false)"
pg_running="$(docker inspect -f '{{.State.Running}}' "$PG_CONTAINER" 2>/dev/null || echo false)"
pg_health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$PG_CONTAINER" 2>/dev/null || echo none)"

if [[ "$app_running" != "true" || "$pg_running" != "true" || ( "$pg_health" != "healthy" && "$pg_health" != "none" ) ]]; then
  log "Container startup check failed. Dumping recent logs."
  echo "----- ${PG_CONTAINER} logs (tail 200) -----"
  docker logs --tail 200 "$PG_CONTAINER" || true
  echo "----- ${APP_CONTAINER} logs (tail 200) -----"
  docker logs --tail 200 "$APP_CONTAINER" || true
  fatal "Deployment failed. Please fix configuration and rerun."
fi

if command -v curl >/dev/null 2>&1; then
  http_wait_sec=120
  http_elapsed=0
  http_ok=false
  while (( http_elapsed < http_wait_sec )); do
    if curl -fsS "http://127.0.0.1:${FLASK_PORT}/" >/dev/null 2>&1; then
      http_ok=true
      break
    fi
    sleep 3
    http_elapsed=$((http_elapsed + 3))
  done
  if [[ "$http_ok" != "true" ]]; then
    log "HTTP check failed at / after ${http_wait_sec}s."
    log "Inspecting app container network/listen status..."
    docker inspect -f 'App status={{.State.Status}} restart={{.RestartCount}}' "$APP_CONTAINER" || true
    docker exec "$APP_CONTAINER" sh -c "ss -lntp 2>/dev/null || netstat -lntp 2>/dev/null || true" || true
    docker logs --tail 200 "$APP_CONTAINER" || true
    fatal "App container is up but HTTP endpoint is not reachable."
  fi
else
  log "curl not found, skipped HTTP check."
fi

if ! pg_identity="$(docker exec -e PGPASSWORD="$POSTGRES_PASSWORD" "$PG_CONTAINER" \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -t -A \
  -c "select current_user||'|'||current_database()||'|'||coalesce(inet_server_addr()::text,'local')||':'||coalesce(inet_server_port()::text,'5432');" 2>/dev/null)"; then
  docker logs --tail 200 "$PG_CONTAINER" || true
  fatal "Unable to verify PostgreSQL identity inside container."
fi
pg_identity="$(echo "$pg_identity" | tr -d '\r' | sed '/^[[:space:]]*$/d' | head -n 1)"
if [[ -z "$pg_identity" ]]; then
  if ! pg_identity="$(docker exec -e PGPASSWORD="$POSTGRES_PASSWORD" "$PG_CONTAINER" \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -t -A \
    -c "select current_user||'|'||current_database();" 2>/dev/null | tr -d '\r' | sed '/^[[:space:]]*$/d' | head -n 1)"; then
    docker logs --tail 200 "$PG_CONTAINER" || true
    fatal "Unable to verify PostgreSQL identity inside container (fallback query failed)."
  fi
fi
if [[ -z "$pg_identity" ]]; then
  fatal "PostgreSQL identity check returned empty output."
fi
log "PostgreSQL identity: ${pg_identity}"

log "Deployment finished successfully."
log "App URL: http://<server-ip>:${FLASK_PORT}"
log "DB host for tools on server: ${POSTGRES_HOST_BIND_IP}:${POSTGRES_HOST_PORT}"
if is_true "$POSTGRES_REMOTE_ACCESS_ENABLED"; then
  if [[ "${#normalized_allowed_cidrs[@]}" -gt 0 ]]; then
    log "Remote DB access is enabled."
    log "Whitelist these CIDRs in cloud security group/firewall for TCP ${POSTGRES_HOST_PORT}: ${normalized_allowed_cidrs[*]}"
  else
    log "Remote DB access is enabled without CIDR whitelist (ALLOW_WIDE_OPEN_PG=true)."
  fi
fi
log "Tip: Avoid 'down -v' during routine upgrades, it will remove DB data volume."
