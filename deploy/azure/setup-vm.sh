#!/usr/bin/env bash
set -euo pipefail

# QuizGen AI - Azure Ubuntu VM Initial Bootstrap (2 vCPU / 8 GB RAM)
echo "[1/5] Tao 4 GB Swap chong het RAM khi build/parse PDF..."
if [ ! -f /swapfile ]; then
  sudo fallocate -l 4G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi

echo "[2/5] Cai dat Docker Engine & Docker Compose v2..."
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl gnupg ufw
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
fi

echo "[3/5] Khoa UFW Firewall (chi mo SSH 22; moi traffic Web di qua Cloudflare Tunnel)..."
sudo ufw --force reset
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw --force enable

echo "[4/5] Cai dat Cron Backup PostgreSQL hang dem luc 02:30..."
BACKUP_DIR="/opt/quizgen-backups"
sudo mkdir -p "$BACKUP_DIR"
sudo chown -R "$USER":"$USER" "$BACKUP_DIR"
CRON_CMD="30 2 * * * docker exec quizgen-postgres pg_dump -U quizgen -Fc quizgen_db > $BACKUP_DIR/quizgen_\$(date +\%Y\%m\%d).dump && find $BACKUP_DIR -name '*.dump' -mtime +7 -delete"
( (crontab -l 2>/dev/null || true) | grep -v "quizgen-postgres" || true; echo "$CRON_CMD" ) | crontab -

echo "[5/5] Hoan tat! Chuan bi thu muc du an & file .env truoc khi chay:"
echo "  docker compose --profile tunnel up -d --build"
