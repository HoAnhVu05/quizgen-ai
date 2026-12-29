#!/usr/bin/env bash
set -euo pipefail

# QuizGen AI — Offsite Backup to Cloudflare R2 (PostgreSQL + /app/data incremental)
# Uses host python3 boto3 (zero secrets printed or logged).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="${QUIZGEN_APP_DIR:-/opt/quizgen-ai}"
ENV_FILE="${QUIZGEN_ENV_FILE:-${APP_DIR}/.env}"
BACKUP_DIR="${QUIZGEN_BACKUP_DIR:-/opt/quizgen-backups}"
DOC_CONTAINER="${QUIZGEN_DOC_CONTAINER:-quizgen-document-service}"
DB_PREFIX="${R2_DB_PREFIX:-backups/postgres/}"
DATA_PREFIX="${R2_DATA_PREFIX:-backups/doc-data/}"
RETAIN_DAYS="${R2_DB_RETAIN_DAYS:-14}"
MIN_KEEP="${R2_DB_MIN_KEEP:-7}"
WORKERS="${R2_SYNC_WORKERS:-8}"
HELPER="${SCRIPT_DIR}/r2_sync_helper.py"
START_TS="$(date +%s)"
CURRENT_STAGE="init"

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
    --data-urlencode "text=${text}" >/dev/null 2>&1 || echo "[r2-backup] WARNING: Telegram notification failed." >&2
}

on_error() {
  local rc=$?
  local msg="[QuizGen AI] BACKUP R2 THAT BAI (stage=${CURRENT_STAGE}, exit=${rc}) luc $(date '+%Y-%m-%d %H:%M:%S %Z'). Kiem tra /var/log/quizgen-backup-r2.log."
  echo "[r2-backup] ERROR: ${msg}" >&2
  notify_telegram "$msg"
  exit "$rc"
}
trap on_error ERR

for key in R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY R2_BUCKET_NAME TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID; do
  if [ -z "${!key:-}" ]; then
    val="$(read_env_val "$key")"
    if [ -n "$val" ]; then
      export "${key}=${val}"
    fi
  fi
done

for req in R2_ACCOUNT_ID R2_ACCESS_KEY_ID R2_SECRET_ACCESS_KEY R2_BUCKET_NAME; do
  if [ -z "${!req:-}" ]; then
    echo "[r2-backup] ERROR: Missing ${req} in ${ENV_FILE}" >&2
    exit 1
  fi
done

CURRENT_STAGE="check-deps"
if ! python3 -c "import boto3" >/dev/null 2>&1; then
  echo "[r2-backup] ERROR: host python3 is missing boto3." >&2
  exit 1
fi
if [ ! -f "$HELPER" ]; then
  echo "[r2-backup] ERROR: missing helper script ${HELPER}" >&2
  exit 1
fi

CURRENT_STAGE="find-latest-dump"
LATEST_DUMP="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name '*.dump' -size +0c -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n 1 | cut -d' ' -f2- || true)"
if [ -z "$LATEST_DUMP" ] || [ ! -s "$LATEST_DUMP" ]; then
  echo "[r2-backup] ERROR: No non-empty .dump file found in ${BACKUP_DIR}" >&2
  exit 1
fi

echo "[r2-backup] === $(date '+%Y-%m-%d %H:%M:%S %Z') Start offsite R2 backup ==="
echo "[r2-backup] Uploading latest DB dump: $(basename "$LATEST_DUMP")"

CURRENT_STAGE="upload-db"
DB_JSON="$(python3 "$HELPER" upload-db \
  --file "$LATEST_DUMP" \
  --prefix "$DB_PREFIX" \
  --retain-days "$RETAIN_DAYS" \
  --min-keep "$MIN_KEEP")"
echo "[r2-backup] DB upload result: ${DB_JSON}"

CURRENT_STAGE="sync-doc-data"
echo "[r2-backup] Starting incremental sync for ${DOC_CONTAINER}:/app/data -> ${DATA_PREFIX}"
DATA_JSON="$(python3 "$HELPER" sync-data \
  --docker-container "$DOC_CONTAINER" \
  --container-data-dir "/app/data" \
  --prefix "$DATA_PREFIX" \
  --workers "$WORKERS")"
echo "[r2-backup] Data sync result: ${DATA_JSON}"

DURATION="$(( $(date +%s) - START_TS ))"
SUMMARY="$(python3 -c '
import json, os, sys
db = json.loads(sys.argv[1])
dt = json.loads(sys.argv[2])
dur = sys.argv[3]
db_mb = round(db["size_bytes"] / (1024 * 1024), 2)
db_name = os.path.basename(db["key"])
total_bk = db["total_backups"]
pruned_cnt = db["pruned_count"]
up_files = dt["uploaded_files"]
up_mb = dt["uploaded_mb"]
skip_files = dt["skipped_files"]
remote_total = dt["remote_total_files"]
print(
    "[QuizGen AI] BACKUP R2 THANH CONG (" + str(dur) + "s)\n"
    "- DB: " + db_name + " (" + str(db_mb) + " MB, giu " + str(total_bk) + " ban, xoa " + str(pruned_cnt) + " cu)\n"
    "- /app/data: upload " + str(up_files) + " file moi (" + str(up_mb) + " MB), bo qua " + str(skip_files) + ", tong R2: " + str(remote_total) + " file"
)
' "$DB_JSON" "$DATA_JSON" "$DURATION")"

echo "$SUMMARY"
notify_telegram "$SUMMARY"
echo "[r2-backup] === Completed in ${DURATION}s ==="
