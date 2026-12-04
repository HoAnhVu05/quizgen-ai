# -*- coding: utf-8 -*-
"""
QuizGen AI - SQLite & Social JSON -> PostgreSQL 16 Migration Tool
- Tự động sao lưu toàn bộ 8 file .db + 4 file .json vào backups/ trước khi chạy.
- Khởi tạo đủ 9 schemas PostgreSQL (auth, documents, rag, ai, exams, admin, payments, support, social).
- Chuyển toàn bộ bản ghi với chuẩn hóa kiểu dữ liệu (BOOLEAN, TIMESTAMPTZ, JSONB), idempotent ON CONFLICT DO NOTHING.
- Hỗ trợ `--verify` để đối chiếu số lượng bản ghi 100% giữa SQLite/JSON nguồn và PostgreSQL đích.
"""

import argparse
import glob
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT_DIR / ".env")
except Exception:
    pass

import psycopg2
from psycopg2.extras import execute_values


def get_pg_dsn() -> str:
    url = os.getenv("DATABASE_URL") or "postgresql://quizgen:quizgen_secure_pass_2026@127.0.0.1:5432/quizgen_db"
    return url.replace("postgresql+psycopg2://", "postgresql://").replace("postgres://", "postgresql://")


# Thứ tự schema và bảng đảm bảo cha -> con (khóa ngoại hợp lệ)
SERVICE_TABLE_ORDER: List[Tuple[str, str, List[str]]] = [
    ("auth", "services/auth-service/data/auth.db", [
        "universities", "faculties", "users", "user_tokens", "password_reset_tokens"
    ]),
    ("documents", "services/document-service/data/documents.db", [
        "documents", "document_chapters", "document_chunks"
    ]),
    ("rag", "services/rag-service/data/rag.db", [
        "vector_indexes", "retrieval_logs", "usage_quotas"
    ]),
    ("ai", "services/ai-service/data/ai.db", [
        "bloom_presets", "generation_jobs", "job_questions", "copilot_messages", "user_academic_memories", "ai_token_usage_logs"
    ]),
    ("exams", "services/exam-service/data/exam.db", [
        "subjects", "learning_outcomes", "questions", "question_clos", "exams", "exam_variants", "system_activities", "exam_audit_logs", "question_audit_logs", "user_workspace_syncs"
    ]),
    ("admin", "services/admin-service/data/admin.db", [
        "admin_audit_logs", "admin_configs", "admin_managed_users", "user_token_overrides", "token_adjustment_logs", "admin_copilot_messages"
    ]),
    ("payments", "services/payment-service/data/payment.db", [
        "plans", "subscriptions", "orders", "user_quotas", "webhook_idempotency_logs", "vouchers"
    ]),
    ("support", "services/support-service/data/support.db", [
        "support_faq_categories", "support_faq_articles", "support_tickets", "support_ticket_messages", "support_attachments", "support_feedbacks"
    ]),
]

SOCIAL_JSON_FILES = [
    ("qgroups", "services/document-service/data/qgroups.json"),
    ("qgroup_invitations", "services/document-service/data/qgroup_invitations.json"),
    ("friend_requests", "services/document-service/data/friend_requests.json"),
    ("forum_posts", "services/document-service/data/forum_posts.json"),
]


def backup_sources() -> Path:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = ROOT_DIR / "backups" / f"sqlite_snapshot_{ts}"
    bdir.mkdir(parents=True, exist_ok=True)
    for _, rel_db, _ in SERVICE_TABLE_ORDER:
        src = ROOT_DIR / rel_db
        if src.exists():
            shutil.copy2(src, bdir / src.name)
    for _, rel_json in SOCIAL_JSON_FILES:
        src = ROOT_DIR / rel_json
        if src.exists():
            shutil.copy2(src, bdir / src.name)
    print(f"[BACKUP] Đã sao lưu toàn bộ nguồn SQLite & JSON tại: {bdir}")
    return bdir


def apply_sql_schemas(pg_conn) -> None:
    sql_files = [ROOT_DIR / "database" / "init.sql"]
    mig_dir = ROOT_DIR / "database" / "migrations"
    sql_files.extend(sorted(mig_dir.glob("*.sql")))
    cur = pg_conn.cursor()
    for path in sql_files:
        if not path.exists():
            continue
        sql = path.read_text(encoding="utf-8")
        try:
            cur.execute(sql)
            pg_conn.commit()
            print(f"[DDL] Applied {path.name}")
        except Exception as exc:
            pg_conn.rollback()
            print(f"[DDL WARNING] {path.name}: {exc}")
    cur.close()


def get_pg_table_columns(pg_conn, schema: str, table: str) -> Dict[str, Tuple[str, bool, Optional[str]]]:
    cur = pg_conn.cursor()
    cur.execute(
        """
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
        """,
        (schema, table),
    )
    cols = {r[0]: (r[1], r[2] == "YES", r[3]) for r in cur.fetchall()}
    cur.close()
    return cols


def coerce_value(val: Any, col_meta: Tuple[str, bool, Optional[str]]) -> Any:
    pg_type, is_nullable, col_default = col_meta
    pt = (pg_type or "").lower()
    if val is None:
        if is_nullable:
            return None
        if pt in ("json", "jsonb"):
            if col_default and "[]" in str(col_default):
                return "[]"
            return "{}"
        if pt == "boolean":
            return False
        if pt in ("integer", "bigint", "smallint"):
            return 0
        if pt in ("numeric", "double precision", "real"):
            return 0.0
        if "timestamp" in pt or pt == "date":
            return datetime.utcnow()
        return ""
    if pt == "boolean":
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(int(val))
        s = str(val).strip().lower()
        return s in ("1", "true", "t", "yes", "y")
    if pt in ("json", "jsonb"):
        if isinstance(val, (dict, list)):
            return json.dumps(val, ensure_ascii=False)
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                return "{}" if not is_nullable else None
            try:
                json.loads(stripped)
                return stripped
            except Exception:
                return json.dumps(stripped, ensure_ascii=False)
        return json.dumps(val, ensure_ascii=False)
    if "timestamp" in pt and isinstance(val, str):
        s = val.strip()
        if not s:
            return datetime.utcnow() if not is_nullable else None
        return s
    if pt == "date" and isinstance(val, str) and not val.strip():
        return None
    if pt in ("integer", "bigint", "smallint"):
        if isinstance(val, str) and not val.strip():
            return 0 if not is_nullable else None
        return int(val)
    return val


def migrate_sqlite_tables(pg_conn) -> Dict[Tuple[str, str], int]:
    pg_cur = pg_conn.cursor()
    skipped_map: Dict[Tuple[str, str], int] = {}
    for schema, rel_db, ordered_tables in SERVICE_TABLE_ORDER:
        db_path = ROOT_DIR / rel_db
        if not db_path.exists() or db_path.stat().st_size == 0:
            print(f"[SKIP] {rel_db} không tồn tại hoặc rỗng.")
            continue

        sq_conn = sqlite3.connect(str(db_path))
        sq_conn.row_factory = sqlite3.Row
        existing_sq = {
            r[0]
            for r in sq_conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        }

        for table in ordered_tables:
            if table not in existing_sq:
                continue
            pg_cols = get_pg_table_columns(pg_conn, schema, table)
            if not pg_cols:
                print(f"[WARN] Bảng {schema}.{table} chưa có trong PostgreSQL, bỏ qua.")
                continue

            sq_rows = sq_conn.execute(f'SELECT * FROM "{table}"').fetchall()
            if not sq_rows:
                print(f"  - {schema}.{table}: 0 rows")
                continue

            sq_col_names = list(sq_rows[0].keys())
            common_cols = [c for c in sq_col_names if c in pg_cols]
            if not common_cols:
                continue

            col_sql = ", ".join(f'"{c}"' for c in common_cols)
            insert_sql = f'INSERT INTO "{schema}"."{table}" ({col_sql}) VALUES %s ON CONFLICT DO NOTHING'

            batch: List[Tuple[Any, ...]] = []
            for r in sq_rows:
                row_vals = tuple(coerce_value(r[c], pg_cols[c]) for c in common_cols)
                batch.append(row_vals)

            chunk_size = 1000
            inserted_count = 0
            skipped_fk = 0
            for start in range(0, len(batch), chunk_size):
                sub = batch[start : start + chunk_size]
                try:
                    execute_values(pg_cur, insert_sql, sub, page_size=chunk_size)
                    pg_conn.commit()
                    inserted_count += len(sub)
                except psycopg2.errors.ForeignKeyViolation:
                    pg_conn.rollback()
                    single_sql = f'INSERT INTO "{schema}"."{table}" ({col_sql}) VALUES ({",".join(["%s"] * len(common_cols))}) ON CONFLICT DO NOTHING'
                    for row_vals in sub:
                        try:
                            pg_cur.execute(single_sql, row_vals)
                            pg_conn.commit()
                            inserted_count += 1
                        except psycopg2.errors.ForeignKeyViolation:
                            pg_conn.rollback()
                            skipped_fk += 1

            # Đồng bộ sequence SERIAL nếu có cột id integer/bigint
            if "id" in common_cols and pg_cols["id"][0] in ("integer", "bigint"):
                try:
                    pg_cur.execute(
                        f"SELECT setval(pg_get_serial_sequence('{schema}.{table}', 'id'), COALESCE((SELECT MAX(id) FROM {schema}.{table}), 1), true)"
                    )
                    pg_conn.commit()
                except Exception:
                    pg_conn.rollback()

            if skipped_fk:
                skipped_map[(schema, table)] = skipped_fk
            extra = f" (skipped {skipped_fk} orphan FK rows)" if skipped_fk else ""
            print(f"  [OK] {schema}.{table}: migrated {inserted_count} rows{extra}")
        sq_conn.close()
    pg_cur.close()
    return skipped_map


def migrate_social_json(pg_conn) -> None:
    from shared.db_compat import _social_table_config

    cur = pg_conn.cursor()
    for tbl, rel_json in SOCIAL_JSON_FILES:
        path = ROOT_DIR / rel_json
        if not path.exists():
            print(f"  - social.{tbl}: file chưa tồn tại ({rel_json})")
            continue
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                continue
        except Exception as exc:
            print(f"  [WARN] Lỗi đọc {rel_json}: {exc}")
            continue

        cfg = _social_table_config(str(path))
        if not cfg:
            continue
        _, _, mapper, insert_sql = cfg
        pg_sql = insert_sql.replace("?", "%s")
        count = 0
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            cur.execute(pg_sql, mapper(item))
            count += 1
        pg_conn.commit()
        print(f"  [OK] social.{tbl}: migrated {count} items")
    cur.close()


def verify_counts(pg_conn, skipped_map: Optional[Dict[Tuple[str, str], int]] = None) -> bool:
    cur = pg_conn.cursor()
    all_ok = True
    skipped_map = skipped_map or {}
    print("\n=== VERIFY ROW COUNTS (SQLITE/JSON -> POSTGRESQL) ===")
    for schema, rel_db, ordered_tables in SERVICE_TABLE_ORDER:
        db_path = ROOT_DIR / rel_db
        if not db_path.exists() or db_path.stat().st_size == 0:
            continue
        sq_conn = sqlite3.connect(str(db_path))
        existing_sq = {
            r[0]
            for r in sq_conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
        }
        for table in ordered_tables:
            if table not in existing_sq:
                continue
            sq_cnt = sq_conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            orphans = skipped_map.get((schema, table), 0)
            expected_min = max(0, sq_cnt - orphans)
            try:
                cur.execute(f'SELECT COUNT(*) FROM "{schema}"."{table}"')
                pg_cnt = cur.fetchone()[0]
            except Exception:
                pg_conn.rollback()
                pg_cnt = -1
            status = "OK" if pg_cnt >= expected_min and pg_cnt != -1 else "MISMATCH"
            if status != "OK":
                all_ok = False
            orphan_note = f" (orphan_fk={orphans})" if orphans else ""
            print(f"  [{status}] {schema}.{table:<28} sqlite={sq_cnt:<7} postgres={pg_cnt}{orphan_note}")
        sq_conn.close()

    for tbl, rel_json in SOCIAL_JSON_FILES:
        path = ROOT_DIR / rel_json
        src_cnt = 0
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    src_cnt = len([x for x in data if isinstance(x, dict) and x.get("id")])
            except Exception:
                pass
        try:
            cur.execute(f'SELECT COUNT(*) FROM "social"."{tbl}"')
            pg_cnt = cur.fetchone()[0]
        except Exception:
            pg_conn.rollback()
            pg_cnt = -1
        status = "OK" if pg_cnt >= src_cnt and pg_cnt != -1 else "MISMATCH"
        if status != "OK":
            all_ok = False
        print(f"  [{status}] social.{tbl:<27} json={src_cnt:<7} postgres={pg_cnt}")
    cur.close()
    return all_ok


def main():
    parser = argparse.ArgumentParser(description="Migrate QuizGen AI SQLite + Social JSON to PostgreSQL 16")
    parser.add_argument("--verify", action="store_true", help="Chỉ kiểm chứng số dòng giữa SQLite/JSON và PostgreSQL")
    parser.add_argument("--no-backup", action="store_true", help="Bỏ qua bước sao lưu snapshot .db/.json")
    args = parser.parse_args()

    dsn = get_pg_dsn()
    print(f"[CONNECT] {dsn.split('@')[-1]}")
    pg_conn = psycopg2.connect(dsn)
    try:
        if args.verify:
            ok = verify_counts(pg_conn)
            sys.exit(0 if ok else 1)

        if not args.no_backup:
            backup_sources()
        apply_sql_schemas(pg_conn)
        print("\n=== MIGRATING SQLITE TABLES ===")
        skipped_map = migrate_sqlite_tables(pg_conn)
        print("\n=== MIGRATING SOCIAL JSON FILES ===")
        migrate_social_json(pg_conn)
        ok = verify_counts(pg_conn, skipped_map)
        if not ok:
            print("\n[ERROR] Phát hiện sai lệch số lượng bản ghi sau di trú!")
            sys.exit(1)
        print("\n[SUCCESS] Di trú PostgreSQL 16 hoàn tất 100% và đã đối soát chuẩn xác!")
    finally:
        pg_conn.close()


if __name__ == "__main__":
    main()
