# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Flow Session Store & Disambiguation Helpers (`flow_session_store.py`):
- Lưu checkpoint phiên Pause/Resume bền vững qua PostgreSQL/SQLite (`shared/db_compat.py`) + fallback RAM.
- Định dạng danh sách lựa chọn disambiguation và khớp câu trả lời xác nhận/chọn mục của người dùng.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

try:
    from .executors.common import AI_SERVICE_DIR, ensure_shared_on_path, parse_bool_arg, strip_accents
except ImportError:
    from src.quanta_v3.executors.common import AI_SERVICE_DIR, ensure_shared_on_path, parse_bool_arg, strip_accents

_CANCEL_CHOICE_RE = re.compile(
    r"^\s*(?:hủy|huỷ|hủy\s*bỏ|huỷ\s*bỏ|thôi|bỏ\s*qua|không\s*chọn|không\s*đồng\s*ý|từ\s*chối|cancel)\s*[!.]*\s*$",
    re.IGNORECASE,
)
_CONFIRM_ACCEPT_RE = re.compile(
    r"^\s*(?:xác\s*nhận|đồng\s*ý|ok\s*đồng\s*ý|ok\s*xác\s*nhận|có|chắc\s*chắn|thực\s*hiện(?:\s*đi|\s*ngay)?|làm\s*đi|tiếp\s*tục|ok|ừ|vâng|dạ\s*(?:vâng|có|đồng\s*ý))\s*[!.]*\s*$",
    re.IGNORECASE,
)
_CONFIRM_REJECT_RE = re.compile(
    r"^\s*(?:không|ko|thôi|bỏ|đừng|hủy|huỷ|hủy\s*bỏ|cancel)\s*[!.]*\s*$",
    re.IGNORECASE,
)


class FlowSessionStore:
    """
    Kho lưu checkpoint phiên Pause/Resume cho Entity Disambiguation và PAUSED_CONFIRM.
    Ưu tiên PostgreSQL qua `shared/db_compat.py` nếu `DATABASE_URL` được cấu hình,
    nếu không dùng SQLite tại `/app/data/quanta_v3_sessions.db` (Docker) hoặc
    `services/ai-service/data/quanta_v3_sessions.db` (local), kèm fallback RAM an toàn.
    """

    def __init__(self, sqlite_path: Optional[str] = None, ttl_minutes: int = 30) -> None:
        self.ttl_minutes = int(ttl_minutes)
        self._lock = threading.Lock()
        self._mem_store: Dict[str, Dict[str, Any]] = {}
        self._schema_ready = False
        if sqlite_path:
            self.sqlite_path = sqlite_path
        elif Path("/app/data").is_dir() or os.path.exists("/.dockerenv"):
            self.sqlite_path = "/app/data/quanta_v3_sessions.db"
        else:
            self.sqlite_path = str(AI_SERVICE_DIR / "data" / "quanta_v3_sessions.db")

    def _open_conn(self):
        ensure_shared_on_path()
        try:
            from shared.db_compat import open_db_connection
        except ImportError:
            return None
        try:
            return open_db_connection(
                self.sqlite_path,
                search_path="ai,public",
                readonly=False,
                timeout=3.0,
            )
        except Exception:
            return None

    def _ensure_table(self, conn) -> None:
        if self._schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quanta_v3_flow_sessions (
                session_id TEXT PRIMARY KEY,
                user_key TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            (),
        )
        try:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_qv3_sessions_user ON quanta_v3_flow_sessions (user_key, status)",
                (),
            )
        except Exception:
            pass
        conn.commit()
        self._schema_ready = True

    def save_session(self, session: Dict[str, Any]) -> str:
        sid = str(session.get("sessionId") or uuid4().hex[:16])
        user_key = str(session.get("userKey") or "anonymous").strip().lower()
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = {**session, "sessionId": sid, "userKey": user_key, "updatedAt": now_iso}
        blob = json.dumps(payload, ensure_ascii=False)

        with self._lock:
            self._mem_store[sid] = payload
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    # Đóng các phiên paused cũ cùng user_key để tránh lẫn lượt
                    conn.execute(
                        "UPDATE quanta_v3_flow_sessions SET status = 'SUPERSEDED', updated_at = ? WHERE user_key = ? AND status = 'PAUSED' AND session_id != ?",
                        (now_iso, user_key, sid),
                    )
                    conn.execute(
                        "DELETE FROM quanta_v3_flow_sessions WHERE session_id = ?",
                        (sid,),
                    )
                    conn.execute(
                        "INSERT INTO quanta_v3_flow_sessions (session_id, user_key, status, payload_json, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (sid, user_key, str(payload.get("status") or "PAUSED"), blob, now_iso),
                    )
                    conn.commit()
                except Exception:
                    pass
                finally:
                    conn.close()
        return sid

    def get_latest_paused(self, user_key: str) -> Optional[Dict[str, Any]]:
        uk = (user_key or "anonymous").strip().lower()
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=self.ttl_minutes)

        with self._lock:
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    rows = conn.execute(
                        "SELECT session_id, payload_json, updated_at FROM quanta_v3_flow_sessions WHERE user_key = ? AND status = 'PAUSED' ORDER BY updated_at DESC LIMIT 1",
                        (uk,),
                    ).fetchall()
                    if rows:
                        row = dict(rows[0])
                        data = json.loads(row.get("payload_json") or "{}")
                        if self._is_fresh(data.get("updatedAt") or row.get("updated_at"), cutoff):
                            return data
                except Exception:
                    pass
                finally:
                    conn.close()

            cands = [
                v for v in self._mem_store.values()
                if v.get("userKey") == uk and v.get("status") == "PAUSED" and self._is_fresh(v.get("updatedAt"), cutoff)
            ]
            if cands:
                cands.sort(key=lambda x: str(x.get("updatedAt") or ""), reverse=True)
                return cands[0]
        return None

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        sid = (session_id or "").strip()
        if not sid:
            return None
        with self._lock:
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    rows = conn.execute(
                        "SELECT payload_json FROM quanta_v3_flow_sessions WHERE session_id = ? LIMIT 1",
                        (sid,),
                    ).fetchall()
                    if rows:
                        return json.loads(dict(rows[0]).get("payload_json") or "{}")
                except Exception:
                    pass
                finally:
                    conn.close()
            return self._mem_store.get(sid)

    def mark_status(self, session_id: str, status: str) -> None:
        sid = (session_id or "").strip()
        if not sid:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            if sid in self._mem_store:
                self._mem_store[sid]["status"] = status
                self._mem_store[sid]["updatedAt"] = now_iso
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    conn.execute(
                        "UPDATE quanta_v3_flow_sessions SET status = ?, updated_at = ? WHERE session_id = ?",
                        (status, now_iso, sid),
                    )
                    conn.commit()
                except Exception:
                    pass
                finally:
                    conn.close()

    @staticmethod
    def _is_fresh(iso_str: Optional[str], cutoff: datetime) -> bool:
        if not iso_str:
            return False
        try:
            dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt >= cutoff
        except Exception:
            return False


_DEFAULT_SESSION_STORE: Optional[FlowSessionStore] = None


def get_flow_session_store() -> FlowSessionStore:
    global _DEFAULT_SESSION_STORE
    if _DEFAULT_SESSION_STORE is None:
        _DEFAULT_SESSION_STORE = FlowSessionStore()
    return _DEFAULT_SESSION_STORE


def _format_disambiguation_choices(entity_type: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    choices: List[Dict[str, Any]] = []
    for idx, item in enumerate(items[:6]):
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id") or "")
        label = str(item.get("name") or item.get("title") or item.get("email") or item_id or f"Lựa chọn {idx + 1}")
        subtitle_parts: List[str] = []
        if item.get("email"):
            subtitle_parts.append(str(item["email"]))
        if item.get("kind"):
            subtitle_parts.append("Bạn bè" if item["kind"] == "friend" else "Nhóm Q-Group")
        if item.get("subject"):
            subtitle_parts.append(str(item["subject"]))
        if item.get("totalPages"):
            subtitle_parts.append(f"{item['totalPages']} trang")
        if item.get("authorName"):
            subtitle_parts.append(f"Tác giả: {item['authorName']}")
        choices.append({
            "index": idx + 1,
            "id": item_id,
            "label": label,
            "subtitle": " • ".join(subtitle_parts),
            "email": str(item.get("email") or ""),
            "entityType": entity_type,
            "raw": item,
        })
    return choices


def match_disambiguation_reply(
    user_message: str,
    paused_session: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Kiểm tra lượt trả lời tiếp theo của người dùng có phải là lựa chọn cho phiên đang tạm dừng không.
    Trả về: `("cancelled", None)`, `("matched", raw_chosen_item)`, hoặc `("unrelated", None)`.
    """
    msg = (user_message or "").strip()
    if _CANCEL_CHOICE_RE.match(msg):
        return "cancelled", None

    if paused_session.get("confirmRequired"):
        ctx = context or {}
        explicit_id = str(ctx.get("disambiguationChoiceId") or ctx.get("selectedChoiceId") or "").strip()
        confirmed_sid = str(ctx.get("confirmedSessionId") or "").strip()
        paused_sid = str(paused_session.get("sessionId") or "").strip()
        if _CANCEL_CHOICE_RE.match(msg) or _CONFIRM_REJECT_RE.match(msg) or explicit_id in ("__cancel__", "cancel"):
            return "cancelled", None
        if (
            (confirmed_sid and paused_sid and confirmed_sid == paused_sid)
            or explicit_id == "__confirm__"
            or _CONFIRM_ACCEPT_RE.match(msg)
        ):
            return "matched", {"id": "__confirm__", "confirmed": True, "sessionId": paused_sid}
        return "unrelated", None

    choices: List[Dict[str, Any]] = paused_session.get("choices") or []
    if not choices:
        return "unrelated", None

    ctx = context or {}
    explicit_id = str(ctx.get("disambiguationChoiceId") or ctx.get("selectedChoiceId") or "").strip()
    if explicit_id:
        for ch in choices:
            if str(ch.get("id")) == explicit_id:
                return "matched", ch.get("raw") or ch

    # Khớp theo số thứ tự: "1", "số 2", "chọn 1", "cái thứ 2"
    num_m = re.match(r"^\s*(?:chọn\s*|số\s*|cái\s*|mục\s*|lựa\s*chọn\s*|thứ\s*)*(\d{1,2})\s*[.)]?\s*$", msg, re.IGNORECASE)
    if num_m:
        idx = int(num_m.group(1))
        for ch in choices:
            if int(ch.get("index") or 0) == idx:
                return "matched", ch.get("raw") or ch

    if re.match(r"^\s*(?:cái\s*)?(?:đầu(?:\s*tiên)?|thứ\s*nhất)\s*$", msg, re.IGNORECASE):
        return "matched", choices[0].get("raw") or choices[0]

    msg_norm = strip_accents(msg)
    if len(msg_norm) >= 3:
        matched: List[Dict[str, Any]] = []
        for ch in choices:
            raw_ch = ch.get("raw") if isinstance(ch.get("raw"), dict) else {}
            email_l = str(ch.get("email") or "").strip().lower()
            label_norm = strip_accents(str(ch.get("label") or ""))
            reply_norm = strip_accents(str(raw_ch.get("replyText") or ""))
            id_l = str(ch.get("id") or "").strip().lower()
            entity_id_l = str(raw_ch.get("entityId") or "").strip().lower()
            if (
                (email_l and email_l in msg.lower())
                or (id_l and id_l == msg.lower())
                or (entity_id_l and re.search(rf"(?<![a-z0-9_-]){re.escape(entity_id_l)}(?![a-z0-9_-])", msg.lower()))
                or (reply_norm and (msg_norm == reply_norm or reply_norm in msg_norm))
                or (label_norm and (msg_norm == label_norm or msg_norm in label_norm or (label_norm in msg_norm and len(msg_norm) <= len(label_norm) + 18)))
            ):
                matched.append(ch)
        if len(matched) == 1:
            return "matched", matched[0].get("raw") or matched[0]

    return "unrelated", None


def _try_narrow_unique(
    items: List[Dict[str, Any]],
    resolved_args: Dict[str, Any],
    tool_out: Dict[str, Any],
    _user_message: str = "",
) -> List[Dict[str, Any]]:
    """Thu hẹp danh sách kết quả disambiguation nếu có 1 bản ghi khớp tuyệt đối."""
    if len(items) <= 1:
        return items
    q = strip_accents(str(resolved_args.get("query") or resolved_args.get("keyword") or ""))
    if q:
        exact = [
            it for it in items
            if isinstance(it, dict)
            and (
                strip_accents(str(it.get("name") or it.get("title") or "")) == q
                or str(it.get("email") or "").strip().lower() == q
                or str(it.get("id") or "").strip().lower() == q
            )
        ]
        if len(exact) == 1:
            return exact
    recent = tool_out.get("recentMatch")
    if isinstance(recent, dict) and parse_bool_arg(resolved_args.get("preferRecent"), default=False) is True:
        for it in items:
            if isinstance(it, dict) and it.get("id") == recent.get("id"):
                return [it]
    want_code = str(resolved_args.get("plan_code") or resolved_args.get("planCode") or resolved_args.get("code") or "").strip().upper()
    if want_code and any(isinstance(it, dict) and str(it.get("code") or "").upper() in ("FREE", "PRO_MONTH", "PRO_YEAR", "ENTERPRISE") for it in items):
        matched_plan = [it for it in items if isinstance(it, dict) and str(it.get("code") or "").upper() == want_code]
        if len(matched_plan) == 1:
            return matched_plan
    return items
