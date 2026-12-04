#!/usr/bin/env bash
set -euo pipefail

BUNDLE_PATH="${1:-backups/quizgen_azure_bundle.tar.gz}"
if [ ! -f "$BUNDLE_PATH" ]; then
  echo "[ERROR] Khong tim thay file bundle: $BUNDLE_PATH"
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "[1/4] Giai nen bundle $BUNDLE_PATH..."
tar -xzf "$BUNDLE_PATH" -C "$TMP_DIR"

echo "[2/4] Khoi phuc PostgreSQL database..."
if [ -f "$TMP_DIR/quizgen_prod.dump" ]; then
  docker exec quizgen-postgres psql -U quizgen -d postgres -c "DROP DATABASE IF EXISTS quizgen_db WITH (FORCE);"
  docker exec quizgen-postgres psql -U quizgen -d postgres -c "CREATE DATABASE quizgen_db OWNER quizgen;"
  docker exec -i quizgen-postgres pg_restore -U quizgen -d quizgen_db --no-owner --no-acl --exit-on-error < "$TMP_DIR/quizgen_prod.dump"
  echo "  [OK] Da nap quizgen_prod.dump vao PostgreSQL."
fi

echo "[3/4] Nap file PDF, anh, chat_uploads va ChromaDB vao Docker volumes..."
for pair in \
  "doc_data:quizgen-document-service" \
  "ai_data:quizgen-ai-service" \
  "rag_data:quizgen-rag-service" \
  "support_data:quizgen-support-service"
do
  folder="${pair%%:*}"
  cname="${pair##*:}"
  if [ -d "$TMP_DIR/$folder" ]; then
    docker cp "$TMP_DIR/$folder/." "$cname:/app/data/"
    echo "  [OK] Copied $folder -> $cname:/app/data/"
  fi
done

echo "[4/4] Khoi dong lai cac service dung file & vector de nhan du lieu moi..."
docker compose restart document-service rag-service ai-service support-service
echo "[DONE] Hoan tat phuc hoi 100% du lieu QuizGen AI len Azure!"
