# -*- coding: utf-8 -*-
"""Saved exam CRUD and download endpoints."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import (
    _assert_exam_staff_access,
    _resolve_exam_owner_aliases,
    _resolve_questions,
    _upsert_exam_questions_to_db,
    _vn_now,
    format_exam_response,
    format_question_response,
)
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import CreateExamRecordRequest, ExamDB, ExamVariantDB, QuestionDB, SystemActivityDB

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/exams/{exam_id}/download")
@router.get("/api/v1/exams/{exam_id}/download")
def download_saved_exam(
    exam_id: str,
    format: str = Query("zip", pattern="^(zip|pdf|docx|qti)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Tải lại bộ đề thi đã lưu trữ theo định dạng yêu cầu (zip, pdf, docx, qti)."""
    role = _assert_exam_staff_access(current_user, "tải đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi với ID tương ứng.")

    owner_aliases = _resolve_exam_owner_aliases(current_user)
    if role == "lecturer" and str(exam.user_id) not in owner_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền tải đề thi của giảng viên khác.")

    snap = getattr(exam, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    q_ids = exam.selected_question_ids or []
    questions = _resolve_questions(snap if isinstance(snap, list) and snap else None, q_ids, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Không tìm thấy câu hỏi thuộc gói đề thi này.")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    export_fmt = format.lower()
    exam_code = str(exam.exam_codes[0] if exam.exam_codes else "101")

    if export_fmt in ("zip", "bundle"):
        zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
            exam_title=exam.title,
            subject=exam.subject,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            exam_code_count=len(exam.exam_codes) if exam.exam_codes else 4,
            base_exam_code=int(exam_code) if exam_code.isdigit() else 101,
            include_answer_key=True,
            include_explanation=True,
            include_omr_sheet=True,
            include_qti=_main()._is_qti_export_enabled(),
        )
        filename = f"Bo_De_Thi_{exam_id}_{timestamp}.zip"
        return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    elif export_fmt == "pdf":
        pdf_bytes = PDFExamExporter.generate_pdf(
            exam_title=exam.title,
            subject=exam.subject,
            exam_code=exam_code,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            include_answer_key=True,
            include_explanation=False,
            include_omr_sheet=True
        )
        filename = f"De_Thi_{exam_code}_{timestamp}.pdf"
        return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    elif export_fmt == "qti":
        if not _main()._is_qti_export_enabled():
            raise HTTPException(
                status_code=403,
                detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
            )
        zip_bytes = QTIExporter.export_qti21_package_zip(title=exam.title, questions=questions)
        filename = f"Goi_LMS_QTI_2.1_{exam_code}_{timestamp}.zip"
        return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    else:
        docx_bytes = WordExamExporter.generate_docx(
            exam_title=exam.title,
            subject=exam.subject,
            exam_code=exam_code,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            include_answer_key=True,
            include_explanation=False,
            include_omr_sheet=True
        )
        filename = f"De_Thi_{exam_code}_{timestamp}.docx"
        return Response(content=docx_bytes, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
