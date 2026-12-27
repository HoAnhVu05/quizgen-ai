# -*- coding: utf-8 -*-
"""Deterministic precondition checks for Quanta v3 plans."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from .error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
    from .executors.common import parse_bounded_int
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
    from src.quanta_v3.executors.common import parse_bounded_int

from .state_snapshot_helpers import UnifiedStateSnapshot, _safe_int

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
