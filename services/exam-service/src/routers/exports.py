# -*- coding: utf-8 -*-
"""Exam variant shuffling and single-format export endpoints."""

from __future__ import annotations

import io
import json
import logging
import os
import random
import re
import sqlite3
import sys
import unicodedata
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..auth import _is_trusted_gateway, get_current_user, get_current_user_id, get_optional_user_id
from ..database import DATABASE_URL, get_db
from ..exam_bloom import BLOOM_LEVEL_STANDARDS, calculate_bloom_taxonomy_stats
from ..exam_formatters import (
    STAFF_EXAM_ROLES,
    _assert_exam_staff_access,
    _format_inspect_question_item,
    _merge_question_extra_metadata,
    _reject_if_student_request,
    _resolve_exam_owner_aliases,
    _resolve_questions,
    _strip_accents_exam,
    _upsert_exam_questions_to_db,
    _vn_now,
    format_audit_log_response,
    format_exam_response,
    format_question_response,
    record_question_audit_log,
)
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import (
    ActivityResponse,
    BatchApproveRequest,
    BloomLevelStat,
    BloomTaxonomyResponse,
    CreateExamRecordRequest,
    ExamAuditLogDB,
    ExamDB,
    ExamVariantDB,
    ExportBundleRequest,
    ExportDocxRequest,
    ExportOmrRequest,
    ExportPdfRequest,
    ExportQtiRequest,
    GenerateVariantsRequest,
    LearningOutcomeDB,
    OptionSchema,
    QuestionAuditLogDB,
    QuestionAuditLogResponse,
    QuestionCreateSchema,
    QuestionDB,
    QuestionReviewRequest,
    QuestionStatusUpdate,
    QuestionUpdateSchema,
    SCHEMA_NAME,
    SubjectDB,
    SubjectResponse,
    SystemActivityDB,
    UnifiedExportRequest,
    UserWorkspaceSyncDB,
    WorkspaceSyncRequest,
)
from ..shuffler import ExamShuffler

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]



@router.post(
    "/generate-variants",
    tags=["quanta_tool"],
    description="Trộn đề thi ngẫu nhiên thành nhiều mã đề từ danh sách câu hỏi đã chọn.",
)
@router.post("/shuffle")
@router.post("/exams/generate-variants")
@router.post("/exams/shuffle")
def generate_variants(req: GenerateVariantsRequest, db: Session = Depends(get_db)):
    target_ids = req.selectedQuestionIds or req.questionIds
    resolved_questions = _resolve_questions(req.questions, target_ids, db)

    if not resolved_questions:
        raise HTTPException(status_code=400, detail="Không tìm thấy câu hỏi nào để tạo mã đề thi.")

    variants_data = ExamShuffler.generate_variants(
        questions=resolved_questions,
        exam_code_count=req.examCodeCount,
        base_exam_code=req.baseExamCode,
        shuffle_questions=req.shuffleQuestions,
        shuffle_options=req.shuffleOptions
    )
    return variants_data


# EXPORT ENDPOINTS (Word, PDF, QTI, Unified)
@router.post("/export/word")
def export_word(
    req: ExportDocxRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất đề thi")
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    docx_bytes = WordExamExporter.generate_docx(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        exam_code=req.get_code(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        include_answer_key=req.get_include_answer_key(),
        include_explanation=req.get_include_explanation(),
        include_omr_sheet=req.get_include_omr_sheet()
    )

    filename = f"De_Thi_{req.get_code()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.post("/export/pdf")
def export_pdf(
    req: ExportPdfRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất đề thi")
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    pdf_bytes = PDFExamExporter.generate_pdf(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        exam_code=req.get_code(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        include_answer_key=req.get_include_answer_key(),
        include_explanation=req.get_include_explanation(),
        include_omr_sheet=req.get_include_omr_sheet()
    )

    filename = f"De_Thi_{req.get_code()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@router.post("/export/omr")
@router.post("/exams/export/omr")
@router.post("/api/v1/exams/export/omr")
def export_omr_sheet(
    req: ExportOmrRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Xuất riêng Phiếu trả lời trắc nghiệm OMR động chuẩn 2025 (PDF hoặc DOCX, đồng bộ 100%)."""
    role = _assert_exam_staff_access(current_user, "xuất phiếu OMR")
    req_qs = list(req.questions) if req.questions else None
    req_qids = req.selectedQuestionIds or req.selected_question_ids
    subj = req.get_subject()
    exam_id = req.get_exam_id()
    if exam_id and not req_qs:
        exam_row = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
        if not exam_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy đề thi theo examId.")
        owner_aliases = _resolve_exam_owner_aliases(current_user)
        if role == "lecturer" and str(exam_row.user_id) not in owner_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xuất phiếu OMR cho đề thi của giảng viên khác.")
        snap = getattr(exam_row, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        if isinstance(snap, list) and snap:
            req_qs = snap
        if not req_qids and exam_row.selected_question_ids:
            req_qids = exam_row.selected_question_ids
        if not (req.subjectName or req.subject) and exam_row.subject:
            subj = exam_row.subject

    resolved_qs = _resolve_questions(req_qs, req_qids, db) if (req_qs or req_qids) else []
    fmt = req.get_format()
    exam_code = req.get_code()
    exam_std = req.get_exam_standard()
    part_mode = req.get_part_numbering_mode()
    shared_blank = req.get_shared_blank_code()
    ts = _vn_now().strftime("%Y%m%d_%H%M%S")
    if fmt == "docx":
        docx_bytes = WordExamExporter.generate_omr_50_docx(
            university=req.get_university(),
            faculty=req.get_faculty(),
            subject=subj,
            exam_code=exam_code,
            questions=resolved_qs or None,
            exam_standard=exam_std,
            part_numbering_mode=part_mode,
            shared_blank_code=shared_blank,
        )
        filename = f"Phieu_Tra_Loi_OMR_{exam_code or 'Chung'}_{ts}.docx"
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    pdf_bytes = PDFExamExporter.generate_omr_50_pdf(
        university=req.get_university(),
        faculty=req.get_faculty(),
        subject=subj,
        exam_code=exam_code,
        questions=resolved_qs or None,
        exam_standard=exam_std,
        part_numbering_mode=part_mode,
        shared_blank_code=shared_blank,
    )
    filename = f"Phieu_Tra_Loi_OMR_{exam_code or 'Chung'}_{ts}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@router.post("/export/bundle")
@router.post("/exams/bundle")
@router.post("/exams/export/bundle")
@router.post("/api/v1/exams/export/bundle")
def export_exam_bundle(
    req: ExportBundleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Đóng gói toàn bộ tài nguyên khảo thí (PDF, DOCX, OMR động, Ma trận đáp án, LMS QTI 2.1 nếu bật) thành file ZIP."""
    _assert_exam_staff_access(current_user, "xuất trọn bộ gói đề thi")
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        exam_code_count=req.get_exam_code_count(),
        base_exam_code=req.get_base_code(),
        shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
        shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
        include_answer_key=req.includeAnswerKey if req.includeAnswerKey is not None else True,
        include_explanation=req.includeExplanation if req.includeExplanation is not None else True,
        include_omr_sheet=req.includeOmrSheet if req.includeOmrSheet is not None else True,
        include_qti=_is_qti_export_enabled(),
    )

    filename = f"Bo_De_Thi_Khao_Thi_{_vn_now().strftime('%Y%m%d_%H%M%S')}.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )
def _is_qti_export_enabled() -> bool:
    try:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from shared.db_compat import open_db_connection
        admin_db = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db")
        )
        conn = open_db_connection(admin_db, search_path="admin,public", readonly=True, timeout=2.0)
        if not conn:
            return True
        try:
            row = conn.execute(
                "SELECT value FROM admin_configs WHERE key = ?",
                ("system_master_config",),
            ).fetchone()
            if row and row[0]:
                cfg = json.loads(row[0])
                flags = cfg.get("feature_flags") if isinstance(cfg, dict) else None
                if isinstance(flags, dict) and isinstance(flags.get("qti_export_enabled"), bool):
                    return flags["qti_export_enabled"]
        finally:
            conn.close()
    except Exception:
        pass
    return True


@router.post("/export/qti")
@router.post("/exams/export/qti")
@router.post("/api/v1/exams/export/qti")
def export_qti(
    req: ExportQtiRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất gói LMS QTI 2.1")
    if not _main()._is_qti_export_enabled():
        raise HTTPException(
            status_code=403,
            detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
        )
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    exam_standard = (req.config or {}).get("examStandard") or (req.config or {}).get("exam_standard")
    part_numbering_mode = (req.config or {}).get("partNumberingMode") or (req.config or {}).get("part_numbering_mode") or "restart"
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")
    qti_format = (req.format or "zip").lower()

    if qti_format in ("zip", "package", "bundle"):
        # Xuất gói IMS QTI 2.1 Content Package chuẩn LMS
        zip_bytes = QTIExporter.export_qti21_package_zip(title=req.title, questions=questions)
        filename = f"Goi_LMS_QTI_2.1_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    else:
        # Xuất file Moodle XML trực tiếp
        xml_content = QTIExporter.export_canvas_moodle_xml(title=req.title, questions=questions)
        filename = f"quiz_export_{timestamp}.xml"
        return Response(
            content=xml_content,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )


def _split_separated_variant_parts(
    questions: List[Dict[str, Any]],
    exam_standard: Optional[str],
    paper_meta: Dict[str, Any],
    export_part_scope: str,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Tách 1 mã đề hỗn hợp thành (phần Trắc nghiệm, phần Tự luận) khi xuất ZIP riêng từng phần."""
    if export_part_scope != "separate_sheets":
        return [], []
    from ..exporters.blueprint_helpers import partition_exam_questions as _part_qs
    v_omr, v_written, _, _, _ = _part_qs(
        questions,
        exam_standard,
        preserve_order=bool(paper_meta.get("customSectionOrder") or paper_meta.get("custom_section_order")),
    )
    return v_omr, v_written
