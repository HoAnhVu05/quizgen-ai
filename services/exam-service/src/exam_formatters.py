# -*- coding: utf-8 -*-
"""Response formatting, DB upsert helpers, and ownership helpers for exam-service."""

from __future__ import annotations

import json, os, re, unicodedata, uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from .auth import _is_trusted_gateway, get_current_user
from .models import ExamDB, QuestionAuditLogDB, QuestionDB

_VN_TZ = timezone(timedelta(hours=7))
STAFF_EXAM_ROLES = ("lecturer", "head_of_department", "admin", "super_admin")


def _vn_now() -> datetime:
    return datetime.now(_VN_TZ)


def build_attachment_headers(filename: str) -> Dict[str, str]:
    """Build RFC 5987 UTF-8 Content-Disposition header safe for Vietnamese filenames and CRLF."""
    safe = str(filename or "exam_export").replace("\r", "").replace("\n", "").replace('"', "'").replace("/", "_").replace("\\", "_").strip() or "exam_export"
    ascii_fb = re.sub(r"[^A-Za-z0-9._-]+", "_", safe).strip("_.") or "exam_export"
    return {"Content-Disposition": f'attachment; filename="{ascii_fb}"; filename*=UTF-8\'\'{quote(safe, safe="")}'}


def _assert_exam_staff_access(current_user: Dict[str, Any], action: str = "truy cập kho đề thi Giảng viên") -> str:
    role = (current_user.get("role") or "lecturer").strip().lower()
    if role == "student" or role not in STAFF_EXAM_ROLES:
        raise HTTPException(
            status_code=403,
            detail=f"Tài khoản Sinh viên không có quyền {action}. Vui lòng làm bài tại Cổng Sinh viên / Lớp học tập.",
        )
    return role


def _reject_if_student_request(request: Request, action: str = "truy cập Ngân hàng câu hỏi Giảng viên") -> None:
    """Chặn truy cập khi caller mang vai trò student (qua JWT hoặc gateway header), giữ tương thích test không JWT."""
    auth_hdr = request.headers.get("Authorization")
    x_role = (request.headers.get("X-User-Role") or "").strip().lower()
    if x_role == "student":
        raise HTTPException(status_code=403, detail=f"Tài khoản Sinh viên không có quyền {action}.")
    if auth_hdr:
        try:
            user = get_current_user(
                credentials=None,
                authorization=auth_hdr,
                x_user_id=request.headers.get("X-User-Id"),
                x_user_role=request.headers.get("X-User-Role"),
                x_internal_gateway_secret=request.headers.get("X-Internal-Gateway-Secret"),
            )
            _assert_exam_staff_access(user, action)
        except HTTPException as exc:
            if exc.status_code == 403:
                raise

# SERIALIZATION & FORMATTING HELPERS
_MULTI_FORMAT_META_KEYS = (
    "questionType", "answerMode", "points", "sectionTitle", "sectionId", "sectionOrder",
    "examStandard", "passageData", "sourceEvidence", "pageNumber", "correctAnswerIds",
    "shortAnswer", "sampleAnswer", "essayRubric", "statements", "matchingPairs",
    "answerLines", "answerLineSpacing", "answerLineWidthPct",
    "imageWidthPct", "imagePositionPct", "imageAlign",
)

_EMPTY_CLEAR_SENTINELS = (None, "", [], 0)


def _merge_question_extra_metadata(existing: Any, payload_obj: Any) -> Dict[str, Any]:
    """Gộp dữ liệu đa định dạng vào `extra_metadata`, xóa sạch các khóa gửi giá trị rỗng tường minh."""
    base: Dict[str, Any] = {}
    if isinstance(existing, dict):
        base = dict(existing)
    elif isinstance(existing, str):
        try:
            parsed = json.loads(existing or "{}")
            if isinstance(parsed, dict):
                base = parsed
        except Exception:
            base = {}

    for key in _MULTI_FORMAT_META_KEYS:
        val = getattr(payload_obj, key, None)
        if val is None:
            continue
        if key == "answerLines" and val == 0:
            base.pop(key, None)
        elif val == "" or val == []:
            base.pop(key, None)
        else:
            base[key] = val
    return base


def format_question_response(q: QuestionDB) -> dict:
    opts = q.options if isinstance(q.options, list) else json.loads(q.options or "[]")
    raw_meta = getattr(q, "extra_metadata", None)
    meta: Dict[str, Any] = {}
    if isinstance(raw_meta, dict):
        meta = raw_meta
    elif isinstance(raw_meta, str):
        try:
            parsed = json.loads(raw_meta or "{}")
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            meta = {}
    res = {
        "id": q.id,
        "documentId": q.document_id,
        "sourceChunkId": q.source_chunk_id,
        "textbookName": q.textbook_name,
        "chapter": q.chapter,
        "bloomLevel": q.bloom_level,
        "question": q.question_text,
        "options": opts,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation or "",
        "confidenceScore": q.confidence_score,
        "status": q.status,
        "imageUrl": getattr(q, "image_url", None),
        "image_url": getattr(q, "image_url", None),
        "hasFormula": getattr(q, "has_formula", False),
        "has_formula": getattr(q, "has_formula", False),
        "imageCaption": getattr(q, "image_caption", None),
        "image_caption": getattr(q, "image_caption", None),
        "createdBy": q.created_by,
        "createdAt": q.created_at.strftime("%d/%m/%Y") if q.created_at else "Hôm nay"
    }
    for key in _MULTI_FORMAT_META_KEYS:
        if key in meta and meta[key] is not None:
            res[key] = meta[key]
    return res


def format_exam_response(e: ExamDB) -> dict:
    codes = e.exam_codes if isinstance(e.exam_codes, list) else json.loads(e.exam_codes or "[]")
    q_ids = e.selected_question_ids if isinstance(e.selected_question_ids, list) else json.loads(e.selected_question_ids or "[]")
    snap = getattr(e, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    q_count = len(q_ids) if len(q_ids) > 0 else (len(snap) if isinstance(snap, list) else 0)
    return {
        "id": e.id,
        "userId": e.user_id,
        "title": e.title,
        "subject": e.subject,
        "faculty": e.faculty,
        "university": e.university,
        "durationMinutes": e.duration_minutes,
        "examCodes": codes,
        "selectedQuestionIds": q_ids,
        "questionCount": q_count,
        "format": e.format,
        "createdAt": e.created_at.isoformat() if e.created_at else datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    }


def _upsert_exam_questions_to_db(
    db: Session,
    questions: Optional[List[Dict[str, Any]]],
    user_id: str,
    *,
    owner_aliases: Optional[List[str]] = None,
    role: str = "lecturer",
) -> None:
    """Lưu hoặc cập nhật câu hỏi từ gói đề vào bảng questions để đồng bộ analytics và tải lại đề."""
    if not questions or not isinstance(questions, list):
        return
    allowed_lower = {str(a).strip().lower() for a in (owner_aliases or [user_id]) if str(a).strip()}
    for q in questions:
        if not isinstance(q, dict):
            continue
        raw_id = str(q.get("id") or "").strip()
        if not raw_id:
            continue
        qid = raw_id[:50]
        q_text = str(q.get("question") or q.get("questionText") or "").strip()
        if not q_text:
            continue
        opts = q.get("options") if isinstance(q.get("options"), list) else []
        qt_u = str(q.get("questionType") or q.get("question_type") or "SINGLE_CHOICE").upper()
        am_u = str(q.get("answerMode") or q.get("answer_mode") or "").upper()
        is_non_mcq = (am_u in ("WRITTEN", "OMR_2025") and not opts) or qt_u in ("ESSAY", "SHORT_ANSWER", "TRUE_FALSE_GROUP", "MATCHING", "CLOZE_PASSAGE") and not opts
        raw_corr = q.get("correctAnswerId")
        if is_non_mcq and not raw_corr:
            corr_id = ""
        else:
            corr_id = str(raw_corr or (opts[0].get("id") if opts and isinstance(opts[0], dict) else "") or "")[:20]
        extra_meta = {k: q[k] for k in _MULTI_FORMAT_META_KEYS if k in q and q[k] is not None and q[k] != "" and q[k] != []}
        bloom = str(q.get("bloomLevel") or "Thông hiểu")[:30]
        tb_name = str(q.get("textbookName") or "Giáo trình tổng hợp")[:255]
        chapter = str(q.get("chapter") or "Chương tổng hợp")[:255]
        doc_id = str(q.get("documentId") or "")[:50] or None
        chunk_id = str(q.get("sourceChunkId") or "chunk-exam-saved")[:100]
        status_val = str(q.get("status") or "approved")[:20]
        img_url = q.get("imageUrl") or q.get("image_url")
        img_cap = q.get("imageCaption") or q.get("image_caption")
        has_formula = bool(q.get("hasFormula") or q.get("has_formula") or False)
        try:
            existing = db.query(QuestionDB).filter(QuestionDB.id == qid).first()
            if existing:
                if role == "lecturer" and existing.created_by and str(existing.created_by).strip().lower() not in allowed_lower:
                    continue
                existing.question_text = q_text
                existing.options = opts
                existing.correct_answer_id = corr_id
                existing.explanation = q.get("explanation") or existing.explanation
                existing.bloom_level = bloom
                existing.textbook_name = tb_name
                existing.chapter = chapter
                if doc_id:
                    existing.document_id = doc_id
                existing.source_chunk_id = chunk_id
                existing.status = status_val
                existing.image_url, existing.image_caption, existing.has_formula = img_url, img_cap, has_formula
                if extra_meta:
                    prev_m = existing.extra_metadata if isinstance(existing.extra_metadata, dict) else {}
                    existing.extra_metadata = {**prev_m, **extra_meta}
            else:
                db.add(QuestionDB(
                    id=qid, document_id=doc_id, source_chunk_id=chunk_id, textbook_name=tb_name,
                    chapter=chapter, bloom_level=bloom, question_text=q_text, options=opts,
                    correct_answer_id=corr_id, explanation=q.get("explanation") or "",
                    confidence_score=int(round(float(q.get("confidenceScore") or 0.95) * 100)) if float(q.get("confidenceScore") or 0) <= 1 else int(q.get("confidenceScore") or 95),
                    status=status_val, image_url=img_url, has_formula=has_formula, image_caption=img_cap,
                    extra_metadata=extra_meta or None, created_by=(user_id or "lecturer")[:50],
                ))
        except Exception as err:
            print(f"[EXAM-SERVICE] Upsert question {qid} warning: {err}")


def format_audit_log_response(log: QuestionAuditLogDB) -> dict:
    prev = log.previous_state if isinstance(log.previous_state, dict) else json.loads(log.previous_state or "{}") if isinstance(log.previous_state, str) else {}
    nxt = log.new_state if isinstance(log.new_state, dict) else json.loads(log.new_state or "{}") if isinstance(log.new_state, str) else {}
    diff = log.field_changes if isinstance(log.field_changes, dict) else json.loads(log.field_changes or "{}") if isinstance(log.field_changes, str) else {}
    return {
        "id": log.id,
        "questionId": log.question_id,
        "lecturerId": log.lecturer_id,
        "action": log.action,
        "changeSummary": log.change_summary or "",
        "fieldChanges": diff,
        "editReason": log.edit_reason or "",
        "previousState": prev,
        "newState": nxt,
        "ipAddress": log.ip_address or "",
        "performedAt": log.performed_at.strftime("%H:%M - %d/%m/%Y") if log.performed_at else "Hôm nay"
    }


def record_question_audit_log(
    db: Session,
    question_id: str,
    lecturer_id: str,
    action: str,
    previous_state: Optional[Dict[str, Any]] = None,
    new_state: Optional[Dict[str, Any]] = None,
    change_summary: Optional[str] = None,
    field_changes: Optional[Dict[str, Any]] = None,
    edit_reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> QuestionAuditLogDB:
    """[SCRUM-58] Ghi nhận vết khảo thí và lịch sử chỉnh sửa câu hỏi của giảng viên"""
    log_id = f"q-audit-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    entry = QuestionAuditLogDB(
        id=log_id,
        question_id=question_id,
        lecturer_id=lecturer_id or "lecturer",
        action=action,
        previous_state=previous_state,
        new_state=new_state,
        change_summary=change_summary,
        field_changes=field_changes,
        edit_reason=edit_reason,
        ip_address=ip_address,
        user_agent=user_agent,
        performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
    )
    db.add(entry)
    return entry


def _resolve_questions(
    questions: Optional[List[Dict[str, Any]]],
    question_ids: Optional[List[str]],
    db: Session,
    current_user: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Lấy danh sách câu hỏi từ payload hoặc truy vấn database theo quyền sở hữu."""
    if questions and len(questions) > 0:
        norm_qs = []
        for q in questions:
            if not isinstance(q, dict):
                continue
            opts = q.get("options")
            if isinstance(opts, list) and any(not isinstance(o, dict) for o in opts):
                clean_opts = [o if isinstance(o, dict) else {"id": chr(65 + i), "label": chr(65 + i), "text": str(o)} for i, o in enumerate(opts)]
                q = {**q, "options": clean_opts}
            norm_qs.append(q)
        return norm_qs
    aliases = _resolve_exam_owner_aliases(current_user) if (current_user and str(current_user.get("role") or "lecturer").strip().lower() == "lecturer") else None
    if question_ids and len(question_ids) > 0:
        q_db = db.query(QuestionDB).filter(QuestionDB.id.in_(question_ids))
        if aliases:
            q_db = q_db.filter(QuestionDB.created_by.in_(aliases))
        return [format_question_response(q) for q in q_db.all()]
    q_db = db.query(QuestionDB)
    if aliases:
        q_db = q_db.filter(QuestionDB.created_by.in_(aliases))
    db_questions = q_db.filter(QuestionDB.status == "approved").limit(20).all() or q_db.limit(20).all()
    return [format_question_response(q) for q in db_questions]

def _strip_accents_exam(val: str) -> str:
    nfd = unicodedata.normalize("NFD", (val or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _resolve_exam_owner_aliases(
    current_user: Dict[str, Any],
    x_user_email: Optional[str] = None,
    x_internal_gateway_secret: Optional[str] = None,
    x_forwarded_host: Optional[str] = None,
    owner_ids_csv: Optional[str] = None,
    explicit_user_id: Optional[str] = None,
) -> List[str]:
    aliases: List[str] = []
    trusted = _is_trusted_gateway(x_internal_gateway_secret)
    role = (current_user.get("role") or "").strip().lower()
    raw_cands: List[str] = [str(current_user.get("user_id") or "").strip()]
    if trusted or role in ("admin", "super_admin", "head_of_department"):
        exp_uid = str(explicit_user_id or "").strip()
        if exp_uid:
            raw_cands.append(exp_uid)
    uid0 = raw_cands[0]
    if uid0.endswith("__staff"):
        raw_cands.append(uid0[:-7])
    elif uid0 and not uid0.endswith("__stu"):
        raw_cands.append(f"{uid0}__staff")
    is_dev_env = os.getenv("ENVIRONMENT", "development").strip().lower() in ("development", "dev", "local")
    if is_dev_env:
        if uid0 in ("usr-lec-001", "usr-lec-001__staff"):
            raw_cands.extend(["usr-lec-001", "lec-001"])
        elif uid0 == "lec-001":
            raw_cands.append("usr-lec-001")

    if trusted and x_user_email and x_user_email.strip():
        raw_cands.append(x_user_email.strip().lower())
    else:
        cur_email = str(current_user.get("email") or "").strip().lower()
        if cur_email and not cur_email.endswith("@vnu.edu.vn"):
            raw_cands.append(cur_email)

    if trusted and owner_ids_csv and (not x_forwarded_host or role in ("admin", "super_admin", "head_of_department")):
        for item in owner_ids_csv.split(","):
            s = item.strip()
            if s:
                raw_cands.append(s)

    for c in raw_cands:
        if c and c not in aliases:
            aliases.append(c)
    return aliases


def _format_inspect_question_item(q: Any) -> Dict[str, Any]:
    if isinstance(q, dict):
        q_text = str(q.get("question") or q.get("question_text") or "")
        corr_id = str(q.get("correctAnswerId") or q.get("correct_answer_id") or "")
        bloom = str(q.get("bloomLevel") or q.get("bloom_level") or "Thông hiểu")
        return {
            **q,
            "question": q_text,
            "question_text": q_text,
            "correctAnswerId": corr_id,
            "correct_answer_id": corr_id,
            "bloomLevel": bloom,
            "bloom_level": bloom,
        }
    d = format_question_response(q)
    return {
        **d,
        "question_text": d.get("question", ""),
        "correct_answer_id": d.get("correctAnswerId", ""),
        "bloom_level": d.get("bloomLevel", "Thông hiểu"),
    }
