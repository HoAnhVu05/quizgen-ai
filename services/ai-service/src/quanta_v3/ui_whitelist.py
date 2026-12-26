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

# Token kebab-case hoặc dotted zone (ví dụ: qgroup-header-huddle-btn, profile.modal)
_CANDIDATE_KEBAB_RE = re.compile(r"(?<![/\w.-])([a-z][a-z0-9]*(?:-[a-z0-9_]+)+)(?![/\w.-])")
_CANDIDATE_ZONE_RE = re.compile(r"(?<![/\w.-])([a-z][a-z0-9_]*\.[a-z][a-z0-9_]*)(?![/\w.-])")

# Fallback regex bắt các data-testid không có trong map nhưng bị bọc trong backtick hoặc (ID: ...)
_UNKNOWN_TESTID_PAT = (
    r"[a-z][a-z0-9]*(?:-[a-z0-9_]+)+-"
    r"(?:btn|input|select|textarea|link|tab|card|toggle|checkbox|range|switch|modal|panel|"
    r"item|filter|dropzone|screen|feed|sidebar|file|slider|picker|menu|trigger|form|close|"
    r"cancel|submit|area|label|drawer|workspace|toolbar|view|control|radio|img)"
)
_ATTR_DATA_TESTID_RE = re.compile(r"""\(?\s*\bdata-testid\s*=\s*["']([^"']+)["']\s*\)?""", re.IGNORECASE)
_BACKTICK_TOKEN_RE = re.compile(r"`([a-zA-Z0-9_.-]+)`")
_PAREN_ID_RE = re.compile(r"\(\s*(?:ID\s*:\s*)?`?([a-zA-Z0-9_.-]+)`?\s*\)", re.IGNORECASE)
_FALLBACK_TESTID_RE = re.compile(rf"^(?:{_UNKNOWN_TESTID_PAT})$", re.IGNORECASE)

# Một số token kỹ thuật ngắn không nằm trong UI map nhưng hay rò từ tool/code
_KNOWN_TECH_TOKEN_LABELS: Dict[str, str] = {
    "search_textbook_rag": "công cụ tra cứu giáo trình thông minh",
    "patch_question": "chỉnh sửa câu hỏi trực tiếp",
    "correctanswerid": "đáp án đúng",
    "create_ticket": "tạo phiếu hỗ trợ",
    "execute_virtual_hands": "Bàn tay ảo",
    "password_hash": "mật khẩu bảo mật",
    "avatar_url": "ảnh đại diện",
    "avatarurl": "ảnh đại diện",
    "staff_id": "mã cán bộ",
    "staffid": "mã cán bộ",
    "join_code": "mã tham gia",
    "joincode": "mã tham gia",
    "plan_tier": "gói dịch vụ",
    "plan_code": "mã gói cước",
    "visibletestids": "danh sách thành phần giao diện",
    "currentscreen": "màn hình hiện tại",
}

_INTERNAL_ENTITY_ID_PREFIX_LABELS: Dict[str, str] = {
    "sgrp": "lớp học tập",
    "qg": "nhóm Q-Group",
    "tb": "giáo trình",
    "post": "bài viết diễn đàn",
    "exam": "đề thi",
    "asg": "bài giao",
    "att": "bài làm",
    "usr": "tài khoản",
    "qgmsg": "tin nhắn Q-Group",
    "sgmsg": "tin nhắn lớp học tập",
}
_INTERNAL_ENTITY_ID_RE = re.compile(
    r"^(sgrp|qg|tb|post|exam|asg|att|usr|qgmsg|sgmsg)-[a-z0-9][a-z0-9_-]{1,}$",
    re.IGNORECASE,
)
_IMAGE_PLACEHOLDER_RE = re.compile(r"!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$")


def resolve_ui_map_path() -> Optional[Path]:
    """Tìm đường dẫn quantaUIAddressMap.json ưu tiên env override, local repo, rồi Docker /app/config."""
    env_path = os.getenv("QUANTA_UI_MAP_PATH", "").strip()
    candidates: List[Path] = []
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend([_DEFAULT_UI_MAP, _DOCKER_UI_MAP, _RELATIVE_DOCKER_UI_MAP])
    for cand in candidates:
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


def _parse_ui_map_payload(raw: Dict[str, Any]) -> Tuple[Dict[str, Dict[str, str]], Dict[str, Dict[str, str]]]:
    elements: Dict[str, Dict[str, str]] = {}
    zones: Dict[str, Dict[str, str]] = {}

    raw_zones = raw.get("zones")
    if isinstance(raw_zones, dict):
        for z_id, z_val in raw_zones.items():
            if not isinstance(z_val, dict):
                continue
            zid = str(z_id).strip()
            if not zid:
                continue
            zones[zid] = {
                "label": str(z_val.get("label") or "").strip(),
                "screen": str(z_val.get("screen") or "*").strip(),
                "parentZone": str(z_val.get("parentZone") or "").strip() or None,
                "openTriggerId": str(z_val.get("openTriggerId") or "").strip() or None,
            }
    elif isinstance(raw_zones, list):
        for z_val in raw_zones:
            if not isinstance(z_val, dict):
                continue
            zid = str(z_val.get("id") or z_val.get("zone") or "").strip()
            if zid:
                zones[zid] = {
                    "label": str(z_val.get("label") or "").strip(),
                    "screen": str(z_val.get("screen") or "*").strip(),
                    "parentZone": str(z_val.get("parentZone") or "").strip() or None,
                    "openTriggerId": str(z_val.get("openTriggerId") or "").strip() or None,
                }

    raw_elements = raw.get("elements")
    if isinstance(raw_elements, dict):
        for el_id, el_val in raw_elements.items():
            if not isinstance(el_val, dict):
                continue
            eid = str(el_id).strip()
            if not eid:
                continue
            elements[eid] = {
                "label": str(el_val.get("label") or "").strip(),
                "zone": str(el_val.get("zone") or "").strip(),
                "type": str(el_val.get("type") or "button").strip(),
                "inputMode": el_val.get("inputMode"),
                "href": str(el_val.get("href") or "").strip() or None,
                "selector": str(el_val.get("selector") or "").strip(),
                "aiCallable": bool(el_val.get("aiCallable", True)),
            }
    elif isinstance(raw_elements, list):
        for el_val in raw_elements:
            if not isinstance(el_val, dict):
                continue
            eid = str(el_val.get("id") or "").strip()
            if eid:
                elements[eid] = {
                    "label": str(el_val.get("label") or "").strip(),
                    "zone": str(el_val.get("zone") or "").strip(),
                    "type": str(el_val.get("type") or "button").strip(),
                    "inputMode": el_val.get("inputMode"),
                    "href": str(el_val.get("href") or "").strip() or None,
                    "aiCallable": bool(el_val.get("aiCallable", True)),
                }

    return elements, zones


def load_ui_whitelist(force_reload: bool = False) -> Dict[str, Dict[str, Dict[str, str]]]:
    """Đọc `quantaUIAddressMap.json` với cache theo `mtime`, trả về `{"elements": ..., "zones": ...}`."""
    map_path = resolve_ui_map_path()
    if map_path is None:
        return {"elements": {}, "zones": {}}

    try:
        mtime = map_path.stat().st_mtime
    except OSError:
        return {"elements": {}, "zones": {}}

    path_str = str(map_path)
    with _CACHE_LOCK:
        if (
            not force_reload
            and _CACHE_STATE["path"] == path_str
            and _CACHE_STATE["mtime"] == mtime
        ):
            return {
                "elements": _CACHE_STATE["elements"],
                "zones": _CACHE_STATE["zones"],
            }

        try:
            with map_path.open("r", encoding="utf-8") as fh:
                raw = json.load(fh)
            elements, zones = _parse_ui_map_payload(raw if isinstance(raw, dict) else {})
        except Exception:
            elements, zones = {}, {}

        _CACHE_STATE["path"] = path_str
        _CACHE_STATE["mtime"] = mtime
        _CACHE_STATE["elements"] = elements
        _CACHE_STATE["zones"] = zones
        return {"elements": elements, "zones": zones}


def get_ui_element(element_id: str) -> Optional[Dict[str, str]]:
    """Tra cứu metadata của 1 phần tử UI theo `data-testid`."""
    data = load_ui_whitelist()
    return data["elements"].get((element_id or "").strip())


def get_ui_zone(zone_id: str) -> Optional[Dict[str, str]]:
    """Tra cứu metadata của 1 zone UI theo `zone_id`."""
    data = load_ui_whitelist()
    return data["zones"].get((zone_id or "").strip())


def _lookup_entity_id_label(token: str) -> Optional[str]:
    clean = (token or "").strip()
    if not clean or "." in clean:
        return None
    m = _INTERNAL_ENTITY_ID_RE.match(clean)
    if not m:
        return None
    return _INTERNAL_ENTITY_ID_PREFIX_LABELS.get(m.group(1).lower(), "mã bản ghi hệ thống")


def _lookup_label(token: str, elements: Dict[str, Dict[str, str]], zones: Dict[str, Dict[str, str]]) -> Optional[str]:
    clean = (token or "").strip()
    if not clean:
        return None
    el = elements.get(clean)
    if el is not None:
        return el.get("label") or _SAFE_UI_FALLBACK_PHRASE
    zn = zones.get(clean)
    if zn is not None:
        return zn.get("label") or _SAFE_UI_FALLBACK_PHRASE
    tech_label = _KNOWN_TECH_TOKEN_LABELS.get(clean.lower())
    if tech_label:
        return tech_label
    return None


def sanitize_ui_leaks(text: str) -> Tuple[str, List[str]]:
    """
    Thay thế mọi `data-testid` hoặc `zone_id` bị rò rỉ trong câu trả lời bằng nhãn tiếng Việt
    tự nhiên từ `quantaUIAddressMap.json` (hoặc cụm an toàn `"nút thao tác trên giao diện"`
    nếu là ID kỹ thuật nằm trong backtick/ngoặc ID chưa có trong map).

    Returns:
        (cleaned_text, list_of_unique_leaked_tokens_in_order)
    """
    if not text:
        return "", []

    whitelist = load_ui_whitelist()
    elements = whitelist["elements"]
    zones = whitelist["zones"]
    leaked: List[str] = []
    seen_leaked = set()

    def _record(tok: str) -> None:
        if tok not in seen_leaked:
            seen_leaked.add(tok)
            leaked.append(tok)

    clean = text

    # 1. Xử lý thuộc tính data-testid="..." hoặc (data-testid="...")
    def _replace_attr(m: re.Match[str]) -> str:
        tok = m.group(1).strip()
        _record(tok)
        label = _lookup_label(tok, elements, zones)
        return label or _SAFE_UI_FALLBACK_PHRASE

    clean = _ATTR_DATA_TESTID_RE.sub(_replace_attr, clean)

    # 2. Xử lý dạng trong ngoặc `(ID: foo-btn)` / `(`foo-btn`)` / `(profile.modal)`
    def _replace_paren(m: re.Match[str]) -> str:
        raw_full = m.group(0)
        tok = m.group(1).strip()
        label = _lookup_label(tok, elements, zones)
        if label is not None:
            _record(tok)
            prefix = clean[max(0, m.start() - 72) : m.start()].lower()
            lbl_low = label.lower()
            if lbl_low and (lbl_low in prefix or prefix.rstrip().endswith(lbl_low)):
                return ""
            # Nếu là `(ID: ...)` hoặc đứng sau chữ mô tả, giữ nguyên cụm nhãn trong ngoặc gọn hoặc thay bằng nhãn
            if re.search(r"\bID\s*:", raw_full, re.IGNORECASE):
                return f"({_SAFE_UI_FALLBACK_PHRASE})" if not label else f"({label})"
            return f"({label})"
        if _FALLBACK_TESTID_RE.match(tok):
            _record(tok)
            return f"({_SAFE_UI_FALLBACK_PHRASE})"
        ent_lbl = _lookup_entity_id_label(tok)
        if ent_lbl is not None:
            _record(tok)
            prefix = clean[max(0, m.start() - 72) : m.start()].lower()
            if ent_lbl in prefix or re.search(r"\bID\s*:", raw_full, re.IGNORECASE):
                return ""
            return f"({ent_lbl})"
        return raw_full

    clean = _PAREN_ID_RE.sub(_replace_paren, clean)

    # 3. Xử lý token bọc backtick `` `...` ``
    def _replace_backtick(m: re.Match[str]) -> str:
        tok = m.group(1).strip()
        label = _lookup_label(tok, elements, zones)
        if label is not None:
            _record(tok)
            return label
        if _FALLBACK_TESTID_RE.match(tok):
            _record(tok)
            return _SAFE_UI_FALLBACK_PHRASE
        ent_lbl = _lookup_entity_id_label(tok)
        if ent_lbl is not None:
            _record(tok)
            return ent_lbl
        return m.group(0)

    clean = _BACKTICK_TOKEN_RE.sub(_replace_backtick, clean)

    # 4. Xử lý bare zone ID (vd: profile.modal, app.sidebar) khớp map
    def _replace_bare_zone(m: re.Match[str]) -> str:
        tok = m.group(1)
        if tok in zones:
            _record(tok)
            return zones[tok].get("label") or _SAFE_UI_FALLBACK_PHRASE
        return tok

    clean = _CANDIDATE_ZONE_RE.sub(_replace_bare_zone, clean)

    # 5. Xử lý bare element data-testid (vd: qgroup-header-huddle-btn) khớp map
    def _replace_bare_kebab(m: re.Match[str]) -> str:
        tok = m.group(1)
        label = _lookup_label(tok, elements, zones)
        if label is not None:
            _record(tok)
            return label
        if _FALLBACK_TESTID_RE.match(tok):
            _record(tok)
            return _SAFE_UI_FALLBACK_PHRASE
        ent_lbl = _lookup_entity_id_label(tok)
        if ent_lbl is not None:
            _record(tok)
            return ent_lbl
        return tok

    clean = _CANDIDATE_KEBAB_RE.sub(_replace_bare_kebab, clean)
    clean = re.sub(
        r"`?data-testid`?",
        lambda _m: (_record("data-testid"), _SAFE_UI_FALLBACK_PHRASE)[1],
        clean,
        flags=re.IGNORECASE,
    )

    # 6. Xử lý bare unknown tech tokens & đường dẫn mã nguồn nội bộ
    def _replace_repo_path(m: re.Match[str]) -> str:
        tok = m.group(0)
        _record(tok)
        return "tài liệu hệ thống"

    clean = re.sub(
        r"`?(?:src|services|docs|tests)/[a-zA-Z0-9_./-]+\.(?:json|py|ts|tsx|md)`?",
        _replace_repo_path,
        clean,
    )
    for tech_tok, vn_label in _KNOWN_TECH_TOKEN_LABELS.items():
        pat = re.compile(rf"(?<![/\w]){re.escape(tech_tok)}(?![/\w])", re.IGNORECASE)
        if pat.search(clean):
            _record(tech_tok)
            clean = pat.sub(vn_label, clean)
    if _IMAGE_PLACEHOLDER_RE.search(clean):
        _record("$IMAGE_placeholder")
        clean = _IMAGE_PLACEHOLDER_RE.sub("ảnh đính kèm", clean)

    # 6.5 Xử lý rò rỉ payload HTTP validation hoặc gợi ý gọi tool nội bộ
    if re.search(r"HTTP_\d{3}\s*:\s*\[\s*\{", clean):
        _record("raw_http_validation_error")
        clean = re.sub(
            r"HTTP_\d{3}\s*:\s*\[\s*\{.*?\}\s*\]?",
            "dữ liệu gửi lên chưa đúng định dạng yêu cầu",
            clean,
            flags=re.DOTALL,
        )
    if re.search(r"\b(?:Hãy\s+)?gọi\s+(?:doc|exam|qgroup|forum|account|payment|support|ui|web)\.[a-zA-Z_]+\([^)]*\)", clean, re.IGNORECASE):
        _record("internal_tool_call_hint")
        clean = re.sub(
            r"(?:Hãy\s+)?gọi\s+(?:doc|exam|qgroup|forum|account|payment|support|ui|web)\.[a-zA-Z_]+\([^)]*\)",
            "chọn lại đúng mục tương ứng",
            clean,
            flags=re.IGNORECASE,
        )

    # Làm gọn khoảng trắng thừa do thay thế
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip()
    return clean, leaked


_UI_KEYWORD_STOPWORDS = {
    "cua", "va", "voi", "cho", "trong", "ngoai", "khi", "de", "nay", "do", "toi", "minh",
    "anh", "chi", "em", "thay", "co", "cac", "nhung", "dang", "da", "vua", "hien", "tu",
    "ra", "vao", "len", "xuong", "lai", "hay", "thi", "la", "khong", "duoc", "bam",
    "nhan", "nut", "o", "cai", "muc", "giup", "truoc", "day", "nhe", "a", "nhu",
    "mo", "chuyen", "sang", "den", "qua", "xem", "web", "trang",
}

_EDIT_INTENT_RE = re.compile(
    r"(chỉnh sửa|sửa lại bài|sửa bài|thêm\s+\d*\s*khổ|bổ sung vào bài|không phải viết bài mới|không phải đăng mới)",
    re.IGNORECASE,
)


def _format_ui_element_entry(
    eid: str,
    edef: Dict[str, Any],
    zdef: Dict[str, Any],
    zscreen: str,
    score: Optional[float] = None,
    visible_set: Optional[set] = None,
    disabled_set: Optional[set] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": eid,
        "screen": zscreen,
        "zone": str(edef.get("zone") or ""),
        "parentZone": zdef.get("parentZone"),
        "openTriggerId": zdef.get("openTriggerId"),
        "type": str(edef.get("type") or "button"),
        "inputMode": edef.get("inputMode"),
        "label": str(edef.get("label") or "").strip(),
        "aiCallable": bool(edef.get("aiCallable", True)),
    }
    if edef.get("href"):
        out["href"] = edef.get("href")
    if visible_set is not None:
        out["visible"] = eid in visible_set
    if disabled_set is not None:
        out["disabled"] = eid in disabled_set
    if score is not None:
        out["score"] = round(float(score), 3)
    return out


def lookup_ui_addresses(
    query: str = "",
    screen: str = "",
    limit: int = 30,
    *,
    include_non_callable: bool = True,
    visible_test_ids: Optional[List[str]] = None,
    disabled_test_ids: Optional[List[str]] = None,
    user_role: Optional[str] = None,
) -> Dict[str, Any]:
    """Tầng 2 Kính lúp Hybrid (multilingual-e5-small Vector + IDF Keyword Synonym Fusion) trên quantaUIAddressMap.json."""
    amap = load_ui_whitelist()
    zones = amap.get("zones") or {}
    elements = amap.get("elements") or {}
    visible_set = {str(x).strip() for x in visible_test_ids if str(x).strip()} if visible_test_ids is not None else None
    disabled_set = {str(x).strip() for x in disabled_test_ids if str(x).strip()} if disabled_test_ids is not None else None
    role_clean = str(user_role or "").strip().lower()
    restrict_admin = bool(role_clean) and role_clean != "admin"
    restrict_student = bool(role_clean) and role_clean not in ("admin", "student")
    q = (query or "").strip()
    scr_filter = (screen or "").strip().lower()
    cap = min(50, max(1, int(limit or 30)))
    q_norm = strip_accents(q)
    base_raw_tokens = [t for t in re.sub(r"[^a-z0-9@._\-]+", " ", q_norm).split() if t]
    base_tokens = [t for t in base_raw_tokens if t not in _UI_KEYWORD_STOPWORDS] or base_raw_tokens
    raw_q_tokens = expand_ui_search_tokens(q)
    syn_only_tokens = [t for t in raw_q_tokens if t not in set(base_raw_tokens) and t not in _UI_KEYWORD_STOPWORDS]
    q_tokens = base_tokens or raw_q_tokens

    valid_entries: Dict[str, tuple] = {}
    kw_hits_map: Dict[str, Tuple[List[str], List[str], bool]] = {}
    token_df: Dict[str, int] = {t: 0 for t in set(base_tokens) | set(syn_only_tokens)}

    for idx, (eid, edef) in enumerate(elements.items()):
        ezone = str(edef.get("zone") or "")
        etype = str(edef.get("type") or "button")
        if etype == "heading" or ezone.startswith("copilot.") or ezone == "lightbox.modal":
            continue
        if not include_non_callable and edef.get("aiCallable") is False:
            continue
        zdef = zones.get(ezone) or {}
        zscreen = str(zdef.get("screen") or "")
        zscr_low = zscreen.lower()
        if restrict_admin and (ezone.startswith("admin") or zscr_low in ("admin", "admin_portal") or eid.startswith(("admin-", "nav-admin-", "topheader-admin-"))):
            continue
        if restrict_student and (ezone.startswith("student") or zscr_low in ("student", "student_portal") or eid.startswith("student-")):
            continue
        if scr_filter and zscr_low not in (scr_filter, "*"):
            continue

        valid_entries[eid] = (idx, edef, zdef, zscreen)
        if not q_tokens:
            continue

        elabel = str(edef.get("label") or "").strip()
        hay_id = strip_accents(eid)
        hay_zone = strip_accents(ezone)
        hay_label = strip_accents(elabel)
        hay_all = f"{hay_id} {hay_zone} {strip_accents(zscreen)} {hay_label}"
        hay_space = re.sub(r"[^a-z0-9]+", " ", hay_all).strip()
        hay_tokens = set(hay_space.split())

        def _tok_hit(tok: str) -> bool:
            if " " in tok:
                return bool(re.search(rf"(?:^| ){re.escape(tok)}(?:$| )", hay_space))
            return tok in hay_tokens or (len(tok) >= 4 and tok in hay_space)

        b_hits = [t for t in base_tokens if _tok_hit(t)]
        s_hits = [t for t in syn_only_tokens if _tok_hit(t)]
        if b_hits or s_hits:
            for t in set(b_hits) | set(s_hits):
                token_df[t] = token_df.get(t, 0) + 1
            is_phrase = bool(q_norm and (q_norm in hay_label or q_norm in hay_id))
            kw_hits_map[eid] = (b_hits, s_hits, is_phrase)

    kw_scores: Dict[str, float] = {}
    if not q_tokens:
        kw_scores = {eid: 1.0 for eid in valid_entries}
    elif kw_hits_map:
        total_docs = max(1, len(valid_entries))
        idf = {t: math.log((total_docs + 1.0) / (token_df.get(t, 0) + 1.0)) + 1.0 for t in token_df}
        total_base_w = sum(idf.get(t, 1.0) for t in base_tokens) or 1.0
        for eid, (b_hits, s_hits, is_phrase) in kw_hits_map.items():
            eff_w = sum(idf.get(t, 1.0) for t in b_hits) + 0.65 * sum(idf.get(t, 1.0) for t in s_hits)
            cov = min(1.0, eff_w / total_base_w)
            bonus = 0.25 if is_phrase else 0.0
            kw_scores[eid] = min(1.0, cov * 0.85 + bonus)

    vec_scores: Dict[str, float] = {}
    if len(q) >= 2:
        try:
            vec_res = query_system_knowledge_sync(
                q,
                top_k=max(20, min(30, cap * 2)),
                screen=scr_filter or None,
                doc_type="ui_element",
                timeout_sec=0.55,
            )
            for item in (vec_res.get("contexts") or []):
                if item.get("docType") != "ui_element":
                    continue
                eid = str(item.get("elementId") or "").strip()
                if eid in valid_entries:
                    vec_scores[eid] = max(vec_scores.get(eid, 0.0), float(item.get("relevanceScore") or 0.0) / 100.0)
        except Exception:
            vec_scores = {}

    candidate_ids = set(kw_scores.keys()) | set(vec_scores.keys()) if q else set(valid_entries.keys())
    matches: List[tuple] = []

    for eid in candidate_ids:
        entry = valid_entries.get(eid)
        if not entry:
            continue
        idx, edef, zdef, zscreen = entry
        if not q:
            combined = 1.0
        elif vec_scores:
            v_raw = vec_scores.get(eid, 0.0)
            v = max(0.0, min(1.0, (v_raw - 0.50) / 0.45)) if v_raw > 0.0 else 0.0
            k = kw_scores.get(eid, 0.0)
            if v > 0.0 and k > 0.0:
                combined = 0.50 * v + 0.50 * k + 0.15
            elif k > 0.0:
                combined = 0.72 * k
            else:
                combined = 0.78 * v
        else:
            combined = kw_scores.get(eid, 0.0)

        matches.append((-combined, idx, _format_ui_element_entry(eid, edef, zdef, zscreen, score=combined, visible_set=visible_set, disabled_set=disabled_set)))

    matches.sort(key=lambda x: (x[0], x[1]))
    results = [item[2] for item in matches[:cap]]
    return {
        "query": q,
        "screen": scr_filter or None,
        "searchMode": "hybrid_e5_keyword" if vec_scores else "keyword_fallback",
        "vectorMatches": len(vec_scores),
        "totalMatches": len(matches),
        "returnedCount": len(results),
        "elements": results,
    }


def _has_visible_zone_trigger(
    zone_id: str,
    zones: Dict[str, Dict[str, Any]],
    visible_set: set,
) -> bool:
    cursor = (zone_id or "").strip()
    seen: set = set()
    while cursor and cursor in zones and cursor not in seen:
        seen.add(cursor)
        zdef = zones.get(cursor) or {}
        trig = str(zdef.get("openTriggerId") or "").strip()
        if trig and trig in visible_set:
            return True
        cursor = str(zdef.get("parentZone") or "").strip()
    return False


def build_planner_ui_candidates(
    query: str,
    current_screen: str = "",
    limit: int = 6,
    min_score: float = 0.40,
    visible_test_ids: Optional[List[str]] = None,
    disabled_test_ids: Optional[List[str]] = None,
) -> str:
    """
    Truy vấn tổng quát các phần tử UI phù hợp (`aiCallable != false`) trên `quantaUIAddressMap.json`,
    siết phạm vi theo `current_screen` và `visible_test_ids`:
    - Nút không phải điều hướng/global chỉ được đề xuất khi thuộc `current_screen` (và reachable trên DOM nếu có `visible_test_ids`).
    - Cho phép phần tử global shell (`app.*`, `href`) và tab/menu điều hướng cấp 1 (`menu_trigger` không có `parentZone`).
    """
    q = (query or "").strip()
    if len(q) < 2:
        return ""
    try:
        res = lookup_ui_addresses(
            query=q,
            screen="",
            limit=max(24, int(limit or 6) * 4),
            include_non_callable=False,
            visible_test_ids=visible_test_ids,
            disabled_test_ids=disabled_test_ids,
            user_role="lecturer",
        )
    except Exception:
        return ""

    amap = load_ui_whitelist()
    zones = amap.get("zones") or {}
    vis_set = {str(x).strip() for x in (visible_test_ids or []) if str(x).strip()}
    elements = res.get("elements") or []
    cur_scr = (current_screen or "").strip().lower()
    scored_rows: List[tuple] = []
    for idx, el in enumerate(elements):
        if not isinstance(el, dict) or el.get("aiCallable") is False:
            continue
        ezone = str(el.get("zone") or "")
        zscreen = str(el.get("screen") or "").strip().lower()
        if ezone.startswith("admin") or zscreen in ("admin", "student") or zscreen.startswith("student"):
            continue
        score = float(el.get("score") or 0.0)
        if score < min_score:
            continue

        eid = str(el.get("id") or "")
        etype = str(el.get("type") or "button").strip().lower()
        has_href = bool(el.get("href"))
        is_global_shell = zscreen == "*" and (ezone.startswith("app.") or not el.get("parentZone") or el.get("visible") is True)
        is_top_nav_trigger = (etype == "menu_trigger" and not el.get("parentZone")) or has_href
        is_same_screen = (not cur_scr) or (zscreen == cur_scr)

        if not (is_same_screen or is_global_shell or is_top_nav_trigger):
            continue

        if vis_set and is_same_screen and cur_scr and not ezone.startswith("app.") and zscreen == cur_scr:
            is_vis_now = eid in vis_set
            has_vis_trigger = _has_visible_zone_trigger(ezone, zones, vis_set)
            if not is_vis_now and not has_vis_trigger:
                continue

        top_level_bonus = 0.03 if not el.get("parentZone") else 0.0
        global_bonus = 0.02 if zscreen == "*" else 0.0
        vis_bonus = 0.08 if (el.get("visible") is True and not el.get("disabled")) else (-0.08 if el.get("disabled") is True else 0.0)
        scored_rows.append((-(score + top_level_bonus + global_bonus + vis_bonus), idx, el))

    if not scored_rows:
        return ""

    scored_rows.sort(key=lambda r: (r[0], r[1]))
    picked = [r[2] for r in scored_rows[: max(1, int(limit or 6))]]
    lines = [
        f"- `{el['id']}` ({el.get('screen') or '*'}): {el.get('label')}"
        + (f" [href: {el['href']}]" if el.get("href") else "")
        + (
            f" [cần bấm mở trước: `{el['openTriggerId']}`]"
            if (el.get("openTriggerId") and el.get("visible") is not True)
            else ""
        )
        + (" [DISABLED]" if el.get("disabled") is True else (" [visible]" if el.get("visible") is True else ""))
        for el in picked
    ]
    return "UI_CANDIDATES (`ui.openView` `click` + `targetName` với nút hiện có/global, hoặc `navigate` + `targetScreen`):\n" + "\n".join(lines)


def _get_system_feature_flags(ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Đọc trạng thái bật/tắt (bảo trì) của các phân hệ từ snapshot hoặc admin.db."""
    try:
        from .executors.common import get_system_feature_flags
        return get_system_feature_flags(ctx)
    except Exception:
        return {}


def authorize_ui_target(
    user_role: str,
    target_screen: str = "",
    target_name: str = "",
    amap: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, str]]:
    """
    Chốt chặn phân quyền RBAC dùng chung cho mọi lệnh điều hướng / tương tác UI (`ui.openView`, `ui.interact`, `virtual_hands`).
    Kiểm tra đồng thời cả `targetScreen` lẫn `zone.screen` tra từ `quantaUIAddressMap.json` để tránh lách quyền qua `targetName`.
    """
    role = str(user_role or "").strip().lower()
    if role == "admin":
        return None

    t_screen = str(target_screen or "").strip().lower()
    t_name = str(target_name or "").strip().lower()
    el_screen = ""
    if t_name:
        safe_map = amap if isinstance(amap, dict) else load_ui_whitelist()
        elements = safe_map.get("elements") if isinstance(safe_map.get("elements"), dict) else {}
        zones = safe_map.get("zones") if isinstance(safe_map.get("zones"), dict) else {}
        el_meta = elements.get(target_name) or elements.get(t_name)
        if isinstance(el_meta, dict):
            z_id = str(el_meta.get("zone") or "")
            el_screen = str((zones.get(z_id) or {}).get("screen") or "").strip().lower()

    effective_screens = {s for s in (t_screen, el_screen) if s}
    if any(s in ("admin", "admin_portal") or s.startswith("admin.") for s in effective_screens) or t_name.startswith(
        ("admin-", "topheader-admin-", "nav-admin-")
    ):
        return {
            "error": "FORBIDDEN_ADMIN_SCOPE",
            "hint": "Tài khoản không có quyền truy cập Cổng Quản trị Hệ thống (Admin Portal). Hãy từ chối lịch sự và thông báo giới hạn phân quyền.",
        }

    if role != "student" and (
        any(s in ("student", "student_portal") or s.startswith("student.") for s in effective_screens)
        or t_name.startswith("student-")
    ):
        return {
            "error": "FORBIDDEN_PORTAL_SCOPE",
            "hint": "Cổng Sinh viên chỉ dành cho tài khoản sinh viên hoặc quản trị viên.",
        }

    lecturer_only_screens = ("upload", "generate", "review", "bank", "qgroup", "forum", "analytics")
    if role == "student" and any(s in lecturer_only_screens for s in effective_screens):
        return {
            "error": "FORBIDDEN_PORTAL_SCOPE",
            "hint": "Tài khoản Sinh viên không có quyền truy cập không gian làm việc của Giảng viên.",
        }

    return None


def validate_virtual_hands_call(
    action_type: str,
    target_name: str,
    payload: Optional[Dict[str, Any]],
    user_message: str = "",
    ctx: Optional[Dict[str, Any]] = None,
    target_screen: str = "",
    *,
    explicit_target_screen: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Chốt chặn Closed-World UI Grounding trước khi phát lệnh Bàn tay ảo xuống trình duyệt:
    - Chặn nếu phân hệ đích đang BẢO TRÌ (`forum_enabled`, `qgroup_enabled`, `payments_enabled`, `qti_export_enabled`).
    - Xác minh chặt `targetName` / `waitZone` / `select_item` / `.modal` với `quantaUIAddressMap.json`.
    - Chặn nhầm `post_forum` khi người dùng yêu cầu chỉnh sửa bài cũ.
    """
    safe_ctx = ctx or {}
    safe_payload = payload if isinstance(payload, dict) else {}
    user_role = str(safe_ctx.get("userRole") or safe_ctx.get("role") or "").strip().lower()
    t_screen = (target_screen or "").strip().lower()
    amap = load_ui_whitelist()

    rbac_err = authorize_ui_target(user_role, t_screen, str(target_name or ""), amap=amap)
    if rbac_err:
        return rbac_err

    if user_role != "admin":
        ui_snap = safe_ctx.get("uiSnapshot") if isinstance(safe_ctx.get("uiSnapshot"), dict) else {}
        snap_global = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
        flags = (
            snap_global.get("featureFlags")
            if isinstance(snap_global.get("featureFlags"), dict) and snap_global.get("featureFlags")
            else _get_system_feature_flags(safe_ctx)
        )
        is_forum_act = t_screen == "forum" or action_type in (
            "post_forum", "edit_post", "delete_post", "like_comment_post", "delete_forum_comment", "share_post"
        )
        is_qgroup_act = t_screen == "qgroup" or action_type in (
            "unfriend", "send_qgroup_message", "send_qgroup_exam", "broadcast_qgroup_message", "send_friend_request",
            "respond_friend_request", "create_qgroup", "leave_group", "call_huddle", "record_voice",
        )
        is_payment_act = action_type in ("open_pricing",)
        is_qti_act = (
            "qti" in (action_type or "").lower()
            or "qti" in str(target_name or "").lower()
            or (
                action_type == "manage_question_bank"
                and str(safe_payload.get("format") or "").strip().lower() in ("qti", "zip")
            )
        )
        if is_forum_act and flags.get("forum_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "forum",
                "hint": "Phân hệ Diễn đàn Học thuật hiện đang BẢO TRÌ theo cấu hình Quản trị viên. BẮT BUỘC dừng thao tác và báo thẳng sự thật cho Thầy/Cô biết.",
            }
        if is_qgroup_act and flags.get("qgroup_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "qgroup",
                "hint": "Phân hệ Nhóm Q-Group hiện đang BẢO TRÌ theo cấu hình Quản trị viên. BẮT BUỘC dừng thao tác và báo thẳng sự thật cho Thầy/Cô biết.",
            }
        if is_payment_act and flags.get("payments_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "payments",
                "hint": "Phân hệ Thanh toán & Gói cước hiện đang BẢO TRÌ theo cấu hình Quản trị viên. Hãy báo thẳng cho Thầy/Cô biết.",
            }
        if is_qti_act and flags.get("qti_export_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "qti_export",
                "hint": "Tính năng Xuất Gói LMS (QTI 2.1) hiện đang TẠM BẢO TRÌ theo cấu hình Quản trị viên. Hãy báo thẳng sự thật cho Thầy/Cô biết.",
            }

    ui_snap_ctx = safe_ctx.get("uiSnapshot") if isinstance(safe_ctx.get("uiSnapshot"), dict) else {}
    snap_glob_ctx = ui_snap_ctx.get("global") if isinstance(ui_snap_ctx.get("global"), dict) else {}
    if "visibleTestIds" in safe_ctx and safe_ctx["visibleTestIds"] is not None:
        raw_vis_ids = safe_ctx["visibleTestIds"]
    elif "visibleTestIds" in ui_snap_ctx and ui_snap_ctx["visibleTestIds"] is not None:
        raw_vis_ids = ui_snap_ctx["visibleTestIds"]
    else:
        raw_vis_ids = snap_glob_ctx.get("visibleTestIds")
    vis_ids_list = [str(x).strip() for x in raw_vis_ids if str(x).strip()] if isinstance(raw_vis_ids, list) else None
    cur_screen_ctx = str(safe_ctx.get("currentScreen") or snap_glob_ctx.get("currentScreen") or "").strip().lower()
    open_modal_ctx = str(safe_ctx.get("openModalId") or ui_snap_ctx.get("openModalId") or snap_glob_ctx.get("openModalId") or "").strip()
    eff_explicit_scr = (explicit_target_screen or str(safe_ctx.get("_explicitTargetScreen") or "")).strip().lower()

    ui_target_err = validate_low_level_ui_target(
        action_type=action_type,
        target_name=target_name,
        payload=safe_payload,
        amap=amap,
        lookup_fn=lookup_ui_addresses,
        current_screen=cur_screen_ctx,
        visible_test_ids=vis_ids_list,
        open_modal_id=open_modal_ctx,
        explicit_target_screen=eff_explicit_scr,
    )
    if ui_target_err:
        return ui_target_err

    if action_type in ("click", "type", "set_value") and target_name:
        _matched_id, el_meta = resolve_registered_ui_element(str(target_name).strip(), amap.get("elements") or {})
        if isinstance(el_meta, dict) and el_meta.get("aiCallable") is False:
            return {
                "error": "UI_ELEMENT_NOT_AI_CALLABLE",
                "targetName": str(target_name).strip(),
                "hint": f"Phần tử '{target_name}' được đánh dấu aiCallable=false, không thể bấm/nhập trực tiếp qua Bàn tay ảo.",
            }

    if action_type == "post_forum" and _EDIT_INTENT_RE.search(user_message or ""):
        return {
            "error": "INTENT_MISMATCH_EDIT_NOT_NEW",
            "hint": (
                "Người dùng yêu cầu CHỈNH SỬA / BỔ SUNG bài viết hiện có, KHÔNG phải đăng bài mới! "
                "Hãy gọi `edit_post` với `mode='append'`."
            ),
        }

    if action_type == "create_qgroup":
        g_name = str(safe_payload.get("groupName") or safe_payload.get("name") or target_name or "").strip()
        if not g_name:
            return {
                "error": "MISSING_GROUP_NAME",
                "hint": "Thiếu tên nhóm mới (`payload.groupName`). Hãy hỏi Thầy tên nhóm muốn tạo.",
            }
        safe_payload["groupName"] = g_name

    if action_type == "manage_question_bank":
        b_act = str(safe_payload.get("bankAction") or "view").strip().lower()
        if b_act not in ("view", "export", "delete", "filter", "reshuffle"):
            return {
                "error": "INVALID_BANK_ACTION",
                "hint": "`payload.bankAction` phải là một trong: 'view', 'export', 'delete', 'filter', 'reshuffle'.",
            }

    if action_type == "review_workspace_action":
        r_act = str(safe_payload.get("reviewAction") or "").strip().lower()
        if r_act not in ("approve", "reject", "approve_all", "select_question", "proceed_to_bank"):
            return {
                "error": "INVALID_REVIEW_ACTION",
                "hint": "`payload.reviewAction` phải là một trong: 'approve', 'reject', 'approve_all', 'select_question', 'proceed_to_bank'.",
            }

    return None
