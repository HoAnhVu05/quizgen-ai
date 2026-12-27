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


from .state_snapshot_helpers import (
    UnifiedStateSnapshot,
    _build_internal_headers,
    _extract_ui_fields,
    _fallback_local_documents_summary,
    _fallback_local_exams_summary,
    _fallback_local_qgroup_summary,
    _fetch_http_json,
    _lookup_quota_summary,
    _normalize_quota_dict,
    _safe_int,
)
from .state_snapshot_preconditions import (
    _seed_known_step_flags,
    check_plan_preconditions,
)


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
