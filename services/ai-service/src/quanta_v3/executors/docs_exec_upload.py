# -*- coding: utf-8 -*-
"""Document chat-upload byte reader and doc.manage upload_from_chat helper."""
from __future__ import annotations
import asyncio, math, os, re, unicodedata
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
try:
    from ...copilot_system_rag import async_query_system_knowledge
    from .ui_whitelist import sanitize_ui_leaks
except (ImportError, ValueError):
    try:
        from src.copilot_system_rag import async_query_system_knowledge
        from src.quanta_v3.ui_whitelist import sanitize_ui_leaks
    except ImportError:
        from copilot_system_rag import async_query_system_knowledge
        from quanta_v3.ui_whitelist import sanitize_ui_leaks
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
from .common import (
    DOCS_DB, _GENERIC_TITLE_FILLERS, _clean_alpha_tokens, _expand_owner_alias_keys,
    build_internal_headers, can_access_document, db_query, document_service_url, escape_like,
    has_backing_store, http_get_json, http_json_with_status, http_post_json, match_text_score,
    norm_result, parse_bool_arg, parse_bounded_int, rag_service_url, strip_accents, tokenize,
)

from .docs_exec_list import _is_docs_http_get_patched, _is_docs_http_post_patched

_DE_FACADE_MOD = None

def _de():
    if _DE_FACADE_MOD is not None:
        return _DE_FACADE_MOD
    from . import docs_exec as _m
    return _m



def _doc_v3_result(
    action: str,
    doc_id: str,
    doc_name: str,
    intent_summary: str,
    params: Dict[str, Any],
    delta: Dict[str, Any],
    *,
    action_type: str = "v3_command",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    v3_cmd = {
        "commandId": "doc.manage",
        "command": "doc.manage",
        "targetScreen": "upload",
        "syncDomain": "textbook",
        "params": params,
        "deltaPayload": delta,
    }
    vh_data: Dict[str, Any] = {
        "targetScreen": "upload",
        "actionType": action_type,
        "targetName": doc_name,
        "intentSummary": intent_summary,
        "payload": params,
        "v3Command": v3_cmd,
    }
    if action_type == "v3_command":
        vh_data["commandId"] = "doc.manage"
        vh_data["params"] = params
    return norm_result(
        True,
        item_id=doc_id,
        action={"type": "virtual_hands", "data": vh_data},
        extra={"v3_command": v3_cmd, **(extra or {})},
    )


def _read_chat_upload_bytes_safe(base_dir: str, rel_or_url: str) -> Optional[Tuple[str, bytes]]:
    clean = str(rel_or_url or "").split("?", 1)[0].strip()
    fname = os.path.basename(clean)
    if not fname or fname in (".", ".."):
        return None
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(os.path.join(real_base, fname))
    if os.path.commonpath([real_base, real_target]) != real_base or not os.path.isfile(real_target):
        return None
    with open(real_target, "rb") as fh:
        return fname, fh.read()


async def _exec_upload_from_chat(
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    uid: str,
    email: str,
    role: str,
) -> Dict[str, Any]:
    import httpx
    try:
        from ...copilot_media import CHAT_UPLOADS_DIR
    except (ImportError, ValueError):
        try:
            from src.copilot_media import CHAT_UPLOADS_DIR
        except ImportError:
            from copilot_media import CHAT_UPLOADS_DIR

    atts = list(ctx.get("_chatAttachments") or ctx.get("chatAttachments") or [])
    if not atts:
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    doc_att = next(
        (
            a for a in atts
            if isinstance(a, dict)
            and (a.get("url") or a.get("fileUrl") or a.get("storedName"))
            and str(a.get("type") or "").lower() != "textbook"
        ),
        None,
    )
    if not isinstance(doc_att, dict):
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    ref_url = str(doc_att.get("storedName") or doc_att.get("url") or doc_att.get("fileUrl") or "")
    loaded = await asyncio.to_thread(_read_chat_upload_bytes_safe, CHAT_UPLOADS_DIR, ref_url)
    if loaded is None:
        return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
    stored_name, file_bytes = loaded
    raw_display_name = str(args.get("documentName") or args.get("name") or doc_att.get("name") or stored_name).strip()
    nfc_name = unicodedata.normalize("NFC", raw_display_name)
    mime = str(doc_att.get("fileType") or doc_att.get("mimeType") or "application/octet-stream").strip()
    form_data: Dict[str, str] = {}
    if args.get("scanLanguage"):
        form_data["scan_language"] = str(args["scanLanguage"]).strip()
    if args.get("parentDocumentId"):
        form_data["parent_document_id"] = str(args["parentDocumentId"]).strip()
    if args.get("versionNote"):
        form_data["version_note"] = str(args["versionNote"]).strip()
    headers = build_internal_headers(uid, email, role, ctx)
    headers.pop("Content-Type", None)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{document_service_url()}/upload",
                headers=headers,
                files={"file": (nfc_name, file_bytes, mime)},
                data=form_data,
            )
    except Exception:
        return norm_result(False, error="SERVICE_UNAVAILABLE")
    if resp.status_code not in (200, 201, 202):
        return norm_result(False, error=f"HTTP_{resp.status_code}")
    try:
        rdata = resp.json() if resp.content else {}
    except Exception:
        rdata = {}
    new_doc_id = str(rdata.get("id") or rdata.get("document_id") or rdata.get("documentId") or "").strip()
    if not new_doc_id:
        return norm_result(False, error="UPLOAD_FROM_CHAT_FAILED")
    delta = {
        "action": "upload_from_chat",
        "documentId": new_doc_id,
        "documentName": str(rdata.get("name") or nfc_name),
        "status": str(rdata.get("status") or "processing"),
        "alreadyExecutedByBackend": True,
    }
    return _doc_v3_result(
        new_doc_id,
        delta["documentName"],
        "upload_from_chat",
        f"Tải tệp '{delta['documentName']}' từ hội thoại lên kho giáo trình",
        delta,
        delta,
        extra={"document": rdata, "status": delta["status"]},
    )
