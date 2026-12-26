# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Standalone Domain Executors Package (`quanta_v3/executors/`).
Độc lập 100% với `copilot_tool_executor.py` và `copilot_context_broker.py`.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .common import (
    ADMIN_DB,
    AI_DB,
    AUTH_DB,
    DOCS_DB,
    EXAM_DB,
    FORUM_POSTS_PATH,
    FRIEND_REQUESTS_PATH,
    PAYMENT_DB,
    QGROUPS_PATH,
    QGROUP_INVITATIONS_PATH,
    SUPPORT_DB,
    build_internal_headers,
    can_access_document,
    db_query,
    document_service_url,
    exam_service_url,
    get_system_feature_flags,
    has_backing_store,
    http_delete_json,
    http_get_json,
    http_patch_json,
    http_post_json,
    http_put_json,
    norm_result,
    payment_service_url,
    rag_service_url,
    read_social_store_sync,
    resolve_verified_user_profile,
    service_url,
    support_service_url,
    sync_auth_preferences,
)
from .account_exec import exec_account_manage, exec_billing_read, exec_payment_manage
from .docs_exec import exec_doc_list, exec_doc_manage, exec_doc_read_pages, exec_doc_search_rag
from .exam_exec import exec_exam_export, exec_exam_generate, exec_exam_list, exec_exam_review_action
from .social_exec import (
    exec_forum_list_posts,
    exec_forum_manage_post,
    exec_qgroup_chat_manage,
    exec_qgroup_find_contacts,
    exec_qgroup_friend,
    exec_qgroup_group,
    exec_qgroup_membership,
    exec_qgroup_send_message,
    exec_qgroup_set_mute,
)
from .study_group_exec import exec_study_group_list, exec_study_group_manage
from .support_exec import exec_support_prepare_ticket, exec_ui_open_view, exec_web_search


async def execute_domain_tool(
    tool_name: str,
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    user_message: str,
    generator: Any = None,
) -> Dict[str, Any]:
    """Định tuyến thực thi các Atomic Command v3 tới module domain tương ứng."""
    try:
        from ..input_and_entity_guard import validate_and_resolve_entity_ids
    except ImportError:
        from src.quanta_v3.input_and_entity_guard import validate_and_resolve_entity_ids  # type: ignore
    id_ok, args, id_err, id_hint = validate_and_resolve_entity_ids(tool_name, args, ctx)
    if not id_ok:
        return norm_result(False, error=id_err, extra={"hint": id_hint})
    if tool_name == "doc.list":
        return await exec_doc_list(args, ctx, user_message)
    if tool_name == "doc.manage":
        return await exec_doc_manage(args, ctx, user_message)
    if tool_name == "doc.readPages":
        return await exec_doc_read_pages(args, ctx, user_message)
    if tool_name == "doc.searchRag":
        return await exec_doc_search_rag(args, ctx, user_message)
    if tool_name == "exam.list":
        return await exec_exam_list(args, ctx, user_message)
    if tool_name == "exam.inspect":
        return await exec_exam_list({**args, "_inspect": True}, ctx, user_message)
    if tool_name == "exam.generate":
        return await exec_exam_generate(args, ctx, user_message)
    if tool_name == "exam.reviewAction":
        return await exec_exam_review_action(args, ctx, user_message)
    if tool_name == "exam.export":
        return await exec_exam_export(args, ctx, user_message)
    if tool_name == "qgroup.findContacts":
        return await exec_qgroup_find_contacts(args, ctx, user_message)
    if tool_name == "qgroup.sendMessage":
        return await exec_qgroup_send_message(args, ctx, user_message)
    if tool_name == "qgroup.chatManage":
        return await exec_qgroup_chat_manage(args, ctx, user_message)
    if tool_name == "qgroup.group":
        return await exec_qgroup_group(args, ctx, user_message)
    if tool_name == "qgroup.friend":
        return await exec_qgroup_friend(args, ctx, user_message)
    if tool_name == "qgroup.setMute":
        return await exec_qgroup_set_mute(args, ctx, user_message)
    if tool_name == "qgroup.membership":
        return await exec_qgroup_membership(args, ctx, user_message)
    if tool_name == "studyGroup.list":
        return await exec_study_group_list(args, ctx, user_message)
    if tool_name == "studyGroup.manage":
        return await exec_study_group_manage(args, ctx, user_message)
    if tool_name == "forum.listPosts":
        return await exec_forum_list_posts(args, ctx, user_message)
    if tool_name == "forum.managePost":
        return await exec_forum_manage_post(args, ctx, user_message)
    if tool_name == "support.prepareTicket":
        return await exec_support_prepare_ticket(args, ctx, user_message)
    if tool_name == "billing.read":
        return await exec_billing_read(args, ctx, user_message)
    if tool_name == "account.manage":
        return await exec_account_manage(args, ctx, user_message)
    if tool_name == "payment.manage":
        return await exec_payment_manage(args, ctx, user_message)
    if tool_name == "ui.openView":
        return await exec_ui_open_view(args, ctx, user_message)
    if tool_name == "web.search":
        return await exec_web_search(args, ctx, user_message, generator=generator)
    return norm_result(False, error=f"UNKNOWN_V3_TOOL:{tool_name}")


__all__ = [
    "ADMIN_DB",
    "AI_DB",
    "AUTH_DB",
    "DOCS_DB",
    "EXAM_DB",
    "FORUM_POSTS_PATH",
    "FRIEND_REQUESTS_PATH",
    "PAYMENT_DB",
    "QGROUPS_PATH",
    "QGROUP_INVITATIONS_PATH",
    "SUPPORT_DB",
    "build_internal_headers",
    "can_access_document",
    "db_query",
    "document_service_url",
    "exam_service_url",
    "exec_account_manage",
    "exec_billing_read",
    "exec_doc_list",
    "exec_doc_manage",
    "exec_doc_read_pages",
    "exec_doc_search_rag",
    "exec_exam_export",
    "exec_exam_generate",
    "exec_exam_list",
    "exec_exam_review_action",
    "exec_forum_list_posts",
    "exec_forum_manage_post",
    "exec_payment_manage",
    "exec_qgroup_chat_manage",
    "exec_qgroup_find_contacts",
    "exec_qgroup_friend",
    "exec_qgroup_group",
    "exec_qgroup_membership",
    "exec_qgroup_send_message",
    "exec_qgroup_set_mute",
    "exec_study_group_list",
    "exec_study_group_manage",
    "exec_support_prepare_ticket",
    "exec_ui_open_view",
    "exec_web_search",
    "execute_domain_tool",
    "get_system_feature_flags",
    "has_backing_store",
    "http_delete_json",
    "http_get_json",
    "http_patch_json",
    "http_post_json",
    "http_put_json",
    "norm_result",
    "payment_service_url",
    "rag_service_url",
    "read_social_store_sync",
    "resolve_verified_user_profile",
    "service_url",
    "support_service_url",
    "sync_auth_preferences",
]
