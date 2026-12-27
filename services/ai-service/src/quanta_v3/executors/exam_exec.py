# -*- coding: utf-8 -*-
"""Quanta v3 Exam Studio executor facade (flat submodules)."""
from __future__ import annotations
import sys as _sys
import asyncio, os, re, uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import httpx
try:
    from ...copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
except (ImportError, ValueError):
    try:
        from src.copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
    except ImportError:
        from copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
try:
    from ..error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
from .common import (
    AI_DB, DOCS_DB, _clean_alpha_tokens, build_internal_headers, can_access_document, db_query,
    document_service_url, escape_like, exam_service_url, get_system_feature_flags, has_backing_store,
    http_get_json, http_json_with_status, http_post_json, match_text_score, norm_result,
    parse_bool_arg, parse_bounded_int, rag_service_url, resolve_verified_user_profile,
)
from .exam_helpers import (
    inspect_exam_async, inspect_exam_sync, list_exams_sync, load_saved_exam_questions_async,
    load_saved_exam_questions_sync, load_workspace_and_chat_questions_async,
    load_workspace_and_chat_questions_sync, normalize_questions_for_export, write_bytes_sync,
)

_orig_exam_http_get = http_get_json



_SECTION_TYPE_ALIASES: Dict[str, str] = {
    "SINGLE_CHOICE": "SINGLE_CHOICE",
    "MCQ": "SINGLE_CHOICE",
    "MULTIPLE_CHOICE": "SINGLE_CHOICE",
    "SINGLE": "SINGLE_CHOICE",
    "MULTIPLE_RESPONSE": "MULTIPLE_RESPONSE",
    "MULTI_CHOICE": "MULTIPLE_RESPONSE",
    "MULTI_RESPONSE": "MULTIPLE_RESPONSE",
    "TRUE_FALSE_GROUP": "TRUE_FALSE_GROUP",
    "TRUE_FALSE": "TRUE_FALSE_GROUP",
    "TF": "TRUE_FALSE_GROUP",
    "GROUP_PASSAGE": "GROUP_PASSAGE",
    "PASSAGE": "GROUP_PASSAGE",
    "CLOZE": "GROUP_PASSAGE",
    "READING": "GROUP_PASSAGE",
    "SHORT_ANSWER": "SHORT_ANSWER",
    "SHORT": "SHORT_ANSWER",
    "FILL_BLANK": "SHORT_ANSWER",
    "MATCHING": "MATCHING",
    "MATCH": "MATCHING",
    "ESSAY": "ESSAY",
    "WRITTEN": "ESSAY",
}



from . import (exam_exec_export as _ex, exam_exec_generate as _eg, exam_exec_list as _el, exam_exec_reconcile as _er, exam_exec_review as _ev)
for _sub in (_el, _er, _eg, _ev, _ex):
    _sub._EE_FACADE_MOD = _sys.modules[__name__]

from .exam_exec_list import (_enrich_recent_jobs_with_book_names_async, _fetch_accessible_docs_http, _fetch_recent_generation_jobs_sync, _is_exam_http_get_patched, _normalize_exam_topic_query, _reconcile_book_against_topic_sync, _reconcile_book_with_rows, _text_matches_topic_tokens, _topic_present_in_book_content_sync, exec_exam_list)
from .exam_exec_reconcile import (_reconcile_book_against_topic_async, _verify_accessible_book_async, _verify_accessible_book_sync)
from .exam_exec_generate import (_normalize_exam_sections, exec_exam_generate)
from .exam_exec_review import (_OPTION_QUESTION_TYPES, _normalize_question_patch_fields, exec_exam_review_action)
from .exam_exec_export import exec_exam_export
