# -*- coding: utf-8 -*-
"""UI map loader and leak sanitizer helpers for ui_whitelist."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .error_catalog import INTERNAL_ERR_CODE_VI_MAP
except ImportError:
    from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP  # type: ignore

import sys

def _uw():
    return sys.modules[f"{__package__}.ui_whitelist"]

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
    candidates.extend([_uw()._DEFAULT_UI_MAP, _uw()._DOCKER_UI_MAP, _uw()._RELATIVE_DOCKER_UI_MAP])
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
    with _uw()._CACHE_LOCK:
        if (
            not force_reload
            and _uw()._CACHE_STATE["path"] == path_str
            and _uw()._CACHE_STATE["mtime"] == mtime
        ):
            return {
                "elements": _uw()._CACHE_STATE["elements"],
                "zones": _uw()._CACHE_STATE["zones"],
            }

        try:
            with map_path.open("r", encoding="utf-8") as fh:
                raw = json.load(fh)
            elements, zones = _parse_ui_map_payload(raw if isinstance(raw, dict) else {})
        except Exception:
            elements, zones = {}, {}

        _uw()._CACHE_STATE["path"] = path_str
        _uw()._CACHE_STATE["mtime"] = mtime
        _uw()._CACHE_STATE["elements"] = elements
        _uw()._CACHE_STATE["zones"] = zones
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
        return el.get("label") or _uw()._SAFE_UI_FALLBACK_PHRASE
    zn = zones.get(clean)
    if zn is not None:
        return zn.get("label") or _uw()._SAFE_UI_FALLBACK_PHRASE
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
        return label or _uw()._SAFE_UI_FALLBACK_PHRASE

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
                return f"({_uw()._SAFE_UI_FALLBACK_PHRASE})" if not label else f"({label})"
            return f"({label})"
        if _FALLBACK_TESTID_RE.match(tok):
            _record(tok)
            return f"({_uw()._SAFE_UI_FALLBACK_PHRASE})"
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
            return _uw()._SAFE_UI_FALLBACK_PHRASE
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
            return zones[tok].get("label") or _uw()._SAFE_UI_FALLBACK_PHRASE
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
            return _uw()._SAFE_UI_FALLBACK_PHRASE
        ent_lbl = _lookup_entity_id_label(tok)
        if ent_lbl is not None:
            _record(tok)
            return ent_lbl
        return tok

    clean = _CANDIDATE_KEBAB_RE.sub(_replace_bare_kebab, clean)
    clean = re.sub(
        r"`?data-testid`?",
        lambda _m: (_record("data-testid"), _uw()._SAFE_UI_FALLBACK_PHRASE)[1],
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
