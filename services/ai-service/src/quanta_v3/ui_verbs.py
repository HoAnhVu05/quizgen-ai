# -*- coding: utf-8 -*-
"""
Single Source of Truth loader for Quanta UI verbs (`src/config/quantaUIVerbs.json`).
Dùng chung bởi `v3_command_normalizer.py` và `executors/support_exec.py`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import FrozenSet, Tuple

_THIS_FILE = Path(__file__).resolve()
_AI_SERVICE_DIR = _THIS_FILE.parents[2] if len(_THIS_FILE.parents) > 2 else _THIS_FILE.parent
_REPO_ROOT = _THIS_FILE.parents[4] if len(_THIS_FILE.parents) > 4 else _AI_SERVICE_DIR

_DEFAULT_INTERACT_VERBS: Tuple[str, ...] = ("click", "type", "set_value", "wait_for", "select_item")
_DEFAULT_OPEN_VIEW_VERBS: Tuple[str, ...] = (
    "navigate",
    "open_document_preview",
    "delete_document",
    "open_profile",
    "open_pricing",
    "open_billing",
    "open_support_tab",
    "open_textbook_snipper",
    "refresh_dashboard",
    "toggle_particles",
    "v3_command",
)


def _resolve_verbs_path() -> Path | None:
    env_p = os.getenv("QUANTA_UI_VERBS_PATH", "").strip()
    cands = ([Path(env_p)] if env_p else []) + [
        _REPO_ROOT / "src" / "config" / "quantaUIVerbs.json",
        Path("/app/config/quantaUIVerbs.json"),
        _AI_SERVICE_DIR / "config" / "quantaUIVerbs.json",
    ]
    for p in cands:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def _load_verbs() -> Tuple[FrozenSet[str], FrozenSet[str]]:
    path = _resolve_verbs_path()
    if path is None:
        return frozenset(_DEFAULT_INTERACT_VERBS), frozenset(_DEFAULT_OPEN_VIEW_VERBS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        interact = frozenset(str(v).strip() for v in (raw.get("interactVerbs") or []) if str(v).strip())
        open_view = frozenset(str(v).strip() for v in (raw.get("openViewVerbs") or []) if str(v).strip())
        if interact and open_view:
            return interact, open_view
    except Exception:
        pass
    return frozenset(_DEFAULT_INTERACT_VERBS), frozenset(_DEFAULT_OPEN_VIEW_VERBS)


UI_INTERACT_VERBS: FrozenSet[str]
UI_OPEN_VIEW_VERBS: FrozenSet[str]
UI_INTERACT_VERBS, UI_OPEN_VIEW_VERBS = _load_verbs()
VALID_UI_ACTION_TYPES: FrozenSet[str] = UI_INTERACT_VERBS | UI_OPEN_VIEW_VERBS
