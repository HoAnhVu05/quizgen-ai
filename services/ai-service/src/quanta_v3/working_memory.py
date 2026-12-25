# -*- coding: utf-8 -*-
"""
Quanta v3.4 — Cross-Turn Working Memory (`working_memory.py`):
- Lưu thực thể vừa thao tác/tham chiếu qua các lượt hội thoại (`lastDoc`, `lastExam`, `lastPost`,
  `lastQGroup`, `lastStudyGroup`, `lastTicket`, `lastOrder`) bền vững qua `shared/db_compat.py` + RAM.
- Tách bạch với `activeBookId` từ `localStorage` UI để Planner luôn nhìn thấy đối tượng vừa bàn
  ngay cả khi bộ lọc chống leak đã che ID nội bộ trong câu trả lời lượt trước.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .executors.common import AI_SERVICE_DIR, ensure_shared_on_path, strip_accents
    from .group_and_workflow_guard import clean_entity_display_name, extract_pending_workflow_update
except ImportError:
    from src.quanta_v3.executors.common import AI_SERVICE_DIR, ensure_shared_on_path, strip_accents
    from src.quanta_v3.group_and_workflow_guard import clean_entity_display_name, extract_pending_workflow_update

_MEM_KEY_ORDER = ("lastDoc", "lastExam", "lastPost", "lastQGroup", "lastStudyGroup", "lastTicket", "lastOrder", "pendingWorkflow", "lastWriteTurn", "lastUiAction")

_PRIOR_REF_RE = re.compile(
    r"\b(?:vừa\s*(?:tóm\s*tắt|đọc|xem|tìm|mở|tạo|đăng|sửa|nhắn|gửi|tra|nói|bàn|nhắc)|"
    r"ở\s*trên|nội\s*dung\s*(?:đó|này|vừa|trên)|(?:sách|cuốn|giáo\s*trình|tài\s*liệu|đề|bài|nhóm|lớp|phiếu)\s*(?:đó|ấy|này|vừa\s*(?:rồi|nãy|xong)))\b",
    re.IGNORECASE,
)

_CHAPTER_HINT_RE = re.compile(r"(?:chương|chapter)\s*\d+[^\n.?!]{0,120}", re.IGNORECASE)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(raw: Any) -> Optional[datetime]:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith("Z") else s)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _norm_tokens(text: str) -> set:
    cleaned = re.sub(r"\.(?:pdf|docx?|pptx?|txt)\b", "", strip_accents(text or ""))
    stop = {"giao", "trinh", "sach", "tai", "lieu", "chuong", "chapter", "cua", "va", "cac", "mot", "cho", "de", "thi"}
    return {t for t in re.split(r"[^a-z0-9]+", cleaned) if len(t) >= 2 and t not in stop}


class WorkingMemoryStore:
    """Kho lưu Working Memory đa lượt theo `user_key` (PostgreSQL/SQLite + RAM cache, TTL 60 phút)."""

    def __init__(self, sqlite_path: Optional[str] = None, ttl_minutes: int = 60) -> None:
        self.ttl_minutes = int(ttl_minutes)
        self._lock = threading.Lock()
        self._mem: Dict[str, Dict[str, Any]] = {}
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
            return open_db_connection(self.sqlite_path, search_path="ai,public", readonly=False, timeout=3.0)
        except Exception:
            return None

    def _ensure_table(self, conn) -> None:
        if self._schema_ready:
            return
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quanta_v3_working_memory (
                user_key TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            (),
        )
        conn.commit()
        self._schema_ready = True

    def _prune_stale(self, data: Dict[str, Any]) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=self.ttl_minutes)
        out: Dict[str, Any] = {}
        for k, v in (data or {}).items():
            if not isinstance(v, dict):
                continue
            dt = _parse_iso(v.get("updatedAt"))
            if dt is None or dt >= cutoff:
                out[k] = v
        return out

    def get(self, user_key: str) -> Dict[str, Any]:
        uk = (user_key or "").strip().lower()
        if not uk or uk in ("anonymous", "guest-copilot"):
            return {}
        with self._lock:
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    rows = conn.execute(
                        "SELECT payload_json, updated_at FROM quanta_v3_working_memory WHERE user_key = ? LIMIT 1",
                        (uk,),
                    ).fetchall()
                    if rows:
                        row = dict(rows[0])
                        raw_data = json.loads(row.get("payload_json") or "{}")
                        if isinstance(raw_data, dict):
                            fresh = self._prune_stale(raw_data)
                            self._mem[uk] = fresh
                            return dict(fresh)
                except Exception:
                    pass
                finally:
                    conn.close()
            mem_val = self._mem.get(uk)
            return dict(self._prune_stale(mem_val)) if isinstance(mem_val, dict) else {}

    def update(self, user_key: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        uk = (user_key or "").strip().lower()
        if not uk or uk in ("anonymous", "guest-copilot") or not isinstance(patch, dict) or not patch:
            return {}
        now_iso = _utc_now_iso()
        current = self.get(uk)
        changed = False
        for k, v in patch.items():
            if k not in _MEM_KEY_ORDER:
                continue
            if v is None:
                if k in current:
                    current.pop(k, None)
                    changed = True
            elif isinstance(v, dict) and (v.get("id") or v.get("name") or v.get("title") or v.get("code") or v.get("goal")):
                merged_entry = {**v, "updatedAt": now_iso}
                if k == "lastDoc" and current.get("lastDoc", {}).get("id") == v.get("id") and not v.get("chapter"):
                    prev_ch = str((current.get("lastDoc") or {}).get("chapter") or "").strip()
                    if prev_ch:
                        merged_entry["chapter"] = prev_ch
                if k in ("lastStudyGroup", "lastQGroup", "lastDoc") and not merged_entry.get("name"):
                    prev_ent = current.get(k) if isinstance(current.get(k), dict) else {}
                    if prev_ent.get("id") == v.get("id") and prev_ent.get("name"):
                        merged_entry["name"] = prev_ent["name"]
                if k in ("lastPost", "lastExam") and not merged_entry.get("title"):
                    prev_ent = current.get(k) if isinstance(current.get(k), dict) else {}
                    if prev_ent.get("id") == v.get("id") and prev_ent.get("title"):
                        merged_entry["title"] = prev_ent["title"]
                current[k] = merged_entry
                changed = True
        if not changed:
            return current

        blob = json.dumps(current, ensure_ascii=False)
        with self._lock:
            self._mem[uk] = dict(current)
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    conn.execute("DELETE FROM quanta_v3_working_memory WHERE user_key = ?", (uk,))
                    conn.execute(
                        "INSERT INTO quanta_v3_working_memory (user_key, payload_json, updated_at) VALUES (?, ?, ?)",
                        (uk, blob, now_iso),
                    )
                    conn.commit()
                except Exception:
                    pass
                finally:
                    conn.close()
        return current

    def clear(self, user_key: str) -> None:
        uk = (user_key or "").strip().lower()
        if not uk:
            return
        with self._lock:
            self._mem.pop(uk, None)
            conn = self._open_conn()
            if conn:
                try:
                    self._ensure_table(conn)
                    conn.execute("DELETE FROM quanta_v3_working_memory WHERE user_key = ?", (uk,))
                    conn.commit()
                except Exception:
                    pass
                finally:
                    conn.close()


_DEFAULT_STORE: Optional[WorkingMemoryStore] = None
_STORE_LOCK = threading.Lock()


def get_working_memory_store() -> WorkingMemoryStore:
    global _DEFAULT_STORE
    with _STORE_LOCK:
        if _DEFAULT_STORE is None:
            _DEFAULT_STORE = WorkingMemoryStore()
        return _DEFAULT_STORE


def _extract_from_tool_call(
    tool_name: str,
    args: Dict[str, Any],
    out: Dict[str, Any],
    patch: Dict[str, Any],
) -> None:
    if not isinstance(out, dict) or not out.get("ok"):
        return
    t = (tool_name or "").strip()
    a = args if isinstance(args, dict) else {}
    items = out.get("items") if isinstance(out.get("items"), list) else []
    out_id = str(out.get("id") or "").strip()

    if t == "doc.list" and len(items) == 1 and isinstance(items[0], dict):
        it = items[0]
        did = str(it.get("id") or it.get("documentId") or out_id).strip()
        dname = clean_entity_display_name(it.get("name") or it.get("title") or it.get("documentName"), did)
        if did:
            patch["lastDoc"] = {"id": did, "name": dname}
    elif t == "doc.readPages":
        did = str(out_id or a.get("document_id") or a.get("documentId") or "").strip()
        rag_srcs_rp = out.get("rag_sources") if isinstance(out.get("rag_sources"), list) else []
        rp_src_name = str(rag_srcs_rp[0].get("documentName") or "").strip() if rag_srcs_rp and isinstance(rag_srcs_rp[0], dict) else ""
        dname = str(out.get("document_name") or out.get("documentName") or out.get("name") or rp_src_name or a.get("documentName") or "").strip()
        ch_hint = ""
        pages_items = out.get("pages") if isinstance(out.get("pages"), list) else items
        if pages_items and isinstance(pages_items[0], dict):
            ch_hint = str(pages_items[0].get("chapter") or "").strip()[:120]
        if not ch_hint:
            ch_hint = str(a.get("chapter_query") or a.get("chapterQuery") or a.get("chapter") or "").strip()[:120]
        if not ch_hint and isinstance(out.get("chapters"), list) and out["chapters"]:
            first_ch = out["chapters"][0]
            if isinstance(first_ch, dict):
                ch_hint = str(first_ch.get("title") or "").strip()[:120]
        if did:
            patch["lastDoc"] = {"id": did, "name": dname, **({"chapter": ch_hint} if ch_hint else {})}
    elif t == "doc.searchRag":
        rag_srcs = out.get("rag_sources") if isinstance(out.get("rag_sources"), list) else []
        first_src = rag_srcs[0] if rag_srcs and isinstance(rag_srcs[0], dict) else (items[0] if len(items) == 1 and isinstance(items[0], dict) else {})
        did = str(first_src.get("documentId") or first_src.get("document_id") or a.get("document_id") or a.get("documentId") or "").strip()
        dname = str(first_src.get("documentName") or first_src.get("name") or "").strip()
        ch_m = _CHAPTER_HINT_RE.search(str(a.get("query") or ""))
        if did:
            patch["lastDoc"] = {"id": did, "name": dname, **({"chapter": ch_m.group(0).strip()} if ch_m else {})}
    elif t == "doc.manage":
        did = str(out_id or a.get("documentId") or a.get("document_id") or "").strip()
        dname = str(a.get("documentName") or a.get("name") or "").strip()
        if did and str(a.get("action") or "").lower() != "delete":
            patch["lastDoc"] = {"id": did, "name": dname}
    elif t == "exam.generate":
        vc_p = ((out.get("v3_command") or {}).get("params") or {}) if isinstance(out.get("v3_command"), dict) else {}
        bid = str(vc_p.get("bookId") or a.get("bookId") or "").strip()
        bname = str(vc_p.get("bookName") or a.get("bookName") or "").strip()
        ch_t = str(vc_p.get("chapterTitle") or a.get("chapterTitle") or "").strip()[:120]
        if bid:
            patch["lastDoc"] = {"id": bid, "name": bname, **({"chapter": ch_t} if ch_t else {})}
    elif t == "exam.list":
        ex_obj = out.get("exam") if isinstance(out.get("exam"), dict) else (items[0] if len(items) == 1 and isinstance(items[0], dict) else None)
        if ex_obj and ex_obj.get("id"):
            ex_id = str(ex_obj["id"])
            patch["lastExam"] = {"id": ex_id, "title": clean_entity_display_name(ex_obj.get("title"), ex_id)}
    elif t == "exam.export":
        eid = str(out_id or a.get("examId") or "").strip()
        etitle = clean_entity_display_name(a.get("examTitle") or out.get("title"), eid)
        if eid or etitle:
            patch["lastExam"] = {"id": eid, "title": etitle}
    elif t == "forum.managePost":
        op = str(a.get("operation") or a.get("action") or "").strip().lower()
        vc_p = ((out.get("v3_command") or {}).get("params") or {}) if isinstance(out.get("v3_command"), dict) else {}
        pid = str(vc_p.get("postId") or out_id or a.get("postId") or "").strip()
        ptitle = clean_entity_display_name(vc_p.get("title") or a.get("title"), pid)
        if op == "delete":
            patch["lastPost"] = None
        elif pid:
            patch["lastPost"] = {"id": pid, "title": ptitle}
    elif t == "forum.listPosts" and len(items) == 1 and isinstance(items[0], dict):
        it = items[0]
        if it.get("id"):
            pid = str(it["id"])
            patch["lastPost"] = {"id": pid, "title": clean_entity_display_name(it.get("title"), pid)}
    elif t in ("qgroup.sendMessage", "qgroup.group", "qgroup.chatManage"):
        scope = str(a.get("scope") or "single").strip().lower()
        vc_p = ((out.get("v3_command") or {}).get("params") or {}) if isinstance(out.get("v3_command"), dict) else {}
        gid = str(vc_p.get("targetId") or vc_p.get("groupId") or out_id or a.get("targetId") or a.get("groupId") or "").strip()
        gname = clean_entity_display_name(vc_p.get("targetName") or vc_p.get("groupName") or a.get("targetName") or a.get("groupName"), gid)
        if gid and not (t == "qgroup.sendMessage" and scope in ("all", "all_friends", "all_groups")):
            patch["lastQGroup"] = {"id": gid, "name": gname}
    elif t == "qgroup.findContacts" and len(items) == 1 and isinstance(items[0], dict):
        it = items[0]
        gid = str(it.get("id") or it.get("email") or "").strip()
        gname = clean_entity_display_name(it.get("name") or it.get("fullName"), gid)
        if gid:
            patch["lastQGroup"] = {"id": gid, "name": gname}
    elif t == "studyGroup.manage":
        vc_p = ((out.get("v3_command") or {}).get("params") or {}) if isinstance(out.get("v3_command"), dict) else {}
        sgid = str(vc_p.get("groupId") or out_id or a.get("groupId") or "").strip()
        sgname = clean_entity_display_name(vc_p.get("name") or vc_p.get("groupName") or a.get("name") or a.get("groupName"), sgid)
        if sgid and str(a.get("action") or "").lower() != "delete_group" and str(a.get("scope") or "single").lower() != "all_groups":
            patch["lastStudyGroup"] = {"id": sgid, "name": sgname}
    elif t == "studyGroup.list" and len(items) == 1 and isinstance(items[0], dict):
        it = items[0]
        if it.get("id"):
            sgid = str(it["id"])
            patch["lastStudyGroup"] = {"id": sgid, "name": clean_entity_display_name(it.get("name"), sgid)}
    elif t == "support.prepareTicket":
        mode = str(a.get("mode") or "prepare").strip().lower()
        if mode == "list" and len(items) == 1 and isinstance(items[0], dict):
            it = items[0]
            patch["lastTicket"] = {"id": str(it.get("id") or ""), "code": str(it.get("ticket_code") or it.get("code") or "")}
        elif out_id:
            patch["lastTicket"] = {"id": out_id, "code": str(a.get("ticket_code") or "")}
    elif t == "billing.read":
        act = str(a.get("action") or "").strip().lower()
        if act in ("order_status", "order_history") and items and isinstance(items[0], dict):
            it = items[0]
            if it.get("id") or it.get("order_code"):
                patch["lastOrder"] = {"id": str(it.get("id") or ""), "code": str(it.get("order_code") or "")}
        elif act == "tickets" and len(items) == 1 and isinstance(items[0], dict):
            it = items[0]
            if it.get("id"):
                patch["lastTicket"] = {"id": str(it.get("id") or ""), "code": str(it.get("ticket_code") or "")}
    elif t == "payment.manage":
        act = str(a.get("action") or "").strip().lower()
        if act in ("create_order", "auto_detect") and out_id:
            vc_d = ((out.get("v3_command") or {}).get("deltaPayload") or {}) if isinstance(out.get("v3_command"), dict) else {}
            patch["lastOrder"] = {"id": out_id, "code": str(vc_d.get("order_code") or "")}


def _record_last_write_turn(tool_name: str, args: Dict[str, Any], out: Dict[str, Any], patch: Dict[str, Any]) -> None:
    try:
        from .tools_catalog import WRITE_TOOL_NAMES
    except ImportError:
        from src.quanta_v3.tools_catalog import WRITE_TOOL_NAMES  # type: ignore
    if tool_name in ("ui.openView", "ui.interact"):
        act_t = str(args.get("actionType") or "").strip().lower()
        if out.get("ok") and act_t in ("click", "select_item", "navigate", "set_value"):
            ui_info: Dict[str, Any] = {
                "tool": tool_name,
                "actionType": act_t,
                "targetName": str(args.get("targetName") or args.get("elementId") or args.get("targetScreen") or "").strip(),
                "ok": True,
            }
            patch["lastUiAction"] = ui_info
        return
    if tool_name not in WRITE_TOOL_NAMES:
        return
    vc_p = ((out.get("v3_command") or {}).get("params") or {}) if isinstance(out.get("v3_command"), dict) else {}
    info: Dict[str, Any] = {
        "tool": tool_name,
        "ok": bool(out.get("ok")),
    }
    bname = clean_entity_display_name(vc_p.get("bookName") or args.get("bookName") or args.get("documentName"))
    if bname:
        info["bookName"] = bname
    tname = clean_entity_display_name(vc_p.get("targetName") or vc_p.get("title") or vc_p.get("name") or args.get("targetName") or args.get("title") or args.get("name"))
    if tname:
        info["targetName"] = tname
    qcnt = vc_p.get("questionCount") or args.get("questionCount")
    if qcnt:
        info["questionCount"] = qcnt
    if out.get("errorCode"):
        info["errorCode"] = str(out.get("errorCode"))
    patch["lastWriteTurn"] = info


def extract_memory_updates_from_execution(
    steps_executed: Any,
    step_outputs: Any,
) -> Dict[str, Any]:
    patch: Dict[str, Any] = {}
    outputs = step_outputs if isinstance(step_outputs, dict) else {}
    for st in (steps_executed or []):
        if not isinstance(st, dict) or st.get("fromPriorTurn"):
            continue
        sid = str(st.get("id") or "").strip()
        tname = str(st.get("tool") or "").strip()
        out = outputs.get(sid)
        args_obj: Dict[str, Any] = {}
        raw_sig = st.get("args") if isinstance(st.get("args"), dict) else None
        if raw_sig is not None:
            args_obj = raw_sig
        elif isinstance(st.get("argsSig"), str) and st["argsSig"].startswith("{"):
            try:
                parsed = json.loads(st["argsSig"])
                if isinstance(parsed, dict):
                    args_obj = parsed
            except Exception:
                pass
        if isinstance(out, dict):
            _extract_from_tool_call(tname, args_obj, out, patch)
            _record_last_write_turn(tname, args_obj, out, patch)
    return patch


def extract_memory_updates_from_react(seen_calls_items: Any) -> Dict[str, Any]:
    patch: Dict[str, Any] = {}
    for entry in (seen_calls_items or []):
        if not (isinstance(entry, (tuple, list)) and len(entry) == 2):
            continue
        key, out = entry
        if not (isinstance(key, (tuple, list)) and len(key) == 2) or not isinstance(out, dict):
            continue
        tname, raw_args = str(key[0] or ""), str(key[1] or "")
        args_obj: Dict[str, Any] = {}
        if raw_args.startswith("{"):
            try:
                parsed = json.loads(raw_args)
                if isinstance(parsed, dict):
                    args_obj = parsed
            except Exception:
                pass
        _extract_from_tool_call(tname, args_obj, out, patch)
    return patch


def merge_working_memory(
    stored: Optional[Dict[str, Any]],
    academic_memory: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out = dict(stored) if isinstance(stored, dict) else {}
    acad = academic_memory if isinstance(academic_memory, dict) else {}
    if acad and "lastDoc" not in out:
        acad_bid = str(acad.get("lastBookId") or acad.get("activeBookId") or "").strip()
        acad_bname = str(acad.get("lastBookName") or acad.get("activeBookName") or "").strip()
        if acad_bid:
            out["lastDoc"] = {"id": acad_bid, "name": acad_bname}
    return out


def format_working_memory_for_prompt(wm: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(wm, dict) or not wm:
        return None
    compact: Dict[str, Any] = {}
    for k in _MEM_KEY_ORDER:
        v = wm.get(k)
        if not isinstance(v, dict):
            continue
        clean = {ek: ev for ek, ev in v.items() if ek != "updatedAt" and ev not in (None, "", [], {})}
        if clean:
            compact[k] = clean
    return compact or None


def get_user_working_memory(
    user_key: str,
    academic_memory: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    uk = (user_key or "").strip().lower()
    stored = get_working_memory_store().get(uk) if uk and uk not in ("anonymous", "guest-copilot") else {}
    return merge_working_memory(stored, academic_memory)


def record_turn_working_memory(
    user_key: str,
    *,
    exec_res: Any = None,
    react_calls: Any = None,
    user_message: str = "",
) -> None:
    uk = (user_key or "").strip().lower()
    if not uk or uk in ("anonymous", "guest-copilot"):
        return
    patch: Dict[str, Any] = {}
    if exec_res is not None:
        patch.update(
            extract_memory_updates_from_execution(
                getattr(exec_res, "stepsExecuted", None),
                getattr(exec_res, "stepOutputs", None),
            )
        )
        existing_wm = get_working_memory_store().get(uk)
        upd_wf, wf_val = extract_pending_workflow_update(
            user_message,
            getattr(exec_res, "stepsExecuted", None),
            getattr(exec_res, "stepOutputs", None),
            existing_wm=existing_wm,
        )
        if upd_wf:
            patch["pendingWorkflow"] = wf_val
    if react_calls:
        patch.update(extract_memory_updates_from_react(react_calls))
    if patch:
        try:
            get_working_memory_store().update(uk, patch)
        except Exception:
            pass


def resolve_exam_book_from_memory(
    sargs: Dict[str, Any],
    snap: Dict[str, Any],
    user_message: str,
) -> Optional[Tuple[str, str]]:
    """
    Ưu tiên `workingMemory.lastDoc` (sách vừa tóm tắt/đọc ở lượt trước) khi:
    - Người dùng nói tắt ("vừa tóm tắt", "sách đó", "nội dung trên"...), HOẶC
    - `chapterTitle` khớp `lastDoc` rõ hơn `activeBookName`, HOẶC
    - Đang đứng ngoài `upload`/`generate` (nơi `activeBookId` thường là giá trị cũ từ `localStorage`).
    """
    wm = snap.get("workingMemory") if isinstance(snap.get("workingMemory"), dict) else {}
    last_doc = wm.get("lastDoc") if isinstance(wm.get("lastDoc"), dict) else None
    if not last_doc:
        return None
    ld_id = str(last_doc.get("id") or "").strip()
    ld_name = str(last_doc.get("name") or "").strip()
    ld_ch = str(last_doc.get("chapter") or "").strip()
    if not ld_id:
        return None

    snap_bid = str(snap.get("activeBookId") or "").strip()
    snap_bname = str(snap.get("activeBookName") or "").strip()
    screen = str(snap.get("currentScreen") or "").strip().lower()
    chapter_title = str(sargs.get("chapterTitle") or sargs.get("chapter_title") or "").strip()

    refs_prior = bool(_PRIOR_REF_RE.search(user_message or ""))
    off_book_screen = screen not in ("upload", "generate")
    ch_tokens = _norm_tokens(chapter_title)
    ld_overlap = len(ch_tokens & (_norm_tokens(ld_name) | _norm_tokens(ld_ch))) if ch_tokens else 0
    snap_overlap = len(ch_tokens & _norm_tokens(snap_bname)) if ch_tokens else 0

    if refs_prior or (ld_overlap > snap_overlap) or (off_book_screen and snap_bid != ld_id) or (not snap_bid):
        return (ld_id, ld_name)
    return None
