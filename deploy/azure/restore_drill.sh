#!/usr/bin/env bash
set -euo pipefail
umask 077

# QuizGen AI — Automated PostgreSQL Restore Drill from Cloudflare R2
# Restores into temporary DB `quizgen_restore_drill` (NEVER touches `quizgen_db`).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${QUIZGEN_APP_DIR:-/opt/quizgen-ai}"
ENV_FILE="${QUIZGEN_ENV_FILE:-${APP_DIR}/.env}"
PG_CONTAINER="${QUIZGEN_PG_CONTAINER:-quizgen-postgres}"
DB_PREFIX="${R2_DB_PREFIX:-backups/postgres/}"
DRILL_DB="quizgen_restore_drill"
TMP_DUMP="/tmp/quizgen_restore_drill.dump"
TMP_LOG="/tmp/quizgen_restore_drill.log"
HELPER="${SCRIPT_DIR}/r2_sync_helper.py"
START_TS="$(date +%s)"
CURRENT_STAGE="init"
DRILL_REPORTED=0

read_env_val() {
  local key="$1"
  if [ ! -f "$ENV_FILE" ]; then
    return 0
  fi
  local line
  line="$(grep -E "^[[:space:]]*${key}=" "$ENV_FILE" | tail -n 1 || true)"
  if [ -z "$line" ]; then
    return 0
  fi
  line="${line#*=}"
  line="$(printf '%s' "$line" | tr -d '\r')"
  line="${line#\"}"
  line="${line%\"}"
  line="${line#\'}"
  line="${line%\'}"
  printf '%s' "$line"
}

notify_telegram() {
  local text="$1"
  if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
    return 0
  fi
  curl -fsS --max-time 15 -X POST \
    "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=${text}" >/dev/null 2>&1 || echo "[restore-drill] WARNING: Telegram notification failed." >&2
}

drop_drill_db() {
  if docker ps -q -f "name=^${PG_CONTAINER}$" | grep -q .; then
    docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ${DRILL_DB} WITH (FORCE);" >/dev/null 2>&1 || true
  fi
}

cleanup() {
  local rc=$?
  drop_drill_db
  rm -f "$TMP_DUMP" "$TMP_LOG"
  if [ "$rc" -ne 0 ] && [ "$DRILL_REPORTED" -eq 0 ]; then
    local msg="[QuizGen AI] RESTORE DRILL THAT BAI (stage=${CURRENT_STAGE}, exit=${rc}) luc $(date '+%Y-%m-%d %H:%M:%S %Z')."
    echo "[restore-drill] ERROR: ${msg}" >&2
    notify_telegram "$msg"
  fi
}
trap cleanup EXIT

for key in R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY R2_BUCKET_NAME TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID POSTGRES_USER; do
  if [ -z "${!key:-}" ]; then
    val="$(read_env_val "$key")"
    if [ -n "$val" ]; then
      export "${key}=${val}"
    fi
  fi
done
PG_USER="${POSTGRES_USER:-quizgen}"

CURRENT_STAGE="download-r2"
echo "[restore-drill] Downloading latest .dump from R2 (${DB_PREFIX})..."
DL_JSON="$(python3 "$HELPER" download-latest-db --prefix "$DB_PREFIX" --output "$TMP_DUMP")"
echo "[restore-drill] Downloaded: ${DL_JSON}"
BACKUP_KEY="$(python3 -c 'import json,os,sys; print(os.path.basename(json.loads(sys.argv[1])["key"]))' "$DL_JSON")"
BACKUP_MB="$(python3 -c 'import json,sys; print(round(json.loads(sys.argv[1])["size_bytes"]/(1024*1024),2))' "$DL_JSON")"

CURRENT_STAGE="create-temp-db"
drop_drill_db
docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${DRILL_DB};" >/dev/null

CURRENT_STAGE="pg-restore"
set +e
docker exec -i "$PG_CONTAINER" pg_restore --no-owner --no-privileges -U "$PG_USER" -d "$DRILL_DB" < "$TMP_DUMP" 2> "$TMP_LOG"
RESTORE_RC=$?
set -e
if [ "$RESTORE_RC" -eq 1 ]; then
  WARN_LINES="$(wc -l < "$TMP_LOG" | tr -d '[:space:]')"
  echo "[restore-drill] pg_restore finished with warnings (exit=1, lines=${WARN_LINES}):"
  head -n 20 "$TMP_LOG" || true
elif [ "$RESTORE_RC" -ge 2 ]; then
  echo "[restore-drill] ERROR: pg_restore fatal error (exit=${RESTORE_RC}):" >&2
  tail -n 40 "$TMP_LOG" >&2 || true
  exit "$RESTORE_RC"
fi

CURRENT_STAGE="verify-counts"
TABLE_COUNT="$(docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$DRILL_DB" -At -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema');")"
USER_COUNT="$(docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$DRILL_DB" -At -c "SELECT count(*) FROM auth.users;")"
ORDER_COUNT="$(docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$DRILL_DB" -At -c "SELECT count(*) FROM payments.orders;")"
DOC_COUNT="$(docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d "$DRILL_DB" -At -c "SELECT count(*) FROM documents.documents;")"

if [ "${TABLE_COUNT:-0}" -lt 10 ] || [ "${USER_COUNT:-0}" -le 0 ]; then
  echo "[restore-drill] ERROR: Verification failed (tables=${TABLE_COUNT}, users=${USER_COUNT})." >&2
  exit 1
fi

CURRENT_STAGE="cleanup-verify"
drop_drill_db
LEFTOVER="$(docker exec "$PG_CONTAINER" psql -U "$PG_USER" -d postgres -At -c "SELECT 1 FROM pg_database WHERE datname='${DRILL_DB}';")"
if [ -n "$LEFTOVER" ]; then
  echo "[restore-drill] ERROR: Temp DB ${DRILL_DB} was not dropped!" >&2
  exit 1
fi

RTO_SEC="$(( $(date +%s) - START_TS ))"
SUMMARY="[QuizGen AI] RESTORE DRILL THANH CONG (RTO: ${RTO_SEC}s)
- Backup: ${BACKUP_KEY} (${BACKUP_MB} MB)
- Bang: ${TABLE_COUNT} | Users: ${USER_COUNT} | Orders: ${ORDER_COUNT} | Documents: ${DOC_COUNT}
- DB tam ${DRILL_DB}: da xoa sach (khong cham quizgen_db)"

echo "$SUMMARY"
notify_telegram "$SUMMARY"
DRILL_REPORTED=1
