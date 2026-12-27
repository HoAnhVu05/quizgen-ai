# -*- coding: utf-8 -*-
"""Quanta v3 Documents & RAG executor facade (flat submodules)."""
from __future__ import annotations
import sys as _sys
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

_orig_docs_http_get = http_get_json
_orig_docs_http_post = http_post_json

from . import docs_exec_list as _dl, docs_exec_manage as _dm, docs_exec_rag as _drag, docs_exec_read as _dr, docs_exec_upload as _du
for _sub in (_dl, _dr, _drag, _du, _dm):
    _sub._DE_FACADE_MOD = _sys.modules[__name__]

from .docs_exec_list import (_extract_docs_list, _fetch_docs_sync, _is_docs_http_get_patched, _is_docs_http_post_patched, _topic_lexical_grounding, exec_doc_list)
from .docs_exec_read import (_read_doc_meta_and_chapters_sync, _read_doc_pages_sync, exec_doc_read_pages)
from .docs_exec_rag import (_accessible_doc_ids_sync, _doc_names_by_ids_sync, _fallback_sql_rag_sync, _humanize_system_source_label, _sanitize_system_rag_item, exec_doc_search_rag)
from .docs_exec_upload import (_doc_v3_result, _exec_upload_from_chat, _read_chat_upload_bytes_safe)
from .docs_exec_manage import exec_doc_manage
