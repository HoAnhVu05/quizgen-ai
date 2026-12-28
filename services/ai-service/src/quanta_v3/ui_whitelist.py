# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Dynamic UI Whitelist & Leak Sanitizer (`ui_whitelist.py`):
- Tự động đọc và cache `quantaUIAddressMap.json` theo `mtime` (tương thích cả môi trường local lẫn Docker `/app/config/quantaUIAddressMap.json`).
- Xây dựng bản đồ `elements` (`id -> {label, zone, type}`) và `zones` (`zone_id -> {label, screen}`).
- Cung cấp `sanitize_ui_leaks(text)` để thay thế mọi mã `data-testid` hoặc mã `zone` nội bộ bị rò rỉ
  bằng nhãn tiếng Việt tự nhiên tương ứng (hoặc cụm an toàn `"nút thao tác trên giao diện"` nếu không có trong map
  nhưng nằm trong backtick/ngoặc ID), loại bỏ hoàn toàn danh sách `internal_dev_tokens` viết cứng thủ công.
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from ..copilot_system_rag import (
        expand_ui_search_tokens,
        query_system_knowledge_sync,
        resolve_registered_ui_element,
        strip_accents,
        validate_low_level_ui_target,
    )
except (ImportError, ValueError):
    try:
        from src.copilot_system_rag import (
            expand_ui_search_tokens,
            query_system_knowledge_sync,
            resolve_registered_ui_element,
            strip_accents,
            validate_low_level_ui_target,
        )
    except ImportError:
        from copilot_system_rag import (
            expand_ui_search_tokens,
            query_system_knowledge_sync,
            resolve_registered_ui_element,
            strip_accents,
            validate_low_level_ui_target,
        )

_THIS_FILE = Path(__file__).resolve()
_AI_SERVICE_DIR = _THIS_FILE.parents[2] if len(_THIS_FILE.parents) > 2 else _THIS_FILE.parent
_REPO_ROOT = _THIS_FILE.parents[4] if len(_THIS_FILE.parents) > 4 else _AI_SERVICE_DIR

_DEFAULT_UI_MAP = _REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
_DOCKER_UI_MAP = Path("/app/config/quantaUIAddressMap.json")
_RELATIVE_DOCKER_UI_MAP = _AI_SERVICE_DIR / "config" / "quantaUIAddressMap.json"

_SAFE_UI_FALLBACK_PHRASE = "nút thao tác trên giao diện"

try:
    from .error_catalog import INTERNAL_ERR_CODE_VI_MAP
except ImportError:
    from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP  # type: ignore

_CACHE_LOCK = threading.Lock()
_CACHE_STATE: Dict[str, Any] = {
    "path": "",
    "mtime": -1.0,
    "elements": {},
    "zones": {},
}


from .ui_whitelist_sanitize import (
    _ATTR_DATA_TESTID_RE,
    _BACKTICK_TOKEN_RE,
    _CANDIDATE_KEBAB_RE,
    _CANDIDATE_ZONE_RE,
    _FALLBACK_TESTID_RE,
    _IMAGE_PLACEHOLDER_RE,
    _INTERNAL_ENTITY_ID_PREFIX_LABELS,
    _INTERNAL_ENTITY_ID_RE,
    _KNOWN_TECH_TOKEN_LABELS,
    _PAREN_ID_RE,
    _UNKNOWN_TESTID_PAT,
    _lookup_entity_id_label,
    _lookup_label,
    _parse_ui_map_payload,
    get_ui_element,
    get_ui_zone,
    load_ui_whitelist,
    resolve_ui_map_path,
    sanitize_ui_leaks,
)
from .ui_whitelist_lookup import (
    _UI_KEYWORD_STOPWORDS,
    _format_ui_element_entry,
    _has_visible_zone_trigger,
    build_planner_ui_candidates,
    lookup_ui_addresses,
)
from .ui_whitelist_guard import (
    _get_system_feature_flags,
    authorize_ui_target,
    validate_virtual_hands_call,
)
