#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(dirname "$0")"
ENV_FILE="$SCRIPT_DIR/../.env"
CONTAINER_NAME="${MOODLE_CONTAINER_NAME:-quizgen-moodle-app}"

EFFECTIVE_WWWROOT="${WWWROOT:-}"
if [ -z "$EFFECTIVE_WWWROOT" ] && [ -f "$ENV_FILE" ]; then
  EFFECTIVE_WWWROOT="$(grep -E '^WWWROOT=' "$ENV_FILE" | tail -n 1 | cut -d '=' -f2- | tr -d '\r' | sed 's/^["'\'']//; s/["'\'']$//')"
fi

echo "[1/3] Đảm bảo reverseproxy=true trong config.php..."
docker exec "$CONTAINER_NAME" sh -c "sed -i 's/\$CFG->reverseproxy\s*=\s*false;/\$CFG->reverseproxy = true;/' /var/www/html/config.php"

case "$EFFECTIVE_WWWROOT" in
  https://*)
    echo "[1b/3] Phát hiện WWWROOT HTTPS ($EFFECTIVE_WWWROOT) — đảm bảo \$CFG->sslproxy = true; trong config.php..."
    docker exec "$CONTAINER_NAME" sh -c "if grep -q 'CFG->sslproxy' /var/www/html/config.php; then sed -i 's/\$CFG->sslproxy\s*=.*/\$CFG->sslproxy = true;/' /var/www/html/config.php; else sed -i '/\$CFG->reverseproxy/a \$CFG->sslproxy = true;' /var/www/html/config.php; fi"
    ;;
esac

echo "[2/3] Chạy Moodle upgrade để đăng ký/cập nhật plugin local_quizgen_bridge..."
docker exec "$CONTAINER_NAME" php /var/www/html/admin/cli/upgrade.php --non-interactive

echo "[3/3] Bật Web Services REST, tạo khóa học mẫu UTH và xuất Token..."
docker cp "$SCRIPT_DIR/setup_moodle_demo.php" "$CONTAINER_NAME:/tmp/setup_moodle_demo.php"
docker exec "$CONTAINER_NAME" php /tmp/setup_moodle_demo.php
