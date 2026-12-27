# -*- coding: utf-8 -*-
"""Quanta v3 Support, UI & Web executor facade (flat submodules)."""
from __future__ import annotations
import sys as _sys
import asyncio, json, re
from typing import Any, Dict, List, Optional
from urllib.parse import quote
try:
    from ...web_search_helper import run_external_web_search
except (ImportError, ValueError):
    try:
        from src.web_search_helper import run_external_web_search
    except ImportError:
        from web_search_helper import run_external_web_search
try:
    from ..ui_whitelist import authorize_ui_target, load_ui_whitelist, sanitize_ui_leaks, validate_virtual_hands_call
except ImportError:
    from src.quanta_v3.ui_whitelist import authorize_ui_target, load_ui_whitelist, sanitize_ui_leaks, validate_virtual_hands_call
try:
    from ..dev_db_fallback import (fallback_get_documents_by_ids, fallback_list_documents,
                                   fallback_payment_subscription_and_limits, fallback_query_support_tickets,
                                   fallback_resolve_auth_user, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_get_documents_by_ids, fallback_list_documents,
                                               fallback_payment_subscription_and_limits, fallback_query_support_tickets,
                                               fallback_resolve_auth_user, is_cross_db_fallback_allowed)
from .common import (
    AUTH_DB, DOCS_DB, PAYMENT_DB, SUPPORT_DB, _expand_owner_alias_keys, build_internal_headers,
    can_access_document, db_query, document_service_url, get_system_feature_flags,
    get_token_quota_summary, has_backing_store, http_get_json, http_json_with_status,
    http_patch_json, match_text_score, norm_result, parse_bool_arg, parse_bounded_int,
    payment_service_url, support_service_url, sync_auth_preferences,
)

from . import support_exec_ticket as _st, support_exec_ui as _su, support_exec_ui_helpers as _suh
for _sub in (_st, _suh, _su):
    _sub._SUP_FACADE_MOD = _sys.modules[__name__]

from .support_exec_ticket import _query_quota_sync, _query_tickets_sync, exec_support_prepare_ticket
from .support_exec_ui_helpers import (_build_ui_intent_summary, _check_doc_access_async, _check_doc_access_sync, _check_qgroup_ui_privacy_guard, _normalize_screen_and_tab, exec_web_search)
from .support_exec_ui import exec_ui_open_view
