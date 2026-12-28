# -*- coding: utf-8 -*-
"""Quanta v3 Q-Group & Forum executor facade (flat submodules)."""
from __future__ import annotations
import sys as _sys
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
from .social_helpers import search_lecturers_sync as _orig_search_lecturers_sync
search_lecturers_sync = _orig_search_lecturers_sync
_orig_fetch_social_list = fetch_social_list

from . import (
    social_exec_chat_manage as _scm, social_exec_contacts as _sc, social_exec_forum as _sf,
    social_exec_forum_manage as _sfm, social_exec_friends as _sfr, social_exec_groups as _sg,
    social_exec_media as _smd, social_exec_messages as _smsg, social_exec_mute as _smu,
)
for _sub in (_sc, _smd, _smsg, _smu, _sf, _sfm, _scm, _sg, _sfr):
    _sub._SE_FACADE_MOD = _sys.modules[__name__]

from .social_exec_contacts import _check_qgroup_maintenance, _fetch_social_checked, _search_lecturers_for_exec, exec_qgroup_find_contacts
from .social_exec_media import (_finalize_attachments_list, _ground_top_level_media_fields, _normalize_fe_message_attachment, _resolve_chat_or_doc_attachments, _resolve_chat_or_doc_attachments_async)
from .social_exec_messages import exec_qgroup_send_message
from .social_exec_mute import exec_qgroup_membership, exec_qgroup_set_mute
from .social_exec_forum import _extract_forum_media_body, _is_raster_image_att, _try_exec_forum_backend, exec_forum_list_posts
from .social_exec_forum_manage import exec_forum_manage_post
from .social_exec_chat_manage import _check_social_res, _qgroup_v3_result, _resolve_qgroup_id, exec_qgroup_chat_manage
from .social_exec_groups import exec_qgroup_group
from .social_exec_friends import exec_qgroup_friend
