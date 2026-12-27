# -*- coding: utf-8 -*-
"""Dataclass and helper builders for UnifiedStateSnapshot."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import httpx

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

logger = logging.getLogger(__name__)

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
