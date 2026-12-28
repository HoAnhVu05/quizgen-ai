"""Router xử lý tải lên và quét đề thi có sẵn trong Kênh học tập (Study Group)."""

from __future__ import annotations

import json
import os
import uuid
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import assert_group_owner, require_staff_actor
from ..database import get_db
from ..exam_file_parser import MAX_UPLOAD_EXAM_BYTES, parse_uploaded_exam_file
from ..exam_image_extractor import resolve_media_path
from ..models import StudyGroupDB, StudyUploadedExamDraftDB

router = APIRouter(prefix="/student/assignments", tags=["StudyAssignments"])

UPLOAD_CHUNK_BYTES = 64 * 1024


async def _read_upload_limited(upload: UploadFile, max_bytes: int = MAX_UPLOAD_EXAM_BYTES) -> bytes:
    """Đọc tệp tải lên theo từng chunk và trả HTTP 413 ngay khi vượt giới hạn."""
    buf = bytearray()
    while True:
        chunk = await upload.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        if len(buf) + len(chunk) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Dung lượng tệp vượt quá giới hạn 15MB.",
            )
        buf.extend(chunk)
    return bytes(buf)


def mark_uploaded_draft_assigned(
    db: Session,
    draft_id: Optional[str],
    group_ids: List[str],
) -> None:
    """Đánh dấu bản nháp đề tải lên đã được giao cho đúng nhóm học tập."""
    cleaned_id = (draft_id or "").strip()
    if not cleaned_id or not group_ids:
        return
    draft = db.execute(
        select(StudyUploadedExamDraftDB).filter_by(id=cleaned_id)
    ).scalar_one_or_none()
    if draft and draft.group_id in group_ids:
        draft.status = "assigned"


@router.post("/parse-uploaded-exam")
async def parse_uploaded_exam(
    group_id: str = Form(...),
    file: UploadFile = File(...),
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Quét file đề thi có sẵn (.docx/.pdf/.txt/ảnh) bằng Quanta AI riêng cho Kênh học tập."""
    grp = db.execute(select(StudyGroupDB).filter_by(id=group_id.strip())).scalar_one_or_none()
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, grp, db)

    file_name = (file.filename or "de_thi_tai_len").strip()
    raw_bytes = await _read_upload_limited(file)
    draft_id = f"udraft-{uuid.uuid4().hex[:10]}"
    try:
        parsed = await parse_uploaded_exam_file(file_name, raw_bytes, draft_id=draft_id)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except RuntimeError as re_err:
        raise HTTPException(status_code=503, detail=str(re_err)) from re_err

    lecturer_email = (actor.get("email") or grp.lecturer_email or "").strip().lower()
    draft = StudyUploadedExamDraftDB(
        id=draft_id,
        group_id=grp.id,
        lecturer_email=lecturer_email,
        file_name=file_name[:255],
        file_ext=os.path.splitext(file_name)[1].lower()[:16],
        file_size=len(raw_bytes),
        detected_title=str(parsed["detectedTitle"])[:255],
        questions_json=json.dumps(parsed["questions"], ensure_ascii=False),
        type_summary_json=json.dumps(parsed["typeSummary"], ensure_ascii=False),
        question_count=int(parsed["questionCount"]),
        status="parsed",
    )
    db.add(draft)
    db.commit()
    return {
        "success": True,
        "draftId": draft_id,
        "fileName": file_name,
        "detectedTitle": parsed["detectedTitle"],
        "questionCount": parsed["questionCount"],
        "typeSummary": parsed["typeSummary"],
        "questions": parsed["questions"],
        "imagePool": parsed.get("imagePool") or [],
    }


@router.get("/media/{draft_id}/{filename}")
def get_uploaded_exam_media(draft_id: str, filename: str):
    """Phục vụ ảnh đã tách/cắt từ đề thi tải lên (hỗ trợ thẻ <img> trình duyệt, chống path traversal)."""
    try:
        path = resolve_media_path(draft_id, filename)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except FileNotFoundError as fnf:
        raise HTTPException(status_code=404, detail=str(fnf)) from fnf
    return FileResponse(
        path=str(path),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )
