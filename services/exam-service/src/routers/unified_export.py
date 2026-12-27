# -*- coding: utf-8 -*-
"""Unified multi-format exam export endpoint."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import _assert_exam_staff_access, _resolve_exam_owner_aliases, _resolve_questions, _vn_now
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.omr_sheet_builder import has_machine_scorable_omr
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import ExamDB, QuestionDB, SystemActivityDB, UnifiedExportRequest
from ..shuffler import ExamShuffler

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]



@router.post(
    "/export/unified",
    tags=["quanta_tool"],
    description="Xuất đề thi hợp nhất sang định dạng Word (.docx), PDF Vector, OMR, QTI hoặc gói ZIP nhiều mã đề.",
)
@router.post("/export")
@router.post("/exams/export")
def unified_export(
    req: UnifiedExportRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "xuất đề thi")
    current_user_id = str(current_user.get("user_id") or "")
    owner_aliases = _resolve_exam_owner_aliases(current_user)
    req_questions = req.questions
    req_qids = req.selectedQuestionIds or req.selected_question_ids
    target_exam_id = req.get_exam_id()
    exam_row = None
    if target_exam_id:
        exam_row = db.query(ExamDB).filter(ExamDB.id == target_exam_id).first()
        if not exam_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi đề thi theo exam_id.")
        if role == "lecturer" and str(exam_row.user_id) not in owner_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xuất đề thi của giảng viên khác.")
        if not req_questions:
            snap = getattr(exam_row, "questions_snapshot", None)
            if isinstance(snap, str):
                try:
                    snap = json.loads(snap or "[]")
                except Exception:
                    snap = []
            if isinstance(snap, list) and snap:
                req_questions = snap
        if not req_qids:
            saved_qids = exam_row.selected_question_ids if isinstance(exam_row.selected_question_ids, list) else json.loads(exam_row.selected_question_ids or "[]")
            if isinstance(saved_qids, list) and saved_qids:
                req_qids = saved_qids
        if not (req.examTitle or req.exam_title or req.title) and exam_row.title:
            req.examTitle = exam_row.title
        if not (req.subjectName or req.subject) and exam_row.subject:
            req.subjectName = exam_row.subject
    questions = _resolve_questions(req_questions, req_qids, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi trống.")

    export_fmt = (req.format or "docx").lower()

    # Tự động ghi nhật ký hệ thống & audit logs
    try:
        act_id = f"act-{uuid.uuid4().hex[:8]}"
        db.add(SystemActivityDB(
            id=act_id,
            user_id=current_user_id,
            action_type="export_exam",
            title=f"Xuất bản đề thi ({export_fmt.upper()})",
            detail=f"{req.subjectName or 'Đề thi'} - {len(questions)} câu - {req.examCodeCount or 1} mã đề",
            icon_name="Download",
            badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        ))
        db.commit()
    except Exception as exp_err:
        logger.warning("[EXAM-SERVICE] Failed to record export activity: %s", exp_err)

    university_name = req.get_university()
    faculty_name = req.get_faculty()
    exam_title = req.get_title()
    subject_name = req.get_subject()
    exam_code = req.get_code()
    duration_minutes = req.get_duration()
    include_answer_key = req.get_include_answer_key()
    include_explanation = req.get_include_explanation()
    include_omr = req.get_include_omr_sheet()
    omr_mode = req.get_omr_mode()

    exam_standard = req.get_exam_standard()
    part_numbering_mode = (req.config or {}).get("partNumberingMode") or (req.config or {}).get("part_numbering_mode") or "restart"
    exam_language = (req.config or {}).get("examLanguage") or (req.config or {}).get("exam_language")
    export_part_scope = str((req.config or {}).get("exportPartScope") or (req.config or {}).get("export_part_scope") or "all").strip()
    raw_meta = (req.config or {}).get("customPaperConfig") or (req.config or {}).get("paperMeta") or {}
    paper_meta: Dict[str, Any] = dict(raw_meta) if isinstance(raw_meta, dict) else {}
    if export_part_scope == "separate_sheets":
        paper_meta["separatePartSheets"] = True
    selected_codes = req.get_selected_codes()
    merge_mode = req.get_merge_mode()
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")

    # Chuẩn bị danh sách biến thể cần xuất (tôn trọng lựa chọn 1/4, 2/4, 3/4, 4/4 và giữ đúng thứ tự Preview)
    selected_variants: List[Dict[str, Any]] = []
    if req.variants and isinstance(req.variants, list):
        for v in req.variants:
            if not isinstance(v, dict):
                continue
            v_code = str(v.get("examCode") or v.get("exam_code") or exam_code)
            v_qs = v.get("questions") or questions
            if not selected_codes or v_code in selected_codes:
                selected_variants.append({"examCode": v_code, "questions": v_qs})
    if not selected_variants:
        if selected_codes and len(selected_codes) > 1:
            shuffled_res = ExamShuffler.generate_variants(
                questions=questions,
                exam_code_count=max(len(selected_codes), req.get_exam_code_count()),
                base_exam_code=req.get_base_code(),
                shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
                shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
            )
            all_vars = shuffled_res.get("variants") or []
            filtered = [v for v in all_vars if str(v.get("examCode")) in selected_codes]
            selected_variants = filtered or all_vars[:len(selected_codes)]
        else:
            single_code = selected_codes[0] if selected_codes else exam_code
            selected_variants = [{"examCode": single_code, "questions": questions}]

    code_label = selected_variants[0]["examCode"] if len(selected_variants) == 1 else f"{len(selected_variants)}_MaDe"

    if export_fmt in ("omr", "omr_pdf", "omr_docx"):
        omr_code = "" if (len(selected_variants) > 1 and omr_mode == "single_shared") else selected_variants[0]["examCode"]
        shared_blank = len(selected_variants) > 1 and omr_mode == "single_shared"
        if export_fmt == "omr_docx":
            omr_bytes = WordExamExporter.generate_omr_50_docx(
                university=university_name, faculty=faculty_name, subject=subject_name,
                exam_code=omr_code, questions=questions, exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode, shared_blank_code=shared_blank,
            )
            return Response(
                content=omr_bytes,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": f'attachment; filename="Phieu_Tra_Loi_OMR_{code_label}_{timestamp}.docx"'},
            )
        omr_bytes = PDFExamExporter.generate_omr_50_pdf(
            university=university_name, faculty=faculty_name, subject=subject_name,
            exam_code=omr_code, questions=questions, exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode, shared_blank_code=shared_blank,
        )
        return Response(
            content=omr_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="Phieu_Tra_Loi_OMR_{code_label}_{timestamp}.pdf"'},
        )

    if export_fmt in ("zip", "bundle"):
        zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
            exam_title=exam_title,
            subject=subject_name,
            questions=questions,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            exam_code_count=req.get_exam_code_count(),
            base_exam_code=req.get_base_code(),
            shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
            shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
            include_qti=_main()._is_qti_export_enabled(),
        )
        filename = f"Bo_De_Thi_{exam_code}_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    elif export_fmt == "pdf":
        is_sep_zip = merge_mode == "zip" and (len(selected_variants) > 1 or export_part_scope == "separate_sheets")
        if is_sep_zip:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                per_var_omr = bool(include_omr and omr_mode == "per_variant")
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    p1_qs, p2_qs = _main()._split_separated_variant_parts(v_qs, exam_standard, paper_meta, export_part_scope)
                    if p1_qs and p2_qs:
                        single_meta = {**paper_meta, "separatePartSheets": False}
                        p1_pdf = PDFExamExporter.generate_pdf(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p1_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        p2_pdf = PDFExamExporter.generate_pdf(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p2_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=False, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan1_TracNghiem.pdf", p1_pdf)
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan2_TuLuan.pdf", p2_pdf)
                        continue
                    v_pdf = PDFExamExporter.generate_pdf(
                        exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=v_qs,
                        university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                        include_answer_key=include_answer_key, include_explanation=include_explanation,
                        include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=paper_meta,
                    )
                    zf.writestr(f"De_Thi_MaDe_{v_code}.pdf", v_pdf)
                if include_omr and omr_mode == "single_shared" and has_machine_scorable_omr(selected_variants[0]["questions"], exam_standard):
                    shared_pdf_omr = PDFExamExporter.generate_omr_50_pdf(
                        university=university_name, faculty=faculty_name, subject=subject_name,
                        exam_code="" if len(selected_variants) > 1 else str(selected_variants[0]["examCode"]),
                        questions=selected_variants[0]["questions"], exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, shared_blank_code=len(selected_variants) > 1,
                    )
                    zf.writestr("Phieu_Tra_Loi_OMR.pdf", shared_pdf_omr)
            zip_buf.seek(0)
            filename = f"Bo_De_PDF_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        pdf_bytes = PDFExamExporter.generate_multi_pdf(
            variants=selected_variants,
            exam_title=exam_title,
            subject=subject_name,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
        )
        filename = f"De_Thi_{code_label}_{timestamp}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    elif export_fmt == "qti":
        if not _main()._is_qti_export_enabled():
            raise HTTPException(
                status_code=403,
                detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
            )
        if len(selected_variants) > 1:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_zip = QTIExporter.export_qti21_package_zip(
                        title=f"{exam_title} - Ma {v_code}",
                        questions=variant["questions"],
                        exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode,
                        exam_language=exam_language,
                        include_answer_key=include_answer_key,
                        include_explanation=include_explanation,
                    )
                    zf.writestr(f"Goi_LMS_QTI_2.1_MaDe_{v_code}.zip", v_zip)
            zip_buf.seek(0)
            filename = f"Goi_LMS_QTI_2.1_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        zip_bytes = QTIExporter.export_qti21_package_zip(
            title=exam_title,
            questions=selected_variants[0]["questions"],
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
        )
        filename = f"Goi_LMS_QTI_2.1_{code_label}_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    else:
        is_sep_zip = merge_mode == "zip" and (len(selected_variants) > 1 or export_part_scope == "separate_sheets")
        if is_sep_zip:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                per_var_omr = bool(include_omr and omr_mode == "per_variant")
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    p1_qs, p2_qs = _main()._split_separated_variant_parts(v_qs, exam_standard, paper_meta, export_part_scope)
                    if p1_qs and p2_qs:
                        single_meta = {**paper_meta, "separatePartSheets": False}
                        p1_docx = WordExamExporter.generate_docx(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p1_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        p2_docx = WordExamExporter.generate_docx(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p2_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=False, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan1_TracNghiem.docx", p1_docx)
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan2_TuLuan.docx", p2_docx)
                        continue
                    v_docx = WordExamExporter.generate_docx(
                        exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=v_qs,
                        university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                        include_answer_key=include_answer_key, include_explanation=include_explanation,
                        include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=paper_meta,
                    )
                    zf.writestr(f"De_Thi_MaDe_{v_code}.docx", v_docx)
                if include_omr and omr_mode == "single_shared" and has_machine_scorable_omr(selected_variants[0]["questions"], exam_standard):
                    shared_docx_omr = WordExamExporter.generate_omr_50_docx(
                        university=university_name, faculty=faculty_name, subject=subject_name,
                        exam_code="" if len(selected_variants) > 1 else str(selected_variants[0]["examCode"]),
                        questions=selected_variants[0]["questions"], exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, shared_blank_code=len(selected_variants) > 1,
                    )
                    zf.writestr("Phieu_Tra_Loi_OMR.docx", shared_docx_omr)
            zip_buf.seek(0)
            filename = f"Bo_De_Word_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        docx_bytes = WordExamExporter.generate_multi_docx(
            variants=selected_variants,
            exam_title=exam_title,
            subject=subject_name,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
        )
        filename = f"De_Thi_{code_label}_{timestamp}.docx"
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
