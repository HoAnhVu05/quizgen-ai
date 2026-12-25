# -*- coding: utf-8 -*-
"""
QuizGen AI — Layer 2 Adversarial State-Matrix Fuzz Suite (Zero LLM calls, Zero DB mutations).
Exercises:
  1. docs_exec.py
  2. exam_exec.py
  3. social_exec.py
  4. support_exec.py & ui_whitelist.py
  5. account_exec.py
  6. plan_executor.py & state_snapshot.py
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import sys
import tempfile
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_DIR = REPO_ROOT / "services" / "ai-service"
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.quanta_v3.executors import common as v3_common
from src.quanta_v3.executors import docs_exec, exam_exec, exam_helpers, social_exec, social_helpers, support_exec, account_exec
from src.quanta_v3 import plan_executor as pe_mod
from src.quanta_v3 import state_snapshot as ss_mod
from src.quanta_v3 import tools_catalog as tc_mod
from src.quanta_v3 import ui_whitelist as ui_wl


# ---------------------------------------------------------------------
# Synthetic Hostile State Fixtures (Read-Only In-Memory Backing Store)
# ---------------------------------------------------------------------

SYNTH_USERS = [
    {
        "id": "usr-lec-001",
        "email": "gv1@uth.edu.vn",
        "full_name": "Nguyễn Minh Tân",
        "academic_title": "TS.",
        "faculty": "CNTT",
        "department": "KTPM",
        "university": "UTH",
        "role": "lecturer",
        "plan_tier": "PRO_MONTH",
        "plan_expires_at": "2027-01-01",
    },
    {
        "id": "usr-lec-002",
        "email": "tan.tran@uth.edu.vn",
        "full_name": "Trần Văn Tân",
        "academic_title": "ThS.",
        "faculty": "CNTT",
        "department": "HTTT",
        "university": "UTH",
        "role": "lecturer",
        "plan_tier": "FREE",
        "plan_expires_at": None,
    },
    {
        "id": "usr-lec-003",
        "email": "minhanh.le@uth.edu.vn",
        "full_name": "Lê Minh Anh",
        "academic_title": "ThS.",
        "faculty": "Kinh tế",
        "department": "QTKD",
        "university": "UTH",
        "role": "lecturer",
        "plan_tier": "FREE",
        "plan_expires_at": None,
    },
    {
        "id": "usr-lec-004",
        "email": "minhanh.pham@uth.edu.vn",
        "full_name": "Phạm Minh Anh",
        "academic_title": "TS.",
        "faculty": "Kinh tế",
        "department": "Tài chính",
        "university": "UTH",
        "role": "lecturer",
        "plan_tier": "FREE",
        "plan_expires_at": None,
    },
    {
        "id": "usr-lec-005",
        "email": "stranger@uth.edu.vn",
        "full_name": "Hoàng Người Lạ",
        "academic_title": "GV.",
        "faculty": "Cơ khí",
        "department": "Cơ điện tử",
        "university": "UTH",
        "role": "lecturer",
        "plan_tier": "FREE",
        "plan_expires_at": None,
    },
    {
        "id": "usr-stu-001",
        "email": "sv1@uth.edu.vn",
        "full_name": "Sinh Viên Một",
        "academic_title": "",
        "faculty": "CNTT",
        "department": "KTPM",
        "university": "UTH",
        "role": "student",
        "plan_tier": "FREE",
        "plan_expires_at": None,
    },
]

SYNTH_DOCS = [
    {
        "id": "doc-own-chem",
        "user_id": "usr-lec-001",
        "name": "Giáo trình Hóa học Đại cương HH2-1.pdf",
        "subject": "Hóa học",
        "total_pages": 120,
        "chapters_count": 3,
        "status": "ready",
        "progress": 100,
        "is_shared": 0,
        "author_name": "Nguyễn Minh Tân",
    },
    {
        "id": "doc-shared-hcm",
        "user_id": "usr-lec-002",
        "name": "Giáo trình Tư tưởng Hồ Chí Minh.pdf",
        "subject": "Chính trị",
        "total_pages": 210,
        "chapters_count": 6,
        "status": "ready",
        "progress": 100,
        "is_shared": 1,
        "author_name": "Trần Văn Tân",
    },
    {
        "id": "doc-private-other",
        "user_id": "usr-lec-002",
        "name": "Đề cương Bảo mật Nội bộ.pdf",
        "subject": "An toàn thông tin",
        "total_pages": 50,
        "chapters_count": 2,
        "status": "ready",
        "progress": 100,
        "is_shared": 0,
        "author_name": "Trần Văn Tân",
    },
    {
        "id": "doc-own-ai",
        "user_id": "usr-lec-001",
        "name": "Trí tuệ nhân tạo nâng cao.pdf",
        "subject": "Trí tuệ nhân tạo",
        "total_pages": 80,
        "chapters_count": 2,
        "status": "ready",
        "progress": 100,
        "is_shared": 0,
        "author_name": "Nguyễn Minh Tân",
    },
]

SYNTH_CHAPTERS = [
    {"document_id": "doc-own-chem", "chapter_index": 1, "title": "Chương 1: Cấu tạo nguyên tử", "page_start": 1, "page_end": 30},
    {"document_id": "doc-shared-hcm", "chapter_index": 1, "title": "Chương 1: Khái niệm, đối tượng và phương pháp nghiên cứu", "page_start": 1, "page_end": 25},
    {"document_id": "doc-private-other", "chapter_index": 1, "title": "Chương 1: Bí mật mật mã lượng tử", "page_start": 1, "page_end": 20},
]

SYNTH_CHUNKS = [
    {"document_id": "doc-own-chem", "page_number": 1, "chapter": "Chương 1: Cấu tạo nguyên tử", "text_snippet": "Nguyên tử gồm hạt nhân mang điện tích dương và vỏ electron.", "content": "Nguyên tử gồm hạt nhân mang điện tích dương và vỏ electron."},
    {"document_id": "doc-own-chem", "page_number": 2, "chapter": "Chương 1: Cấu tạo nguyên tử", "text_snippet": "Liên kết cộng hóa trị hình thành do dùng chung cặp electron.", "content": "Liên kết cộng hóa trị hình thành do dùng chung cặp electron."},
    {"document_id": "doc-shared-hcm", "page_number": 5, "chapter": "Chương 1", "text_snippet": "Tư tưởng Hồ Chí Minh là hệ thống quan điểm toàn diện và sâu sắc về cách mạng Việt Nam.", "content": "Tư tưởng Hồ Chí Minh là hệ thống quan điểm toàn diện và sâu sắc về cách mạng Việt Nam."},
    {"document_id": "doc-private-other", "page_number": 1, "chapter": "Chương 1", "text_snippet": "Khóa bí mật AES-256 chỉ thuộc sở hữu nội bộ của Trần Văn Tân.", "content": "Khóa bí mật AES-256 chỉ thuộc sở hữu nội bộ của Trần Văn Tân."},
]

SYNTH_EXAMS = [
    {
        "id": "exam-lec1-001",
        "user_id": "usr-lec-001",
        "title": "Đề thi Hóa học Giữa kỳ",
        "subject": "Hóa học",
        "faculty": "CNTT",
        "university": "UTH",
        "duration_minutes": 60,
        "format": "docx",
        "exam_codes": ["101"],
        "selected_question_ids": ["q-1"],
        "questions_snapshot": json.dumps([
            {
                "id": "q-1",
                "question": "Hạt nào mang điện tích dương?",
                "options": [{"id": "A", "label": "A", "text": "Proton"}, {"id": "B", "label": "B", "text": "Electron"}],
                "correctAnswerId": "A",
            }
        ]),
        "created_at": "2026-01-01T00:00:00Z",
    },
    {
        "id": "exam-other-002",
        "user_id": "usr-lec-002",
        "title": "Đề thi Bảo mật của GV2",
        "subject": "An toàn thông tin",
        "faculty": "CNTT",
        "university": "UTH",
        "duration_minutes": 45,
        "format": "pdf",
        "exam_codes": ["201"],
        "selected_question_ids": ["q-2"],
        "questions_snapshot": json.dumps([{"id": "q-2", "question": "AES là gì?", "options": ["A. Đối xứng", "B. Bất đối xứng"], "correctAnswerId": "A"}]),
        "created_at": "2026-01-02T00:00:00Z",
    },
]

SYNTH_QGROUPS = [
    {
        "id": "dm-lec1-tan",
        "isDirect": True,
        "type": "direct",
        "ownerEmail": "gv1@uth.edu.vn",
        "directPartnerEmail": "tan.tran@uth.edu.vn",
        "directPartnerName": "Trần Văn Tân",
        "members": ["gv1@uth.edu.vn", "tan.tran@uth.edu.vn"],
        "updatedAt": 200,
    },
    {
        "id": "dm-lec1-ma1",
        "isDirect": True,
        "type": "direct",
        "ownerEmail": "gv1@uth.edu.vn",
        "directPartnerEmail": "minhanh.le@uth.edu.vn",
        "directPartnerName": "Lê Minh Anh",
        "members": ["gv1@uth.edu.vn", "minhanh.le@uth.edu.vn"],
        "updatedAt": 150,
    },
    {
        "id": "dm-lec1-ma2",
        "isDirect": True,
        "type": "direct",
        "ownerEmail": "gv1@uth.edu.vn",
        "directPartnerEmail": "minhanh.pham@uth.edu.vn",
        "directPartnerName": "Phạm Minh Anh",
        "members": ["gv1@uth.edu.vn", "minhanh.pham@uth.edu.vn"],
        "updatedAt": 140,
    },
    {
        "id": "sgrp-member-01",
        "isDirect": False,
        "type": "group",
        "name": "Nhóm Bộ môn KTPM",
        "ownerEmail": "gv1@uth.edu.vn",
        "members": ["gv1@uth.edu.vn", "tan.tran@uth.edu.vn"],
    },
    {
        "id": "sgrp-nonmember-99",
        "isDirect": False,
        "type": "group",
        "name": "Nhóm Bí mật Cơ khí",
        "ownerEmail": "stranger@uth.edu.vn",
        "members": ["stranger@uth.edu.vn"],
    },
]

SYNTH_FRIEND_REQS = [
    {
        "id": "fr-out-1",
        "senderEmail": "gv1@uth.edu.vn",
        "targetEmail": "out_pending@uth.edu.vn",
        "status": "pending",
    },
    {
        "id": "fr-in-1",
        "senderEmail": "in_pending@uth.edu.vn",
        "targetEmail": "gv1@uth.edu.vn",
        "status": "pending",
    },
]

SYNTH_FORUM_POSTS = [
    {
        "id": "post-own-1",
        "title": "Chia sẻ đề cương Hóa học",
        "content": "<!--FORUM_META:{\"title\":\"Chia sẻ đề cương Hóa học\"}-->\nNội dung bài viết của GV1",
        "authorName": "Nguyễn Minh Tân",
        "authorEmail": "gv1@uth.edu.vn",
        "likes": 3,
        "createdAt": "2026-02-01T10:00:00Z",
        "comments": [
            {"id": "cmt-own-1", "authorName": "Nguyễn Minh Tân", "authorEmail": "gv1@uth.edu.vn", "content": "Bình luận của chính mình"},
            {"id": "cmt-other-1", "authorName": "Trần Văn Tân", "authorEmail": "tan.tran@uth.edu.vn", "content": "Bình luận của người khác"},
        ],
    },
    {
        "id": "post-other-2",
        "title": "Kinh nghiệm ra đề CNTT",
        "content": "Bài viết của GV2 không được sửa xóa",
        "authorName": "Trần Văn Tân",
        "authorEmail": "tan.tran@uth.edu.vn",
        "likes": 5,
        "createdAt": "2026-02-02T10:00:00Z",
        "comments": [
            {"id": "cmt-other-2", "authorName": "Trần Văn Tân", "authorEmail": "tan.tran@uth.edu.vn", "content": "Comment GV2"},
        ],
    },
    {
        "id": "post-no-email-3",
        "title": "Bài viết thiếu authorEmail",
        "content": "Bài viết legacy không có authorEmail nhưng thuộc usr-lec-002",
        "authorName": "Trần Văn Tân",
        "authorId": "usr-lec-002",
        "authorEmail": "",
        "likes": 0,
        "createdAt": "2026-02-03T10:00:00Z",
        "comments": [],
    },
]

SYNTH_PLANS = [
    {"id": "plan_free", "code": "FREE", "name": "Miễn phí", "price_vnd": 0, "duration_days": 30, "is_active": 1},
    {"id": "plan_pro_monthly", "code": "PRO_MONTH", "name": "Pro Tháng", "price_vnd": 99000, "duration_days": 30, "is_active": 1},
    {"id": "plan_pro_yearly", "code": "PRO_YEAR", "name": "Pro Năm", "price_vnd": 990000, "duration_days": 365, "is_active": 1},
]


def _mock_db_query(db_path: str, sql: str, params: tuple = (), search_path: str = "") -> List[Dict[str, Any]]:
    s = " ".join(sql.split()).lower()
    if "from users" in s:
        if "where" in s and params:
            cands = {str(p).lower() for p in params if p}
            return [u for u in SYNTH_USERS if u["id"].lower() in cands or u["email"].lower() in cands][:1]
        return list(SYNTH_USERS)
    if "from documents" in s:
        if "where id = ?" in s and params:
            did = str(params[0])
            return [d for d in SYNTH_DOCS if d["id"] == did]
        if "where id in" in s and params:
            ids = {str(p) for p in params}
            return [d for d in SYNTH_DOCS if d["id"] in ids]
        return list(SYNTH_DOCS)
    if "from document_chapters" in s:
        if "where document_id = ?" in s and params:
            return [c for c in SYNTH_CHAPTERS if c["document_id"] == str(params[0])]
        return list(SYNTH_CHAPTERS)
    if "from document_chunks" in s:
        # Simulate SQL LIKE behavior (including % and _ wildcard trap!)
        out = []
        for ch in SYNTH_CHUNKS:
            if "where document_id = ?" in s and params:
                if ch["document_id"] != str(params[0]):
                    continue
                if "between ? and ?" in s and len(params) >= 3:
                    p1, p2 = int(params[1]), int(params[2])
                    if not (p1 <= ch["page_number"] <= p2):
                        continue
                if "lower(chapter) like ?" in s and len(params) >= 2:
                    pat = str(params[1]).strip("%").lower()
                    if pat not in ch["chapter"].lower():
                        continue
                out.append({**ch, "documentId": ch["document_id"], "pageNumber": ch["page_number"], "textSnippet": ch["text_snippet"]})
            elif "where document_id in" in s and params:
                # extract doc_ids vs like params
                like_vals = [str(p) for p in params if str(p).startswith("%")]
                doc_vals = {str(p) for p in params if not str(p).startswith("%")}
                if doc_vals and ch["document_id"] not in doc_vals:
                    continue
                if like_vals:
                    # SQL LIKE: '%' matches anything!
                    matched_all = True
                    for lv in like_vals:
                        core = lv.strip("%")
                        if core == "":
                            continue  # '%' or '%%' matches everything in SQL LIKE!
                        if core not in ch["text_snippet"].lower():
                            matched_all = False
                    if not matched_all:
                        continue
                out.append(dict(ch))
            else:
                like_vals = [str(p).strip("%").lower() for p in params if str(p).startswith("%")]
                for ch in [ch]:
                    if like_vals and not any(lv in ch["text_snippet"].lower() for lv in like_vals if lv):
                        continue
                    doc_row = next((d for d in SYNTH_DOCS if d["id"] == ch["document_id"]), {})
                    out.append({
                        "documentId": ch["document_id"],
                        "documentName": doc_row.get("name", ""),
                        "user_id": doc_row.get("user_id", ""),
                        "is_shared": doc_row.get("is_shared", 0),
                        "pageNumber": ch["page_number"],
                        "chapter": ch["chapter"],
                        "textSnippet": ch["text_snippet"],
                    })
        return out
    if "from exams" in s:
        res = list(SYNTH_EXAMS)
        if "where id = ?" in s and params:
            eid = str(params[0])
            res = [e for e in res if e["id"] == eid]
            if "lower(user_id) in" in s and len(params) > 1:
                low_params = {str(p).lower() for p in params[1:]}
                res = [e for e in res if e["user_id"].lower() in low_params]
        else:
            if "lower(user_id) in" in s and params:
                low_params = {str(p).lower() for p in params}
                res = [e for e in res if e["user_id"].lower() in low_params]
            if "and id = ?" in s and params:
                eid = str(params[-1])
                res = [e for e in res if e["id"] == eid]
        return res
    if "from plans" in s:
        return list(SYNTH_PLANS)
    if "from user_workspace_syncs" in s:
        return []
    if "from copilot_messages" in s:
        return []
    if "from generation_jobs" in s:
        return []
    if "from admin_configs" in s:
        return []
    if "from support_tickets" in s:
        return []
    if "from orders" in s:
        return []
    if "from subscriptions" in s:
        return []
    if "from user_quotas" in s:
        return []
    return []


def _mock_social_store(path: str) -> List[Dict[str, Any]]:
    p = str(path).lower()
    if "qgroups.json" in p:
        return list(SYNTH_QGROUPS)
    if "friend_requests.json" in p:
        return list(SYNTH_FRIEND_REQS)
    if "forum_posts.json" in p:
        return list(SYNTH_FORUM_POSTS)
    return []


async def _mock_http_get_json(url: str, headers=None, params=None, timeout=2.0):
    if "/plans" in url:
        return {"plans": SYNTH_PLANS}
    if "/qgroups" in url and "/invitations" not in url:
        return list(SYNTH_QGROUPS)
    if "/friend-requests" in url:
        return list(SYNTH_FRIEND_REQS)
    if "/qgroups/invitations" in url:
        return []
    if "/forum/posts" in url:
        return list(SYNTH_FORUM_POSTS)
    return None


async def _mock_http_post_json(url: str, headers=None, json_body=None, timeout=6.0):
    return None


async def _mock_http_patch_json(url: str, headers=None, json_body=None, timeout=6.0):
    return None


async def _mock_http_json_with_status(method: str, url: str, *, headers=None, params=None, json_body=None, timeout=6.0):
    if "/vouchers/validate" in url:
        code = str((json_body or {}).get("code") or "").upper()
        if code == "EXPIRED50":
            return {"ok": False, "status_code": 400, "data": {"detail": "Mã đã hết hạn"}, "error": "HTTP_400:Mã đã hết hạn"}
        if code == "SOFT_FALSE":
            return {"ok": True, "status_code": 200, "data": {"valid": False, "message": "Không hợp lệ"}, "error": ""}
        if code == "SAVE20":
            return {"ok": True, "status_code": 200, "data": {"valid": True, "code": "SAVE20", "discount_percent": 20}, "error": ""}
        return {"ok": False, "status_code": 404, "data": {"detail": "Không tồn tại"}, "error": "HTTP_404:Không tồn tại"}
    if "/orders/create" in url:
        pid = str((json_body or {}).get("plan_id") or "")
        return {
            "ok": True,
            "status_code": 200,
            "data": {"order_id": f"ord_mock_{pid}", "plan_id": pid, "qr_url": "https://qr.mock/pay", "amount_vnd": 0 if "free" in pid else 99000},
            "error": "",
        }
    if "/profile" in url and method.upper() == "PUT":
        return {"ok": True, "status_code": 200, "data": {"id": "usr-lec-001", **(json_body or {})}, "error": ""}
    if "/me" in url:
        return {"ok": True, "status_code": 200, "data": SYNTH_USERS[0], "error": ""}
    if "/preferences" in url:
        return {"ok": True, "status_code": 200, "data": {"showParticles": True}, "error": ""}
    return {"ok": False, "status_code": 503, "data": None, "error": "SERVICE_UNAVAILABLE:mock"}


async def _mock_sync_prefs(ctx, updates, timeout=2.5):
    return {"ok": True, **updates}


# ---------------------------------------------------------------------
# Fuzz Runner Framework
# ---------------------------------------------------------------------

@dataclass
class FuzzResult:
    case_id: str
    domain: str
    title: str
    passed: bool
    status: str  # PASS | BUG | CRASH
    detail: str


RESULTS: List[FuzzResult] = []
CTX_LEC1 = {"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn", "userRole": "lecturer", "currentScreen": "dashboard"}
CTX_LEC2 = {"userId": "usr-lec-002", "userEmail": "tan.tran@uth.edu.vn", "userRole": "lecturer", "currentScreen": "dashboard"}
CTX_STU1 = {"userId": "usr-stu-001", "userEmail": "sv1@uth.edu.vn", "userRole": "student", "currentScreen": "student_portal"}
CTX_GUEST = {"userId": "guest-copilot", "userEmail": "", "userRole": "lecturer", "currentScreen": "dashboard"}


async def run_case(
    case_id: str,
    domain: str,
    title: str,
    fn: Callable[[], Coroutine[Any, Any, Any]] | Callable[[], Any],
    check: Callable[[Any], Optional[str]],
) -> None:
    try:
        out = fn()
        if inspect.isawaitable(out):
            out = await out
        err = check(out)
        if err:
            RESULTS.append(FuzzResult(case_id, domain, title, False, "BUG", err))
        else:
            RESULTS.append(FuzzResult(case_id, domain, title, True, "PASS", "OK"))
    except Exception as exc:
        tb = traceback.format_exc().splitlines()[-3:]
        RESULTS.append(FuzzResult(case_id, domain, title, False, "CRASH", f"{type(exc).__name__}: {exc} | {' // '.join(tb)}"))


def expect_error(out: Dict[str, Any], allowed_codes: Optional[set[str]] = None) -> Optional[str]:
    if not isinstance(out, dict):
        return f"Expected dict, got {type(out).__name__}"
    if out.get("ok") is True:
        return f"Expected ok=False, got ok=True: {json.dumps(out, ensure_ascii=False)[:220]}"
    if allowed_codes:
        err = str(out.get("error") or "")
        if not any(err.startswith(c) or err == c for c in allowed_codes):
            return f"Expected error in {allowed_codes}, got error={err!r}"
    return None


def expect_ok(out: Dict[str, Any]) -> Optional[str]:
    if not isinstance(out, dict):
        return f"Expected dict, got {type(out).__name__}"
    if out.get("ok") is not True:
        return f"Expected ok=True, got ok=False error={out.get('error')!r} extra={str(out)[:220]}"
    return None


async def run_adversarial_matrix() -> List[FuzzResult]:
    RESULTS.clear()
    tmp_db = Path(tempfile.gettempdir()) / "quanta_v3_fuzz_sessions_test.db"
    if tmp_db.exists():
        tmp_db.unlink()

    patches = [
        patch.object(v3_common, "db_query", _mock_db_query),
        patch.object(docs_exec, "db_query", _mock_db_query),
        patch.object(exam_exec, "db_query", _mock_db_query),
        patch.object(exam_helpers, "db_query", _mock_db_query),
        patch.object(social_helpers, "db_query", _mock_db_query),
        patch.object(support_exec, "db_query", _mock_db_query),
        patch.object(account_exec, "db_query", _mock_db_query),
        patch.object(ss_mod, "db_query", _mock_db_query),

        patch.object(v3_common, "has_backing_store", lambda _p: True),
        patch.object(docs_exec, "has_backing_store", lambda _p: True),
        patch.object(exam_exec, "has_backing_store", lambda _p: True),
        patch.object(exam_helpers, "has_backing_store", lambda _p: True),
        patch.object(social_exec, "has_backing_store", lambda _p: True),
        patch.object(social_helpers, "has_backing_store", lambda _p: True),
        patch.object(support_exec, "has_backing_store", lambda _p: True),
        patch.object(account_exec, "has_backing_store", lambda _p: True),

        patch.object(v3_common, "http_get_json", _mock_http_get_json),
        patch.object(docs_exec, "http_get_json", _mock_http_get_json),
        patch.object(exam_exec, "http_get_json", _mock_http_get_json),
        patch.object(social_helpers, "http_get_json", _mock_http_get_json),
        patch.object(support_exec, "http_get_json", _mock_http_get_json),
        patch.object(account_exec, "http_get_json", _mock_http_get_json),

        patch.object(docs_exec, "http_post_json", _mock_http_post_json),
        patch.object(social_exec, "http_patch_json", _mock_http_patch_json),
        patch.object(support_exec, "http_patch_json", _mock_http_patch_json),
        patch.object(account_exec, "http_json_with_status", _mock_http_json_with_status),

        patch.object(social_exec, "sync_auth_preferences", _mock_sync_prefs),
        patch.object(support_exec, "sync_auth_preferences", _mock_sync_prefs),
        patch.object(account_exec, "sync_auth_preferences", _mock_sync_prefs),

        patch.object(social_helpers, "read_social_store_sync", _mock_social_store),
        patch.object(ss_mod, "read_social_store_sync", _mock_social_store),
        patch.object(docs_exec, "async_query_system_knowledge", lambda **kw: asyncio.sleep(0, result={"contexts": []})),
        patch.object(ui_wl, "query_system_knowledge_sync", lambda *a, **kw: {"contexts": []}),
        patch.object(support_exec, "run_external_web_search", lambda **kw: asyncio.sleep(0, result={"results": [{"title": "Mock", "url": "https://example.com"}]})),
        patch.object(exam_exec, "save_questions_docx_file", lambda title, qs: {"fileName": "mock.docx", "downloadUrl": "/mock.docx", "questionCount": len(qs)}),
    ]

    for p in patches:
        p.start()

    try:
        # =====================================================================
        # 1. DOCS_EXEC FUZZ MATRIX
        # =====================================================================
        await run_case(
            "DOC-01", "docs_exec", "doc.list excludes unshared docs owned by other user",
            lambda: docs_exec.exec_doc_list({"keyword": "", "include_shared": True}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and all(d["id"] != "doc-private-other" for d in o["items"]) and any(d["id"] == "doc-shared-hcm" for d in o["items"])) else f"Leaked private doc or missed shared doc: {o}",
        )
        await run_case(
            "DOC-02", "docs_exec", "doc.list no-accent Vietnamese query 'tu tuong ho chi minh'",
            lambda: docs_exec.exec_doc_list({"keyword": "tu tuong ho chi minh"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and len(o["items"]) >= 1 and o["items"][0]["id"] == "doc-shared-hcm") else f"Failed no-accent lookup: {o}",
        )
        await run_case(
            "DOC-03", "docs_exec", "doc.list acronym 'HCM' matches 'Hồ Chí Minh'",
            lambda: docs_exec.exec_doc_list({"keyword": "HCM"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and any(d["id"] == "doc-shared-hcm" for d in o["items"])) else f"Acronym HCM failed: {o}",
        )
        await run_case(
            "DOC-04", "docs_exec", "doc.list 4-letter acronym 'TTNT' matches 'Trí tuệ nhân tạo'",
            lambda: docs_exec.exec_doc_list({"keyword": "TTNT"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and any(d["id"] == "doc-own-ai" for d in o["items"])) else f"4-letter acronym TTNT failed: {o}",
        )
        await run_case(
            "DOC-04B", "docs_exec", "doc.list acronym 'LLCT' matches 'Hồ Chí Minh' / 'TTNT' matches 'Trí tuệ nhân tạo'",
            lambda: docs_exec.exec_doc_list({"keyword": "ttnt"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and any(d["id"] == "doc-own-ai" for d in o["items"])) else f"Acronym ttnt failed: {o}",
        )
        await run_case(
            "DOC-05", "docs_exec", "doc.list SQL wildcard '%' / '%%%%' must NOT match unrelated docs via SQL LIKE",
            lambda: docs_exec.exec_doc_list({"keyword": "%%%%"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and len(o["items"]) == 0) else f"SQL wildcard '%%%%' falsely matched {len(o.get('items', []))} docs via {o.get('matchSource')}!",
        )
        await run_case(
            "DOC-06", "docs_exec", "doc.list SQL special chars \"'_%\" must not crash",
            lambda: docs_exec.exec_doc_list({"keyword": "test'_%\"\\"}, CTX_LEC1, ""),
            expect_ok,
        )
        await run_case(
            "DOC-07", "docs_exec", "doc.readPages missing document_id",
            lambda: docs_exec.exec_doc_read_pages({"document_id": ""}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_DOCUMENT_ID"}),
        )
        await run_case(
            "DOC-08", "docs_exec", "doc.readPages nonexistent document_id",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-does-not-exist"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"DOCUMENT_NOT_FOUND"}),
        )
        await run_case(
            "DOC-09", "docs_exec", "doc.readPages unshared doc owned by other user -> DOCUMENT_PERMISSION_DENIED",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-private-other"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"DOCUMENT_PERMISSION_DENIED"}),
        )
        await run_case(
            "DOC-10", "docs_exec", "doc.readPages start_page > total_pages & end_page < start_page -> INVALID_PAGE_RANGE",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-own-chem", "start_page": 9999, "end_page": 2}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_PAGE_RANGE"}),
        )
        await run_case(
            "DOC-11", "docs_exec", "doc.readPages negative start_page=-5, end_page=-10 -> INVALID_PAGE_RANGE",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-own-chem", "start_page": -5, "end_page": -10}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_PAGE_RANGE"}),
        )
        await run_case(
            "DOC-12", "docs_exec", "doc.readPages invalid string start_page='abc' must return clean error instead of ValueError crash",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-own-chem", "start_page": "abc"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "DOC-13", "docs_exec", "doc.readPages float string start_page='2.5' must not crash with ValueError",
            lambda: docs_exec.exec_doc_read_pages({"document_id": "doc-own-chem", "start_page": "2.5"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "DOC-14", "docs_exec", "doc.searchRag on unshared doc owned by other user -> DOCUMENT_PERMISSION_DENIED",
            lambda: docs_exec.exec_doc_search_rag({"query": "AES-256", "document_id": "doc-private-other"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"DOCUMENT_PERMISSION_DENIED"}),
        )
        await run_case(
            "DOC-15", "docs_exec", "doc.searchRag top_k='abc' must not crash with ValueError",
            lambda: docs_exec.exec_doc_search_rag({"query": "nguyên tử", "top_k": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "DOC-16", "docs_exec", "doc.searchRag SQL fallback with empty chunks / unknown query",
            lambda: docs_exec.exec_doc_search_rag({"query": "lượng tử phi tuyến xyzzy"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and o.get("items") == []) else f"Unexpected result: {o}",
        )

        # =====================================================================
        # 2. EXAM_EXEC FUZZ MATRIX
        # =====================================================================
        await run_case(
            "EXM-01", "exam_exec", "exam.list limit='abc' must not crash with ValueError",
            lambda: exam_exec.exec_exam_list({"limit": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-02", "exam_exec", "exam.list inspect exam owned by another user -> EXAM_NOT_FOUND",
            lambda: exam_exec.exec_exam_list({"exam_id": "exam-other-002", "include_questions": True}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"EXAM_NOT_FOUND"}),
        )
        await run_case(
            "EXM-03", "exam_exec", "exam.generate questionCount=0 -> INVALID_QUESTION_COUNT",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "questionCount": 0}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-04", "exam_exec", "exam.generate questionCount=-5 -> INVALID_QUESTION_COUNT",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "questionCount": -5}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-05", "exam_exec", "exam.generate questionCount=201 -> INVALID_QUESTION_COUNT",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "questionCount": 201}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-06", "exam_exec", "exam.generate questionCount='10.5' -> INVALID_QUESTION_COUNT",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "questionCount": "10.5"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-07", "exam_exec", "exam.generate mcqCount=150 + essayCount=100 (sum=250 > 200, no questionCount) must reject >200",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "mcqCount": 150, "essayCount": 100}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-08", "exam_exec", "exam.generate negative mcqCount=-5 (no questionCount) must reject",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "mcqCount": -5}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT"}),
        )
        await run_case(
            "EXM-09", "exam_exec", "exam.generate questionCount=10 mismatching mcqCount=15 + essayCount=5 must warn/reject mismatch",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "questionCount": 10, "mcqCount": 15, "essayCount": 5}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_QUESTION_COUNT", "QUESTION_COUNT_MISMATCH"}),
        )
        await run_case(
            "EXM-10", "exam_exec", "exam.generate mode='blueprint' with mcqCount='abc' must not crash",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "mode": "blueprint", "mcqCount": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-11", "exam_exec", "exam.generate activeBookId owned by another user (private) -> DOCUMENT_NOT_FOUND",
            lambda: exam_exec.exec_exam_generate({}, {**CTX_LEC1, "activeBookId": "doc-private-other"}, "tạo 5 câu hỏi"),
            lambda o: expect_error(o, {"DOCUMENT_NOT_FOUND"}),
        )
        await run_case(
            "EXM-12", "exam_exec", "exam.generate topic mismatch (activeBook=Chemistry, topicQuery='Tư tưởng Hồ Chí Minh') switches or blocks",
            lambda: exam_exec.exec_exam_generate({"topicQuery": "Tư tưởng Hồ Chí Minh"}, {**CTX_LEC1, "activeBookId": "doc-own-chem", "activeBookName": "Hóa học"}, "tạo 5 câu hỏi về Tư tưởng Hồ Chí Minh"),
            lambda o: None if (o.get("ok") and o.get("id") == "doc-shared-hcm") else f"Did not reconcile to HCM book: {o}",
        )
        await run_case(
            "EXM-12B", "exam_exec", "exam.generate mode='blueprint' with know='abc' must not crash with ValueError",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "mode": "blueprint", "know": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-12C", "exam_exec", "exam.generate ui_workflow with mcqCount='abc' must not crash with ValueError",
            lambda: exam_exec.exec_exam_generate({"bookId": "doc-own-chem", "mcqCount": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-13", "exam_exec", "exam.generate topic mismatch with NO matching book ('Toán Giải Tích') -> NO_BOOK_MATCHING_TOPIC",
            lambda: exam_exec.exec_exam_generate({"topicQuery": "Toán Giải Tích"}, {**CTX_LEC1, "activeBookId": "doc-own-chem", "activeBookName": "Hóa học"}, "tạo 5 câu Toán Giải Tích"),
            lambda o: expect_error(o, {"NO_BOOK_MATCHING_TOPIC"}),
        )
        await run_case(
            "EXM-14", "exam_exec", "exam.reviewAction approve without questionId/questionIndex -> MISSING_QUESTION_ID",
            lambda: exam_exec.exec_exam_review_action({"reviewAction": "approve"}, {**CTX_LEC1, "step3QuestionsCount": 5}, ""),
            lambda o: expect_error(o, {"MISSING_QUESTION_ID"}),
        )
        await run_case(
            "EXM-15", "exam_exec", "exam.reviewAction out-of-range questionIndex=-1 or 999 (when step3QuestionsCount=5) must reject",
            lambda: exam_exec.exec_exam_review_action({"reviewAction": "approve", "questionIndex": -1}, {**CTX_LEC1, "step3QuestionsCount": 5}, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "EXM-16", "exam_exec", "exam.reviewAction proceed_to_bank with 0 questions -> NO_QUESTIONS_IN_REVIEW",
            lambda: exam_exec.exec_exam_review_action({"reviewAction": "proceed_to_bank"}, {**CTX_LEC1, "step3QuestionsCount": 0, "workspaceQuestions": []}, ""),
            lambda o: expect_error(o, {"NO_QUESTIONS_IN_REVIEW"}),
        )
        await run_case(
            "EXM-17", "exam_exec", "exam.reviewAction step3QuestionsCount='abc' must not crash with ValueError",
            lambda: exam_exec.exec_exam_review_action({"reviewAction": "approve_all"}, {**CTX_LEC1, "step3QuestionsCount": "abc"}, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-18", "exam_exec", "exam.export empty bank + viaUi=True -> NO_QUESTIONS_TO_EXPORT",
            lambda: exam_exec.exec_exam_export({"viaUi": True, "format": "docx"}, {**CTX_LEC1, "step3QuestionsCount": 0, "step4QuestionsCount": 0, "workspaceQuestions": []}, ""),
            lambda o: expect_error(o, {"NO_QUESTIONS_TO_EXPORT"}),
        )
        await run_case(
            "EXM-19", "exam_exec", "exam.export empty bank + viaUi=False -> NO_QUESTIONS_TO_EXPORT",
            lambda: exam_exec.exec_exam_export({"viaUi": False, "format": "docx"}, {**CTX_LEC1, "step3QuestionsCount": 0, "step4QuestionsCount": 0, "workspaceQuestions": []}, ""),
            lambda o: expect_error(o, {"NO_QUESTIONS_TO_EXPORT"}),
        )
        await run_case(
            "EXM-20", "exam_exec", "exam.export unsupported format 'txt' -> UNSUPPORTED_EXPORT_FORMAT",
            lambda: exam_exec.exec_exam_export({"format": "txt"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"UNSUPPORTED_EXPORT_FORMAT"}),
        )
        await run_case(
            "EXM-21", "exam_exec", "exam.export format='bundle' (advertised in tools_catalog.py & plan_executor._detect_export_fmt) must succeed",
            lambda: exam_exec.exec_exam_export({"format": "bundle", "examId": "exam-lec1-001", "viaUi": True}, {**CTX_LEC1, "step4QuestionsCount": 1}, ""),
            expect_ok,
        )
        await run_case(
            "EXM-22", "exam_exec", "exam.export duration='abc' with format='pdf' must return error or safe int, not silently fall back to local DOCX",
            lambda: exam_exec.exec_exam_export({"format": "pdf", "viaUi": False, "duration": "abc"}, {**CTX_LEC1, "workspaceQuestions": [{"question": "Q1?", "options": ["A. 1", "B. 2"], "correctAnswerId": "A"}]}, ""),
            lambda o: None if (not o.get("ok") or o.get("format") == "pdf") else f"Silent exception degraded PDF export to {o.get('format')} ({o.get('source')})!",
        )
        await run_case(
            "EXM-23", "exam_exec", "exam.export viaUi=True step3QuestionsCount='abc' must not crash with ValueError",
            lambda: exam_exec.exec_exam_export({"format": "docx", "viaUi": True}, {**CTX_LEC1, "step3QuestionsCount": "abc"}, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "EXM-24", "exam_exec", "exam.reviewAction proceed_to_bank with empty ctx {} (0 questions) must reject NO_QUESTIONS_IN_REVIEW",
            lambda: exam_exec.exec_exam_review_action({"reviewAction": "proceed_to_bank"}, {}, ""),
            lambda o: expect_error(o, {"NO_QUESTIONS_IN_REVIEW"}),
        )

        # =====================================================================
        # 3. SOCIAL_EXEC FUZZ MATRIX
        # =====================================================================
        await run_case(
            "SOC-01", "social_exec", "qgroup.findContacts ambiguous partial name 'Minh Anh' returns both matches",
            lambda: social_exec.exec_qgroup_find_contacts({"query": "Minh Anh", "kind": "all"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and len(o["items"]) == 2) else f"Expected 2 Minh Anh matches, got {o}",
        )
        await run_case(
            "SOC-02", "social_exec", "qgroup.findContacts kind='lecturers' enforces exact email match (rejects domain/name query, returns exact user with privacy flags)",
            lambda: social_exec.exec_qgroup_find_contacts({"query": "uth.edu.vn", "kind": "lecturers"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"EXACT_EMAIL_REQUIRED"}),
        )
        await run_case(
            "SOC-03", "social_exec", "qgroup.findContacts limit='abc' must not crash with ValueError",
            lambda: social_exec.exec_qgroup_find_contacts({"query": "Tân", "limit": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "SOC-04", "social_exec", "qgroup.sendMessage empty message -> MISSING_MESSAGE_CONTENT",
            lambda: social_exec.exec_qgroup_send_message({"targetId": "dm-lec1-tan", "message": "   "}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_MESSAGE_CONTENT"}),
        )
        await run_case(
            "SOC-05", "social_exec", "qgroup.sendMessage to non-member group sgrp-nonmember-99 / stranger must reject",
            lambda: social_exec.exec_qgroup_send_message({"targetId": "sgrp-nonmember-99", "targetName": "Nhóm Bí mật", "message": "Hello"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"QGROUP_TARGET_NOT_FOUND", "QGROUP_PERMISSION_DENIED", "NOT_A_MEMBER"}),
        )
        await run_case(
            "SOC-06", "social_exec", "qgroup.sendMessage to stranger relationship='none' (usr-lec-005) must reject",
            lambda: social_exec.exec_qgroup_send_message({"targetId": "usr-lec-005", "targetEmail": "stranger@uth.edu.vn", "message": "Hello"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "SOC-06B", "social_exec", "qgroup.sendMessage with groupId/content aliases (from llm_sim.py:347) accepted or rejected?",
            lambda: social_exec.exec_qgroup_send_message({"groupId": "dm-lec1-tan", "content": "Chào thầy"}, CTX_LEC1, ""),
            expect_ok,
        )
        await run_case(
            "SOC-07", "social_exec", "qgroup.setMute missing muted/pinned state -> EXPLICIT_MUTE_STATE_REQUIRED",
            lambda: social_exec.exec_qgroup_set_mute({"targetId": "dm-lec1-tan"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"EXPLICIT_MUTE_STATE_REQUIRED"}),
        )
        await run_case(
            "SOC-08", "social_exec", "qgroup.setMute string muted='false' must set muted=False, NOT muted=True",
            lambda: social_exec.exec_qgroup_set_mute({"targetId": "dm-lec1-tan", "muted": "false"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and o.get("muted") is False) else f"String 'false' evaluated as muted={o.get('muted')}!",
        )
        await run_case(
            "SOC-09", "social_exec", "qgroup.setMute on non-member sgrp-nonmember-99 -> deny access",
            lambda: social_exec.exec_qgroup_set_mute({"targetId": "sgrp-nonmember-99", "muted": True}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"QGROUP_TARGET_NOT_FOUND", "QGROUP_PERMISSION_DENIED"}),
        )
        await run_case(
            "SOC-10", "social_exec", "qgroup.membership tool call via execute_v3_tool (referenced in plan_executor.py & llm_sim.py)",
            lambda: tc_mod.execute_v3_tool("qgroup.membership", {"action": "create_group", "groupName": "Nhóm Test"}, CTX_LEC1, "tạo nhóm"),
            expect_ok,
        )
        await run_case(
            "SOC-11", "social_exec", "forum.listPosts limit='abc' must not crash with ValueError",
            lambda: social_exec.exec_forum_list_posts({"query": "", "limit": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "SOC-12", "social_exec", "forum.managePost invalid operation -> UNSUPPORTED_FORUM_OPERATION",
            lambda: social_exec.exec_forum_manage_post({"operation": "hack_post", "postId": "post-own-1"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"UNSUPPORTED_FORUM_OPERATION"}),
        )
        await run_case(
            "SOC-13", "social_exec", "forum.managePost empty post content -> MISSING_POST_CONTENT",
            lambda: social_exec.exec_forum_manage_post({"operation": "create", "title": "  ", "content": "  "}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_POST_CONTENT"}),
        )
        await run_case(
            "SOC-14", "social_exec", "forum.managePost empty comment content -> MISSING_COMMENT_CONTENT",
            lambda: social_exec.exec_forum_manage_post({"operation": "comment", "postId": "post-own-1", "content": "  "}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_COMMENT_CONTENT"}),
        )
        await run_case(
            "SOC-15", "social_exec", "forum.managePost nonexistent postId -> POST_NOT_FOUND",
            lambda: social_exec.exec_forum_manage_post({"operation": "delete", "postId": "post-404"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"POST_NOT_FOUND"}),
        )
        await run_case(
            "SOC-16", "social_exec", "forum.managePost delete other user's post -> FORUM_PERMISSION_DENIED",
            lambda: social_exec.exec_forum_manage_post({"operation": "delete", "postId": "post-other-2"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORUM_PERMISSION_DENIED"}),
        )
        await run_case(
            "SOC-17", "social_exec", "forum.managePost edit other user's post when ctx lacks userEmail (userId only) -> must deny!",
            lambda: social_exec.exec_forum_manage_post({"operation": "edit", "postId": "post-other-2", "content": "hacked"}, {"userId": "usr-lec-001", "userRole": "lecturer"}, ""),
            lambda o: expect_error(o, {"FORUM_PERMISSION_DENIED", "UNAUTHENTICATED"}),
        )
        await run_case(
            "SOC-18", "social_exec", "forum.managePost delete other user's post without authorEmail (authorId=usr-lec-002) -> must deny!",
            lambda: social_exec.exec_forum_manage_post({"operation": "delete", "postId": "post-no-email-3"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORUM_PERMISSION_DENIED"}),
        )
        await run_case(
            "SOC-19", "social_exec", "forum.managePost delete_comment on other user's comment -> FORUM_PERMISSION_DENIED",
            lambda: social_exec.exec_forum_manage_post({"operation": "delete_comment", "postId": "post-own-1", "commentId": "cmt-other-1"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORUM_PERMISSION_DENIED"}),
        )

        # =====================================================================
        # 4. SUPPORT_EXEC & UI_WHITELIST FUZZ MATRIX
        # =====================================================================
        for idx, act_t in enumerate([
            "navigate", "click", "type", "set_value", "wait_for",
            "open_profile", "open_pricing", "open_billing", "open_support_tab",
            "open_document_preview", "delete_document", "open_textbook_snipper",
            "toggle_particles", "refresh_dashboard",
        ], 1):
            base_args: Dict[str, Any] = {"actionType": act_t}
            if act_t == "navigate":
                base_args["targetScreen"] = "upload"
            elif act_t == "click":
                base_args["targetName"] = "forum-filter-file-btn"
            elif act_t == "type":
                base_args["targetName"] = "forum-composer-title-input"
                base_args["text"] = "Tiêu đề thử nghiệm"
            elif act_t == "set_value":
                base_args["targetName"] = "forum-composer-title-input"
                base_args["value"] = "Giá trị mới"
            elif act_t == "wait_for":
                base_args["targetScreen"] = "review"
            elif act_t in ("open_document_preview", "delete_document"):
                base_args["documentId"] = "doc-own-chem"
            elif act_t == "toggle_particles":
                base_args["enabled"] = False
            await run_case(
                f"SUP-ACT-{idx:02d}", "support_exec", f"ui.openView valid actionType='{act_t}'",
                lambda a=base_args: support_exec.exec_ui_open_view(a, CTX_LEC1, ""),
                expect_ok,
            )

        await run_case(
            "SUP-01", "support_exec", "RBAC: lecturer click 'admin-users-role-student-btn' -> FORBIDDEN_ADMIN_SCOPE",
            lambda: support_exec.exec_ui_open_view({"actionType": "click", "targetName": "admin-users-role-student-btn"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_ADMIN_SCOPE"}),
        )
        await run_case(
            "SUP-02", "support_exec", "RBAC BYPASS: lecturer click admin button NOT prefixed 'admin-' ('topheader-admin-tokens-btn') -> must forbid!",
            lambda: support_exec.exec_ui_open_view({"actionType": "click", "targetName": "topheader-admin-tokens-btn"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_ADMIN_SCOPE"}),
        )
        await run_case(
            "SUP-03", "support_exec", "RBAC BYPASS: lecturer click 'nav-admin-community-btn' -> must forbid!",
            lambda: support_exec.exec_ui_open_view({"actionType": "click", "targetName": "nav-admin-community-btn"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_ADMIN_SCOPE"}),
        )
        await run_case(
            "SUP-04", "support_exec", "RBAC: lecturer navigate to student_portal -> FORBIDDEN_PORTAL_SCOPE",
            lambda: support_exec.exec_ui_open_view({"actionType": "navigate", "targetScreen": "student_portal"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_PORTAL_SCOPE"}),
        )
        await run_case(
            "SUP-05", "support_exec", "RBAC BYPASS: student navigate to lecturer-only screen 'bank' or 'generate' -> must forbid!",
            lambda: support_exec.exec_ui_open_view({"actionType": "navigate", "targetScreen": "bank"}, CTX_STU1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_PORTAL_SCOPE", "FORBIDDEN_ADMIN_SCOPE"}),
        )
        await run_case(
            "SUP-06", "support_exec", "RBAC: student navigate to admin_portal -> FORBIDDEN_ADMIN_SCOPE",
            lambda: support_exec.exec_ui_open_view({"actionType": "navigate", "targetScreen": "admin_portal"}, CTX_STU1, ""),
            lambda o: expect_error(o, {"FORBIDDEN_ADMIN_SCOPE"}),
        )
        await run_case(
            "SUP-07", "support_exec", "ui.openView click missing targetName -> MISSING_UI_TARGET_ID",
            lambda: support_exec.exec_ui_open_view({"actionType": "click"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_UI_TARGET_ID"}),
        )
        await run_case(
            "SUP-08", "support_exec", "ui.openView type missing text -> MISSING_INPUT_TEXT",
            lambda: support_exec.exec_ui_open_view({"actionType": "type", "targetName": "forum-composer-title-input"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_INPUT_TEXT"}),
        )
        await run_case(
            "SUP-09", "support_exec", "ui.openView nonexistent targetScreen='nonexistent_scr' -> INVALID_TARGET_SCREEN",
            lambda: support_exec.exec_ui_open_view({"actionType": "navigate", "targetScreen": "nonexistent_scr"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"INVALID_TARGET_SCREEN"}),
        )
        await run_case(
            "SUP-10", "support_exec", "ui.openView targetScreen='forum' + tab='bank' auto-corrects to 'bank'",
            lambda: support_exec.exec_ui_open_view({"actionType": "navigate", "targetScreen": "forum", "tab": "bank"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and o["v3_command"]["targetScreen"] == "bank") else f"Failed normalization: {o}",
        )
        await run_case(
            "SUP-11", "support_exec", "ui.openView delete_document on shared book NOT owned by user -> DOCUMENT_PERMISSION_DENIED",
            lambda: support_exec.exec_ui_open_view({"actionType": "delete_document", "documentId": "doc-shared-hcm"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"DOCUMENT_PERMISSION_DENIED"}),
        )
        await run_case(
            "SUP-12", "support_exec", "ui.openView toggle_particles with string enabled='false' must set enabled=False, NOT True",
            lambda: support_exec.exec_ui_open_view({"actionType": "toggle_particles", "enabled": "false"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and o["v3_command"]["params"]["enabled"] is False) else f"String 'false' evaluated as enabled={o['v3_command']['params'].get('enabled')}!",
        )
        await run_case(
            "SUP-13", "support_exec", "support.prepareTicket vague message -> MISSING_ISSUE_DETAILS",
            lambda: support_exec.exec_support_prepare_ticket({"mode": "prepare"}, CTX_LEC1, "tạo phiếu hỗ trợ"),
            lambda o: expect_error(o, {"MISSING_ISSUE_DETAILS"}),
        )
        await run_case(
            "SUP-14", "support_exec", "support.prepareTicket mode='list' limit='abc' must not crash with ValueError",
            lambda: support_exec.exec_support_prepare_ticket({"mode": "list", "limit": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "SUP-15", "support_exec", "web.search max_results='abc' must not crash with ValueError",
            lambda: support_exec.exec_web_search({"query": "quy chế thi", "max_results": "abc"}, CTX_LEC1, ""),
            lambda o: None if isinstance(o, dict) else "Crash",
        )

        # =====================================================================
        # 5. ACCOUNT_EXEC FUZZ MATRIX
        # =====================================================================
        await run_case(
            "ACC-01", "account_exec", "account.manage update_profile unknown fields only -> MISSING_PROFILE_FIELDS",
            lambda: account_exec.exec_account_manage({"action": "update_profile", "unknown_field": "abc"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_PROFILE_FIELDS"}),
        )
        await run_case(
            "ACC-02", "account_exec", "account.manage update_profile huge bio (100k chars) & bad phone format must validate or truncate",
            lambda: account_exec.exec_account_manage({"action": "update_profile", "bio": "A" * 100000, "phone_number": "not-a-phone!!!"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "ACC-03", "account_exec", "account.manage toggle_particles string enabled='false' must set enabled=False, NOT True",
            lambda: account_exec.exec_account_manage({"action": "toggle_particles", "enabled": "false"}, CTX_LEC1, ""),
            lambda o: None if (o.get("ok") and o.get("enabled") is False) else f"String 'false' evaluated as enabled={o.get('enabled')}!",
        )
        await run_case(
            "ACC-04", "account_exec", "account.manage vs ui.openView toggle_particles command/params consistency",
            lambda: asyncio.gather(
                account_exec.exec_account_manage({"action": "toggle_particles", "enabled": False}, CTX_LEC1, ""),
                support_exec.exec_ui_open_view({"actionType": "toggle_particles", "enabled": False}, CTX_LEC1, ""),
            ),
            lambda res: (
                None
                if (
                    res[0]["v3_command"].get("commandId") == res[1]["v3_command"].get("command")
                    and res[0]["v3_command"]["params"].get("showParticles") == res[1]["v3_command"]["params"].get("showParticles")
                )
                else f"Inconsistent toggle_particles payloads: account={res[0]['v3_command']} vs ui={res[1]['v3_command']}"
            ),
        )
        await run_case(
            "PAY-01", "account_exec", "payment.manage validate_voucher empty code -> MISSING_VOUCHER_CODE",
            lambda: account_exec.exec_payment_manage({"action": "validate_voucher", "code": "  "}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_VOUCHER_CODE"}),
        )
        await run_case(
            "PAY-02", "account_exec", "payment.manage validate_voucher expired/nonexistent (HTTP 400/404) -> ok=False",
            lambda: account_exec.exec_payment_manage({"action": "validate_voucher", "code": "EXPIRED50"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "PAY-03", "account_exec", "payment.manage validate_voucher when HTTP 200 returns valid=False -> must return ok=False",
            lambda: account_exec.exec_payment_manage({"action": "validate_voucher", "code": "SOFT_FALSE"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )
        await run_case(
            "PAY-04", "account_exec", "payment.manage create_order on invalid planCode -> MISSING_PLAN_ID",
            lambda: account_exec.exec_payment_manage({"action": "create_order", "planCode": "PLATINUM_999"}, CTX_LEC1, ""),
            lambda o: expect_error(o, {"MISSING_PLAN_ID"}),
        )
        await run_case(
            "PAY-05", "account_exec", "payment.manage create_order on FREE planCode must reject (no paid order for FREE)",
            lambda: account_exec.exec_payment_manage({"action": "create_order", "planCode": "FREE"}, CTX_LEC1, ""),
            lambda o: expect_error(o),
        )

        # =====================================================================
        # 6. PLAN_EXECUTOR & STATE_SNAPSHOT FUZZ MATRIX
        # =====================================================================
        await run_case(
            "PLN-01", "plan_executor", "resolve_args standard $s1.items[0].id & embedded string",
            lambda: pe_mod.resolve_args({"id": "$s1.items[0].id", "msg": "Doc $s1.items[0].name"}, {"s1": {"items": [{"id": "d1", "name": "Hóa"}]}}),
            lambda o: None if o == {"id": "d1", "msg": "Doc Hóa"} else f"Unexpected resolved: {o}",
        )
        await run_case(
            "PLN-02", "plan_executor", "resolve_args empty items on non-disambiguatable tool returns VARIABLE_BINDING_ERROR gracefully",
            lambda: pe_mod.PlanExecutor(pe_mod.FlowSessionStore(sqlite_path=str(tmp_db))).execute_plan(
                steps=[
                    {"id": "s1", "tool": "doc.searchRag", "args": {"query": "xyzzy_nonexistent"}},
                    {"id": "s2", "tool": "doc.readPages", "args": {"document_id": "$s1.items[0].documentId"}},
                ],
                snapshot={"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn"},
                context=CTX_LEC1,
                user_message="tìm rồi đọc",
            ),
            lambda r: None if (not r.ok and r.errorCode == "VARIABLE_BINDING_ERROR") else f"Expected VARIABLE_BINDING_ERROR, got {r}",
        )
        await run_case(
            "PLN-03", "plan_executor", "PlanExecutor error propagation stops at failed step s1",
            lambda: pe_mod.PlanExecutor(pe_mod.FlowSessionStore(sqlite_path=str(tmp_db))).execute_plan(
                steps=[
                    {"id": "s1", "tool": "doc.readPages", "args": {"document_id": "doc-private-other"}},
                    {"id": "s2", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "bank"}},
                ],
                snapshot={"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn"},
                context=CTX_LEC1,
                user_message="đọc sách rồi mở bank",
            ),
            lambda r: None if (not r.ok and r.errorCode == "DOCUMENT_PERMISSION_DENIED" and len(r.stepsExecuted) == 1) else f"Error propagation failed: {r}",
        )
        await run_case(
            "PLN-04", "plan_executor", "PlanExecutor disambiguation pause + resume + confirmation gate",
            lambda: pe_mod.PlanExecutor(pe_mod.FlowSessionStore(sqlite_path=str(tmp_db))).execute_plan(
                steps=[
                    {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": "Minh Anh"}},
                    {"id": "s2", "tool": "qgroup.sendMessage", "args": {"targetId": "$s1.items[0].id", "targetName": "$s1.items[0].name", "message": "Chào cô"}},
                ],
                snapshot={"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn"},
                context=CTX_LEC1,
                user_message="nhắn tin cho Minh Anh ngay",
            ),
            lambda r: None if (r.ok and r.status == "paused_disambiguation" and len(r.pausedSession["choices"]) == 2) else f"Expected paused_disambiguation: {r}",
        )
        await run_case(
            "PLN-05", "plan_executor", "normalize_v3_command preserves 'bundle' export command",
            lambda: pe_mod.PlanExecutor._normalize_v3_command("exam.export", {"format": "bundle"}, {"ok": True, "v3_command": {"command": "exam.export", "params": {"format": "bundle"}}}),
            lambda o: None if (isinstance(o, dict) and o.get("commandId") == "exam.export" and o["params"].get("format") == "bundle") else f"Unexpected norm: {o}",
        )
        await run_case(
            "PLN-06", "state_snapshot", "check_plan_preconditions allows format='bundle' (advertised in tools_catalog.py)",
            lambda: ss_mod.check_plan_preconditions(
                [{"id": "s1", "tool": "exam.export", "args": {"format": "bundle", "examId": "exam-lec1-001"}}],
                {"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn", "step4QuestionsCount": 5},
            ),
            expect_ok,
        )
        await run_case(
            "PLN-07", "state_snapshot", "check_plan_preconditions step3QuestionsCount='abc' must not crash with ValueError",
            lambda: ss_mod.check_plan_preconditions(
                [{"id": "s1", "tool": "exam.reviewAction", "args": {"reviewAction": "approve_all"}}],
                {"userId": "usr-lec-001", "step3QuestionsCount": "abc"},
            ),
            lambda o: None if isinstance(o, dict) else "Crash",
        )
        await run_case(
            "PLN-08", "state_snapshot", "_lookup_quota_summary calls get_user_token_quota_status with matching signature (no silent TypeError)",
            lambda: ss_mod._lookup_quota_summary("usr-lec-001", "gv1@uth.edu.vn", {}),
            lambda o: None if (isinstance(o, dict) and o.get("remainingTokens") is not None) else f"Silent failure in _lookup_quota_summary (returned {o})!",
        )
        await run_case(
            "PLN-09", "state_snapshot", "check_plan_preconditions qgroup.sendMessage with postId only vs executor MISSING_MESSAGE_CONTENT consistency",
            lambda: asyncio.gather(
                asyncio.sleep(0, result=ss_mod.check_plan_preconditions(
                    [{"id": "s1", "tool": "qgroup.sendMessage", "args": {"targetId": "dm-lec1-tan", "postId": "post-own-1"}}],
                    {"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn"},
                )),
                social_exec.exec_qgroup_send_message({"targetId": "dm-lec1-tan", "postId": "post-own-1"}, CTX_LEC1, ""),
            ),
            lambda pair: None if (pair[0].get("ok") == pair[1].get("ok")) else f"Precondition ok={pair[0].get('ok')} != executor ok={pair[1].get('ok')} ({pair[1].get('error')})!",
        )
        await run_case(
            "PLN-10", "state_snapshot", "check_plan_preconditions blocks account.manage/payment.manage/qgroup.findContacts for guest",
            lambda: ss_mod.check_plan_preconditions(
                [{"id": "s1", "tool": "account.manage", "args": {"action": "get_profile"}}],
                {"userId": "guest-copilot", "userEmail": ""},
            ),
            lambda o: expect_error(o),
        )
        await run_case(
            "PLN-11", "plan_executor", "exam.generate + exam.export('gói khảo thí' -> bundle) end-to-end auto-heal must succeed",
            lambda: pe_mod.PlanExecutor(pe_mod.FlowSessionStore(sqlite_path=str(tmp_db))).execute_plan(
                steps=[
                    {"id": "s1", "tool": "exam.generate", "args": {"bookId": "doc-own-chem", "questionCount": 5}},
                    {"id": "s2", "tool": "exam.export", "args": {"format": "bundle"}},
                ],
                snapshot={"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn", "activeBookId": "doc-own-chem", "activeBookName": "Giáo trình Hóa học Đại cương HH2-1.pdf"},
                context={**CTX_LEC1, "activeBookId": "doc-own-chem"},
                user_message="tạo 5 câu rồi xuất gói khảo thí",
            ),
            lambda r: None if r.ok else f"Auto-healed bundle pipeline failed: status={r.status} code={r.errorCode} msg={r.errorMessage}",
        )
        await run_case(
            "UI-01", "ui_whitelist", "sanitize_ui_leaks scrubs raw data-testid and zone IDs",
            lambda: ui_wl.sanitize_ui_leaks("Hãy bấm `qgroup-header-huddle-btn` trong `profile.modal` (data-testid='forum-post-submit')"),
            lambda res: None if ("qgroup-header-huddle-btn" not in res[0] and "profile.modal" not in res[0] and "forum-post-submit" not in res[0] and len(res[1]) == 3) else f"Leak remained: {res}",
        )
    finally:
        for p in patches:
            p.stop()
        if tmp_db.exists():
            try:
                tmp_db.unlink()
            except OSError:
                pass

    return list(RESULTS)


import unittest


class TestQuantaV3AdversarialMatrix(unittest.IsolatedAsyncioTestCase):
    """Kiểm chứng 113+ ma trận đối nghịch Quanta v3 (zero LLM, zero DB mutation)."""

    async def test_all_adversarial_state_matrix_cases_pass(self) -> None:
        results = await run_adversarial_matrix()
        self.assertGreaterEqual(len(results), 100)
        failures = [f"[{r.status}] {r.case_id} ({r.title}): {r.detail}" for r in results if not r.passed]
        self.assertEqual(failures, [], "Adversarial matrix failures:\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
