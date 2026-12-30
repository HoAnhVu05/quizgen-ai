# -*- coding: utf-8 -*-
"""Upload structural gate, precheck quota/tier, and temp file creation helpers."""

from __future__ import annotations

import logging
import os
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import select

from .abuse_guard import EXEMPT_ROLES, check_upload_allowed, record_violation_and_enforce
from .database import SessionLocal
from .doc_common import _get_system_max_upload_mb, get_user_plan_tier
from .doc_progress_helpers import _lazy_cleanup_stale_ocr_waits
from .models import DocumentDB
from .policy_config import get_tier_policy
from .storage_helpers import AUTH_DB_PATH

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _check_structural_gate_file(
    file_path: Path,
    filename: str,
    ext: str,
    total_bytes: int,
    max_bytes: int,
    max_pdf_pages: int,
) -> Dict[str, Any]:
    """Tầng 0 trên đĩa (0MB RAM đệm): kiểm tra magic byte, ZIP-bomb DOCX, PDF mật khẩu & DoS trang."""
    if _main().check_structural_gate is not _main()._ORIGINAL_CHECK_STRUCTURAL_GATE:
        return _main().check_structural_gate(file_path.read_bytes(), filename, ext, max_bytes, max_pdf_pages)

    if total_bytes <= 0 or not file_path.exists():
        return {
            "ok": False,
            "error": "Tệp rỗng (0 bytes). Vui lòng chọn tệp có nội dung hợp lệ.",
            "severity": "low",
            "violation_type": "empty_file",
        }
    if total_bytes > max_bytes:
        mb = round(max_bytes / (1024 * 1024))
        return {
            "ok": False,
            "error": f"Kích thước tệp vượt quá giới hạn dung lượng của gói ({mb} MB).",
            "severity": "low",
            "violation_type": "oversize_file",
        }

    ext_l = (ext or "").strip().lower()
    with open(file_path, "rb") as fh:
        head_bytes = fh.read(4096)

    if ext_l == "pdf":
        if not head_bytes.startswith(b"%PDF"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp PDF không hợp lệ hoặc đã bị đổi phần mở rộng.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        try:
            from . import pre_screener as _ps_mod
            fitz_mod = getattr(_ps_mod, "fitz", None)
        except Exception:
            fitz_mod = None
        if fitz_mod is not None and hasattr(fitz_mod, "open"):
            pdf_doc = None
            try:
                pdf_doc = fitz_mod.open(str(file_path))
                if pdf_doc.is_encrypted and not pdf_doc.authenticate(""):
                    return {
                        "ok": False,
                        "error": "Tài liệu PDF đang được bảo vệ bằng mật khẩu. Vui lòng gỡ mật khẩu trước khi tải lên.",
                        "severity": "low",
                        "violation_type": "encrypted_pdf",
                    }
                page_count = len(pdf_doc)
                if page_count <= 0:
                    return {
                        "ok": False,
                        "error": "Tệp PDF không chứa trang nào hợp lệ.",
                        "severity": "low",
                        "violation_type": "empty_pdf",
                    }
                if page_count > max_pdf_pages:
                    return {
                        "ok": False,
                        "error": f"Tệp PDF có {page_count} trang, vượt quá ngưỡng an toàn hệ thống ({max_pdf_pages} trang).",
                        "severity": "high",
                        "violation_type": "page_bomb_pdf",
                    }
                return {"ok": True, "page_count": page_count}
            except Exception as exc:
                return {
                    "ok": False,
                    "error": f"Không thể mở cấu trúc tệp PDF: {str(exc)[:140]}",
                    "severity": "low",
                    "violation_type": "corrupted_pdf",
                }
            finally:
                if pdf_doc is not None:
                    try:
                        pdf_doc.close()
                    except Exception:
                        pass
        return {"ok": True, "page_count": 0}

    if ext_l == "docx":
        if not head_bytes.startswith(b"PK\x03\x04"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp Word (.docx) không hợp lệ.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        try:
            from .pre_screener import (
                MAX_DOCX_UNCOMPRESSED_BYTES,
                MAX_DOCX_ZIP_ENTRIES,
                MAX_DOCX_ZIP_RATIO,
            )
            with zipfile.ZipFile(str(file_path)) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_DOCX_ZIP_ENTRIES:
                    return {
                        "ok": False,
                        "error": "Tệp Word chứa quá nhiều thành phần nén bất thường (nghi vấn ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
                total_uncompressed = sum(max(0, int(i.file_size)) for i in infos)
                ratio = total_uncompressed / max(1, total_bytes)
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES or ratio > MAX_DOCX_ZIP_RATIO:
                    return {
                        "ok": False,
                        "error": "Tệp Word có tỷ lệ giải nén bất thường vượt ngưỡng an toàn (ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
        except zipfile.BadZipFile:
            return {
                "ok": False,
                "error": "Tệp DOCX bị hỏng cấu trúc lưu trữ ZIP.",
                "severity": "low",
                "violation_type": "corrupted_docx",
            }
        return {"ok": True, "page_count": 0}

    if ext_l == "txt":
        if b"\x00" in head_bytes and not head_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
            return {
                "ok": False,
                "error": "Tệp văn bản (.txt) chứa dữ liệu nhị phân không hợp lệ.",
                "severity": "low",
                "violation_type": "binary_disguised_txt",
            }
        return {"ok": True, "page_count": 1}

    return {
        "ok": False,
        "error": f"Định dạng '.{ext_l}' không được hỗ trợ.",
        "severity": "low",
        "violation_type": "unsupported_ext",
    }


def _precheck_upload_sync(
    user_id: str,
    claimed_role: str,
    caller_email: Optional[str],
    parent_document_id: Optional[str] = None,
) -> Dict[str, Any]:
    plan_tier = _main().get_user_plan_tier(user_id, caller_email)
    real_role = _main().check_upload_allowed(user_id, claimed_role, _main().cache, plan_tier)
    tier_policy = _main().get_tier_policy(plan_tier, real_role)
    mod_policy = _main().get_moderation_policy()
    max_allowed_docs = int(tier_policy.get("max_docs", 3))
    max_upload_mb = int(tier_policy.get("max_mb", 15))
    max_quarantined_allowed = int(mod_policy.get("max_quarantined_files", 10))
    max_pdf_pages = int(mod_policy.get("max_pdf_pages", 2000))
    pending_ocr_limit = int(mod_policy.get("pending_ocr_confirm_limit", 3))

    _main()._lazy_cleanup_stale_ocr_waits()

    db_pre = _main().SessionLocal()
    try:
        from .routers.lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
        scope_uids = resolve_scope_user_ids(user_id, caller_email, real_role, AUTH_DB_PATH)
        clean_parent_id = parent_document_id.strip() if isinstance(parent_document_id, str) and parent_document_id.strip() else None
        is_valid_new_version = False
        if clean_parent_id:
            p_doc = db_pre.execute(select(DocumentDB).filter_by(id=clean_parent_id)).scalar_one_or_none()
            if p_doc and str(getattr(p_doc, "status", "") or "").lower() == "ready" and (p_doc.user_id in scope_uids or real_role in EXEMPT_ROLES):
                is_valid_new_version = True
        if not is_valid_new_version:
            current_doc_count = count_distinct_user_lineages(db_pre, scope_uids)
            if current_doc_count >= max_allowed_docs:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=f"Tài khoản gói {plan_tier} đã đạt giới hạn tối đa {max_allowed_docs} giáo trình (hiện có: {current_doc_count} tài liệu). Vui lòng nâng cấp lên Gói PRO để nạp giáo trình không giới hạn!"
                )

        pending_ocr_waits = db_pre.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.status == "awaiting_ocr_confirm",
        ).count()
        if pending_ocr_waits >= pending_ocr_limit and real_role not in EXEMPT_ROLES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Bạn đang có {pending_ocr_waits}/{pending_ocr_limit} tệp scan chờ xác nhận quét OCR. Vui lòng bấm Chấp nhận hoặc Hủy bớt tệp đang chờ trước khi tải thêm tệp mới."
            )

        quarantined_cnt = db_pre.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.status.in_(["quarantined", "appealing"]),
        ).count()
        if quarantined_cnt >= max_quarantined_allowed and real_role not in EXEMPT_ROLES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Bạn đang có quá nhiều tệp bị cách ly chưa xử lý (tối đa {max_quarantined_allowed} tệp). Vui lòng xóa bớt tệp lỗi hoặc chờ Quản trị viên xét duyệt khiếu nại."
            )
    finally:
        db_pre.close()

    return {
        "plan_tier": plan_tier,
        "real_role": real_role,
        "max_upload_mb": max_upload_mb,
        "max_pdf_pages": max_pdf_pages,
    }


def _create_temp_upload_file(ext: str) -> Any:
    _main().TMP_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return tempfile.NamedTemporaryFile(
        mode="wb",
        prefix="up_",
        suffix=f".{ext}",
        dir=str(_main().TMP_UPLOAD_DIR),
        delete=False,
    )
