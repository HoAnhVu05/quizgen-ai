# -*- coding: utf-8 -*-
"""Question bank CRUD endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import (
    _assert_exam_staff_access,
    _merge_question_extra_metadata,
    _reject_if_student_request,
    _resolve_exam_owner_aliases,
    format_question_response,
    record_question_audit_log,
)
from ..models import (
    QuestionAuditLogDB,
    QuestionCreateSchema,
    QuestionDB,
    QuestionUpdateSchema,
    SystemActivityDB,
)

router = APIRouter()
_VALID_Q_STATUSES = ("pending", "approved", "rejected")



@router.get("/questions", tags=["quanta_tool"])
@router.get("/bank", tags=["quanta_tool"])
def list_questions(
    request: Request,
    search: Optional[str] = None,
    status: Optional[str] = Query(None, description="pending, approved, rejected"),
    chapter: Optional[str] = Query(None),
    bloomLevel: Optional[str] = Query(None),
    bloom_level: Optional[str] = Query(None),
    textbookName: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None, description="Lọc theo người tạo câu hỏi"),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    _reject_if_student_request(request, "xem Ngân hàng câu hỏi Giảng viên")
    role = _assert_exam_staff_access(current_user, "xem Ngân hàng câu hỏi Giảng viên")
    query = db.query(QuestionDB)
    if role == "lecturer":
        query = query.filter(QuestionDB.created_by.in_(_resolve_exam_owner_aliases(current_user)))
    elif user_id:
        query = query.filter(QuestionDB.created_by == user_id)
    if status and status != "all":
        query = query.filter(QuestionDB.status == status)
    if chapter:
        query = query.filter(QuestionDB.chapter == chapter)
    b_level = bloomLevel or bloom_level
    if b_level and b_level != "all":
        query = query.filter(QuestionDB.bloom_level == b_level)
    if textbookName:
        query = query.filter(QuestionDB.textbook_name.ilike(f"%{textbookName}%"))

    if search:
        query = query.filter(
            (QuestionDB.question_text.ilike(f"%{search}%")) |
            (QuestionDB.chapter.ilike(f"%{search}%"))
        )

    query = query.order_by(desc(QuestionDB.created_at))
    if offset:
        query = query.offset(offset)
    if limit:
        query = query.limit(limit)

    items = query.all()
    return [format_question_response(q) for q in items]


@router.post(
    "/questions",
    status_code=status.HTTP_201_CREATED,
    tags=["quanta_tool"],
    description="Tạo mới một câu hỏi trắc nghiệm vào Ngân hàng câu hỏi giảng viên.",
)
def create_question(
    payload: QuestionCreateSchema,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "tạo câu hỏi mới")
    creator_uid = (payload.created_by or current_user["user_id"]) if role in ("admin", "super_admin") else str(current_user["user_id"])
    qid = payload.id or f"q-{uuid.uuid4().hex[:8]}"
    options_data = [opt.model_dump() for opt in payload.options]

    new_q = QuestionDB(
        id=qid,
        document_id=payload.documentId or payload.document_id,
        source_chunk_id=payload.get_source_chunk_id(),
        textbook_name=payload.get_textbook_name(),
        chapter=payload.chapter or "Chương 1",
        bloom_level=payload.get_bloom_level(),
        question_text=payload.get_question_text(),
        options=options_data,
        correct_answer_id=payload.get_correct_answer_id(),
        explanation=payload.explanation or "",
        confidence_score=payload.get_confidence_score(),
        status=payload.status or "pending",
        image_url=payload.get_image_url(),
        has_formula=payload.get_has_formula(),
        image_caption=payload.get_image_caption(),
        extra_metadata=_merge_question_extra_metadata({}, payload) or None,
        created_by=creator_uid
    )
    db.add(new_q)
    db.commit()
    db.refresh(new_q)
    return format_question_response(new_q)


@router.get("/questions/{question_id}", tags=["quanta_tool"])
def get_question(
    question_id: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _reject_if_student_request(request, "xem chi tiết câu hỏi trong Ngân hàng Giảng viên")
    role = _assert_exam_staff_access(current_user, "xem chi tiết câu hỏi trong Ngân hàng Giảng viên")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi với ID tương ứng.")
    if role == "lecturer" and q.created_by:
        lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
        if str(q.created_by).strip().lower() not in lower_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem câu hỏi của giảng viên khác.")
    return format_question_response(q)


@router.put(
    "/questions/{question_id}",
    tags=["quanta_tool"],
    description="Cập nhật nội dung, đáp án, giải thích hoặc mức độ Bloom của câu hỏi.",
)
def update_question(
    question_id: str, 
    payload: QuestionUpdateSchema, 
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    x_user_id: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    [SCRUM-58] Cập nhật câu hỏi và tự động ghi nhận vết chỉnh sửa của giảng viên vào exams.question_audit_logs.
    Tính toán diff chi tiết (field_changes), lưu previous_state/new_state và tạo change_summary.
    """
    _reject_if_student_request(request, "chỉnh sửa câu hỏi Ngân hàng Giảng viên")
    role = _assert_exam_staff_access(current_user, "chỉnh sửa câu hỏi Ngân hàng Giảng viên")
    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        creator_uid = str(current_user["user_id"])
        opts_data = [opt.model_dump() for opt in (payload.options or [])]
        q = QuestionDB(
            id=question_id,
            source_chunk_id=payload.sourceChunkId or payload.source_chunk_id or "chunk-ai",
            textbook_name=payload.textbookName or payload.textbook_name or "Giáo trình chuẩn",
            chapter=payload.chapter or "Chương tổng hợp",
            bloom_level=payload.get_bloom_level() or "Thông hiểu",
            question_text=payload.get_question_text() or "",
            options=opts_data,
            correct_answer_id=payload.get_correct_answer_id() or "",
            explanation=payload.explanation or "",
            confidence_score=payload.get_confidence_score() or 95,
            status=payload.status or "pending",
            image_url=payload.imageUrl or payload.image_url,
            has_formula=bool(payload.hasFormula if payload.hasFormula is not None else payload.has_formula),
            image_caption=payload.imageCaption or payload.image_caption,
            extra_metadata=_merge_question_extra_metadata({}, payload) or None,
            created_by=creator_uid,
        )
        db.add(q)
        db.commit()
        db.refresh(q)
        return {
            "status": "success",
            "message": "Đã lưu và cập nhật câu hỏi mới vào CSDL.",
            "question": format_question_response(q),
        }

    if role == "lecturer" and q.created_by and str(q.created_by).strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa câu hỏi của giảng viên khác.")

    # 1. Chụp lại snapshot trạng thái trước khi sửa
    previous_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 2. Phát hiện và ghi nhận các trường có thay đổi (field_changes)
    field_changes: Dict[str, Any] = {}
    changes_desc = []

    new_q_text = payload.get_question_text()
    if new_q_text is not None and new_q_text != q.question_text:
        field_changes["question"] = {"old": q.question_text, "new": new_q_text}
        changes_desc.append("nội dung câu hỏi")
        q.question_text = new_q_text

    if payload.options is not None:
        opts_dict = [opt.model_dump() for opt in payload.options]
        if opts_dict != q.options:
            field_changes["options"] = {"old": q.options, "new": opts_dict}
            changes_desc.append("các lựa chọn trả lời")
            q.options = opts_dict

    new_corr = payload.get_correct_answer_id()
    if new_corr is not None and new_corr != q.correct_answer_id:
        field_changes["correctAnswerId"] = {"old": q.correct_answer_id, "new": new_corr}
        changes_desc.append(f"đáp án đúng ({q.correct_answer_id} -> {new_corr})")
        q.correct_answer_id = new_corr

    if payload.explanation is not None and payload.explanation != q.explanation:
        field_changes["explanation"] = {"old": q.explanation, "new": payload.explanation}
        changes_desc.append("lời giải thích chi tiết")
        q.explanation = payload.explanation

    new_bloom = payload.get_bloom_level()
    if new_bloom is not None and new_bloom != q.bloom_level:
        field_changes["bloomLevel"] = {"old": q.bloom_level, "new": new_bloom}
        changes_desc.append(f"mức nhận thức Bloom ({q.bloom_level} -> {new_bloom})")
        q.bloom_level = new_bloom

    new_conf = payload.get_confidence_score()
    if new_conf is not None and new_conf != q.confidence_score:
        field_changes["confidenceScore"] = {"old": q.confidence_score, "new": new_conf}
        q.confidence_score = new_conf

    new_img = payload.imageUrl if payload.imageUrl is not None else payload.image_url
    if new_img is not None and new_img != q.image_url:
        field_changes["image_url"] = {"old": q.image_url, "new": new_img}
        changes_desc.append("hình vẽ sơ đồ")
        q.image_url = new_img

    new_formula = payload.hasFormula if payload.hasFormula is not None else payload.has_formula
    if new_formula is not None and new_formula != q.has_formula:
        field_changes["has_formula"] = {"old": q.has_formula, "new": new_formula}
        changes_desc.append("cờ công thức LaTeX")
        q.has_formula = new_formula

    new_caption = payload.imageCaption if payload.imageCaption is not None else payload.image_caption
    if new_caption is not None and new_caption != q.image_caption:
        field_changes["image_caption"] = {"old": q.image_caption, "new": new_caption}
        changes_desc.append("chú thích hình vẽ")
        q.image_caption = new_caption

    if payload.status is not None:
        if payload.status not in _VALID_Q_STATUSES:
            raise HTTPException(status_code=400, detail=f"Trạng thái không hợp lệ. Chỉ chấp nhận: {', '.join(_VALID_Q_STATUSES)}.")
        if payload.status != q.status:
            field_changes["status"] = {"old": q.status, "new": payload.status}
            changes_desc.append(f"trạng thái ({q.status} -> {payload.status})")
            q.status = payload.status

    new_tb = payload.textbookName if payload.textbookName is not None else payload.textbook_name
    if new_tb is not None and new_tb != q.textbook_name:
        field_changes["textbookName"] = {"old": q.textbook_name, "new": new_tb}
        changes_desc.append("tên giáo trình")
        q.textbook_name = new_tb

    if payload.chapter is not None and payload.chapter != q.chapter:
        field_changes["chapter"] = {"old": q.chapter, "new": payload.chapter}
        changes_desc.append("chương mục")
        q.chapter = payload.chapter

    new_chunk = payload.sourceChunkId if payload.sourceChunkId is not None else payload.source_chunk_id
    if new_chunk is not None and new_chunk != q.source_chunk_id:
        field_changes["sourceChunkId"] = {"old": q.source_chunk_id, "new": new_chunk}
        changes_desc.append("đoạn trích nguồn")
        q.source_chunk_id = new_chunk

    old_meta = dict(q.extra_metadata) if isinstance(q.extra_metadata, dict) else {}
    merged_meta = _merge_question_extra_metadata(old_meta, payload)
    if merged_meta != old_meta:
        field_changes["extra_metadata"] = {"old": old_meta, "new": merged_meta}
        changes_desc.append("cấu trúc đa định dạng")
        q.extra_metadata = merged_meta or None

    # 3. Snapshot trạng thái mới
    new_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 4. Xác định action & tạo change summary
    if payload.action:
        action_name = payload.action
    elif "bloomLevel" in field_changes and len(field_changes) == 1:
        action_name = "update_bloom"
    else:
        action_name = "inline_edit"

    if changes_desc:
        summary = f"Giảng viên chỉnh sửa {', '.join(changes_desc)}"
    else:
        summary = "Hiệu chỉnh và xác nhận nội dung câu hỏi"

    # 5. Lưu vào question_audit_logs
    lecturer = str(current_user["user_id"])
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=action_name,
        previous_state=previous_state,
        new_state=new_state,
        change_summary=summary,
        field_changes=field_changes,
        edit_reason=payload.get_edit_reason(),
        ip_address=client_ip,
        user_agent=user_agent
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return format_question_response(q)


@router.delete(
    "/questions/{question_id}",
    tags=["quanta_tool"],
    description="Xóa một câu hỏi khỏi Ngân hàng câu hỏi giảng viên (kiểm tra quyền sở hữu).",
)
def delete_question(
    question_id: str,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _reject_if_student_request(request, "xóa câu hỏi Ngân hàng Giảng viên")
    role = _assert_exam_staff_access(current_user, "xóa câu hỏi Ngân hàng Giảng viên")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi cần xóa.")
    if role == "lecturer" and q.created_by:
        lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
        if str(q.created_by).strip().lower() not in lower_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xóa câu hỏi của giảng viên khác.")

    db.query(QuestionAuditLogDB).filter_by(question_id=q.id).delete(synchronize_session=False)
    db.add(SystemActivityDB(
        id=f"act-qdel-{uuid.uuid4().hex[:8]}",
        user_id=str(current_user["user_id"]),
        action_type="delete_question",
        title="Xóa câu hỏi khỏi ngân hàng",
        detail=f"{(q.question_text or '')[:60]} (ID: {question_id})",
        icon_name="Trash2",
        badge_color="text-rose-400 bg-rose-500/10 border-rose-500/20",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    ))
    db.delete(q)
    db.commit()
    return {"status": "success", "deletedId": question_id}
