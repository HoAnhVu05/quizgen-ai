#!/usr/bin/env bash
set -euo pipefail

# QuizGen AI — Azure VM Telegram Watchdog (cron every 5 minutes)
# Checks:
#   1. Any quizgen-* container not running or unhealthy
#   2. http://127.0.0.1:8000/health != 200 within 10s
#   3. RAM available < 15% (used > 85%)
#   4. Root disk / usage > 80%
# Cooldown: 30 minutes per alert key; sends RECOVERED once resolved.

APP_DIR="${QUIZGEN_APP_DIR:-/opt/quizgen-ai}"
ENV_FILE="${QUIZGEN_ENV_FILE:-${APP_DIR}/.env}"
HEALTH_URL="${WATCHDOG_HEALTH_URL:-http://127.0.0.1:8000/health}"
STATE_DIR="${WATCHDOG_STATE_DIR:-/tmp/quizgen_watchdog_state}"
COOLDOWN_SEC="${WATCHDOG_COOLDOWN_SEC:-1800}"
RAM_MIN_AVAIL_PCT="${WATCHDOG_RAM_MIN_AVAIL_PCT:-15}"
DISK_MAX_USED_PCT="${WATCHDOG_DISK_MAX_USED_PCT:-80}"

mkdir -p "$STATE_DIR"
chmod 700 "$STATE_DIR" 2>/dev/null || true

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

if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
  TELEGRAM_BOT_TOKEN="$(read_env_val TELEGRAM_BOT_TOKEN)"
fi
if [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
  TELEGRAM_CHAT_ID="$(read_env_val TELEGRAM_CHAT_ID)"
fi

notify_telegram() {
  local text="$1"
  if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
    echo "[watchdog] (Telegram disabled) ${text}"
    return 0
  fi
  curl -fsS --max-time 12 -X POST \
    "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=${text}" >/dev/null 2>&1 || echo "[watchdog] WARNING: Telegram send failed." >&2
}

report_alert() {
  local key="$1"
  local msg="$2"
  local state_file="${STATE_DIR}/${key}.ts"
  local now_ts last_ts=0
  now_ts="$(date +%s)"
  if [ -f "$state_file" ]; then
    last_ts="$(tr -d '[:space:]' < "$state_file" 2>/dev/null || echo 0)"
    case "$last_ts" in ''|*[!0-9]*) last_ts=0 ;; esac
  fi
  if [ $((now_ts - last_ts)) -ge "$COOLDOWN_SEC" ]; then
    notify_telegram "[QuizGen AI][ALERT:${key}] ${msg}"
    printf '%s\n' "$now_ts" > "$state_file"
  fi
}

clear_alert() {
  local key="$1"
  local recovery_msg="$2"
  local state_file="${STATE_DIR}/${key}.ts"
  if [ -f "$state_file" ]; then
    notify_telegram "[QuizGen AI][RECOVERED:${key}] ${recovery_msg}"
    rm -f "$state_file"
  fi
}

HOST_LABEL="$(hostname -s 2>/dev/null || echo 'azure-vm')"
NOW_STR="$(date '+%Y-%m-%d %H:%M:%S %Z')"

# 1. Docker container states
BAD_CONTAINERS=""
TOTAL_CONTAINERS=0
while IFS='|' read -r cname state status; do
  [ -z "$cname" ] && continue
  TOTAL_CONTAINERS=$((TOTAL_CONTAINERS + 1))
  if [ "$state" != "running" ] || printf '%s' "$status" | grep -qi "unhealthy"; then
    BAD_CONTAINERS="${BAD_CONTAINERS}${cname}(${state}:${status}) "
  fi
done < <(docker ps -a --filter "name=^quizgen-" --format '{{.Names}}|{{.State}}|{{.Status}}' 2>/dev/null || true)

if [ "$TOTAL_CONTAINERS" -eq 0 ]; then
  report_alert "containers" "Khong tim thay container quizgen-* nao tren ${HOST_LABEL} luc ${NOW_STR}."
elif [ -n "$BAD_CONTAINERS" ]; then
  report_alert "containers" "Container loi tren ${HOST_LABEL}: ${BAD_CONTAINERS} (${NOW_STR})"
else
  clear_alert "containers" "Toan bo ${TOTAL_CONTAINERS} container quizgen-* da running/healthy tro lai tren ${HOST_LABEL} (${NOW_STR})."
fi

# 2. Gateway /health HTTP 200 within 10s
HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 "$HEALTH_URL" 2>/dev/null || echo '000')"
if [ "$HTTP_CODE" != "200" ]; then
  report_alert "health" "Endpoint ${HEALTH_URL} tra HTTP ${HTTP_CODE} (yeu cau 200) tren ${HOST_LABEL} luc ${NOW_STR}."
else
  clear_alert "health" "Endpoint ${HEALTH_URL} da tra HTTP 200 binh thuong tren ${HOST_LABEL} (${NOW_STR})."
fi

# 3. RAM available < 15% (used > 85%)
MEM_TOTAL_KB="$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)"
MEM_AVAIL_KB="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
if [ "${MEM_TOTAL_KB:-0}" -gt 0 ]; then
  RAM_AVAIL_PCT=$((MEM_AVAIL_KB * 100 / MEM_TOTAL_KB))
  RAM_USED_PCT=$((100 - RAM_AVAIL_PCT))
  if [ "$RAM_AVAIL_PCT" -lt "$RAM_MIN_AVAIL_PCT" ]; then
    report_alert "ram" "RAM kha dung thap (${RAM_AVAIL_PCT}% con trong / ${RAM_USED_PCT}% da dung) tren ${HOST_LABEL} luc ${NOW_STR}."
  else
    clear_alert "ram" "RAM da tro ve muc an toan (${RAM_AVAIL_PCT}% con trong / ${RAM_USED_PCT}% da dung) tren ${HOST_LABEL} (${NOW_STR})."
  fi
fi

# 4. Disk / usage > 80%
DISK_USED_PCT="$(df -P / | awk 'NR==2 {gsub("%","",$5); print $5}')"
if [ -n "${DISK_USED_PCT:-}" ] && [ "$DISK_USED_PCT" -gt "$DISK_MAX_USED_PCT" ]; then
  report_alert "disk" "O dia / su dung cao (${DISK_USED_PCT}% > ${DISK_MAX_USED_PCT}%) tren ${HOST_LABEL} luc ${NOW_STR}."
else
  clear_alert "disk" "O dia / da tro ve muc an toan (${DISK_USED_PCT:-0}% da dung) tren ${HOST_LABEL} (${NOW_STR})."
fi
