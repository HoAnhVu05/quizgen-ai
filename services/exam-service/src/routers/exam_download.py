# -*- coding: utf-8 -*-
"""Saved exam download endpoint with saved ExamVariantDB reconstruction & RFC 5987 headers."""

from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import (
    _assert_exam_staff_access,
    _resolve_exam_owner_aliases,
    _resolve_questions,
    build_attachment_headers,
)
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import ExamDB, ExamVariantDB

router = APIRouter()
_OPT_LABELS = ["A", "B", "C", "D", "E", "F", "G", "H"]


def _qti_enabled() -> bool:
    main_mod = sys.modules.get(f"{__package__.rsplit('.', 1)[0]}.main") if __package__ else None
    fn = getattr(main_mod, "_is_qti_export_enabled", None)
    return bool(fn()) if callable(fn) else True


def _parse_json_list(val: Any) -> List[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val or "[]")
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def _reconstruct_saved_variants(db: Session, exam: ExamDB, questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rebuild exact saved ExamVariantDB ordering, option permutations, and answer keys."""
    rows = (
        db.query(ExamVariantDB)
        .filter(ExamVariantDB.exam_id == exam.id)
        .order_by(ExamVariantDB.exam_code.asc())
        .all()
    )
    if not rows:
        return []
    q_by_id = {str(q.get("id")): q for q in questions if isinstance(q, dict) and q.get("id")}
    rebuilt: List[Dict[str, Any]] = []
    for v in rows:
        seq = _parse_json_list(v.question_sequence)
        perms_raw = _parse_json_list(v.options_permutation)
        perm_map: Dict[str, List[str]] = {}
        for entry in perms_raw:
            if isinstance(entry, dict):
                for qid, opt_ids in entry.items():
                    if isinstance(opt_ids, list):
                        perm_map[str(qid)] = [str(oid) for oid in opt_ids]

        ordered_qs: List[Dict[str, Any]] = []
        if seq:
            for qid in seq:
                base_q = q_by_id.get(str(qid))
                if base_q is None:
                    continue
                q_copy = copy.deepcopy(base_q)
                opt_order = perm_map.get(str(qid))
                opts = q_copy.get("options") or []
                if opt_order and isinstance(opts, list) and opts:
                    opt_by_id = {str(o.get("id")): o for o in opts if isinstance(o, dict) and o.get("id") is not None}
                    reordered = [opt_by_id[oid] for oid in opt_order if oid in opt_by_id]
                    remaining = [o for o in opts if isinstance(o, dict) and str(o.get("id")) not in set(opt_order)]
                    final_opts = reordered + remaining
                    for oi, opt in enumerate(final_opts):
                        opt["label"] = _OPT_LABELS[oi] if oi < len(_OPT_LABELS) else str(oi + 1)
                    q_copy["options"] = final_opts
                ordered_qs.append(q_copy)
        if not ordered_qs:
            ordered_qs = copy.deepcopy(questions)

        ans_keys = _parse_json_list(v.answer_keys)
        norm_keys = []
        for idx, ak in enumerate(ans_keys, 1):
            if isinstance(ak, dict):
                opt_val = ak.get("correctOption") or ak.get("answer") or ""
                norm_keys.append({**ak, "questionNumber": ak.get("questionNumber") or ak.get("question") or idx, "correctOption": str(opt_val)})
        rebuilt.append({
            "examCode": str(v.exam_code),
            "questionCount": len(ordered_qs),
            "questions": ordered_qs,
            "answerKey": norm_keys,
        })
    return rebuilt


@router.get("/exams/{exam_id}/download")
@router.get("/api/v1/exams/{exam_id}/download")
def download_saved_exam(
    exam_id: str,
    format: str = Query("zip", pattern="^(zip|pdf|docx|qti)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Tải lại bộ đề thi đã lưu trữ theo định dạng yêu cầu (zip, pdf, docx, qti), bảo toàn biến thể đã lưu."""
    role = _assert_exam_staff_access(current_user, "tải đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi với ID tương ứng.")

    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    if role == "lecturer" and str(exam.user_id or "").strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền tải đề thi của giảng viên khác.")

    snap = _parse_json_list(getattr(exam, "questions_snapshot", None))
    q_ids = exam.selected_question_ids or []
    questions = _resolve_questions(snap if snap else None, q_ids, db, current_user=current_user)
    if not questions:
        raise HTTPException(status_code=400, detail="Không tìm thấy câu hỏi thuộc gói đề thi này.")

    saved_variants = _reconstruct_saved_variants(db, exam, questions)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    export_fmt = format.lower()
    exam_code = saved_variants[0]["examCode"] if saved_variants else str(exam.exam_codes[0] if exam.exam_codes else "101")
    uni = exam.university or "ĐẠI HỌC QUỐC GIA"
    fac = exam.faculty or "Khoa Kinh tế & Quản trị"
    dur = exam.duration_minutes or 60

    if export_fmt in ("zip", "bundle"):
        zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
            exam_title=exam.title, subject=exam.subject, questions=questions,
            university=uni, faculty=fac, duration_minutes=dur,
            exam_code_count=len(exam.exam_codes) if exam.exam_codes else 4,
            base_exam_code=int(exam_code) if exam_code.isdigit() else 101,
            include_answer_key=True, include_explanation=True, include_omr_sheet=True,
            include_qti=_qti_enabled(),
            precomputed_variants=saved_variants or None,
        )
        return Response(content=zip_bytes, media_type="application/zip", headers=build_attachment_headers(f"Bo_De_Thi_{exam_id}_{timestamp}.zip"))

    if export_fmt == "pdf":
        if len(saved_variants) > 1:
            pdf_bytes = PDFExamExporter.generate_multi_pdf(
                variants=saved_variants, exam_title=exam.title, subject=exam.subject,
                university=uni, faculty=fac, duration_minutes=dur,
                include_answer_key=True, include_explanation=False, include_omr_sheet=True,
            )
            fname = f"De_Thi_{len(saved_variants)}_MaDe_{timestamp}.pdf"
        else:
            v_qs = saved_variants[0]["questions"] if saved_variants else questions
            pdf_bytes = PDFExamExporter.generate_pdf(
                exam_title=exam.title, subject=exam.subject, exam_code=exam_code, questions=v_qs,
                university=uni, faculty=fac, duration_minutes=dur,
                include_answer_key=True, include_explanation=False, include_omr_sheet=True,
            )
            fname = f"De_Thi_{exam_code}_{timestamp}.pdf"
        return Response(content=pdf_bytes, media_type="application/pdf", headers=build_attachment_headers(fname))

    if export_fmt == "qti":
        if not _qti_enabled():
            raise HTTPException(status_code=403, detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên.")
        zip_bytes = QTIExporter.export_qti21_package_zip(title=exam.title, questions=questions)
        return Response(content=zip_bytes, media_type="application/zip", headers=build_attachment_headers(f"Goi_LMS_QTI_2.1_{exam_code}_{timestamp}.zip"))

    if len(saved_variants) > 1:
        docx_bytes = WordExamExporter.generate_multi_docx(
            variants=saved_variants, exam_title=exam.title, subject=exam.subject,
            university=uni, faculty=fac, duration_minutes=dur,
            include_answer_key=True, include_explanation=False, include_omr_sheet=True,
        )
        fname = f"De_Thi_{len(saved_variants)}_MaDe_{timestamp}.docx"
    else:
        v_qs = saved_variants[0]["questions"] if saved_variants else questions
        docx_bytes = WordExamExporter.generate_docx(
            exam_title=exam.title, subject=exam.subject, exam_code=exam_code, questions=v_qs,
            university=uni, faculty=fac, duration_minutes=dur,
            include_answer_key=True, include_explanation=False, include_omr_sheet=True,
        )
        fname = f"De_Thi_{exam_code}_{timestamp}.docx"
    return Response(content=docx_bytes, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers=build_attachment_headers(fname))
