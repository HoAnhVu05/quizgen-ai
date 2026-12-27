# -*- coding: utf-8 -*-
"""Semantic UI address lookup & planner candidate builder for ui_whitelist."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .ui_whitelist_sanitize import get_ui_element, get_ui_zone, load_ui_whitelist

import sys

def _uw():
    return sys.modules[f"{__package__}.ui_whitelist"]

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
    q_norm = _uw().strip_accents(q)
    base_raw_tokens = [t for t in re.sub(r"[^a-z0-9@._\-]+", " ", q_norm).split() if t]
    base_tokens = [t for t in base_raw_tokens if t not in _UI_KEYWORD_STOPWORDS] or base_raw_tokens
    raw_q_tokens = _uw().expand_ui_search_tokens(q)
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
        hay_id = _uw().strip_accents(eid)
        hay_zone = _uw().strip_accents(ezone)
        hay_label = _uw().strip_accents(elabel)
        hay_all = f"{hay_id} {hay_zone} {_uw().strip_accents(zscreen)} {hay_label}"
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
            vec_res = _uw().query_system_knowledge_sync(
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
