# -*- coding: utf-8 -*-
"""
Quanta Copilot Media & Document Export Helpers:
- Fix #3: Lưu trữ ảnh/tệp đính kèm chat xuống ổ đĩa (data/chat_uploads/) thay vì strip base64.
- Fix #5 & SCRUM-145: Xuất trực tiếp bộ câu hỏi từ Quanta ra file Microsoft Word (.docx) chuẩn khảo thí:
  * OpenXML w:cs và w:eastAsia trên mọi style/run cho hiển thị tiếng Việt sắc nét không bị lệch font.
  * Bộ chuyển đổi LaTeX sang Unicode Toán học trực quan (clean_latex_to_text).
  * Khử lỗi token hóa ký tự 'Ư' rác trước dấu câu.
  * Ánh xạ mã đáp án kỹ thuật (opt-a, opt-1) sang chữ cái A, B, C, D chuẩn mực.
  * Slug tiếng Việt không dấu cho tên tệp tải về sạch sẽ.
  * Header hành chính 2 cột (Bộ GD&ĐT / Trường, Môn thi, Mã đề) và bảng đáp án ma trận 5 cột.
"""

import base64
import io
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

_VN_TZ = timezone(timedelta(hours=7))


def _vn_now() -> datetime:
    """Trả về thời gian thực tế theo múi giờ Việt Nam (UTC+7) ổn định trên cả Windows lẫn container Linux UTC."""
    return datetime.now(_VN_TZ)

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

AI_DATA_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../data"))
CHAT_UPLOADS_DIR = os.path.join(AI_DATA_DIR, "chat_uploads")
CHAT_EXPORTS_DIR = os.path.join(AI_DATA_DIR, "chat_exports")

os.makedirs(CHAT_UPLOADS_DIR, exist_ok=True)
os.makedirs(CHAT_EXPORTS_DIR, exist_ok=True)

_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.ms-powerpoint": "ppt",
    "text/plain": "txt",
    "text/markdown": "md",
    "text/csv": "csv",
    "application/json": "json",
    "text/x-python": "py",
    "application/javascript": "js",
    "text/javascript": "js",
    "application/zip": "zip",
    "application/x-zip-compressed": "zip",
}

_SAFE_UPLOAD_EXTS = {
    "png", "jpg", "jpeg", "webp", "gif", "pdf",
    "docx", "doc", "xlsx", "xls", "pptx", "ppt",
    "txt", "md", "csv", "json", "py", "ts", "tsx", "js", "zip",
}


def persist_chat_attachments(
    attachments: Optional[List[Dict[str, Any]]],
    uploads_dir: Optional[str] = None,
) -> Optional[List[Dict[str, Any]]]:
    """
    Lưu ảnh/tệp đính kèm từ base64 data URI xuống ổ đĩa để đồng bộ đa thiết bị & reload.
    Trả về danh sách metadata nhẹ (chứa `url` thay cho `data` base64 khổng lồ).
    """
    if not uploads_dir:
        uploads_dir = CHAT_UPLOADS_DIR
    if not attachments:
        return None

    os.makedirs(uploads_dir, exist_ok=True)
    persisted: List[Dict[str, Any]] = []

    for att in attachments[:5]:
        mime = str(att.get("mimeType") or att.get("type") or "").lower().strip()
        item: Dict[str, Any] = {
            "id": att.get("id") or f"att-{uuid4().hex[:10]}",
            "name": att.get("name") or "attachment",
            "mimeType": mime or "application/octet-stream",
            "size": att.get("size") or 0,
        }

        existing_url = att.get("url")
        if isinstance(existing_url, str) and existing_url.startswith("/api/v1/ai/chat/uploads/"):
            item["url"] = existing_url
            persisted.append(item)
            continue

        raw_data = att.get("data") or ""
        if isinstance(raw_data, str) and raw_data.startswith("data:") and ";base64," in raw_data:
            try:
                header, b64_payload = raw_data.split(";base64,", 1)
                detected_mime = header.replace("data:", "").strip().lower()
                if not mime:
                    mime = detected_mime
                    item["mimeType"] = mime
                ext = _MIME_TO_EXT.get(mime)
                if not ext and mime.startswith("image/"):
                    cand_img = mime.split("/", 1)[1].split("+", 1)[0].lower().strip()
                    if cand_img in _SAFE_UPLOAD_EXTS:
                        ext = cand_img
                if not ext and "." in str(item["name"]):
                    cand_ext = str(item["name"]).rsplit(".", 1)[-1].lower().strip()
                    if cand_ext in _SAFE_UPLOAD_EXTS:
                        ext = cand_ext
                if ext == "svg" or ext not in _SAFE_UPLOAD_EXTS:
                    ext = None
                if ext:
                    decoded = base64.b64decode(b64_payload)
                    if len(decoded) <= 10 * 1024 * 1024:
                        filename = f"{uuid4().hex[:16]}.{ext}"
                        file_path = os.path.join(uploads_dir, filename)
                        with open(file_path, "wb") as f:
                            f.write(decoded)
                        item["url"] = f"/api/v1/ai/chat/uploads/{filename}"
                        item["size"] = len(decoded)
            except Exception as err:
                print(f"[AI-MEDIA] Warning persisting attachment {item['name']}: {err}")
        elif "url" not in item and isinstance(att.get("textContent"), str) and att.get("textContent"):
            try:
                raw_text = att["textContent"].encode("utf-8")
                if len(raw_text) <= 8 * 1024 * 1024:
                    cand_ext = str(item["name"]).rsplit(".", 1)[-1].lower().strip() if "." in str(item["name"]) else "txt"
                    ext = cand_ext if cand_ext in {"txt", "md", "csv", "json", "py", "ts", "tsx", "js"} else "txt"
                    filename = f"{uuid4().hex[:16]}.{ext}"
                    file_path = os.path.join(uploads_dir, filename)
                    with open(file_path, "wb") as f:
                        f.write(raw_text)
                    item["url"] = f"/api/v1/ai/chat/uploads/{filename}"
                    item["size"] = len(raw_text)
                    item["textContent"] = att["textContent"]
            except Exception as err:
                print(f"[AI-MEDIA] Warning persisting text attachment {item['name']}: {err}")

        # Fallback: giữ preview nhỏ nếu lưu file thất bại
        if "url" not in item and isinstance(raw_data, str) and raw_data.startswith("data:image/") and len(raw_data) < 150000:
            item["data"] = raw_data

        persisted.append(item)

    return persisted


try:
    from .copilot_media_text import (
        _clean_latex_for_word,
        _set_element_fonts,
        clean_latex_to_text,
        clean_stray_u,
        enforce_document_fonts,
        remove_vietnamese_diacritics,
        resolve_option_label,
        set_run_font,
        slugify_vietnamese_filename,
    )
    from .copilot_media_docx import (
        build_questions_docx_bytes,
        extract_questions_from_chat_text,
        save_questions_docx_file,
    )
except (ImportError, ValueError):
    from copilot_media_text import (
        _clean_latex_for_word,
        _set_element_fonts,
        clean_latex_to_text,
        clean_stray_u,
        enforce_document_fonts,
        remove_vietnamese_diacritics,
        resolve_option_label,
        set_run_font,
        slugify_vietnamese_filename,
    )
    from copilot_media_docx import (
        build_questions_docx_bytes,
        extract_questions_from_chat_text,
        save_questions_docx_file,
    )
