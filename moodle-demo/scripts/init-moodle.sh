#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(dirname "$0")"
ENV_FILE="$SCRIPT_DIR/../.env"
CONTAINER_NAME="${MOODLE_CONTAINER_NAME:-quizgen-moodle-app}"

read_env_var() {
  key="$1"
  if [ -f "$ENV_FILE" ]; then
    grep -E "^${key}=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f2- | tr -d '\r' | sed 's/^["'\'']//; s/["'\'']$//' || true
  fi
}

EFFECTIVE_WWWROOT="${WWWROOT:-}"
if [ -z "$EFFECTIVE_WWWROOT" ]; then
  EFFECTIVE_WWWROOT="$(read_env_var WWWROOT)"
fi

EFFECTIVE_LECTURER_PASSWORD="${MOODLE_LECTURER_PASSWORD:-}"
if [ -z "$EFFECTIVE_LECTURER_PASSWORD" ]; then
  EFFECTIVE_LECTURER_PASSWORD="$(read_env_var MOODLE_LECTURER_PASSWORD)"
fi

echo "[1/3] Cấu hình reverseproxy / sslproxy an toàn trong /var/www/html/config.php..."
docker exec -u root "$CONTAINER_NAME" php -r '
$cfgPath = "/var/www/html/config.php";
$wwwroot = $argv[1] ?? "";
$isHttps = str_starts_with(strtolower($wwwroot), "https://");
$reverse = $isHttps ? "false" : "true";
$ssl = $isHttps ? "true" : "false";
$src = file_get_contents($cfgPath);
if ($src === false) {
    fwrite(STDERR, "Cannot read {$cfgPath}\n");
    exit(1);
}
$setProp = function (string $content, string $name, string $val): string {
    $line = "\$CFG->{$name} = {$val};";
    $pattern = "/^\\s*\\\$CFG->{$name}\\s*=.*?;/m";
    if (preg_match($pattern, $content)) {
        return (string)preg_replace($pattern, $line, $content, 1);
    }
    $anchor = "require_once(__DIR__ . \x27/lib/setup.php\x27);";
    if (str_contains($content, $anchor)) {
        return str_replace($anchor, $line . "\n" . $anchor, $content);
    }
    return rtrim($content) . "\n" . $line . "\n";
};
$src = $setProp($src, "reverseproxy", $reverse);
$src = $setProp($src, "sslproxy", $ssl);
if ($wwwroot !== "") {
    $quoted = var_export(rtrim($wwwroot, "/"), true);
    $src = $setProp($src, "wwwroot", $quoted);
}
file_put_contents($cfgPath, $src);
echo "Updated config.php: reverseproxy={$reverse}, sslproxy={$ssl}\n";
' "$EFFECTIVE_WWWROOT"

echo "[2/3] Chạy Moodle upgrade để đăng ký/cập nhật plugin local_quizgen_bridge..."
docker exec "$CONTAINER_NAME" php /var/www/html/admin/cli/upgrade.php --non-interactive

echo "[3/3] Bật Web Services REST, tạo giảng viên & môn mẫu UTH, cấu hình giao diện & Token..."
docker cp "$SCRIPT_DIR/setup_moodle_demo.php" "$CONTAINER_NAME:/tmp/setup_moodle_demo.php"
docker exec -e MOODLE_LECTURER_PASSWORD="$EFFECTIVE_LECTURER_PASSWORD" "$CONTAINER_NAME" php /tmp/setup_moodle_demo.php
