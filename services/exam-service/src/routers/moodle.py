# -*- coding: utf-8 -*-
"""Moodle XML export and Moodle Question Bank bridge endpoints."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import sys
import zipfile
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from shared.moodle_connection_store import canonical_moodle_user_id, infer_institution_name, serialize_moodle_connection_public
from shared.token_cipher import decrypt_secret_value, encrypt_secret_value

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import _assert_exam_staff_access, _resolve_exam_owner_aliases, _resolve_questions, _vn_now, build_attachment_headers
from ..exporters.moodle_xml_exporter import MoodleXMLExporter
from ..models import ExamDB, UserMoodleConnectionDB, _utc_now
from ..models_moodle_schemas import ExportMoodleXmlRequest, MoodleCoursesRequest, MoodleCredentialsConnectRequest, MoodlePushRequest
from ..moodle_client import MoodleBridgeError, MoodleClient

logger = logging.getLogger("exam-service.moodle")
router = APIRouter()


def _upsert_user_moodle_connection(
    db: Session, *, user_id: str, moodle_url: str, ws_token: str,
    institution_name: Optional[str], moodle_username: str, auth_method: str,
) -> UserMoodleConnectionDB:
    canonical_uid = canonical_moodle_user_id(user_id)
    clean_url = str(moodle_url or "").strip().rstrip("/")[:512]
    encrypted_token = encrypt_secret_value(str(ws_token).strip(), aad=canonical_uid)
    inst_name, username_clean, method_clean, now_utc = (
        infer_institution_name(clean_url, institution_name),
        str(moodle_username or "").strip()[:150],
        str(auth_method or "credentials").strip()[:30],
        _utc_now(),
    )
    row = db.query(UserMoodleConnectionDB).filter(UserMoodleConnectionDB.user_id == canonical_uid).first()
    if row is None:
        row = UserMoodleConnectionDB(
            user_id=canonical_uid, moodle_url=clean_url, institution_name=inst_name,
            moodle_username=username_clean, auth_method=method_clean,
            ws_token_encrypted=encrypted_token, created_at=now_utc, updated_at=now_utc,
        )
        db.add(row)
    else:
        row.moodle_url, row.institution_name = clean_url, inst_name
        row.moodle_username, row.auth_method = username_clean, method_clean
        row.ws_token_encrypted, row.updated_at = encrypted_token, now_utc
    db.commit()
    db.refresh(row)
    return row


def _load_user_moodle_connection(db: Session, user_id: str) -> Optional[Tuple[UserMoodleConnectionDB, str]]:
    canonical_uid = canonical_moodle_user_id(user_id)
    row = db.query(UserMoodleConnectionDB).filter(UserMoodleConnectionDB.user_id == canonical_uid).first()
    if row is None:
        return None
    try:
        token = decrypt_secret_value(row.ws_token_encrypted, aad=canonical_uid)
    except Exception as exc:
        logger.warning("Failed to decrypt saved Moodle token for user_id=%s: %s", canonical_uid, type(exc).__name__)
        return None
    return row, token


def _resolve_exam_snapshot_questions(
    questions: Optional[List[Dict[str, Any]]],
    exam_id: Optional[str],
    selected_qids: Optional[List[str]],
    db: Session,
    current_user: Dict[str, Any],
) -> List[Dict[str, Any]]:
    role = _assert_exam_staff_access(current_user, "xuất đề thi")
    owner_aliases = _resolve_exam_owner_aliases(current_user)
    raw_qs = questions
    if exam_id:
        exam_row = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
        if not exam_row:
            if not raw_qs:
                raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi đề thi theo exam_id.")
        else:
            owner_aliases_lower = {str(a).strip().lower() for a in owner_aliases if str(a).strip()}
            if role == "lecturer" and str(exam_row.user_id or "").strip().lower() not in owner_aliases_lower:
                raise HTTPException(status_code=403, detail="Bạn không có quyền xuất đề thi của giảng viên khác.")
            if not raw_qs:
                snap = getattr(exam_row, "questions_snapshot", None)
                if isinstance(snap, str):
                    try:
                        snap = json.loads(snap or "[]")
                    except Exception:
                        snap = []
                if isinstance(snap, list) and snap:
                    raw_qs = snap
    resolved = _resolve_questions(raw_qs, selected_qids, db, current_user=current_user)
    if not resolved:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")
    return resolved


def build_moodle_xml_response(
    *,
    exam_title: str,
    subject_name: str,
    selected_variants: List[Dict[str, Any]],
    merge_mode: str,
    code_label: str,
    timestamp: str,
    exam_standard: Optional[str],
    exam_language: Optional[str],
    include_explanation: bool,
    true_false_mode: str,
) -> Response:
    tf_mode = "split" if str(true_false_mode or "cloze").lower() == "split" else "cloze"
    if len(selected_variants) > 1 and merge_mode == "zip":
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for variant in selected_variants:
                v_code = str(variant["examCode"])
                v_qs = variant["questions"]
                xml_str = MoodleXMLExporter.export_moodle_xml(
                    title=f"{exam_title} - Mã đề {v_code}",
                    questions=v_qs,
                    exam_standard=exam_standard,
                    exam_language=exam_language,
                    include_explanation=include_explanation,
                    true_false_mode=tf_mode,
                    category_name=f"{subject_name} - MaDe {v_code}",
                )
                zf.writestr(f"UTH_Courses_Moodle_MaDe_{v_code}.xml", xml_str.encode("utf-8"))
        zip_buf.seek(0)
        return Response(
            content=zip_buf.getvalue(),
            media_type="application/zip",
            headers=build_attachment_headers(f"UTH_Courses_Moodle_{code_label}_{timestamp}.zip"),
        )

    if len(selected_variants) > 1:
        xml_str = MoodleXMLExporter.export_multi_variant_moodle_xml(
            selected_variants, exam_title=exam_title, subject_name=subject_name or exam_title,
            exam_standard=exam_standard, exam_language=exam_language,
            include_explanation=include_explanation, true_false_mode=tf_mode,
        )
    else:
        xml_str = MoodleXMLExporter.export_moodle_xml(
            title=f"{exam_title} - Mã đề {selected_variants[0]['examCode']}",
            questions=selected_variants[0]["questions"], exam_standard=exam_standard,
            exam_language=exam_language, include_explanation=include_explanation,
            true_false_mode=tf_mode, category_name=subject_name or exam_title,
        )
    return Response(
        content=xml_str.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers=build_attachment_headers(f"UTH_Courses_Moodle_{code_label}_{timestamp}.xml"),
    )


@router.post("/export/moodle-xml")
@router.post("/exams/export/moodle-xml")
@router.post("/api/v1/exams/export/moodle-xml")
def export_moodle_xml(
    req: ExportMoodleXmlRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất đề thi Moodle XML")
    cfg = req.config if isinstance(req.config, dict) else {}
    exam_title = req.examTitle or str(cfg.get("examTitle") or req.title or "De_Thi_UTH_Courses")
    subject_name = req.subjectName or str(cfg.get("subjectName") or req.categoryName or exam_title)
    include_exp = (
        bool(cfg["includeExplanation"])
        if "includeExplanation" in cfg
        else (True if req.includeExplanation is None else bool(req.includeExplanation))
    )
    tf_mode = str(cfg.get("trueFalseMode") or req.trueFalseMode or "cloze")
    exam_standard = req.examStandard or cfg.get("examStandard")
    exam_language = req.examLanguage or cfg.get("examLanguage")
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")

    if req.variants and isinstance(req.variants, list):
        selected_variants = [
            {"examCode": str(v.get("examCode") or "101"), "questions": v.get("questions") or []}
            for v in req.variants
            if isinstance(v, dict) and v.get("questions")
        ]
        if selected_variants:
            code_label = (
                selected_variants[0]["examCode"]
                if len(selected_variants) == 1
                else f"{len(selected_variants)}_MaDe"
            )
            return build_moodle_xml_response(
                exam_title=exam_title,
                subject_name=subject_name,
                selected_variants=selected_variants,
                merge_mode=str(req.mergeMode or cfg.get("mergeMode") or "single"),
                code_label=code_label,
                timestamp=timestamp,
                exam_standard=exam_standard,
                exam_language=exam_language,
                include_explanation=include_exp,
                true_false_mode=tf_mode,
            )

    resolved = _resolve_exam_snapshot_questions(
        req.questions, req.examId, req.selectedQuestionIds, db, current_user
    )
    resolved_tf = "split" if tf_mode.lower() == "split" else "cloze"
    xml_content = MoodleXMLExporter.export_moodle_xml(
        title=exam_title,
        questions=resolved,
        exam_standard=exam_standard,
        exam_language=exam_language,
        include_explanation=include_exp,
        true_false_mode=resolved_tf,
        category_name=req.categoryName or subject_name,
    )
    filename = f"UTH_Courses_Moodle_{timestamp}.xml"
    return Response(
        content=xml_content.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers=build_attachment_headers(filename),
    )


@router.get("/exams/moodle/connection")
@router.get("/api/v1/exams/moodle/connection")
def get_moodle_connection(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xem liên kết Moodle / UTH Courses")
    canonical_uid = canonical_moodle_user_id(current_user["user_id"])
    row = db.query(UserMoodleConnectionDB).filter(UserMoodleConnectionDB.user_id == canonical_uid).first()
    if row is None:
        return {"connected": False}
    return serialize_moodle_connection_public(row)


@router.delete("/exams/moodle/connection")
@router.delete("/api/v1/exams/moodle/connection")
def delete_moodle_connection(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "hủy liên kết Moodle / UTH Courses")
    canonical_uid = canonical_moodle_user_id(current_user["user_id"])
    row = db.query(UserMoodleConnectionDB).filter(UserMoodleConnectionDB.user_id == canonical_uid).first()
    if row is not None:
        db.delete(row)
        db.commit()
    return {"deleted": True, "connected": False}


@router.post("/exams/moodle/connect-credentials")
@router.post("/api/v1/exams/moodle/connect-credentials")
async def moodle_connect_credentials(
    req: MoodleCredentialsConnectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "kết nối Moodle / UTH Courses")
    try:
        tok = await MoodleClient.exchange_credentials_for_token(
            req.moodleUrl, req.username, req.password, req.service or "quizgen_bridge"
        )
        courses_res = await MoodleClient.fetch_courses(tok["moodleUrl"], tok["wsToken"])
        saved_row = _upsert_user_moodle_connection(
            db,
            user_id=current_user["user_id"],
            moodle_url=tok["moodleUrl"],
            ws_token=tok["wsToken"],
            institution_name=req.institutionName,
            moodle_username=tok.get("username") or req.username,
            auth_method="credentials",
        )
        return {
            "moodleUrl": tok["moodleUrl"],
            "courses": courses_res.get("courses", []),
            "connection": serialize_moodle_connection_public(saved_row),
        }
    except MoodleBridgeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)


@router.post("/exams/moodle/courses")
@router.post("/api/v1/exams/moodle/courses")
async def moodle_get_courses(
    req: MoodleCoursesRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "kết nối Moodle / UTH Courses")
    explicit_token = (req.wsToken or "").strip()
    if req.useSavedConnection or not explicit_token:
        loaded = _load_user_moodle_connection(db, current_user["user_id"])
        if loaded is None:
            raise HTTPException(status_code=404, detail="Chưa có liên kết Moodle nào được lưu cho tài khoản này.")
        saved_row, saved_token = loaded
        try:
            courses_res = await MoodleClient.fetch_courses(saved_row.moodle_url, saved_token)
            return {
                "moodleUrl": courses_res.get("moodleUrl", saved_row.moodle_url),
                "courses": courses_res.get("courses", []),
                "connection": serialize_moodle_connection_public(saved_row),
            }
        except MoodleBridgeError as err:
            raise HTTPException(status_code=err.status_code, detail=err.message)

    clean_url = (req.moodleUrl or "").strip()
    if not clean_url:
        raise HTTPException(status_code=400, detail="Vui lòng nhập đầy đủ Moodle URL và Web Service Token.")
    try:
        courses_res = await MoodleClient.fetch_courses(clean_url, explicit_token)
        saved_row = _upsert_user_moodle_connection(
            db,
            user_id=current_user["user_id"],
            moodle_url=courses_res.get("moodleUrl", clean_url),
            ws_token=explicit_token,
            institution_name=req.institutionName,
            moodle_username="",
            auth_method="token",
        )
        return {
            "moodleUrl": courses_res.get("moodleUrl", clean_url),
            "courses": courses_res.get("courses", []),
            "connection": serialize_moodle_connection_public(saved_row),
        }
    except MoodleBridgeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)


@router.post("/exams/moodle/push")
@router.post("/api/v1/exams/moodle/push")
async def moodle_push_exam(
    req: MoodlePushRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "đẩy đề sang Moodle / UTH Courses")
    explicit_url = (req.moodleUrl or "").strip()
    explicit_token = (req.wsToken or "").strip()
    if not req.useSavedConnection and explicit_url and explicit_token:
        target_url, target_token = explicit_url, explicit_token
    else:
        loaded = _load_user_moodle_connection(db, current_user["user_id"])
        if loaded is None:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng kết nối tài khoản Moodle ở Bước 1 trước khi đẩy đề.",
            )
        saved_row, target_token = loaded
        target_url = saved_row.moodle_url

    resolved = _resolve_exam_snapshot_questions(
        req.questions, req.examId, req.selectedQuestionIds, db, current_user
    )
    tf_mode = "split" if str(req.trueFalseMode or "cloze").lower() == "split" else "cloze"
    target_cat_id = int(req.categoryId or 0)
    include_category = target_cat_id <= 0
    xml_content = await asyncio.to_thread(
        MoodleXMLExporter.export_moodle_xml,
        title=req.title, questions=resolved, exam_standard=req.examStandard,
        exam_language=req.examLanguage,
        include_explanation=True if req.includeExplanation is None else bool(req.includeExplanation),
        true_false_mode=tf_mode,
        category_name=(req.categoryName or req.title) if include_category else None,
        include_category=include_category,
    )
    try:
        return await MoodleClient.push_moodle_xml(
            moodle_url=target_url,
            ws_token=target_token,
            course_id=req.courseId,
            category_id=target_cat_id,
            xml_content=xml_content,
        )
    except MoodleBridgeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)
