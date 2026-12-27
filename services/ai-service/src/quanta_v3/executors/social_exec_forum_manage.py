# -*- coding: utf-8 -*-
"""Forum managePost executor (create/edit/comment/moderate)."""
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

from .social_exec_forum import _extract_forum_media_body, _try_exec_forum_backend
from .social_exec_media import _finalize_attachments_list, _ground_top_level_media_fields, _resolve_chat_or_doc_attachments_async
_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_forum_manage_post(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    role = str(ctx.get("userRole") or ctx.get("role") or "").lower()
    if role != "admin":
        flags = await asyncio.to_thread(_se().get_system_feature_flags, ctx)
        if flags.get("forum_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:forum")

    op = str(args.get("operation") or args.get("action") or args.get("op") or "").strip().lower()
    op_to_vh = {
        "create": "post_forum",
        "edit": "edit_post",
        "delete": "delete_post",
        "delete_comment": "delete_forum_comment",
        "edit_comment": "edit_forum_comment",
        "like": "like_comment_post",
        "comment": "like_comment_post",
        "share": "share_post",
        "bookmark": "bookmark_post",
    }
    vh_type = op_to_vh.get(op)
    if not vh_type:
        return norm_result(False, error=f"UNSUPPORTED_FORUM_OPERATION:{op}")

    post_id = str(args.get("postId") or "").strip()
    comment_id = str(args.get("commentId") or "").strip()
    user_email = str(ctx.get("userEmail") or "").strip().lower()

    if op in ("comment", "edit_comment"):
        cmt_pre = str(args.get("content") or args.get("commentText") or args.get("text") or "").strip()
        if not cmt_pre:
            return norm_result(False, error="MISSING_COMMENT_CONTENT")
    elif op == "create":
        raw_pre = str(args.get("content") or args.get("text") or args.get("title") or "").strip()
        if not raw_pre:
            return norm_result(False, error="MISSING_POST_CONTENT")

    if op != "create" and not post_id:
        return norm_result(False, error="MISSING_POST_ID")
    if op == "edit":
        if not (str(args.get("title") or "").strip() or str(args.get("content") or args.get("text") or "").strip()):
            return norm_result(False, item_id=post_id, error="MISSING_EDIT_CONTENT")
    elif op == "share":
        if not str(args.get("targetId") or args.get("targetName") or "").strip():
            return norm_result(False, item_id=post_id, error="MISSING_SHARE_TARGET")

    if op in ("edit", "delete", "delete_comment", "edit_comment", "like", "comment", "share", "bookmark") and post_id:
        posts = await _se().fetch_social_list("/forum/posts", FORUM_POSTS_PATH, ctx)
        found = next((p for p in posts if isinstance(p, dict) and str(p.get("id") or "") == post_id), None)
        if not found:
            return norm_result(False, item_id=post_id, error=f"POST_NOT_FOUND:{post_id}")
    else:
        found = None
    if found is not None:
        if op == "bookmark":
            uid_f = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
            headers_f = build_internal_headers(uid_f, user_email, role or "lecturer", ctx)
            res_bm = await _se().http_json_with_status(
                "POST",
                f"{document_service_url()}/documents/forum/posts/{quote(post_id, safe='')}/bookmark",
                headers=headers_f,
                json_body={"userEmail": user_email} if user_email else {},
                timeout=4.0,
            )
            if not res_bm.get("ok"):
                return norm_result(False, item_id=post_id, error=str(res_bm.get("error") or "BOOKMARK_POST_FAILED"))
            is_bm = bool((res_bm.get("data") or {}).get("isBookmarked", True)) if isinstance(res_bm.get("data"), dict) else True
            bm_steps = [
                {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Lưu / bỏ lưu bài viết trên Diễn đàn"},
            ]
            bm_params = {"operation": "bookmark", "postId": post_id, "isBookmarked": is_bm, "alreadyExecutedByBackend": True, "visualSteps": bm_steps}
            bm_cmd = {"command": "forum.managePost", "targetScreen": "forum", "params": bm_params, "syncDomain": "forum", "deltaPayload": bm_params, "visualSteps": bm_steps}
            return norm_result(True, item_id=post_id, action={"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command", "commandId": "forum.managePost", "targetName": post_id, "intentSummary": "Lưu / bỏ lưu bài viết trên Diễn đàn", "params": bm_params, "payload": bm_params, "v3Command": bm_cmd}}, extra={"isBookmarked": is_bm, "v3_command": bm_cmd})
        if op in ("edit", "delete") and role != "admin":
            author_email = str(found.get("authorEmail") or found.get("author_email") or "").strip().lower()
            if not user_email or not author_email or author_email != user_email:
                return norm_result(False, item_id=post_id, error="FORUM_PERMISSION_DENIED")
        if op in ("delete_comment", "edit_comment"):
            comments = found.get("comments") if isinstance(found.get("comments"), list) else []
            target_comment = None
            if comment_id:
                target_comment = next((c for c in comments if isinstance(c, dict) and str(c.get("id") or "") == comment_id), None)
            elif comments:
                content_hint = strip_accents(str(args.get("content") or args.get("commentText") or "")) if op == "delete_comment" else ""
                if role == "admin":
                    pool = [c for c in comments if isinstance(c, dict)]
                else:
                    pool = [
                        c for c in comments
                        if isinstance(c, dict)
                        and user_email
                        and str(c.get("authorEmail") or c.get("author_email") or "").strip().lower() == user_email
                    ]
                if content_hint:
                    matches = [c for c in pool if content_hint in strip_accents(str(c.get("content") or ""))]
                    if len(matches) == 1:
                        target_comment = matches[0]
                    elif len(matches) >= 2:
                        return norm_result(
                            False,
                            item_id=post_id,
                            error="AMBIGUOUS_COMMENT",
                            extra={
                                "candidates": [{"id": c.get("id"), "content": str(c.get("content") or "")[:100]} for c in matches[:5]],
                                "hint": "Có nhiều bình luận khớp nội dung yêu cầu. Thầy/Cô vui lòng nêu rõ bình luận cần thao tác ạ.",
                            },
                        )
                else:
                    if len(pool) == 1:
                        target_comment = pool[0]
                    elif len(pool) >= 2:
                        return norm_result(
                            False,
                            item_id=post_id,
                            error="AMBIGUOUS_COMMENT",
                            extra={
                                "candidates": [{"id": c.get("id"), "content": str(c.get("content") or "")[:100]} for c in pool[:5]],
                                "hint": "Thầy/Cô có nhiều bình luận trên bài viết này. Vui lòng nêu rõ nội dung bình luận cần sửa hoặc xóa ạ.",
                            },
                        )
                if target_comment is not None:
                    comment_id = str(target_comment.get("id") or "").strip()
            if not target_comment or not comment_id:
                return norm_result(False, item_id=post_id, error="COMMENT_NOT_FOUND")
            if role != "admin":
                c_email = str(target_comment.get("authorEmail") or target_comment.get("author_email") or "").strip().lower()
                if not user_email or not c_email or c_email != user_email:
                    return norm_result(False, item_id=comment_id, error="FORUM_PERMISSION_DENIED")
        if op == "edit_comment":
            new_cmt = str(args.get("content") or args.get("commentText") or args.get("text") or "").strip()
            uid_f = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
            headers_f = build_internal_headers(uid_f, user_email, role or "lecturer", ctx)
            res_ec = await _se().http_json_with_status(
                "PUT",
                f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments/{quote(comment_id, safe='')}",
                headers=headers_f,
                json_body={"content": new_cmt},
                timeout=5.0,
            )
            if not res_ec.get("ok"):
                return norm_result(False, item_id=comment_id, error=str(res_ec.get("error") or "EDIT_COMMENT_FAILED"))
            ec_steps = [
                {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Cập nhật bình luận trên Diễn đàn"},
            ]
            ec_params = {"operation": "edit_comment", "postId": post_id, "commentId": comment_id, "content": new_cmt, "alreadyExecutedByBackend": True, "visualSteps": ec_steps}
            ec_cmd = {"command": "forum.managePost", "targetScreen": "forum", "params": ec_params, "syncDomain": "forum", "deltaPayload": {**ec_params, "comment": (res_ec.get("data") or {}).get("comment") if isinstance(res_ec.get("data"), dict) else None}, "visualSteps": ec_steps}
            return norm_result(True, item_id=comment_id, action={"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command", "commandId": "forum.managePost", "targetName": post_id, "intentSummary": "Cập nhật bình luận trên Diễn đàn", "params": ec_params, "payload": ec_params, "v3Command": ec_cmd}}, extra={"v3_command": ec_cmd})

    payload = {k: v for k, v in args.items() if k != "operation" and v is not None}
    if op in ("create", "edit", "comment"):
        forum_atts, forum_att_err = await _resolve_chat_or_doc_attachments_async(args, ctx, user_message)
        if forum_att_err:
            return norm_result(False, error=forum_att_err)
        if forum_atts:
            payload["attachments"] = forum_atts
            payload["attachment"] = forum_atts[0]
        else:
            payload.pop("attachments", None)
            payload.pop("attachment", None)
        top_forum_err = _ground_top_level_media_fields(payload, ctx, user_message)
        if top_forum_err:
            return norm_result(False, error=top_forum_err)
    if comment_id:
        payload["commentId"] = comment_id
    for tk in ("title", "content"):
        if isinstance(payload.get(tk), str) and "$IMAGE_" in payload[tk]:
            payload[tk] = re.sub(r"!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$", "", payload[tk]).strip()
    if op == "like":
        payload["like"] = True

    visual_steps: List[Dict[str, Any]] = []
    if op == "delete_comment":
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã xóa bình luận trên Diễn đàn"},
        ]
    elif op == "delete":
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã xóa bài viết khỏi Diễn đàn"},
        ]
    elif op == "comment":
        cmt_txt = str(payload.get("content") or payload.get("commentText") or payload.get("text") or "").strip()
        if not cmt_txt:
            return norm_result(False, error="MISSING_COMMENT_CONTENT")
        payload["content"] = cmt_txt
    elif op == "create":
        from .media_grounding import user_requests_media_post
        media_check = _extract_forum_media_body(payload)
        if user_requests_media_post(user_message) and not media_check.get("imageUrl") and not media_check.get("attachmentDownloadUrl"):
            return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
        raw_content = str(payload.get("content") or payload.get("text") or payload.get("title") or "").strip()
        if not raw_content:
            return norm_result(False, error="MISSING_POST_CONTENT")
        raw_title = str(payload.get("title") or "").strip()
        if not raw_title or raw_title.lower() == raw_content.lower():
            first_line = re.split(r"[\n.!?]", raw_content)[0].strip()
            if len(first_line) > 72:
                sliced = first_line[:72]
                sp = sliced.rfind(" ")
                first_line = (sliced[:sp] if sp > 24 else sliced).strip()
            raw_title = first_line or "Thảo luận chuyên môn"
        payload["title"] = raw_title
        payload["content"] = raw_content
        is_draft_create = bool(parse_bool_arg(args.get("draftOnly"), default=False)) or (parse_bool_arg(args.get("autoSubmit"), default=True) is False)
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {
                "kind": "open_modal",
                "triggerTestId": "create-post-btn",
                "modalTestId": "forum-composer-title-input",
                "label": "Mở khung soạn bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-composer-title-input",
                "text": str(payload["title"]),
                "mode": "replace",
                "label": "Nhập tiêu đề bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-composer-content-input",
                "text": str(payload["content"]),
                "mode": "replace",
                "label": "Nhập nội dung bài viết",
            },
        ]
        if is_draft_create:
            payload["draftOnly"] = True
            payload["autoSubmit"] = False
            payload["alreadyExecutedByBackend"] = False
            visual_steps.append(
                {
                    "kind": "sync_spotlight",
                    "testId": "forum-composer-content-input",
                    "label": "Đã điền sẵn bản nháp bài viết trên khung soạn thảo",
                }
            )
        else:
            visual_steps.extend([
                {
                    "kind": "fake_click",
                    "testId": "forum-post-submit",
                    "closeTestId": "forum-composer-close-btn",
                    "label": "Đăng bài lên Diễn đàn",
                },
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã đăng bài viết Diễn đàn"},
            ])
    elif op == "edit":
        post_sel = f'[data-post-id="{post_id}"] ' if post_id else ""
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {
                "kind": "open_modal",
                "triggerTestId": "post-options-btn",
                "triggerSelector": f'{post_sel}[data-testid="post-options-btn"]',
                "modalTestId": "forum-post-edit-btn",
                "label": "Mở tùy chọn bài viết",
            },
            {
                "kind": "open_modal",
                "triggerTestId": "forum-post-edit-btn",
                "triggerSelector": f'{post_sel}[data-testid="forum-post-edit-btn"]',
                "modalTestId": "forum-edit-title-input",
                "label": "Mở hộp thoại chỉnh sửa bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-edit-title-input",
                "text": str(payload.get("title") or ""),
                "mode": "replace",
                "label": "Sửa tiêu đề bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-edit-content-input",
                "text": str(payload.get("content") or ""),
                "mode": "replace",
                "label": "Sửa nội dung bài viết",
            },
            {
                "kind": "fake_click",
                "testId": "forum-edit-save-btn",
                "closeTestId": "forum-edit-close-btn",
                "label": "Lưu chỉnh sửa bài viết",
            },
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã cập nhật bài Diễn đàn"},
        ]

    is_draft = bool(parse_bool_arg(args.get("draftOnly"), default=False)) or (parse_bool_arg(args.get("autoSubmit"), default=True) is False)
    if is_draft:
        payload["draftOnly"] = True
        payload["alreadyExecutedByBackend"] = False
    else:
        be_res = await _try_exec_forum_backend(
            op, post_id, comment_id, payload, found, args, ctx, user_email, role
        )
        if be_res is not None:
            return be_res

    delta_payload = {"operation": op, "id": post_id, "postId": post_id, **payload}
    cmd_obj: Dict[str, Any] = {
        "command": "forum.managePost",
        "params": {"operation": op, **payload},
        "syncDomain": "forum",
        "deltaPayload": delta_payload,
    }
    if visual_steps:
        cmd_obj["visualSteps"] = visual_steps

    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "forum",
            "actionType": vh_type,
            "targetName": str(args.get("title") or post_id or "Diễn đàn"),
            "intentSummary": f"Thực hiện {op} trên Diễn đàn Học thuật",
            "payload": payload,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(
        True,
        item_id=post_id,
        action=action,
        extra={"v3_command": cmd_obj},
    )
