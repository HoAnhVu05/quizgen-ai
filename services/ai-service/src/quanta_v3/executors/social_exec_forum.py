# -*- coding: utf-8 -*-
"""Forum listPosts, media body builder, and backend helper."""
from __future__ import annotations
import asyncio, json, re, time
from typing import Any, Dict, List, Optional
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

from .social_exec_media import _resolve_chat_or_doc_attachments_async; from .social_time_helpers import resolve_clean_sender_name, utc_iso_now, vn_hhmm_now
_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_forum_list_posts(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    q = str(args.get("query") or "").strip()
    limit, lim_ok = parse_bounded_int(args.get("limit"), 10, min_val=1, max_val=20)
    if not lim_ok or limit is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 20."})
    if _se().fetch_social_list is not _se()._orig_fetch_social_list:
        posts = await _se().fetch_social_list("/forum/posts", FORUM_POSTS_PATH, ctx)
    else:
        posts, fetch_err = await fetch_social_list_with_status("/forum/posts", FORUM_POSTS_PATH, ctx)
        if fetch_err:
            return norm_result(False, error=fetch_err)
    def _forum_ts_ms(post_obj: Dict[str, Any]) -> int:
        raw_ms = post_obj.get("createdAtMs") or post_obj.get("created_at_ms")
        if raw_ms is not None:
            try:
                return int(raw_ms)
            except (ValueError, TypeError):
                pass
        raw_iso = str(post_obj.get("createdAt") or post_obj.get("timestamp") or "").strip()
        if raw_iso:
            try:
                from datetime import datetime as _dt
                parsed_dt = _dt.fromisoformat(raw_iso.replace("Z", "+00:00"))
                return int(parsed_dt.timestamp() * 1000)
            except Exception:
                pass
        return 0

    def _fmt_gmt7(ms_val: int, fallback: str) -> str:
        if ms_val <= 0:
            return fallback
        try:
            from datetime import datetime as _dt, timezone as _tz, timedelta as _td
            return _dt.fromtimestamp(ms_val / 1000.0, tz=_tz(_td(hours=7))).strftime("%d/%m/%Y %H:%M")
        except Exception:
            return fallback

    posts.sort(key=lambda p: (_forum_ts_ms(p), str(p.get("createdAt") or p.get("timestamp") or "")), reverse=True)
    q_tokens = set(tokenize(q))
    q_norm = strip_accents(q)
    out: List[Dict[str, Any]] = []
    for p in posts:
        if not isinstance(p, dict):
            continue
        raw_content = str(p.get("content") or "")
        meta: Dict[str, Any] = {}
        content = raw_content
        m_meta = re.match(r"^<!--FORUM_META:(.*?)-->\s*\n?", raw_content)
        if m_meta:
            try:
                parsed_meta = json.loads(m_meta.group(1))
                if isinstance(parsed_meta, dict):
                    meta = parsed_meta
                content = raw_content[m_meta.end() :]
            except Exception:
                pass
        title = str(meta.get("title") or p.get("title") or "").strip()
        if not title and content:
            title = content.split("\n", 1)[0][:80]
        author = str(p.get("authorName") or "")
        comments_list = p.get("comments") if isinstance(p.get("comments"), list) else []
        if q_tokens:
            comments_blob = " ".join(
                f"{c.get('authorName', '')} {c.get('content', '')}"
                for c in comments_list
                if isinstance(c, dict)
            )
            hay = strip_accents(f"{title} {author} {content} {comments_blob}")
            if q_norm not in hay and not q_tokens.issubset(set(tokenize(hay))):
                continue
        p_ms = _forum_ts_ms(p)
        p_created = _fmt_gmt7(p_ms, str(p.get("createdAt") or p.get("timestamp") or ""))
        out.append({
            "id": p.get("id"),
            "title": title,
            "authorName": author,
            "authorEmail": p.get("authorEmail") or "",
            "createdAt": p_created,
            "createdAtMs": p_ms,
            "timestamp": str(p.get("timestamp") or p_created),
            "likes": p.get("likes") or 0,
            "commentsCount": len(comments_list),
            "comments": [
                {
                    "id": str(c.get("id") or ""),
                    "authorName": str(c.get("authorName") or ""),
                    "authorEmail": str(c.get("authorEmail") or ""),
                    "content": str(c.get("content") or "")[:140],
                }
                for c in comments_list[-8:]
                if isinstance(c, dict) and c.get("id")
            ],
            "content": content,
            "contentPreview": content[:240],
        })
        if len(out) >= limit:
            break
    first_id = str(out[0].get("id") or "") if out else ""
    return norm_result(True, item_id=first_id, items=out, extra={"count": len(out), "posts": out})


def _is_raster_image_att(att: Dict[str, Any], url: str, filename: str) -> bool:
    t = str(att.get("type") or "").strip().lower()
    mt = str(att.get("fileType") or att.get("mimeType") or "").strip().lower()
    if mt == "image/svg+xml" or url.lower().endswith(".svg") or filename.lower().endswith(".svg"):
        return False
    if t == "image" or mt.startswith("image/"):
        return True
    check_str = (url or filename).lower().split("?", 1)[0]
    return check_str.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))


def _extract_forum_media_body(payload: Dict[str, Any]) -> Dict[str, str]:
    raw_atts = payload.get("attachments")
    if isinstance(raw_atts, list):
        att_list = [a for a in raw_atts if isinstance(a, dict)]
    elif isinstance(raw_atts, dict):
        att_list = [raw_atts]
    else:
        att_list = []

    out: Dict[str, str] = {}
    img = payload.get("imageUrl")
    if isinstance(img, str) and img.strip() and "$IMAGE_" not in img:
        out["imageUrl"] = img.strip()

    explicit_doc_url = payload.get("attachmentUrl") or payload.get("attachmentDownloadUrl")
    if isinstance(explicit_doc_url, str) and explicit_doc_url.strip():
        out["attachmentDownloadUrl"] = explicit_doc_url.strip()
        out["attachmentUrl"] = explicit_doc_url.strip()
    if payload.get("attachmentFileName"):
        out["attachmentFileName"] = str(payload["attachmentFileName"]).strip()
    if payload.get("attachmentFileSize") is not None and str(payload.get("attachmentFileSize")).strip():
        out["attachmentFileSize"] = str(payload["attachmentFileSize"]).strip()

    for item in att_list:
        cand_url = str(
            item.get("imageUrl")
            or item.get("attachmentUrl")
            or item.get("attachmentDownloadUrl")
            or item.get("fileUrl")
            or item.get("url")
            or ""
        ).strip()
        cand_doc_id = str(item.get("documentId") or "").strip()
        if not cand_url and cand_doc_id:
            cand_url = f"/api/v1/documents/documents/{quote(cand_doc_id, safe='')}/download"
        cand_name = str(
            item.get("attachmentFileName")
            or item.get("fileName")
            or item.get("name")
            or ""
        ).strip()
        cand_size = item.get("attachmentFileSize") or item.get("fileSize") or item.get("size")
        if not cand_url or "$IMAGE_" in cand_url:
            continue
        if cand_doc_id and "documentId" not in out:
            out["documentId"] = cand_doc_id
        if item.get("lineageId") and "lineageId" not in out:
            out["lineageId"] = str(item["lineageId"]).strip()
        if item.get("versionNumber") is not None and "versionNumber" not in out:
            out["versionNumber"] = str(item["versionNumber"]).strip()
        if _is_raster_image_att(item, cand_url, cand_name):
            if "imageUrl" not in out:
                out["imageUrl"] = cand_url
        else:
            if "attachmentDownloadUrl" not in out:
                out["attachmentDownloadUrl"] = cand_url
                out["attachmentUrl"] = cand_url
                if cand_name and "attachmentFileName" not in out:
                    out["attachmentFileName"] = cand_name
                if cand_size is not None and str(cand_size).strip() and "attachmentFileSize" not in out:
                    out["attachmentFileSize"] = str(cand_size).strip()

    if payload.get("videoUrl"):
        out["videoUrl"] = str(payload["videoUrl"]).strip()
    return out


async def _try_exec_forum_backend(
    op: str,
    post_id: str,
    comment_id: str,
    payload: Dict[str, Any],
    found: Optional[Dict[str, Any]],
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    user_email: str,
    role: str,
) -> Optional[Dict[str, Any]]:
    """Thực thi đột biến Diễn đàn trực tiếp qua `document-service`; trả `None` nếu `SERVICE_UNAVAILABLE` (offline dev/test)."""
    uid_raw = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    prof = await asyncio.to_thread(_se().resolve_verified_user_profile, uid_raw, user_email, ctx)
    v_uid = str(prof.get("id") or uid_raw or user_email or "").strip()
    v_email = str(prof.get("email") or user_email or "").strip().lower()
    v_title = str(prof.get("academic_title") or ctx.get("academicTitle") or "ThS.").strip()
    v_name = resolve_clean_sender_name(prof, ctx, v_email, v_title)
    v_dept = str(ctx.get("department") or prof.get("faculty") or prof.get("department") or "Khoa Công nghệ Thông tin").strip()
    v_avatar = str(ctx.get("avatarUrl") or prof.get("avatar_url") or "").strip()
    headers = build_internal_headers(v_uid, v_email, role or "lecturer", ctx)
    media = _extract_forum_media_body(payload)

    def _be_res(item_id_val: str, summary: str, params_obj: Dict[str, Any], delta_obj: Dict[str, Any], extra_top: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        is_share = str(params_obj.get("operation") or "") == "share"
        t_screen = "qgroup" if is_share else "forum"
        spot_id = "qgroup-composer-send-btn" if is_share else "forum-main-feed"
        min_steps = [
            {"kind": "navigate", "screen": t_screen, "label": "Mở Q-Group" if is_share else "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": spot_id, "label": summary},
        ]
        params_with_steps = {**params_obj, "visualSteps": min_steps}
        cmd = {"command": "forum.managePost", "targetScreen": t_screen, "params": params_with_steps, "syncDomain": "forum", "deltaPayload": delta_obj, "visualSteps": min_steps}
        ex = {"v3_command": cmd, **(extra_top or {})}
        return norm_result(
            True,
            item_id=item_id_val,
            action={"type": "virtual_hands", "data": {"targetScreen": t_screen, "actionType": "v3_command", "commandId": "forum.managePost", "targetName": str(params_obj.get("title") or item_id_val or "Diễn đàn"), "intentSummary": summary, "params": params_with_steps, "payload": params_with_steps, "v3Command": cmd}},
            extra=ex,
        )

    def _http_err(res: Dict[str, Any], default_code: str, item_val: str) -> Optional[Dict[str, Any]]:
        err_s = str(res.get("error") or default_code)
        if err_s.startswith("SERVICE_UNAVAILABLE"):
            return None
        sc = int(res.get("status_code") or 0)
        if sc in (401, 403):
            return norm_result(False, item_id=item_val, error="FORUM_PERMISSION_DENIED")
        if sc == 404:
            return norm_result(False, item_id=item_val, error="COMMENT_NOT_FOUND" if op == "delete_comment" else f"POST_NOT_FOUND:{item_val}")
        return norm_result(False, item_id=item_val, error=err_s)

    if op == "create":
        new_pid = f"post-{int(time.time() * 1000)}"
        tags_in = payload.get("tags") if isinstance(payload.get("tags"), list) else ([str(payload["tag"]).strip()] if payload.get("tag") else ["Thảo luận"])
        cat_in = str(payload.get("category") or "qa").strip().lower()
        enriched, meta_obj = build_forum_meta_content(
            title=str(payload.get("title") or ""),
            body=str(payload.get("content") or ""),
            category=cat_in,
            tags=tags_in,
            payload={**payload, **media, **({"authorAvatarUrl": v_avatar} if v_avatar else {}), **({"authorTitle": v_title} if v_title else {})},
        )
        req_body: Dict[str, Any] = {
            "id": new_pid,
            "title": meta_obj["title"],
            "content": enriched,
            "authorEmail": v_email,
            "authorName": v_name,
            "authorTitle": v_title,
            "authorRole": "Giảng viên",
            "authorAvatarUrl": v_avatar,
            "department": v_dept,
            "tag": str(payload.get("tag") or (meta_obj["tags"][0] if meta_obj.get("tags") else "Thảo luận")),
            "tags": meta_obj["tags"],
            "privacy": str(payload.get("privacy") or "public"),
            **{k: v for k, v in media.items() if k in ("imageUrl", "attachmentFileName", "attachmentFileSize", "attachmentDownloadUrl", "videoUrl", "documentId", "lineageId", "versionNumber")},
        }
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/forum/posts", headers=headers, json_body=req_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "CREATE_POST_FAILED", new_pid)
        saved_post = (res.get("data") or {}).get("post") if isinstance(res.get("data"), dict) and isinstance((res.get("data") or {}).get("post"), dict) else req_body
        saved_id = str(saved_post.get("id") or new_pid)
        be_params = {"operation": "create", "id": saved_id, "postId": saved_id, "title": meta_obj["title"], "content": str(payload.get("content") or ""), "category": meta_obj["category"], "tags": meta_obj["tags"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "createdPostId": saved_id, "createdPost": {**saved_post, "title": meta_obj["title"], "content": str(payload.get("content") or ""), "category": meta_obj["category"], "tags": meta_obj["tags"]}}
        return _be_res(saved_id, "Đăng bài viết lên Diễn đàn Học thuật", be_params, be_delta)

    if op == "edit":
        _, old_body = parse_forum_meta_content(str((found or {}).get("content") or ""))
        edit_mode = "replace" if str(payload.get("mode") or "").strip().lower() == "replace" else "append"
        incoming = str(payload.get("content") or payload.get("text") or "").strip()
        next_body = f"{old_body.rstrip()}\n\n{incoming}" if (edit_mode == "append" and old_body and incoming) else (incoming or old_body)
        next_title = str(payload.get("title") or "").strip() or str((found or {}).get("title") or "").strip()
        tags_in = payload.get("tags") if isinstance(payload.get("tags"), list) else ([str(payload["tag"]).strip()] if payload.get("tag") else None)
        enriched, meta_obj = build_forum_meta_content(
            title=next_title,
            body=next_body,
            category=str(payload.get("category") or ""),
            tags=tags_in,
            payload={**payload, **media, **({"authorAvatarUrl": v_avatar} if v_avatar else {}), **({"authorTitle": v_title} if v_title else {})},
            existing_post=found,
        )
        req_body = {"title": meta_obj["title"], "content": enriched, "tag": str(payload.get("tag") or (meta_obj["tags"][0] if meta_obj.get("tags") else "Thảo luận"))}
        for k in (
            "privacy",
            "imageUrl",
            "videoUrl",
            "attachmentFileName",
            "attachmentFileSize",
            "attachmentDownloadUrl",
            "documentId",
            "lineageId",
            "versionNumber",
        ):
            val = payload.get(k) if payload.get(k) is not None else media.get(k)
            if val is not None:
                req_body[k] = val
        res = await _se().http_json_with_status("PUT", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}", headers=headers, json_body=req_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "EDIT_POST_FAILED", post_id)
        saved_post = (res.get("data") or {}).get("post") if isinstance(res.get("data"), dict) and isinstance((res.get("data") or {}).get("post"), dict) else {**(found or {}), **req_body, "id": post_id}
        be_params = {"operation": "edit", "id": post_id, "postId": post_id, "title": meta_obj["title"], "content": next_body, "category": meta_obj["category"], "tags": meta_obj["tags"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "updatedPostId": post_id, "updatedPost": {**saved_post, "title": meta_obj["title"], "content": next_body, "category": meta_obj["category"], "tags": meta_obj["tags"]}}
        return _be_res(post_id, "Cập nhật bài viết trên Diễn đàn Học thuật", be_params, be_delta)

    if op == "delete":
        res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "DELETE_POST_FAILED", post_id)
        be_params = {"operation": "delete", "id": post_id, "postId": post_id, "deletedPostId": post_id, "alreadyExecutedByBackend": True}
        return _be_res(post_id, "Xóa bài viết khỏi Diễn đàn Học thuật", be_params, be_params)

    if op == "like":
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/like", headers=headers, json_body={"userEmail": v_email}, timeout=4.0)
        if not res.get("ok"):
            return _http_err(res, "LIKE_POST_FAILED", post_id)
        rdata = res.get("data") if isinstance(res.get("data"), dict) else {}
        be_params = {"operation": "like", "postId": post_id, "interactedPostId": post_id, "likes": rdata.get("likes"), "hasLiked": rdata.get("hasLiked"), "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "likedByEmails": rdata.get("likedByEmails")}
        return _be_res(post_id, "Thả tim bài viết trên Diễn đàn", be_params, be_delta)

    if op == "comment":
        cmt_body = {"content": str(payload.get("content") or ""), "authorEmail": v_email, "authorName": v_name, "authorAvatarUrl": v_avatar, "authorTitle": v_title}
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments", headers=headers, json_body=cmt_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "COMMENT_POST_FAILED", post_id)
        cmt_obj = (res.get("data") or {}).get("comment") if isinstance(res.get("data"), dict) else None
        be_params = {"operation": "comment", "postId": post_id, "interactedPostId": post_id, "content": cmt_body["content"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "comment": cmt_obj}
        return _be_res(post_id, "Gửi bình luận lên Diễn đàn", be_params, be_delta)

    if op == "delete_comment":
        res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments/{quote(comment_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "DELETE_COMMENT_FAILED", comment_id)
        be_params = {"operation": "delete_comment", "postId": post_id, "commentId": comment_id, "deletedCommentId": comment_id, "alreadyExecutedByBackend": True}
        return _be_res(comment_id, "Xóa bình luận trên Diễn đàn", be_params, be_params)

    if op == "share":
        t_gid, t_gname, _, q_err = await _se()._resolve_qgroup_id(ctx, v_email, {"targetId": payload.get("targetId"), "targetName": payload.get("targetName"), "targetEmail": payload.get("targetEmail")})
        if q_err:
            return norm_result(False, item_id=post_id, error=q_err)
        if not t_gid:
            return norm_result(False, item_id=post_id, error="QGROUP_TARGET_NOT_FOUND")
        _, body_clean = parse_forum_meta_content(str((found or {}).get("content") or ""))
        note_txt = str(args.get("note") or payload.get("note") or "").strip()
        share_msg: Dict[str, Any] = {
            "id": f"msg-share-{int(time.time() * 1000)}",
            "senderEmail": v_email,
            "senderName": v_name,
            "senderTitle": v_title,
            "avatarColor": "bg-slate-700",
            **({"text": note_txt} if note_txt else {}),
            "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
            "sharedPost": {
                "id": post_id,
                "tag": str((found or {}).get("tag") or "Chuyên môn"),
                "title": str((found or {}).get("title") or ""),
                "authorName": str((found or {}).get("authorName") or v_name),
                "department": str((found or {}).get("department") or v_dept),
                "content": (body_clean[:150] + "...") if len(body_clean) > 150 else body_clean,
                "fullContent": body_clean,
                "timestamp": "Vừa xong",
                **({"note": note_txt} if note_txt else {}),
            },
        }
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(t_gid, safe='')}/messages", headers=headers, json_body=share_msg, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "SHARE_POST_FAILED", post_id)
        saved_msg = (res.get("data") or {}).get("message") if isinstance(res.get("data"), dict) else share_msg
        be_params = {"operation": "share", "postId": post_id, "targetId": t_gid, "targetName": t_gname, "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "newMessage": saved_msg}
        return _be_res(post_id, f"Chia sẻ bài viết sang {t_gname or t_gid}", be_params, be_delta)
    return None
