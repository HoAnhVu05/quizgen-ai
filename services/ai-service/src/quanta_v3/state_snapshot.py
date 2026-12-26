# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Unified State Snapshot & Precondition Gate (`state_snapshot.py`):
- Chuẩn hóa toàn bộ ngữ cảnh phiên hiện tại (`userId`, `userEmail`, `role`, `currentScreen`,
  `activeBookId`, `activeBookName`, `step3QuestionsCount`, `openModalId`, `uiSnapshot`).
- Tự động tổng hợp dữ liệu sống từ `DOCUMENT_SERVICE_URL` và `EXAM_SERVICE_URL` qua HTTP async
  (timeout ngắn ~1.6s, chuyển tiếp `Authorization` / `X-User-Id` / `X-Internal-Gateway-Secret`),
  tự động fallback an toàn về DB cục bộ / context nếu service ngoại tuyến (Docker-safe).
- Cung cấp `check_flow_preconditions(flow_id, params, snapshot)` trả về mã lỗi tất định
  (`NO_ACTIVE_BOOK`, `QUOTA_EXHAUSTED`, `UNAUTHENTICATED`, `NO_QUESTIONS_IN_REVIEW`, ...).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

try:
    from .error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS

_THIS_FILE = Path(__file__).resolve()
logger = logging.getLogger(__name__)

try:
    from .dev_db_fallback import (
        fallback_list_documents,
        fallback_query_exams,
        fallback_read_social_store,
        is_cross_db_fallback_allowed,
    )
    from .executors.common import (
        DOCS_DB,
        EXAM_DB,
        FORUM_POSTS_PATH,
        QGROUPS_PATH,
        build_internal_headers,
        db_query,
        document_service_url,
        exam_service_url,
        parse_bounded_int,
        read_social_store_sync,
        resolve_verified_user_profile,
        student_service_url,
    )
    from .executors.social_helpers import extract_qgroup_entities
    from .working_memory import get_user_working_memory
except ImportError:
    from src.quanta_v3.dev_db_fallback import (
        fallback_list_documents,
        fallback_query_exams,
        fallback_read_social_store,
        is_cross_db_fallback_allowed,
    )
    from src.quanta_v3.executors.common import (
        DOCS_DB,
        EXAM_DB,
        FORUM_POSTS_PATH,
        QGROUPS_PATH,
        build_internal_headers,
        db_query,
        document_service_url,
        exam_service_url,
        parse_bounded_int,
        read_social_store_sync,
        resolve_verified_user_profile,
        student_service_url,
    )
    from src.quanta_v3.executors.social_helpers import extract_qgroup_entities
    from src.quanta_v3.working_memory import get_user_working_memory


@dataclass
class UnifiedStateSnapshot:
    """Ảnh chụp trạng thái hợp nhất của người dùng và workspace tại thời điểm lập kế hoạch."""

    userId: str = ""
    userEmail: str = ""
    userName: str = "anh/chị"
    role: str = "lecturer"
    currentScreen: str = "dashboard"
    activeBookId: str = ""
    activeBookName: str = ""
    step3QuestionsCount: int = 0
    step4QuestionsCount: int = 0
    openModalId: str = ""
    visibleTestIds: List[str] = field(default_factory=list)
    disabledTestIds: List[str] = field(default_factory=list)
    uiSnapshot: Dict[str, Any] = field(default_factory=dict)
    documentsSummary: Dict[str, Any] = field(default_factory=dict)
    examsSummary: Dict[str, Any] = field(default_factory=dict)
    qgroupSummary: Dict[str, Any] = field(default_factory=dict)
    studyGroupsSummary: Dict[str, Any] = field(default_factory=dict)
    quotaSummary: Dict[str, Any] = field(default_factory=dict)
    workingMemory: Dict[str, Any] = field(default_factory=dict)
    chatAttachments: List[Dict[str, Any]] = field(default_factory=list)
    snapshotMeta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _build_internal_headers(
    user_id: str,
    user_email: str,
    role: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret
    if user_id:
        headers["X-User-Id"] = user_id
    if user_email:
        headers["X-User-Email"] = user_email
    if role:
        headers["X-User-Role"] = role
    ctx = context or {}
    auth_hdr = str(ctx.get("authorization") or ctx.get("_authHeader") or "").strip()
    if auth_hdr:
        headers["Authorization"] = auth_hdr
    return headers


def _extract_ui_fields(context: Dict[str, Any]) -> Dict[str, Any]:
    ui_snap = context.get("uiSnapshot")
    if not isinstance(ui_snap, dict):
        ui_snap = {}

    snap_glob = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
    snap_s1 = ui_snap.get("step1_upload") if isinstance(ui_snap.get("step1_upload"), dict) else {}
    snap_s2 = ui_snap.get("step2_generate") if isinstance(ui_snap.get("step2_generate"), dict) else {}
    snap_s3 = ui_snap.get("step3_review") if isinstance(ui_snap.get("step3_review"), dict) else {}
    snap_s4 = ui_snap.get("step4_bank") if isinstance(ui_snap.get("step4_bank"), dict) else {}

    s2_book = snap_s2.get("selectedBook")
    s1_book = snap_s1.get("previewDocument") or snap_s1.get("selectedBook")

    active_book_id = str(
        context.get("activeBookId")
        or snap_glob.get("activeBookId")
        or (s2_book if isinstance(s2_book, str) else (s2_book.get("id") if isinstance(s2_book, dict) else ""))
        or (s1_book.get("id") if isinstance(s1_book, dict) else "")
        or context.get("documentId")
        or context.get("document_id")
        or ""
    ).strip()

    active_book_name = str(
        context.get("activeBookName")
        or snap_glob.get("activeBookName")
        or snap_s2.get("selectedBookName")
        or (s2_book.get("name") if isinstance(s2_book, dict) else "")
        or (s1_book.get("name") if isinstance(s1_book, dict) else "")
        or context.get("documentName")
        or context.get("document_name")
        or ""
    ).strip()

    ws_qs = context.get("workspaceQuestions")
    raw_count = (
        context.get("step3QuestionsCount")
        if context.get("step3QuestionsCount") is not None
        else snap_s3.get("totalQuestions")
        if snap_s3.get("totalQuestions") is not None
        else snap_glob.get("totalQuestions")
        if snap_glob.get("totalQuestions") is not None
        else context.get("totalQuestions")
    )
    if raw_count is None and isinstance(ws_qs, list):
        raw_count = len(ws_qs)
    try:
        step3_count = max(0, int(raw_count or 0))
    except (TypeError, ValueError):
        step3_count = 0

    raw_s4_count = (
        context.get("step4QuestionsCount")
        if context.get("step4QuestionsCount") is not None
        else snap_s4.get("totalQuestions")
        if snap_s4.get("totalQuestions") is not None
        else 0
    )
    try:
        step4_count = max(0, int(raw_s4_count or 0))
    except (TypeError, ValueError):
        step4_count = 0

    open_modal_id = str(
        context.get("openModalId")
        or ui_snap.get("openModalId")
        or snap_glob.get("openModalId")
        or ""
    ).strip()

    def _clean_id_list(raw: Any) -> List[str]:
        if not isinstance(raw, list):
            return []
        out_ids: List[str] = []
        seen_ids: set = set()
        for it in raw[:300]:
            s = str(it or "").strip()
            if s and s not in seen_ids:
                seen_ids.add(s)
                out_ids.append(s)
        return out_ids

    visible_test_ids = _clean_id_list(
        context.get("visibleTestIds") or ui_snap.get("visibleTestIds") or snap_glob.get("visibleTestIds")
    )
    disabled_test_ids = _clean_id_list(
        context.get("disabledTestIds") or ui_snap.get("disabledTestIds") or snap_glob.get("disabledTestIds")
    )

    return {
        "uiSnapshot": ui_snap,
        "activeBookId": active_book_id,
        "activeBookName": active_book_name,
        "step3QuestionsCount": step3_count,
        "step4QuestionsCount": step4_count,
        "openModalId": open_modal_id,
        "visibleTestIds": visible_test_ids,
        "disabledTestIds": disabled_test_ids,
    }


def _fallback_local_documents_summary(user_id: str, user_email: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"count": 0, "ownCount": 0, "sharedCount": 0, "items": []}
    rows = fallback_list_documents(
        columns="id, user_id, name, total_pages, chapters_count, status, is_shared",
        limit=60,
        db_query_fn=db_query,
    )
    if not rows:
        return {"count": 0, "ownCount": 0, "sharedCount": 0, "items": []}

    owner_keys = {k for k in (user_id.lower(), user_email.lower()) if k and k != "guest-copilot"}
    items: List[Dict[str, Any]] = []
    own_count = 0
    shared_count = 0
    for row in rows:
        row_uid = str(row.get("user_id") or "").strip().lower()
        is_owner = bool(row_uid and row_uid in owner_keys)
        is_shared = bool(row.get("is_shared"))
        if not is_owner and not is_shared:
            continue
        if is_owner:
            own_count += 1
        else:
            shared_count += 1
        items.append({
            "id": str(row.get("id") or ""),
            "name": str(row.get("name") or ""),
            "status": str(row.get("status") or ""),
            "totalPages": int(row.get("total_pages") or 0),
            "chaptersCount": int(row.get("chapters_count") or 0),
            "isShared": is_shared,
        })
    return {
        "count": len(items),
        "ownCount": own_count,
        "sharedCount": shared_count,
        "items": items[:20],
    }


def _fallback_local_exams_summary(user_id: str, user_email: str, role: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"count": 0, "items": []}
    if role == "admin":
        rows = fallback_query_exams(
            "SELECT id, user_id, title, subject, format, created_at FROM exams ORDER BY created_at DESC LIMIT 20",
            (),
            db_query_fn=db_query,
        )
    else:
        keys = [k for k in (user_id, user_email) if k and k != "guest-copilot"]
        if not keys:
            return {"count": 0, "items": []}
        ph = ",".join("?" for _ in keys)
        rows = fallback_query_exams(
            f"SELECT id, user_id, title, subject, format, created_at FROM exams WHERE LOWER(user_id) IN ({ph}) ORDER BY created_at DESC LIMIT 20",
            tuple(k.lower() for k in keys),
            db_query_fn=db_query,
        )

    items = [
        {
            "id": str(r.get("id") or ""),
            "title": str(r.get("title") or ""),
            "subject": str(r.get("subject") or ""),
            "format": str(r.get("format") or "docx"),
        }
        for r in rows
    ]
    return {"count": len(items), "items": items}


def _fallback_local_qgroup_summary(user_email: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"friendsCount": 0, "channelsCount": 0, "recentPostsCount": 0}
    try:
        clean_me = (user_email or "").strip().lower()
        friends_cnt = 0
        channels_cnt = 0
        if clean_me:
            ent = extract_qgroup_entities(fallback_read_social_store(QGROUPS_PATH, read_social_fn=read_social_store_sync), clean_me)
            friends_cnt = len(ent.get("friends") or [])
            channels_cnt = len(ent.get("channels") or [])
        posts = fallback_read_social_store(FORUM_POSTS_PATH, read_social_fn=read_social_store_sync)
        return {
            "friendsCount": friends_cnt,
            "channelsCount": channels_cnt,
            "recentPostsCount": min(10, len(posts)),
        }
    except Exception:
        return {"friendsCount": 0, "channelsCount": 0, "recentPostsCount": 0}


def _safe_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool) or str(val).strip() == "":
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _normalize_quota_dict(
    raw_q: Dict[str, Any],
    *,
    default_plan: str = "free",
    default_limit: Optional[int] = 0,
) -> Dict[str, Any]:
    plan_code = str(raw_q.get("planCode") or raw_q.get("plan_code") or default_plan)
    rem_raw = raw_q.get("remainingTokens") if raw_q.get("remainingTokens") is not None else raw_q.get("remaining_tokens")
    remaining_tokens = _safe_int(rem_raw)
    lim_raw = raw_q.get("limitTokens")
    if lim_raw is None:
        lim_raw = raw_q.get("effectiveLimit")
    if lim_raw is None:
        lim_raw = raw_q.get("monthly_token_limit")
    parsed_limit = _safe_int(lim_raw)
    limit_tokens = parsed_limit if parsed_limit is not None else default_limit

    if "exhausted" in raw_q and raw_q["exhausted"] is not None:
        exhausted = bool(raw_q["exhausted"])
    elif "isOverQuota" in raw_q and raw_q["isOverQuota"] is not None:
        exhausted = bool(raw_q["isOverQuota"])
    elif "isExhausted" in raw_q and raw_q["isExhausted"] is not None:
        exhausted = bool(raw_q["isExhausted"])
    elif remaining_tokens is not None and limit_tokens is not None and limit_tokens > 0:
        exhausted = remaining_tokens <= 0
    else:
        exhausted = False

    return {
        "planCode": plan_code,
        "remainingTokens": remaining_tokens,
        "limitTokens": limit_tokens,
        "exhausted": exhausted,
    }


def _lookup_quota_summary(user_id: str, user_email: str, context: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(context.get("quotaSummary"), dict):
        return _normalize_quota_dict(context["quotaSummary"], default_plan="free", default_limit=0)
    try:
        try:
            from ..token_quota import get_user_token_quota_status
        except (ImportError, ValueError):
            try:
                from src.token_quota import get_user_token_quota_status
            except ImportError:
                from token_quota import get_user_token_quota_status

        st = get_user_token_quota_status(
            user_id or user_email or "guest-copilot",
            x_user_email=user_email or None,
        )
        if isinstance(st, dict):
            return _normalize_quota_dict(st, default_plan="FREE", default_limit=None)
    except Exception as exc:
        logger.warning("[state_snapshot] _lookup_quota_summary failed: %s", exc)
    return {"planCode": "FREE", "remainingTokens": None, "limitTokens": None, "exhausted": False}


async def _fetch_http_json(
    client: httpx.AsyncClient,
    url: str,
    headers: Dict[str, str],
    params: Optional[Dict[str, Any]] = None,
) -> Optional[Any]:
    try:
        resp = await client.get(url, headers=headers, params=params)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        return None
    return None


async def build_unified_state_snapshot(
    context: Optional[Dict[str, Any]],
    user_id: str = "",
    user_email: str = "",
    include_social: bool = True,
) -> Dict[str, Any]:
    """
    Xây dựng `UnifiedStateSnapshot` chuẩn hóa cho phiên hiện tại.
    Gọi song song `DOCUMENT_SERVICE_URL` và `EXAM_SERVICE_URL` qua HTTP async (timeout 1.5s),
    tự động fallback sang DB/broker cục bộ nếu offline.
    """
    ctx = dict(context or {})
    raw_uid = str(user_id or ctx.get("userId") or ctx.get("user_id") or "").strip()
    raw_email = str(user_email or ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    raw_role = str(ctx.get("role") or ctx.get("userRole") or "lecturer").strip().lower() or "lecturer"

    verified_uid = str(ctx.get("verifiedUserId") or "").strip()
    verified_email = str(ctx.get("verifiedUserEmail") or "").strip().lower()
    if verified_uid and verified_uid != "guest-copilot" and verified_email:
        eff_uid = verified_uid
        eff_email = verified_email
        eff_role = str(ctx.get("verifiedUserRole") or ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower() or "lecturer"
    else:
        try:
            prof = await asyncio.to_thread(resolve_verified_user_profile, raw_uid, raw_email, ctx)
            eff_uid = str(prof.get("user_id") or raw_uid or raw_email or "guest-copilot").strip()
            eff_email = str(prof.get("email") or raw_email).strip().lower()
            eff_role = str(prof.get("role") or raw_role).strip().lower() or "lecturer"
        except Exception:
            eff_uid = raw_uid or raw_email or "guest-copilot"
            eff_email = raw_email
            eff_role = raw_role

    ui_fields = _extract_ui_fields(ctx)
    doc_service_url = document_service_url()
    exam_service_url_val = exam_service_url()
    headers = build_internal_headers(eff_uid, eff_email, eff_role, ctx)

    sources: List[str] = []
    fallbacks: List[str] = []

    docs_payload: Optional[Any] = None
    qgroups_payload: Optional[Any] = None
    forum_payload: Optional[Any] = None
    exams_payload: Optional[Any] = None
    workspace_payload: Optional[Any] = None

    async with httpx.AsyncClient(timeout=1.6) as client:
        docs_task = _fetch_http_json(client, f"{doc_service_url}/documents", headers, params={"scope": "my", "limit": 30})
        shared_docs_task = _fetch_http_json(client, f"{doc_service_url}/documents", headers, params={"scope": "shared", "limit": 30})
        exams_task = _fetch_http_json(client, f"{exam_service_url_val}/exams", headers, params={"limit": 20})
        ws_task = _fetch_http_json(client, f"{exam_service_url_val}/exams/workspace/sync", headers)
        if include_social:
            qg_task = _fetch_http_json(client, f"{doc_service_url}/qgroups", headers)
            forum_task = _fetch_http_json(client, f"{doc_service_url}/forum/posts", headers)
            sg_url = f"{student_service_url()}/student/groups/lecturer" if eff_role in ("lecturer", "head_of_department", "admin") else f"{student_service_url()}/student/groups/my"
            sg_param_k = "lecturer_email" if eff_role in ("lecturer", "head_of_department", "admin") else "student_email"
            sg_task = _fetch_http_json(client, sg_url, headers, params={sg_param_k: eff_email}) if eff_email else asyncio.sleep(0, result=None)
        else:
            qg_task = asyncio.sleep(0, result=None)
            forum_task = asyncio.sleep(0, result=None)
            sg_task = asyncio.sleep(0, result=None)
        docs_payload, shared_docs_payload, qgroups_payload, forum_payload, exams_payload, workspace_payload, sg_payload = await asyncio.gather(
            docs_task,
            shared_docs_task,
            qg_task,
            forum_task,
            exams_task,
            ws_task,
            sg_task,
        )

    # 1. Documents summary (gộp cả giáo trình cá nhân và Thư viện dùng chung)
    def _extract_docs(p: Optional[Any]) -> Optional[List[Dict[str, Any]]]:
        if isinstance(p, dict) and isinstance(p.get("documents"), list):
            return [d for d in p["documents"] if isinstance(d, dict)]
        if isinstance(p, list):
            return [d for d in p if isinstance(d, dict)]
        return None

    my_docs_raw = _extract_docs(docs_payload)
    shared_docs_raw = _extract_docs(shared_docs_payload)
    raw_docs: Optional[List[Dict[str, Any]]] = None
    if my_docs_raw is not None or shared_docs_raw is not None:
        raw_docs = []
        seen_doc_ids = set()
        for bucket in (my_docs_raw or [], shared_docs_raw or []):
            for d in bucket:
                did = str(d.get("id") or "").strip()
                if did and did in seen_doc_ids:
                    continue
                if did:
                    seen_doc_ids.add(did)
                raw_docs.append(d)

    if raw_docs is not None:
        sources.append("document-service:/documents")
        doc_items = [
            {
                "id": str(d.get("id") or ""),
                "name": str(d.get("name") or ""),
                "status": str(d.get("status") or ""),
                "totalPages": int(d.get("total_pages") or d.get("totalPages") or 0),
                "chaptersCount": int(d.get("chapters_count") or d.get("chaptersCount") or 0),
                "isShared": bool(d.get("is_shared") if "is_shared" in d else d.get("isShared")),
            }
            for d in raw_docs[:20]
            if isinstance(d, dict)
        ]
        own_cnt = sum(1 for item in doc_items if not item["isShared"])
        shared_cnt = sum(1 for item in doc_items if item["isShared"])
        docs_summary = {
            "count": len(raw_docs),
            "ownCount": own_cnt,
            "sharedCount": shared_cnt,
            "items": doc_items,
        }
    else:
        fallbacks.append("documents:local_db")
        docs_summary = await asyncio.to_thread(_fallback_local_documents_summary, eff_uid, eff_email)

    # 2. Exams summary & workspace step3 count
    if isinstance(exams_payload, list):
        sources.append("exam-service:/exams")
        exam_items = [
            {
                "id": str(e.get("id") or ""),
                "title": str(e.get("title") or ""),
                "subject": str(e.get("subject") or ""),
                "totalQuestions": int(e.get("totalQuestions") or len(e.get("selected_question_ids") or []) or 0),
            }
            for e in exams_payload[:20]
            if isinstance(e, dict)
        ]
        exams_summary = {"count": len(exams_payload), "items": exam_items}
    else:
        fallbacks.append("exams:local_db")
        exams_summary = await asyncio.to_thread(_fallback_local_exams_summary, eff_uid, eff_email, eff_role)

    step3_count = ui_fields["step3QuestionsCount"]
    step4_count = ui_fields["step4QuestionsCount"]
    if isinstance(workspace_payload, dict) and isinstance(workspace_payload.get("questions"), list):
        sources.append("exam-service:/exams/workspace/sync")
        ws_len = len(workspace_payload["questions"])
        if step3_count == 0 and ws_len > 0:
            step3_count = ws_len

    # 3. Q-Group & Forum summary (chỉ truy vấn khi `include_social=True`)
    if include_social:
        if isinstance(qgroups_payload, list):
            sources.append("document-service:/qgroups")
            ent_http = extract_qgroup_entities(qgroups_payload, eff_email)
            friends_cnt = len(ent_http.get("friends") or [])
            channels_cnt = len(ent_http.get("channels") or [])
        else:
            fallbacks.append("qgroup:local")
            qg_local = await asyncio.to_thread(_fallback_local_qgroup_summary, eff_email)
            friends_cnt = qg_local.get("friendsCount", 0)
            channels_cnt = qg_local.get("channelsCount", 0)

        if isinstance(forum_payload, list):
            sources.append("document-service:/forum/posts")
            posts_cnt = min(10, len(forum_payload))
        else:
            if "qgroup:local" not in fallbacks:
                fallbacks.append("forum:local")
                qg_local = await asyncio.to_thread(_fallback_local_qgroup_summary, eff_email)
            posts_cnt = qg_local.get("recentPostsCount", 0)

        qgroup_summary = {
            "friendsCount": friends_cnt,
            "channelsCount": channels_cnt,
            "recentPostsCount": posts_cnt,
        }

        study_groups_summary: Dict[str, Any] = {"count": 0, "pendingMembersTotal": 0, "items": []}
        if isinstance(sg_payload, dict) and isinstance(sg_payload.get("groups"), list):
            sources.append("student-service:/student/groups")
            sg_rows = [g for g in sg_payload["groups"] if isinstance(g, dict)]
            study_groups_summary = {
                "count": len(sg_rows),
                "pendingMembersTotal": sum(int(g.get("pendingCount") or 0) for g in sg_rows),
                "items": [
                    {
                        "id": str(g.get("id") or ""),
                        "name": str(g.get("name") or ""),
                        "subject": str(g.get("subject") or ""),
                        "memberCount": int(g.get("memberCount") or 0),
                        "pendingCount": int(g.get("pendingCount") or 0),
                    }
                    for g in sg_rows[:10]
                ],
            }
    else:
        qgroup_summary = {"friendsCount": 0, "channelsCount": 0, "recentPostsCount": 0}
        study_groups_summary = {"count": 0, "pendingMembersTotal": 0, "items": []}

    # 4. Quota summary & cross-turn working memory
    quota_summary = await asyncio.to_thread(_lookup_quota_summary, eff_uid, eff_email, ctx)
    wm_key = (eff_uid or eff_email or "").strip().lower()
    working_memory = await asyncio.to_thread(get_user_working_memory, wm_key, ctx.get("_academicMemory"))

    raw_atts = ctx.get("_chatAttachments") or ctx.get("chatAttachments") or []
    compact_atts = [
        {
            "id": str(a.get("id") or ""),
            "name": str(a.get("name") or "file"),
            "mimeType": str(a.get("mimeType") or a.get("type") or ""),
            "size": a.get("size") or 0,
            **({"url": a["url"]} if a.get("url") else {}),
            **({"fileUrl": a["fileUrl"]} if a.get("fileUrl") else {}),
        }
        for a in raw_atts[:5]
        if isinstance(a, dict) and (a.get("url") or a.get("fileUrl") or a.get("name"))
    ] if isinstance(raw_atts, list) else []

    snap = UnifiedStateSnapshot(
        userId=eff_uid,
        userEmail=eff_email,
        userName=str(ctx.get("userName") or "anh/chị"),
        role=eff_role,
        currentScreen=str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard",
        activeBookId=ui_fields["activeBookId"],
        activeBookName=ui_fields["activeBookName"],
        step3QuestionsCount=step3_count,
        step4QuestionsCount=step4_count,
        openModalId=ui_fields["openModalId"],
        visibleTestIds=ui_fields["visibleTestIds"],
        disabledTestIds=ui_fields["disabledTestIds"],
        uiSnapshot=ui_fields["uiSnapshot"],
        documentsSummary=docs_summary,
        examsSummary=exams_summary,
        qgroupSummary=qgroup_summary,
        studyGroupsSummary=study_groups_summary,
        quotaSummary=quota_summary,
        workingMemory=working_memory,
        chatAttachments=compact_atts,
        snapshotMeta={
            "fetchedAt": datetime.now(timezone.utc).isoformat(),
            "sources": sources,
            "offlineFallbacks": fallbacks,
        },
    )
    return snap.to_dict()


def _seed_known_step_flags(
    known_step_outputs: Optional[Dict[str, Any]],
) -> Tuple[bool, bool, bool, bool]:
    """Suy luận các bước tra cứu/sinh đề đã hoàn tất từ `known_step_outputs` của các nhịp `read_then_plan` trước."""
    has_doc = False
    has_exam_gen = False
    has_qgroup = False
    has_forum = False
    if not isinstance(known_step_outputs, dict):
        return has_doc, has_exam_gen, has_qgroup, has_forum

    for out in known_step_outputs.values():
        if not isinstance(out, dict) or not (out.get("ok") or out.get("resolvedByUser")):
            continue
        v3_cmd = out.get("v3_command") if isinstance(out.get("v3_command"), dict) else {}
        tool_tag = str(
            out.get("_tool") or out.get("tool") or v3_cmd.get("command") or v3_cmd.get("commandId") or ""
        ).strip()
        has_items = bool(
            out.get("resolvedByUser")
            or out.get("id")
            or (isinstance(out.get("items"), list) and len(out["items"]) > 0)
        )
        if tool_tag in ("doc.list", "doc.searchRag") and has_items:
            has_doc = True
        elif tool_tag == "exam.generate":
            has_exam_gen = True
        elif tool_tag == "qgroup.findContacts" and has_items:
            has_qgroup = True
        elif tool_tag == "forum.listPosts" and has_items:
            has_forum = True

        if isinstance(out.get("questions"), list) and len(out["questions"]) > 0:
            has_exam_gen = True
        if not tool_tag and isinstance(out.get("items"), list) and len(out["items"]) > 0:
            first = out["items"][0]
            if isinstance(first, dict):
                if any(k in first for k in ("totalPages", "chaptersCount", "isShared", "documentId")):
                    has_doc = True
                if any(k in first for k in ("kind", "email", "isDirect")):
                    has_qgroup = True
                if any(k in first for k in ("authorEmail", "postId", "comments")):
                    has_forum = True

    return has_doc, has_exam_gen, has_qgroup, has_forum


def check_plan_preconditions(
    steps: Optional[List[Dict[str, Any]]],
    snapshot: Optional[Dict[str, Any]],
    known_step_outputs: Optional[Dict[str, Any]] = None,
    user_message: str = "",
) -> Dict[str, Any]:
    """
    Kiểm tra điều kiện tiên quyết tất định cho Dynamic Plan (`steps`) trước khi chạy `execute_plan`.
    Trả về `{"ok": True, ...}` nếu đủ điều kiện, hoặc `{"ok": False, "errorCode": ..., "message": ...}`.
    """
    step_list = [s for s in (steps or []) if isinstance(s, dict)]
    snap = snapshot if isinstance(snapshot, dict) else {}

    quota = snap.get("quotaSummary") if isinstance(snap.get("quotaSummary"), dict) else {}
    docs = snap.get("documentsSummary") if isinstance(snap.get("documentsSummary"), dict) else {}
    exams = snap.get("examsSummary") if isinstance(snap.get("examsSummary"), dict) else {}
    user_id = str(snap.get("userId") or "").strip()
    user_email = str(snap.get("userEmail") or "").strip()

    (
        has_earlier_doc_lookup,
        has_earlier_exam_gen,
        has_earlier_qgroup_lookup,
        has_earlier_forum_lookup,
    ) = _seed_known_step_flags(known_step_outputs)
    has_earlier_exam_lookup = any(
        isinstance(v, dict) and v.get("ok") and isinstance(v.get("items"), list) and any(isinstance(it, dict) and ("examCodeCount" in it or "questionCount" in it or "title" in it) for it in v.get("items", []))
        for v in (known_step_outputs or {}).values()
    )

    for step in step_list:
        tname = str(step.get("tool") or "").strip()
        p = step.get("args") if isinstance(step.get("args"), dict) else {}

        if tname == "doc.list":
            has_earlier_doc_lookup = True
            continue
        if tname in ("exam.list", "exam.inspect"):
            has_earlier_exam_lookup = True
            continue
        if tname == "qgroup.findContacts":
            has_earlier_qgroup_lookup = True
            continue
        if tname == "forum.listPosts":
            has_earlier_forum_lookup = True
            continue

        if tname == "exam.generate":
            has_earlier_exam_gen = True
            if quota.get("exhausted"):
                return {
                    "ok": False,
                    "errorCode": "QUOTA_EXHAUSTED",
                    "message": "Tài khoản đã hết hạn mức token AI cho phép. Vui lòng kiểm tra gói cước hoặc nâng cấp trước khi sinh đề.",
                    "missing": ["quota"],
                }
            has_book_param = bool(
                has_earlier_doc_lookup
                or str(p.get("bookId") or p.get("documentId") or p.get("bookName") or p.get("documentName") or "").strip()
            )
            has_active_book = bool(str(snap.get("activeBookId") or snap.get("activeBookName") or "").strip())
            if not has_book_param and not has_active_book and int(docs.get("count") or 0) == 0:
                return {
                    "ok": False,
                    "errorCode": "NO_ACTIVE_BOOK",
                    "message": "Chưa có giáo trình nào được chọn hoặc tải lên thư viện. Vui lòng chọn hoặc tải lên giáo trình ở Bước 1 trước.",
                    "missing": ["bookId"],
                }

        elif tname == "exam.reviewAction":
            rev_act = str(p.get("reviewAction") or "approve_all").strip()
            valid_rev = (
                "approve", "reject", "approve_all", "select_question", "proceed_to_bank",
                "patch_question", "delete_exam", "create_question", "delete_question", "generate_variants",
            )
            if rev_act not in valid_rev:
                return {
                    "ok": False,
                    "errorCode": "INVALID_REVIEW_ACTION",
                    "message": f"Thao tác duyệt câu hỏi '{rev_act}' không hợp lệ.",
                    "missing": ["reviewAction"],
                }
            target_scr_r = str(p.get("targetScreen") or "").strip().lower()
            if rev_act in ("delete_exam", "generate_variants"):
                has_ex_ref = bool(str(p.get("examId") or p.get("exam_id") or "").strip()) or has_earlier_exam_lookup
                if rev_act == "delete_exam" and not has_ex_ref:
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Cần chỉ rõ mã đề thi cần xóa trong Ngân hàng Đề.",
                        "missing": ["examId"],
                    }
            elif rev_act in ("approve", "reject", "select_question", "patch_question", "delete_question"):
                if not str(p.get("questionId") or "").strip() and p.get("questionIndex") is None:
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Cần chỉ rõ mã hoặc số thứ tự câu hỏi cần thao tác.",
                        "missing": ["questionIndex"],
                    }
            skip_s3_check = (
                rev_act in ("delete_exam", "generate_variants", "create_question")
                or target_scr_r == "bank"
            )
            step3_cnt = int(parse_bounded_int(snap.get("step3QuestionsCount"), 0, min_val=0, clamp=True)[0] or 0)
            if not skip_s3_check and not has_earlier_exam_gen and step3_cnt == 0:
                return {
                    "ok": False,
                    "errorCode": "NO_QUESTIONS_IN_REVIEW",
                    "message": "Hiện chưa có câu hỏi nào trong phiên duyệt Bước 3 để duyệt hoặc chỉnh sửa.",
                    "missing": ["questions"],
                }

        elif tname == "exam.export":
            fmt_raw = str(p.get("format") or "docx").strip().lower()
            if fmt_raw not in SUPPORTED_EXAM_EXPORT_FORMATS:
                return {
                    "ok": False,
                    "errorCode": "UNSUPPORTED_EXPORT_FORMAT",
                    "message": f"Định dạng xuất đề '{fmt_raw}' không được hỗ trợ (chỉ hỗ trợ {', '.join(SUPPORTED_EXAM_EXPORT_FORMATS)}).",
                    "missing": ["format"],
                }
            has_exam_ref = bool(str(p.get("examId") or p.get("exam_id") or p.get("examTitle") or "").strip())
            step3_cnt = int(parse_bounded_int(snap.get("step3QuestionsCount"), 0, min_val=0, clamp=True)[0] or 0)
            step4_cnt = int(parse_bounded_int(snap.get("step4QuestionsCount"), 0, min_val=0, clamp=True)[0] or 0)
            if not has_earlier_exam_gen and not has_exam_ref and step3_cnt == 0 and step4_cnt == 0 and int(exams.get("count") or 0) == 0:
                return {
                    "ok": False,
                    "errorCode": "NO_QUESTIONS_IN_REVIEW",
                    "message": "Hiện chưa có câu hỏi trong phiên duyệt Bước 3/Bước 4 và chưa có đề thi nào được lưu để xuất.",
                    "missing": ["examId"],
                }

        elif tname in (
            "qgroup.setMute",
            "qgroup.chatManage",
            "qgroup.group",
            "qgroup.friend",
            "qgroup.sendMessage",
            "qgroup.findContacts",
            "qgroup.membership",
            "studyGroup.list",
            "studyGroup.manage",
            "doc.manage",
            "billing.read",
            "forum.managePost",
            "account.manage",
            "payment.manage",
        ):
            act_low = str(p.get("action") or "").strip().lower()
            is_public_plans_read = (
                (tname == "payment.manage" and act_low == "list_plans")
                or (tname == "billing.read" and act_low in ("list_plans", "plans"))
                or (tname == "studyGroup.list" and str(p.get("scope") or "").strip().lower() == "public")
                or (tname == "doc.manage" and act_low in ("preview", "inspect", ""))
            )
            if not is_public_plans_read and (not user_id or user_id == "guest-copilot") and not user_email:
                return {
                    "ok": False,
                    "errorCode": "UNAUTHENTICATED",
                    "message": "Cần đăng nhập tài khoản giảng viên để thực hiện thao tác này.",
                    "missing": ["auth"],
                }

            if tname in ("qgroup.setMute", "qgroup.chatManage"):
                act = str(p.get("action") or "").strip().lower()
                is_mute_or_pin = tname == "qgroup.setMute" or act in ("mute", "pin")
                has_target = bool(
                    has_earlier_qgroup_lookup
                    or str(p.get("targetId") or p.get("groupId") or p.get("targetName") or p.get("query") or "").strip()
                )
                if not has_target:
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Chưa xác định tên nhóm hoặc người bạn Q-Group cần thao tác.",
                        "missing": ["targetName"],
                    }
                if is_mute_or_pin:
                    if act == "pin" or (tname == "qgroup.setMute" and p.get("pinned") is not None):
                        if p.get("pinned") is None:
                            return {
                                "ok": False,
                                "errorCode": "MISSING_REQUIRED_PARAM",
                                "message": "Cần xác định rõ trạng thái `pinned` (ghim hay bỏ ghim hội thoại).",
                                "missing": ["pinned"],
                            }
                    elif p.get("muted") is None:
                        return {
                            "ok": False,
                            "errorCode": "MISSING_REQUIRED_PARAM",
                            "message": "Cần xác định rõ trạng thái `muted` (tắt hay bật thông báo), không tự động đảo trạng thái mù.",
                            "missing": ["muted"],
                        }

            elif tname == "qgroup.sendMessage":
                scope = str(p.get("scope") or "").strip().lower()
                has_target = bool(
                    has_earlier_qgroup_lookup
                    or scope in ("all", "all_friends", "all_groups")
                    or str(p.get("targetId") or p.get("groupId") or p.get("targetName") or p.get("query") or "").strip()
                )
                if not has_target:
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Chưa rõ người nhận hoặc nhóm Q-Group cần nhắn tin/chia sẻ.",
                        "missing": ["targetName"],
                    }
                has_content = bool(
                    str(
                        p.get("message") or p.get("content") or p.get("text")
                        or p.get("examId") or p.get("examTitle") or p.get("documentId") or ""
                    ).strip()
                    or p.get("attachment")
                    or p.get("attachments")
                )
                if not has_content:
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Chưa có nội dung tin nhắn hoặc đề thi cần gửi qua Q-Group.",
                        "missing": ["message"],
                    }

            elif tname == "studyGroup.manage":
                gid_arg = str(p.get("groupId") or p.get("group_id") or p.get("id") or "").strip()
                msg_str = str(user_message or "")
                qg_refs = re.findall(r"\b(?:qg|dm)-[a-z0-9_-]+\b", msg_str, re.IGNORECASE)
                gid_explicitly_named = bool(gid_arg) and gid_arg.lower() in msg_str.lower()
                if gid_arg.lower().startswith(("qg-", "dm-")) or (
                    qg_refs and not gid_explicitly_named and (not gid_arg or gid_arg.lower().startswith(("sg-", "sgrp-")))
                ):
                    return {
                        "ok": False,
                        "errorCode": "USE_QGROUP_TOOL_FOR_QG",
                        "message": "Đây là nhóm chat Q-Group, không phải lớp học tập sinh viên. Em cần xử lý ở phần Q-Group thay vì lớp học tập ạ.",
                        "missing": ["groupId"],
                    }

            elif tname == "forum.managePost":
                op = str(p.get("operation") or p.get("action") or p.get("op") or "").strip().lower()
                if op not in ("create", "edit", "delete", "like", "comment", "share", "delete_comment", "edit_comment", "bookmark"):
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Thao tác Diễn đàn không hợp lệ (chỉ hỗ trợ create/edit/delete/like/comment/share/delete_comment/edit_comment/bookmark).",
                        "missing": ["operation"],
                    }
                if op != "create" and not (
                    has_earlier_forum_lookup
                    or str(p.get("postId") or p.get("query") or p.get("title") or "").strip()
                ):
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Chưa rõ bài viết Diễn đàn nào cần thao tác.",
                        "missing": ["postId"],
                    }
                if op == "share" and not (
                    has_earlier_qgroup_lookup
                    or str(p.get("targetId") or p.get("targetName") or "").strip()
                ):
                    return {
                        "ok": False,
                        "errorCode": "MISSING_REQUIRED_PARAM",
                        "message": "Chưa rõ nhóm hoặc người nhận Q-Group cần chia sẻ bài viết tới.",
                        "missing": ["targetId"],
                    }

    return {"ok": True, "errorCode": "", "message": "", "missing": []}
