# -*- coding: utf-8 -*-
"""Q-Group attachment normalization and media URL grounding."""
from __future__ import annotations
import asyncio, json, re, time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
try:
    from ..dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed
from .common import (
    DOCS_DB, FORUM_POSTS_PATH, FRIEND_REQUESTS_PATH, QGROUPS_PATH, QGROUP_INVITATIONS_PATH,
    build_internal_headers, db_query, document_service_url, extract_search_query,
    get_system_feature_flags, has_backing_store, http_delete_json, http_get_json,
    http_json_with_status, http_patch_json, http_post_json, match_text_score, norm_result,
    parse_bool_arg, parse_bounded_int, payment_service_url, resolve_verified_user_profile,
    strip_accents, sync_auth_preferences, tokenize,
)
from .exam_helpers import load_saved_exam_questions_async, load_saved_exam_questions_sync, normalize_questions_for_export
from .social_helpers import (
    build_forum_meta_content, extract_qgroup_entities, fetch_social_list,
    fetch_social_list_with_status, filter_channels, filter_friends, is_strict_valid_email,
    is_study_channel_group, parse_forum_meta_content, parse_requests,
    resolve_and_authorize_qgroup_target, search_lecturers_async,
)

_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


def _normalize_fe_message_attachment(att: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(att, dict):
        return None
    url = str(att.get("fileUrl") or att.get("url") or att.get("data") or "").strip()
    name = str(att.get("name") or att.get("fileName") or "attachment").strip()
    mime = str(att.get("fileType") or att.get("mimeType") or "").strip().lower()
    raw_kind = str(att.get("type") or "").strip().lower()
    if raw_kind == "textbook" or att.get("documentId"):
        att_type = "textbook"
    elif raw_kind == "image" or mime.startswith("image/") or re.search(r"\.(?:png|jpe?g|webp|gif)$", name, re.IGNORECASE):
        att_type = "image"
    else:
        att_type = "file"
    if not (url or name or att.get("documentId")):
        return None
    out: Dict[str, Any] = {
        "id": str(att.get("id") or f"att-{int(time.time() * 1000)}"),
        "type": att_type,
        "name": name,
        "size": int(att.get("size") or 0) if str(att.get("size") or "").isdigit() else (att.get("size") or 0),
        "fileType": mime or ("image/png" if att_type == "image" else "application/octet-stream"),
    }
    if url:
        out["fileUrl"] = url
    if att.get("documentId"):
        out["documentId"] = str(att["documentId"])
    return out


def _finalize_attachments_list(raw_list: List[Any]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in raw_list[:5]:
        norm = _normalize_fe_message_attachment(item)
        if not norm:
            continue
        key = str(norm.get("fileUrl") or norm.get("documentId") or norm.get("id") or "")
        if key and key in seen_ids:
            continue
        if key:
            seen_ids.add(key)
        normalized.append(norm)
    return normalized


def _resolve_chat_or_doc_attachments(args: Dict[str, Any], ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_list: List[Any] = []
    if isinstance(args.get("attachments"), list):
        raw_list.extend(args["attachments"])
    if isinstance(args.get("attachment"), dict):
        raw_list.append(args["attachment"])
    if not raw_list:
        doc_id = str(args.get("documentId") or "").strip()
        doc_name = str(args.get("documentName") or "").strip()
        if doc_id:
            if not doc_name and is_cross_db_fallback_allowed() and _se().has_backing_store(DOCS_DB):
                rows = fallback_get_documents_by_ids([doc_id], columns="id, name", db_query_fn=db_query, has_store_fn=_se().has_backing_store)
                if rows:
                    doc_name = str(rows[0].get("name") or "")
            raw_list.append({
                "id": doc_id,
                "type": "textbook",
                "name": doc_name or f"Giáo trình {doc_id}",
                "documentId": doc_id,
                "fileType": "application/pdf",
            })
        elif isinstance(ctx.get("_chatAttachments"), list) and ctx["_chatAttachments"]:
            raw_list.extend(ctx["_chatAttachments"])
        elif isinstance(ctx.get("chatAttachments"), list) and ctx["chatAttachments"]:
            raw_list.extend(ctx["chatAttachments"])
    return _finalize_attachments_list(raw_list)


async def _resolve_chat_or_doc_attachments_async(
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    user_message: str = "",
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    from .media_grounding import validate_and_ground_attachment_list

    raw_list: List[Any] = []
    if isinstance(args.get("attachments"), list):
        raw_list.extend(args["attachments"])
    if isinstance(args.get("attachment"), dict):
        raw_list.append(args["attachment"])
    if raw_list:
        raw_list, att_err = validate_and_ground_attachment_list(raw_list, ctx, user_message)
        if att_err:
            return [], att_err
        enriched_raw: List[Any] = []
        for _item in raw_list:
            if isinstance(_item, dict) and _item.get("documentId"):
                _did = str(_item["documentId"]).strip()
                _dname = str(_item.get("name") or _item.get("fileName") or "").strip()
                _ver = _item.get("versionNumber") or _item.get("version_number")
                _lin = str(_item.get("lineageId") or _item.get("lineage_id") or "").strip()
                if not _dname or _ver is None or not _lin:
                    _uid = str(ctx.get("userId") or "").strip()
                    _em = str(ctx.get("userEmail") or "").strip().lower()
                    _rl = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
                    _hdr = build_internal_headers(_uid, _em, _rl, ctx)
                    _meta = await _se().http_get_json(f"{document_service_url()}/documents/{quote(_did, safe='')}", headers=_hdr, timeout=2.0)
                    if isinstance(_meta, dict):
                        _dname = _dname or str(_meta.get("name") or "")
                        if _ver is None and (_meta.get("versionNumber") or _meta.get("version_number")):
                            _ver = int(_meta.get("versionNumber") or _meta.get("version_number") or 1)
                        _lin = _lin or str(_meta.get("lineageId") or _meta.get("lineage_id") or "")
                _url = str(_item.get("fileUrl") or _item.get("url") or _item.get("attachmentUrl") or "").strip()
                if not _url:
                    _url = f"/api/v1/documents/documents/{quote(_did, safe='')}/download"
                _upd = {
                    **_item,
                    "documentId": _did,
                    "type": _item.get("type") or "textbook",
                    "name": _dname or f"Giáo trình {_did}",
                    "fileUrl": _url,
                    **({"versionNumber": int(_ver)} if _ver is not None else {}),
                    **({"lineageId": _lin} if _lin else {}),
                }
                enriched_raw.append(_upd)
            else:
                enriched_raw.append(_item)
        raw_list = enriched_raw
    if not raw_list:
        doc_id = str(args.get("documentId") or "").strip()
        doc_name = str(args.get("documentName") or "").strip()
        if doc_id:
            ver_num: Optional[int] = None
            lineage_id = ""
            is_shared_flag: Optional[bool] = None
            if not doc_name or args.get("versionNumber") is None:
                uid = str(ctx.get("userId") or "").strip()
                email = str(ctx.get("userEmail") or "").strip().lower()
                role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
                headers = build_internal_headers(uid, email, role, ctx)
                meta = await _se().http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.0)
                if isinstance(meta, dict):
                    if not doc_name and meta.get("name"):
                        doc_name = str(meta["name"])
                    if meta.get("versionNumber") or meta.get("version_number"):
                        ver_num = int(meta.get("versionNumber") or meta.get("version_number") or 1)
                    lineage_id = str(meta.get("lineageId") or meta.get("lineage_id") or "")
                    if "isShared" in meta or "is_shared" in meta:
                        is_shared_flag = bool(meta.get("isShared") if "isShared" in meta else meta.get("is_shared"))
                elif is_cross_db_fallback_allowed() and _se().has_backing_store(DOCS_DB):
                    rows = await asyncio.to_thread(
                        fallback_get_documents_by_ids, [doc_id], "id, name, version_number, lineage_id, is_shared", db_query, _se().has_backing_store
                    )
                    if rows:
                        doc_name = doc_name or str(rows[0].get("name") or "")
                        ver_num = int(rows[0].get("version_number") or 1)
                        lineage_id = str(rows[0].get("lineage_id") or "")
                        is_shared_flag = bool(rows[0].get("is_shared"))
            tb_att: Dict[str, Any] = {
                "id": doc_id,
                "type": "textbook",
                "name": doc_name or f"Giáo trình {doc_id}",
                "documentId": doc_id,
                "fileType": "application/pdf",
                "fileUrl": f"/api/v1/documents/documents/{quote(doc_id, safe='')}/download",
            }
            if ver_num is not None:
                tb_att["versionNumber"] = ver_num
            if lineage_id:
                tb_att["lineageId"] = lineage_id
            if is_shared_flag is not None:
                tb_att["isShared"] = is_shared_flag
            raw_list.append(tb_att)
        elif isinstance(ctx.get("_chatAttachments"), list) and ctx["_chatAttachments"]:
            raw_list.extend(ctx["_chatAttachments"])
        elif isinstance(ctx.get("chatAttachments"), list) and ctx["chatAttachments"]:
            raw_list.extend(ctx["chatAttachments"])
    return _finalize_attachments_list(raw_list), None


def _ground_top_level_media_fields(
    target: Dict[str, Any],
    ctx: Dict[str, Any],
    user_message: str,
) -> Optional[str]:
    from .media_grounding import validate_or_ground_media_url

    for key, prefer_img in (("imageUrl", True), ("attachmentUrl", False), ("attachmentDownloadUrl", False)):
        if target.get(key):
            g_url, g_err = validate_or_ground_media_url(target.get(key), ctx, user_message, prefer_image=prefer_img)
            if g_err:
                return g_err
            if g_url:
                target[key] = g_url
            else:
                target.pop(key, None)
    return None
