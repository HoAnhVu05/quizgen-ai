#!/usr/bin/env sh
set -eu

CONTAINER_NAME="${MOODLE_CONTAINER_NAME:-quizgen-moodle-app}"

echo "[1/3] Đảm bảo reverseproxy=true trong config.php..."
docker exec "$CONTAINER_NAME" sh -c "sed -i 's/\$CFG->reverseproxy\s*=\s*false;/\$CFG->reverseproxy = true;/' /var/www/html/config.php"

echo "[2/3] Chạy Moodle upgrade để đăng ký/cập nhật plugin local_quizgen_bridge..."
docker exec "$CONTAINER_NAME" php /var/www/html/admin/cli/upgrade.php --non-interactive

echo "[3/3] Bật Web Services REST, tạo khóa học mẫu UTH và xuất Token..."
docker cp "$(dirname "$0")/setup_moodle_demo.php" "$CONTAINER_NAME:/tmp/setup_moodle_demo.php"
docker exec "$CONTAINER_NAME" php /tmp/setup_moodle_demo.php
