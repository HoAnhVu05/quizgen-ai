#!/usr/bin/env bash
set -euo pipefail

# QuizGen AI — Azure VM Production Deploy Script
# Features:
#   1. Pulls prebuilt images from ghcr.io (no heavy docker build on VM)
#   2. Runs compressed pg_dump snapshot before updating containers
#   3. Verifies api-gateway /health + all 9 microservice containers
#   4. Automatically rolls back to last known good GHCR tag if health check fails

DEPLOY_TAG="${1:?Usage: deploy_vm.sh <image_tag> [image_owner]}"
RAW_OWNER="${2:-hoanhvu05}"
IMAGE_OWNER="$(printf '%s' "$RAW_OWNER" | tr '[:upper:]' '[:lower:]')"

COMPOSE_FILES="-f docker-compose.yml -f docker-compose.ghcr.yml"
APP_SERVICES="api-gateway auth-service document-service rag-service ai-service exam-service admin-service payment-service support-service student-service"
APP_CONTAINERS="quizgen-api-gateway quizgen-auth-service quizgen-document-service quizgen-rag-service quizgen-ai-service quizgen-exam-service quizgen-admin-service quizgen-payment-service quizgen-support-service quizgen-student-service"

BACKUP_DIR="/opt/quizgen-backups"
if ! (mkdir -p "$BACKUP_DIR" 2>/dev/null && touch "$BACKUP_DIR/.write_test" 2>/dev/null && rm -f "$BACKUP_DIR/.write_test"); then
  BACKUP_DIR="$HOME/quizgen-backups"
  mkdir -p "$BACKUP_DIR"
fi
STATE_FILE="$BACKUP_DIR/last_good_image_tag"

LOGGED_IN_GHCR=0
cleanup() {
  if [ "$LOGGED_IN_GHCR" -eq 1 ]; then
    docker logout ghcr.io >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if [ -n "${GHCR_TOKEN:-}" ] && [ -n "${GHCR_USER:-}" ]; then
  printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin >/dev/null
  LOGGED_IN_GHCR=1
fi

notify_telegram() {
  local text="$1"
  if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ]; then
    return 0
  fi
  curl -fsS --max-time 12 -X POST \
    "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" \
    --data-urlencode "text=${text}" >/dev/null 2>&1 || true
}

upload_dump_telegram() {
  local file_path="$1"
  local caption="$2"
  if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_CHAT_ID:-}" ] || [ ! -s "$file_path" ]; then
    return 0
  fi
  local size_bytes
  size_bytes="$(wc -c < "$file_path" | tr -d '[:space:]')"
  if [ "${size_bytes:-0}" -le 47185920 ]; then
    if curl -fsS --max-time 90 -F "chat_id=${TELEGRAM_CHAT_ID}" -F "caption=${caption}" -F "document=@${file_path}" \
      "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendDocument" >/dev/null 2>&1; then
      echo "[backup] Uploaded off-site snapshot to Telegram."
    else
      echo "[backup] WARNING: Telegram off-site upload failed (local VM backup preserved)." >&2
    fi
  else
    notify_telegram "[QuizGen AI] Snapshot DB (${size_bytes} bytes) vuot gioi han 45MB cua Telegram; chi luu tren Azure VM: ${file_path}"
  fi
}

read_env_val() {
  local key="$1"
  local env_file=".env"
  if [ ! -f "$env_file" ]; then
    return 0
  fi
  local line
  line="$(grep -E "^[[:space:]]*${key}=" "$env_file" | tail -n 1 || true)"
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

MISSING_PROD_VARS=""
for req_var in SECRET_KEY INTERNAL_GATEWAY_SECRET POSTGRES_PASSWORD; do
  val="${!req_var:-}"
  if [ -z "$val" ]; then
    val="$(read_env_val "$req_var")"
  fi
  if [ -z "$val" ]; then
    if [ -z "$MISSING_PROD_VARS" ]; then
      MISSING_PROD_VARS="$req_var"
    else
      MISSING_PROD_VARS="${MISSING_PROD_VARS}, ${req_var}"
    fi
  fi
done

if [ -z "$MISSING_PROD_VARS" ]; then
  COMPOSE_FILES="${COMPOSE_FILES} -f docker-compose.prod.yml"
  echo "[parity] Đã bật docker-compose.prod.yml (đủ SECRET_KEY, INTERNAL_GATEWAY_SECRET, POSTGRES_PASSWORD)."
else
  WARN_MSG="[parity][WARNING] Thiếu biến (${MISSING_PROD_VARS}) trong .env; chưa bật docker-compose.prod.yml"
  echo "$WARN_MSG" >&2
  notify_telegram "[QuizGen AI] ${WARN_MSG}"
fi

SHORT_TAG="$(printf '%.12s' "$DEPLOY_TAG")"
DUMP_SIZE="N/A"

PREV_TAG=""
if [ -f "$STATE_FILE" ]; then
  PREV_TAG="$(tr -d '[:space:]' < "$STATE_FILE")"
fi
if [ -z "$PREV_TAG" ]; then
  CURRENT_IMG="$(docker inspect -f '{{.Config.Image}}' quizgen-api-gateway 2>/dev/null || true)"
  case "$CURRENT_IMG" in
    ghcr.io/${IMAGE_OWNER}/quizgen-api-gateway:*)
      PREV_TAG="${CURRENT_IMG##*:}"
      ;;
  esac
fi

# 1. Pre-deploy PostgreSQL Snapshot (pg_dump custom compressed format)
if docker ps -q -f "name=^quizgen-postgres$" | grep -q .; then
  echo "[backup] Checking PostgreSQL readiness before pre-deploy snapshot..."
  for _ in $(seq 1 12); do
    if docker exec quizgen-postgres sh -c 'pg_isready -U "${POSTGRES_USER:-quizgen}" -d "${POSTGRES_DB:-quizgen_db}"' >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done

  DUMP_FILE="$BACKUP_DIR/pre_deploy_${SHORT_TAG}_$(date +%Y%m%d_%H%M%S).dump"
  TMP_DUMP="${DUMP_FILE}.tmp"
  if docker exec quizgen-postgres sh -c 'pg_dump -U "${POSTGRES_USER:-quizgen}" -Fc "${POSTGRES_DB:-quizgen_db}"' > "$TMP_DUMP" && [ -s "$TMP_DUMP" ]; then
    mv "$TMP_DUMP" "$DUMP_FILE"
    DUMP_SIZE="$(du -h "$DUMP_FILE" | cut -f1)"
    echo "[backup] Pre-deploy PostgreSQL snapshot saved: $DUMP_FILE ($DUMP_SIZE)"
    upload_dump_telegram "$DUMP_FILE" "[QuizGen AI] Pre-deploy PostgreSQL Backup | Commit: ${SHORT_TAG} | Size: ${DUMP_SIZE}"
    ls -1t "$BACKUP_DIR"/pre_deploy_*.dump 2>/dev/null | tail -n +11 | xargs -r rm -f || true
  else
    rm -f "$TMP_DUMP"
    echo "[backup] ERROR: Pre-deploy pg_dump failed or produced empty file. Aborting deploy." >&2
    notify_telegram "[QuizGen AI] DEPLOY BI HUY (Commit ${SHORT_TAG}): Pre-deploy pg_dump that bai, he thong giu nguyen container cu."
    exit 1
  fi
else
  echo "[backup] quizgen-postgres is not running yet; skipping pre-deploy snapshot."
fi

# 2. Ensure non-root UID 10001 ownership on persisted runtime volumes
for v in $(docker volume ls -q | grep -E '(^|_)(doc|rag|ai|support|student)_data$' || true); do
  docker run --rm -v "$v:/v" python:3.11-slim chown -R 10001:10001 /v || true
done

# 3. Pull prebuilt GHCR images while current containers stay online
export IMAGE_OWNER
export IMAGE_TAG="$DEPLOY_TAG"
echo "[deploy] Pulling prebuilt images from ghcr.io/${IMAGE_OWNER} (tag=${IMAGE_TAG})..."
docker compose $COMPOSE_FILES --profile tunnel pull $APP_SERVICES

verify_stack_health() {
  local attempt stable=0
  for attempt in $(seq 1 20); do
    if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then
      local all_up=1
      local cname
      for cname in $APP_CONTAINERS; do
        local status_pair
        status_pair="$(docker inspect -f '{{.State.Running}}:{{.State.Restarting}}:{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$cname" 2>/dev/null || echo 'false:true:none')"
        case "$status_pair" in
          true:false:healthy|true:false:starting|true:false:none)
            ;;
          *)
            all_up=0
            break
            ;;
        esac
      done
      if [ "$all_up" -eq 1 ]; then
        stable=$((stable + 1))
        if [ "$stable" -ge 2 ]; then
          echo "[health] api-gateway /health OK and all 10 containers stable (attempt $attempt/20)."
          return 0
        fi
        echo "[health] Health OK ($stable/2), confirming container stability..."
        sleep 5
        continue
      fi
    fi
    stable=0
    echo "[health] Waiting for stack health ($attempt/20)..."
    sleep 5
  done
  return 1
}

# 4. Recreate updated services (no build on VM) & verify health
echo "[deploy] Recreating services with IMAGE_TAG=${IMAGE_TAG} (--no-build)..."
docker compose $COMPOSE_FILES --profile tunnel up -d --no-build --remove-orphans

if verify_stack_health; then
  printf '%s\n' "$DEPLOY_TAG" > "$STATE_FILE"
  echo "[deploy] Success. Recorded last good image tag: $DEPLOY_TAG"
  notify_telegram "[QuizGen AI] DEPLOY THANH CONG (Backend Azure VM) | Commit: ${SHORT_TAG} | Backup DB: ${DUMP_SIZE} | https://api-quizgenai.hoanhvu.id.vn/health"
  for img_id in $(docker images --format '{{.Repository}}:{{.Tag}}' "ghcr.io/${IMAGE_OWNER}/quizgen-*" 2>/dev/null || true); do
    img_tag="${img_id##*:}"
    if [ "$img_tag" != "$DEPLOY_TAG" ] && [ "$img_tag" != "$PREV_TAG" ] && [ "$img_tag" != "latest" ] && [ "$img_tag" != "<none>" ]; then
      docker rmi "$img_id" >/dev/null 2>&1 || true
    fi
  done
  docker image prune -f >/dev/null 2>&1 || true
  exit 0
fi

# 5. Auto-Rollback on failure
echo "[deploy] ERROR: Stack health check failed for tag ${DEPLOY_TAG}!" >&2
docker compose $COMPOSE_FILES --profile tunnel ps || true
docker compose $COMPOSE_FILES --profile tunnel logs --tail=80 api-gateway || true

if [ -n "$PREV_TAG" ] && [ "$PREV_TAG" != "$DEPLOY_TAG" ]; then
  echo "[rollback] Triggering automatic rollback to previous good tag: ${PREV_TAG}..." >&2
  export IMAGE_TAG="$PREV_TAG"
  docker compose $COMPOSE_FILES --profile tunnel pull $APP_SERVICES || true
  docker compose $COMPOSE_FILES --profile tunnel up -d --no-build --remove-orphans
  if verify_stack_health; then
    echo "[rollback] Rollback to ${PREV_TAG} succeeded — live backend restored." >&2
    notify_telegram "[QuizGen AI] CANH BAO: Deploy ${SHORT_TAG} loi /health! He thong DA AUTO-ROLLBACK ve phien ban $(printf '%.12s' "$PREV_TAG") va da hoat dong binh thuong."
  else
    echo "[rollback] CRITICAL: Rollback to ${PREV_TAG} also failed health check!" >&2
    notify_telegram "[QuizGen AI] KHAN CAP: Deploy ${SHORT_TAG} loi VA rollback ve $(printf '%.12s' "$PREV_TAG") cung that bai! Can kiem tra Azure VM ngay."
  fi
else
  echo "[rollback] No previous GHCR tag recorded in ${STATE_FILE}; manual intervention needed." >&2
  notify_telegram "[QuizGen AI] DEPLOY LOI (Commit ${SHORT_TAG}) va chua co last_good_image_tag de rollback tu dong. Can kiem tra Azure VM."
fi

exit 1
