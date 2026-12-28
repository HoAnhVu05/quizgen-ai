"""
QuizGen AI - Shared PostgreSQL / SQLite Dual-Mode Compatibility Layer.
- Khi DATABASE_URL là PostgreSQL: dùng SQLAlchemy QueuePool + psycopg2 + search_path đa schema,
  đồng thời cung cấp adapter giống hệt sqlite3.Connection / sqlite3.Row để mọi truy vấn
  chéo schema (auth, documents, exams, admin, payments, ai, rag, support, social) chạy
  nhất quán không cần nhân bản code.
- Khi DATABASE_URL chưa cấu hình (fallback local): kết nối SQLite WAL an toàn.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

_POOL_LOCK = threading.Lock()
_ENGINES: Dict[Tuple[str, str], Any] = {}


def resolve_database_url(database_url: Optional[str] = None) -> Optional[str]:
    url = (database_url or os.getenv("DATABASE_URL") or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql"):
        try:
            import psycopg2  # noqa: F401
            return url
        except ImportError:
            return None
    return None


def is_postgres_active(database_url: Optional[str] = None) -> bool:
    return resolve_database_url(database_url) is not None


def _get_pooled_engine(database_url: str, search_path: str):
    key = (database_url, search_path)
    with _POOL_LOCK:
        eng = _ENGINES.get(key)
        if eng is not None:
            return eng
        from sqlalchemy import create_engine

        eng = create_engine(
            database_url,
            connect_args={"options": f"-csearch_path={search_path}"},
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=1800,
        )
        _ENGINES[key] = eng
        return eng


class CompatRow(dict):
    """Dict-like row hỗ trợ cả truy cập theo tên cột row['col'] lẫn chỉ số row[0]."""

    def __init__(self, pairs: Sequence[Tuple[str, Any]]):
        super().__init__(pairs)
        self._ordered_vals: Tuple[Any, ...] = tuple(v for _, v in pairs)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._ordered_vals[key]
        return super().__getitem__(key)


def _translate_qmark_to_pyformat(sql: str) -> str:
    """Chuyển placeholder '?' của SQLite sang '%s' của psycopg2 (chỉ ngoài chuỗi nháy)."""
    out: List[str] = []
    in_single = False
    in_double = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'" and not in_double:
            if in_single and i + 1 < n and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single = not in_single
            out.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "%" and not in_single and not in_double:
            out.append("%%")
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _adapt_sql_for_postgres(sql: str) -> str:
    stripped = sql.strip()
    low = stripped.lower()

    # PRAGMA table_info(table_name)
    m_pragma = re.match(r"^pragma\s+table_info\(\s*['\"]?([a-zA-Z0-9_]+)['\"]?\s*\)\s*;?$", low)
    if m_pragma:
        tbl = m_pragma.group(1)
        return (
            "SELECT (ordinal_position - 1) AS cid, column_name AS name, data_type AS type, "
            "0 AS notnull, column_default AS dflt_value, 0 AS pk "
            f"FROM information_schema.columns WHERE table_name = '{tbl}' "
            "AND table_schema NOT IN ('pg_catalog', 'information_schema') "
            "ORDER BY ordinal_position"
        )

    # sqlite_master table check
    m_master = re.search(
        r"from\s+sqlite_master\s+where\s+type\s*=\s*'table'\s+and\s+name\s*=\s*'([a-zA-Z0-9_]+)'",
        low,
    )
    if m_master:
        tbl = m_master.group(1)
        return (
            f"SELECT 1 FROM information_schema.tables WHERE table_name = '{tbl}' "
            "AND table_schema NOT IN ('pg_catalog', 'information_schema') LIMIT 1"
        )

    adapted = stripped
    if "autoincrement" in low:
        adapted = re.sub(
            r"INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT",
            "SERIAL PRIMARY KEY",
            adapted,
            flags=re.IGNORECASE,
        )

    if re.search(r"insert\s+or\s+replace\s+into\s+webhook_idempotency_logs", low):
        adapted = re.sub(
            r"INSERT\s+OR\s+REPLACE\s+INTO\s+webhook_idempotency_logs",
            "INSERT INTO webhook_idempotency_logs",
            adapted,
            flags=re.IGNORECASE,
        )
        adapted = adapted.rstrip(";") + (
            " ON CONFLICT (idempotency_key) DO UPDATE SET "
            "order_code = EXCLUDED.order_code, source = EXCLUDED.source, "
            "status = EXCLUDED.status, response_payload = EXCLUDED.response_payload"
        )
    elif re.search(r"insert\s+or\s+ignore\s+into\s+", low):
        adapted = re.sub(
            r"INSERT\s+OR\s+IGNORE\s+INTO\s+",
            "INSERT INTO ",
            adapted,
            flags=re.IGNORECASE,
        )
        adapted = adapted.rstrip(";") + " ON CONFLICT DO NOTHING"

    return _translate_qmark_to_pyformat(adapted)


class PgCompatCursor:
    def __init__(self, raw_cursor):
        self._cur = raw_cursor
        self.lastrowid = None
        self.rowcount = -1

    def execute(self, sql: str, params: Any = None):
        pg_sql = _adapt_sql_for_postgres(sql)
        if params is None:
            self._cur.execute(pg_sql)
        else:
            self._cur.execute(pg_sql, tuple(params) if not isinstance(params, (tuple, dict)) else params)
        self.rowcount = self._cur.rowcount
        return self

    def executemany(self, sql: str, seq_of_params: Iterable[Any]):
        pg_sql = _adapt_sql_for_postgres(sql)
        self._cur.executemany(pg_sql, seq_of_params)
        self.rowcount = self._cur.rowcount
        return self

    def _wrap_row(self, row: Any) -> Any:
        if row is None:
            return None
        cols = [d[0] for d in (self._cur.description or [])]
        return CompatRow(list(zip(cols, row)))

    def fetchone(self):
        row = self._cur.fetchone()
        return self._wrap_row(row)

    def fetchall(self) -> List[Any]:
        rows = self._cur.fetchall()
        cols = [d[0] for d in (self._cur.description or [])]
        return [CompatRow(list(zip(cols, r))) for r in rows]

    def close(self):
        self._cur.close()


class PgCompatConnection:
    def __init__(self, raw_conn):
        self._conn = raw_conn
        self.row_factory = None

    def cursor(self) -> PgCompatCursor:
        return PgCompatCursor(self._conn.cursor())

    def execute(self, sql: str, params: Any = None) -> PgCompatCursor:
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def executemany(self, sql: str, seq_of_params: Iterable[Any]) -> PgCompatCursor:
        cur = self.cursor()
        cur.executemany(sql, seq_of_params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        try:
            self._conn.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is not None:
                self.rollback()
            else:
                self.commit()
        finally:
            self.close()
        return False


def open_db_connection(
    sqlite_path: Optional[str] = None,
    *,
    search_path: str = "admin,auth,documents,exams,payments,ai,rag,support,social,public",
    database_url: Optional[str] = None,
    readonly: bool = False,
    timeout: float = 5.0,
):
    """
    Mở kết nối DB thống nhất:
    - Nếu có PostgreSQL DATABASE_URL: trả PgCompatConnection lấy từ QueuePool.
    - Ngược lại: mở SQLite cục bộ (chỉ khi file tồn tại nếu readonly=True).
    """
    pg_url = resolve_database_url(database_url)
    if pg_url:
        eng = _get_pooled_engine(pg_url, search_path)
        return PgCompatConnection(eng.raw_connection())

    if not sqlite_path:
        return None
    if readonly and not os.path.exists(sqlite_path):
        return None
    if not readonly:
        os.makedirs(os.path.dirname(os.path.abspath(sqlite_path)), exist_ok=True)
    if readonly:
        try:
            conn = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True, timeout=timeout)
        except Exception:
            conn = sqlite3.connect(sqlite_path, timeout=timeout)
    else:
        conn = sqlite3.connect(sqlite_path, timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn


# ----------------------------------------------------------------------------
# SOCIAL JSON <-> POSTGRESQL `social.*` TABLE HELPERS
# ----------------------------------------------------------------------------
def load_social_payload_list(
    table_name: str,
    order_clause: str = "updated_at_ms DESC",
    database_url: Optional[str] = None,
) -> Optional[List[Dict[str, Any]]]:
    if not is_postgres_active(database_url):
        return None
    conn = open_db_connection(
        search_path="social,public",
        database_url=database_url,
    )
    if conn is None:
        return None
    try:
        rows = conn.execute(f"SELECT payload FROM social.{table_name} ORDER BY {order_clause}").fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            val = r[0]
            if isinstance(val, str):
                val = json.loads(val)
            if isinstance(val, dict):
                out.append(val)
        return out
    finally:
        conn.close()


def sync_social_payload_list(
    table_name: str,
    items: List[Dict[str, Any]],
    row_mapper: Callable[[Dict[str, Any]], Tuple[Any, ...]],
    insert_sql: str,
    database_url: Optional[str] = None,
) -> bool:
    """Đồng bộ danh sách JSON social (Q-Group, Invitations, Friends, Forum) vào PostgreSQL trong 1 transaction."""
    if not is_postgres_active(database_url):
        return False
    conn = open_db_connection(
        search_path="social,public",
        database_url=database_url,
    )
    if conn is None:
        return False
    try:
        keep_ids: List[str] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            item_id = str(item["id"])
            keep_ids.append(item_id)
            conn.execute(insert_sql, row_mapper(item))

        if keep_ids:
            placeholders = ",".join("?" for _ in keep_ids)
            conn.execute(
                f"DELETE FROM social.{table_name} WHERE id NOT IN ({placeholders})",
                tuple(keep_ids),
            )
        else:
            conn.execute(f"DELETE FROM social.{table_name}")
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _social_table_config(fallback_json_path: str):
    base = os.path.basename(fallback_json_path).lower()
    if base == "qgroups.json":
        return (
            "qgroups",
            "updated_at_ms DESC",
            lambda g: (
                str(g.get("id")),
                str(g.get("code") or ""),
                bool(g.get("isDirect") or g.get("type") == "direct"),
                str(g.get("ownerEmail") or "").strip().lower(),
                str(g.get("directPartnerEmail") or "").strip().lower(),
                int(g.get("updatedAt") or 0),
                json.dumps(g, ensure_ascii=False),
            ),
            """INSERT INTO social.qgroups (id, code, is_direct, owner_email, direct_partner_email, updated_at_ms, payload, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, CAST(? AS jsonb), CURRENT_TIMESTAMP)
               ON CONFLICT (id) DO UPDATE SET
                 code = EXCLUDED.code,
                 is_direct = EXCLUDED.is_direct,
                 owner_email = EXCLUDED.owner_email,
                 direct_partner_email = EXCLUDED.direct_partner_email,
                 updated_at_ms = EXCLUDED.updated_at_ms,
                 payload = EXCLUDED.payload,
                 updated_at = CURRENT_TIMESTAMP""",
        )
    if base == "qgroup_invitations.json":
        return (
            "qgroup_invitations",
            "updated_at DESC",
            lambda inv: (
                str(inv.get("id")),
                str(inv.get("groupId") or ""),
                str(inv.get("targetEmail") or inv.get("inviteeEmail") or "").strip().lower(),
                str(inv.get("status") or "pending").strip().lower(),
                json.dumps(inv, ensure_ascii=False),
            ),
            """INSERT INTO social.qgroup_invitations (id, group_id, invitee_email, status, payload, updated_at)
               VALUES (?, ?, ?, ?, CAST(? AS jsonb), CURRENT_TIMESTAMP)
               ON CONFLICT (id) DO UPDATE SET
                 group_id = EXCLUDED.group_id,
                 invitee_email = EXCLUDED.invitee_email,
                 status = EXCLUDED.status,
                 payload = EXCLUDED.payload,
                 updated_at = CURRENT_TIMESTAMP""",
        )
    if base == "friend_requests.json":
        return (
            "friend_requests",
            "updated_at DESC",
            lambda fr: (
                str(fr.get("id")),
                str(fr.get("senderEmail") or "").strip().lower(),
                str(fr.get("targetEmail") or fr.get("recipientEmail") or "").strip().lower(),
                str(fr.get("status") or "pending").strip().lower(),
                json.dumps(fr, ensure_ascii=False),
            ),
            """INSERT INTO social.friend_requests (id, sender_email, receiver_email, status, payload, updated_at)
               VALUES (?, ?, ?, ?, CAST(? AS jsonb), CURRENT_TIMESTAMP)
               ON CONFLICT (id) DO UPDATE SET
                 sender_email = EXCLUDED.sender_email,
                 receiver_email = EXCLUDED.receiver_email,
                 status = EXCLUDED.status,
                 payload = EXCLUDED.payload,
                 updated_at = CURRENT_TIMESTAMP""",
        )
    if base == "forum_posts.json":
        def _extract_forum_created_at_ms(p: Dict[str, Any]) -> int:
            raw_ms = p.get("createdAtMs")
            try:
                if raw_ms is not None and int(raw_ms) > 0:
                    return int(raw_ms)
            except (TypeError, ValueError):
                pass
            raw_iso = str(p.get("createdAt") or "").strip()
            if raw_iso:
                try:
                    from datetime import datetime, timezone
                    norm = raw_iso[:-1] + "+00:00" if raw_iso.endswith("Z") else raw_iso
                    dt = datetime.fromisoformat(norm)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    return int(dt.timestamp() * 1000)
                except Exception:
                    pass
            m_id = re.match(r"^post-(\d{12,14})$", str(p.get("id") or "").strip())
            if m_id:
                return int(m_id.group(1))
            import time as _t
            return int(_t.time() * 1000)

        return (
            "forum_posts",
            "created_at_ms DESC",
            lambda p: (
                str(p.get("id")),
                str(p.get("authorEmail") or "").strip().lower(),
                str(p.get("category") or p.get("tag") or "general").strip(),
                _extract_forum_created_at_ms(p),
                json.dumps(p, ensure_ascii=False),
            ),
            """INSERT INTO social.forum_posts (id, author_email, category, created_at_ms, payload, updated_at)
               VALUES (?, ?, ?, ?, CAST(? AS jsonb), CURRENT_TIMESTAMP)
               ON CONFLICT (id) DO UPDATE SET
                 author_email = EXCLUDED.author_email,
                 category = EXCLUDED.category,
                 created_at_ms = EXCLUDED.created_at_ms,
                 payload = EXCLUDED.payload,
                 updated_at = CURRENT_TIMESTAMP""",
        )
    return None


def read_social_store(
    fallback_json_path: str,
    default_items: Optional[List[Dict[str, Any]]] = None,
    database_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    cfg = _social_table_config(fallback_json_path)
    if cfg and is_postgres_active(database_url):
        tbl, order_clause, mapper, insert_sql = cfg
        try:
            items = load_social_payload_list(tbl, order_clause=order_clause, database_url=database_url)
            if items is not None:
                if len(items) == 0 and default_items:
                    sync_social_payload_list(tbl, default_items, mapper, insert_sql, database_url=database_url)
                    return list(default_items)
                return items
        except Exception:
            pass
    if os.path.exists(fallback_json_path):
        try:
            with open(fallback_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    return list(default_items) if default_items else []


def write_social_store(
    fallback_json_path: str,
    items: List[Dict[str, Any]],
    database_url: Optional[str] = None,
) -> None:
    cfg = _social_table_config(fallback_json_path)
    if cfg and is_postgres_active(database_url):
        tbl, _, mapper, insert_sql = cfg
        sync_social_payload_list(tbl, items, mapper, insert_sql, database_url=database_url)
        return
    os.makedirs(os.path.dirname(os.path.abspath(fallback_json_path)), exist_ok=True)
    tmp_path = f"{fallback_json_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, fallback_json_path)


def strip_scoped_user_suffix(raw_user_id: Optional[str]) -> str:
    """Tách hậu tố phân tách hồ sơ (__staff / __stu) về base account ID."""
    val = str(raw_user_id or "").strip()
    for suffix in ("__staff", "__stu"):
        if val.endswith(suffix) and len(val) > len(suffix):
            return val[: -len(suffix)]
    return val


def resolve_canonical_account_ids(
    user_id: Optional[str],
    email: Optional[str] = None,
    auth_db_path: Optional[str] = None,
    database_url: Optional[str] = None,
) -> Tuple[str, List[str], Optional[Dict[str, Any]]]:
    """
    Ánh xạ mọi định danh (base user_id, scoped_user_id dạng <id>__staff / <id>__stu, hoặc email)
    về tài khoản gốc trong bảng auth.users, đồng thời trả về:
      (canonical_user_id, danh_sách_mọi_id_liên_kết, dict_dòng_users_nếu_có)
    """
    raw_uid = str(user_id or "").strip()
    base_uid = strip_scoped_user_suffix(raw_uid)
    clean_email = str(email or "").strip().lower()
    if not clean_email and "@" in raw_uid:
        clean_email = raw_uid.lower()

    candidates: List[str] = []
    for item in (base_uid, raw_uid):
        if item and item not in candidates:
            candidates.append(item)

    canonical_uid = base_uid or raw_uid
    user_row: Optional[Dict[str, Any]] = None

    conn = open_db_connection(
        auth_db_path or "",
        search_path="auth,public",
        database_url=database_url,
        readonly=True,
        timeout=3.0,
    )
    if conn:
        try:
            cur = conn.cursor()
            # 1. Thử ánh xạ từ user_role_profiles nếu truyền scoped_user_id
            if raw_uid:
                try:
                    cur.execute(
                        "SELECT user_id, scoped_user_id FROM user_role_profiles WHERE scoped_user_id = ? OR user_id = ?",
                        (raw_uid, base_uid or raw_uid),
                    )
                    for prof in cur.fetchall() or []:
                        p_uid = str(prof["user_id"] or "").strip()
                        s_uid = str(prof["scoped_user_id"] or "").strip()
                        if p_uid and p_uid not in candidates:
                            candidates.insert(0, p_uid)
                        if s_uid and s_uid not in candidates:
                            candidates.append(s_uid)
                except Exception:
                    pass

            # 2. Tra bảng users theo các candidate ID hoặc email
            for cand in list(candidates):
                if "@" in cand:
                    continue
                cur.execute(
                    "SELECT id, email, role, plan_tier, plan_expires_at FROM users WHERE id = ? LIMIT 1",
                    (cand,),
                )
                row = cur.fetchone()
                if row:
                    user_row = dict(row)
                    canonical_uid = str(user_row["id"]).strip()
                    break

            if user_row is None and clean_email:
                cur.execute(
                    "SELECT id, email, role, plan_tier, plan_expires_at FROM users WHERE LOWER(email) = ? LIMIT 1",
                    (clean_email,),
                )
                row = cur.fetchone()
                if row:
                    user_row = dict(row)
                    canonical_uid = str(user_row["id"]).strip()

            # 3. Nạp toàn bộ scoped_user_id của canonical_uid
            if canonical_uid:
                if canonical_uid not in candidates:
                    candidates.insert(0, canonical_uid)
                try:
                    cur.execute(
                        "SELECT scoped_user_id FROM user_role_profiles WHERE user_id = ?",
                        (canonical_uid,),
                    )
                    for prof in cur.fetchall() or []:
                        s_uid = str(prof["scoped_user_id"] or "").strip()
                        if s_uid and s_uid not in candidates:
                            candidates.append(s_uid)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            conn.close()

    if canonical_uid:
        for derived in (canonical_uid, f"{canonical_uid}__staff", f"{canonical_uid}__stu"):
            if derived and derived not in candidates:
                candidates.append(derived)

    return canonical_uid, candidates, user_row
