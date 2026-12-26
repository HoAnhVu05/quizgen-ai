# -*- coding: utf-8 -*-
"""
Quanta Closed-World System Knowledge RAG Client & Local Hybrid Fallback (`copilot_system_rag.py`).

Phục vụ Tầng 2 (System Knowledge RAG) + Tầng 4 (UI Grounding & Strict Address Validation):
1. Truy vấn `rag-service` collection `system_knowledge_chunks` (Zone Passports + `docs/`).
2. Tự động fallback sang chỉ mục cục bộ từ `quantaUIAddressMap.json` + `docs/` nếu `rag-service` đang bận/offline.
3. Mở rộng từ đồng nghĩa tiếng Việt cho `lookup_ui_addresses` và kiểm tra hợp lệ `targetName` với Bàn tay ảo.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SERVICES_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_UI_MAP = SERVICES_ROOT.parent / "src" / "config" / "quantaUIAddressMap.json"
_DOCKER_UI_MAP = Path(__file__).resolve().parents[1] / "config" / "quantaUIAddressMap.json"
_DEFAULT_DOCS_DIR = SERVICES_ROOT.parent / "docs"
_DOCKER_DOCS_DIR = Path(__file__).resolve().parents[1] / "docs"

_SYS_RAG_CACHE: Dict[Tuple[str, str, str, int], Tuple[float, List[Dict[str, Any]]]] = {}
_LOCAL_INDEX_CACHE: Dict[str, Any] = {"ui_mtime": 0.0, "chunks": []}

_VIET_SYNONYM_GROUPS: Dict[str, List[str]] = {
    "mic": ["ghi am", "tin nhan thoai", "voice", "micro", "record"],
    "thu am": ["ghi am", "tin nhan thoai", "voice", "record", "mic"],
    "voice": ["tin nhan thoai", "ghi am", "record", "huddle", "dam thoai"],
    "mat khau": ["bao mat", "quen mat khau", "otp", "dang nhap", "thu hoi phien"],
    "avatar": ["anh dai dien", "anh chan dung", "ho so", "upload"],
    "ho so": ["profile", "hoc ham", "hoc vi", "don vi", "bao mat", "phien"],
    "goi cuoc": ["bang gia", "pricing", "pro", "free", "enterprise", "vietqr", "voucher"],
    "hoan tien": ["hoan huy", "thanh toan", "vietqr", "chinh sach"],
    "xuat de": ["docx", "pdf", "omr", "bundle", "ngan hang de", "tron de"],
    "quen mat khau": ["otp", "smtp", "khoi phuc", "dang nhap"],
    "huddle": ["goi thoai", "phong thoai", "am thanh", "livekit", "webrtc"],
    "fb": ["facebook", "fanpage", "trang facebook"],
    "yt": ["youtube", "kenh youtube"],
    "ytb": ["youtube", "kenh youtube"],
    "tt": ["tiktok", "kenh tiktok"],
    "trang ca nhan": ["ho so", "ho so ca nhan", "profile", "tai khoan"],
}

_SYSTEM_PREFETCH_RE = re.compile(
    r"(?:cách\s*(?:dùng|làm|sử\s*dụng|bật|tắt|đổi|xóa|tạo|xuất|nạp|thanh\s*toán|mua|lấy)|"
    r"làm\s*sao|như\s*thế\s*nào|ở\s*đâu|chỗ\s*nào|tính\s*năng|chức\s*năng|có\s*hỗ\s*trợ|có\s*thể|được\s*không|"
    r"tại\s*sao|vì\s*sao|bị\s*lỗi|khắc\s*phục|hướng\s*dẫn|quy\s*trình|chính\s*sách|bảo\s*mật|hoàn\s*tiền|"
    r"điều\s*khoản|mật\s*khẩu|đổi\s*mật|quên\s*mật|hồ\s*sơ|bảo\s*hiểm|luật\s*91|gói\s*cước|bảng\s*giá|vietqr|voucher|"
    r"\b(?:omr|qti|docx|pdf|bundle|huddle|voice|mic|thu\s*âm|ghi\s*âm|rbac|2fa|sla|quota|token)\b)",
    re.IGNORECASE,
)


def strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def expand_ui_search_tokens(query: str) -> List[str]:
    norm = strip_accents(query)
    base = [t for t in re.sub(r"[^a-z0-9@._\-]+", " ", norm).split() if t]
    expanded = list(base)
    for k, syns in _VIET_SYNONYM_GROUPS.items():
        matched = (k in norm) if len(k) >= 4 else any(t == k for t in base)
        if matched:
            for syn in syns:
                expanded.extend(syn.split())
    seen = set()
    out: List[str] = []
    for t in expanded:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def should_prefetch_system_knowledge(message: str) -> bool:
    clean = (message or "").strip()
    if len(clean) < 5:
        return False
    return bool(_SYSTEM_PREFETCH_RE.search(clean))


def format_current_user_identity_line(ctx: Dict[str, Any], display_user: str, screen_label: str, screen: str) -> str:
    """Dòng định danh chính chủ tại đầu System Prompt để AI không nhầm email user với bạn bè Q-Group."""
    verified_email = str(ctx.get("verifiedUserEmail") or ctx.get("userEmail") or "").strip().lower()
    email_part = f" | Email tài khoản đang đăng nhập: {verified_email}" if verified_email else ""
    return f"Người dùng hiện tại: {display_user}{email_part} | Màn hình: {screen_label} ({screen})."


def _resolve_ui_map_path() -> Optional[Path]:
    for cand in (_DEFAULT_UI_MAP, _DOCKER_UI_MAP):
        if cand.is_file():
            return cand
    return None


def _resolve_docs_dir() -> Optional[Path]:
    for cand in (_DEFAULT_DOCS_DIR, _DOCKER_DOCS_DIR):
        if cand.is_dir():
            return cand
    return None


def _build_local_chunks() -> List[Dict[str, Any]]:
    ui_path = _resolve_ui_map_path()
    docs_dir = _resolve_docs_dir()
    ui_mtime = ui_path.stat().st_mtime if ui_path else 0.0
    if _LOCAL_INDEX_CACHE["chunks"] and _LOCAL_INDEX_CACHE["ui_mtime"] == ui_mtime:
        return _LOCAL_INDEX_CACHE["chunks"]

    chunks: List[Dict[str, Any]] = []
    if ui_path:
        try:
            amap = json.loads(ui_path.read_text(encoding="utf-8"))
            zones = amap.get("zones") or {}
            elements = amap.get("elements") or {}
            by_zone: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
            for eid, edef in elements.items():
                if not isinstance(edef, dict):
                    continue
                ezone = str(edef.get("zone") or "")
                if not ezone or ezone.startswith("copilot.") or ezone == "lightbox.modal":
                    continue
                by_zone.setdefault(ezone, []).append((str(eid), edef))

            for zid, zdef in zones.items():
                if zid.startswith("copilot.") or zid == "lightbox.modal":
                    continue
                zscreen = str((zdef or {}).get("screen") or "*")
                zlabel = str((zdef or {}).get("label") or zid)
                trig = str((zdef or {}).get("openTriggerId") or "trực tiếp")
                parent = str((zdef or {}).get("parentZone") or "gốc màn hình")
                elems = by_zone.get(zid) or []
                lines = [
                    f"[ZONE PASSPORT: {zid}] Màn hình: {zscreen} | Khu vực: {zlabel} | Mở qua: {trig} (in {parent})",
                    f"Danh sách ĐẦY ĐỦ {len(elems)} thành phần đã cài đặt:",
                ]
                for eid, edef in elems[:30]:
                    lines.append(f"- `{eid}` [{edef.get('type', 'button')}]: {edef.get('label', '')}")
                if len(elems) > 30:
                    lines.append(f"... (cùng {len(elems) - 30} phần tử khác — dùng lookup_ui_addresses nếu cần đủ ID)")
                lines.append("Quy tắc Tập Đóng: Chỉ các thành phần trong danh sách trên thực sự tồn tại ở zone này.")
                text = "\n".join(lines)
                chunks.append({
                    "chunkId": f"local-zone::{zid}",
                    "docType": "zone_passport",
                    "screen": zscreen,
                    "zone": zid,
                    "sourceFile": "src/config/quantaUIAddressMap.json",
                    "heading": f"Zone {zid} ({zscreen})",
                    "text": text,
                    "_haystack": strip_accents(text),
                })
        except Exception:
            pass

    if docs_dir:
        for md in sorted(docs_dir.rglob("*.md")):
            try:
                rel = f"docs/{md.relative_to(docs_dir).as_posix()}"
                raw = md.read_text(encoding="utf-8", errors="ignore")
                sections = re.split(r"(?m)^#{1,3}\s+", raw)
                for idx, sec in enumerate(sections):
                    sec_clean = sec.strip()
                    if len(sec_clean) < 30:
                        continue
                    first_nl = sec_clean.find("\n")
                    heading = sec_clean[:first_nl].strip() if first_nl > 0 else md.stem
                    snippet = sec_clean[:1000]
                    chunks.append({
                        "chunkId": f"local-doc::{rel}::{idx}",
                        "docType": "product_doc",
                        "screen": "system",
                        "zone": "",
                        "sourceFile": rel,
                        "heading": heading[:100],
                        "text": f"[Tài liệu: {rel} | Mục: {heading}]\n{snippet}",
                        "_haystack": strip_accents(f"{rel} {heading} {snippet}"),
                    })
            except Exception:
                continue

    _LOCAL_INDEX_CACHE["ui_mtime"] = ui_mtime
    _LOCAL_INDEX_CACHE["chunks"] = chunks
    return chunks


def _query_local_fallback(
    query: str,
    top_k: int = 4,
    screen: Optional[str] = None,
    doc_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    chunks = _build_local_chunks()
    if not chunks:
        return []
    terms = expand_ui_search_tokens(query)
    q_norm = strip_accents(query)
    scr = (screen or "").strip().lower()
    dtype = (doc_type or "").strip()

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for ch in chunks:
        if dtype and ch["docType"] != dtype:
            continue
        hay = ch["_haystack"]
        hits = sum(1 for t in terms if t in hay)
        if hits == 0:
            continue
        score = hits / max(1, len(terms))
        if q_norm and q_norm in hay:
            score += 0.35
        if scr and str(ch["screen"]).lower() == scr:
            score += 0.12
        if ch["docType"] == "zone_passport":
            score += 0.05
        scored.append((
            score,
            {
                "chunkId": ch["chunkId"],
                "docType": ch["docType"],
                "screen": ch["screen"],
                "zone": ch["zone"],
                "sourceFile": ch["sourceFile"],
                "heading": ch["heading"],
                "relevanceScore": round(min(1.0, score) * 100, 2),
                "text": ch["text"],
            },
        ))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:top_k]]


def query_system_knowledge_sync(
    query: str,
    top_k: int = 4,
    screen: Optional[str] = None,
    doc_type: Optional[str] = None,
    timeout_sec: float = 1.8,
) -> Dict[str, Any]:
    """Truy vấn `rag-service` `/system-knowledge/query`, tự động fallback local nếu HTTP gián đoạn."""
    clean_q = (query or "").strip()
    if not clean_q:
        return {"query": "", "source": "none", "contexts": []}

    cap = min(30, max(1, int(top_k or 4)))
    scr = (screen or "").strip()
    dtype = (doc_type or "").strip()
    cache_key = (clean_q.lower(), scr.lower(), dtype.lower(), cap)
    now_ts = time.time()
    cached = _SYS_RAG_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < 45.0:
        return {"query": clean_q, "source": "cache", "contexts": cached[1]}

    rag_url = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
    contexts: List[Dict[str, Any]] = []
    source_used = "local_fallback"

    try:
        import httpx
        payload: Dict[str, Any] = {"query": clean_q, "top_k": cap}
        if scr:
            payload["screen"] = scr
        if dtype:
            payload["doc_type"] = dtype
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.post(f"{rag_url}/system-knowledge/query", json=payload)
            if resp.status_code == 200:
                data = resp.json() or {}
                raw_ctxs = data.get("contexts") or []
                if isinstance(raw_ctxs, list) and raw_ctxs:
                    contexts = raw_ctxs[:cap]
                    source_used = "rag_service"
    except Exception:
        contexts = []

    if not contexts:
        contexts = _query_local_fallback(clean_q, top_k=cap, screen=scr or None, doc_type=dtype or None)

    if contexts:
        if len(_SYS_RAG_CACHE) > 256:
            _SYS_RAG_CACHE.clear()
        _SYS_RAG_CACHE[cache_key] = (now_ts, contexts)

    return {"query": clean_q, "source": source_used, "totalMatches": len(contexts), "contexts": contexts}


async def async_query_system_knowledge(
    query: str,
    top_k: int = 5,
    screen: Optional[str] = None,
    doc_type: Optional[str] = None,
    timeout_sec: float = 3.0,
) -> Dict[str, Any]:
    """Bản async dùng cho Copilot Native Tool (`search_system_knowledge`)."""
    import asyncio
    return await asyncio.to_thread(query_system_knowledge_sync, query, top_k, screen, doc_type, timeout_sec)


def format_system_knowledge_prefetch(
    user_message: str,
    screen: str,
    limit: int = 3,
) -> str:
    """Rút gọn Top-K tri thức Closed-World (Zone Passports + Docs) thành block sạch cho System Prompt."""
    if not should_prefetch_system_knowledge(user_message):
        return ""
    res = query_system_knowledge_sync(user_message, top_k=limit, screen=screen, timeout_sec=1.5)
    contexts = res.get("contexts") or []
    if not contexts:
        return ""
    lines = [
        f"TRI THỨC HỆ THỐNG ĐỐI CHIẾU TẬP ĐÓNG (System RAG — nguồn: {res.get('source', 'rag')}, "
        "CHỈ những tính năng/nút xuất hiện ở đây hoặc TẦNG 1/2 mới tồn tại thật):"
    ]
    for idx, c in enumerate(contexts, 1):
        heading = c.get("heading") or c.get("zone") or c.get("sourceFile") or "System"
        snippet = str(c.get("text") or "").strip()[:700]
        lines.append(f"  [{idx}] ({c.get('docType', 'doc')} | {heading})\n{snippet}")
    return "\n".join(lines)


_PREFIX_TESTID_RE = re.compile(r'data-testid\^="([^"]+)"')


def resolve_registered_ui_element(
    clean_target: str,
    elements: Dict[str, Any],
) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Khớp ID chính xác trong `elements`, hoặc khớp ID động theo tiền tố `[data-testid^="..."]` dài nhất."""
    if not clean_target or not elements:
        return None, None
    exact = elements.get(clean_target)
    if isinstance(exact, dict):
        return clean_target, exact
    best_id: Optional[str] = None
    best_def: Optional[Dict[str, Any]] = None
    best_len = -1
    for eid, edef in elements.items():
        if not isinstance(edef, dict):
            continue
        sel = str(edef.get("selector") or "")
        for px in _PREFIX_TESTID_RE.findall(sel):
            if px and clean_target.startswith(px) and len(px) > best_len:
                best_id = eid
                best_def = edef
                best_len = len(px)
    return best_id, best_def


def validate_low_level_ui_target(
    action_type: str,
    target_name: str,
    payload: Dict[str, Any],
    amap: Dict[str, Any],
    lookup_fn: Any,
    *,
    current_screen: str = "",
    visible_test_ids: Optional[List[str]] = None,
    open_modal_id: str = "",
    explicit_target_screen: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Tầng 4 Validator chặt cho các lệnh UI cấp thấp (`click`, `type`, `set_value`, `wait_for`):
    - Ngăn chặn AI truyền nhầm `zoneId` (vd `app.sidebar`, `profile.modal`) thay vì `data-testid` thật.
    - Chặn 100% ID ảo không tồn tại trong `quantaUIAddressMap.json`, kèm danh sách ID gợi ý đúng.
    """
    zones = amap.get("zones") or {}
    elements = amap.get("elements") or {}
    if not elements and not zones:
        return None

    clean_target = (target_name or str(payload.get("targetName") or "")).strip()

    if action_type == "wait_for":
        wait_zone = str(payload.get("waitZone") or "").strip()
        if wait_zone and zones and wait_zone not in zones:
            return {
                "error": "INVALID_WAIT_ZONE",
                "waitZone": wait_zone,
                "hint": f"Zone '{wait_zone}' không tồn tại trong quantaUIAddressMap.json. Gọi `lookup_ui_addresses` để kiểm tra lại `zone` hợp lệ.",
            }
        return None

    if action_type == "select_item":
        if clean_target and re.match(r"^(?:bước\s*\d|tổng\s*quan|ngân\s*hàng|diễn\s*đàn)", clean_target, re.IGNORECASE):
            return {
                "error": "INVALID_SELECT_ITEM_TARGET",
                "targetName": clean_target,
                "hint": f"'{clean_target}' là tên màn hình, không phải selector hay loại thẻ dữ liệu (`doc`/`exam`/`group`/`post`/`question`) cho `select_item`. Nếu muốn chuyển màn hình hãy dùng `actionType='navigate'`.",
            }
        return None

    if action_type not in ("click", "type", "set_value"):
        return None

    if not clean_target:
        return {
            "error": "MISSING_UI_TARGET_ID",
            "actionType": action_type,
            "hint": f"Lệnh `{action_type}` bắt buộc truyền `targetName` là một ID thật trong quantaUIAddressMap.json (không được để trống). Hãy gọi `lookup_ui_addresses` trước.",
        }

    # Nếu AI đoán nhầm tên zone (vd "app.sidebar", "profile.modal") -> chỉ thẳng danh sách nút thật trong zone đó
    if clean_target in zones:
        zone_elems = [
            f"{eid} ({edef.get('label', '')})"
            for eid, edef in elements.items()
            if isinstance(edef, dict) and edef.get("zone") == clean_target and edef.get("type") != "heading"
        ]
        return {
            "error": "INVALID_UI_TARGET_IS_ZONE",
            "targetName": clean_target,
            "zoneElements": zone_elems[:15],
            "hint": (
                f"'{clean_target}' là tên KHU VỰC (zone), không phải ID nút/ô nhập để `{action_type}`. "
                f"Các ID thật thực sự có trong `{clean_target}`: {', '.join(zone_elems[:10]) or '(không có phần tử nào)'}. "
                "Nếu chức năng bạn tìm không có trong danh sách này thì hệ thống chưa hỗ trợ — hãy báo trung thực, không tự bịa."
            ),
        }

    # Khớp exact ID hoặc dynamic ID theo selector `[data-testid^="..."]` đã đăng ký
    resolved_el_id, resolved_el_def = resolve_registered_ui_element(clean_target, elements)
    if resolved_el_def is None:
        # Chấp nhận trường hợp đặc biệt cho selector cụ thể chứa dấu cách / thuộc tính DOM đã biết (không phải ID trần sai)
        if clean_target.startswith("[data-"):
            return None
        suggestions = lookup_fn(query=clean_target, screen="", limit=6).get("elements") or []
        sug_desc = ", ".join(f"{e['id']} ({e['label']})" for e in suggestions) or "không có phần tử khớp từ khóa này"
        return {
            "error": "UI_ELEMENT_NOT_FOUND",
            "targetName": clean_target,
            "suggestions": suggestions,
            "hint": (
                f"ID '{clean_target}' KHÔNG tồn tại trong quantaUIAddressMap.json. "
                f"Các ID gần nhất: {sug_desc}. "
                "Hãy gọi `lookup_ui_addresses(query=...)` hoặc `search_system_knowledge(...)` để xác minh tính năng thực tế trước khi điều khiển Bàn tay ảo."
            ),
        }

    elem_def = resolved_el_def or {}
    elem_type = str(elem_def.get("type") or "").strip().lower()
    if action_type == "type":
        if elem_type in ("button", "menu_trigger", "modal_trigger", "link", "heading", "tab", "checkbox", "range"):
            return {
                "error": "INVALID_UI_ELEMENT_TYPE",
                "targetName": clean_target,
                "elementType": elem_type,
                "hint": f"Phần tử '{clean_target}' có kiểu '{elem_type}', không phải ô nhập liệu để dùng actionType='type'.",
            }
        txt_val = payload.get("text")
        mode_val = str(payload.get("mode") or "replace").strip().lower()
        if (txt_val is None or str(txt_val).strip() == "") and mode_val != "clear":
            return {
                "error": "MISSING_INPUT_TEXT",
                "targetName": clean_target,
                "hint": "Thiếu nội dung `text` cần nhập vào ô giao diện.",
            }
    if action_type == "set_value" and elem_type in ("button", "menu_trigger", "modal_trigger", "link", "heading"):
        return {
            "error": "INVALID_UI_ELEMENT_TYPE",
            "targetName": clean_target,
            "elementType": elem_type,
            "hint": f"Phần tử '{clean_target}' có kiểu '{elem_type}', không thể gán giá trị `set_value`.",
        }

    elem_zone_id = str(elem_def.get("zone") or "")
    elem_zone_def = zones.get(elem_zone_id) or {}
    vis_set_early = {str(x).strip() for x in (visible_test_ids or []) if str(x).strip()}
    modal_low_early = (open_modal_id or "").strip().lower()
    zone_sel_low_early = str(elem_zone_def.get("containerSelector") or "").strip().lower()
    is_modal_currently_open = bool(
        (modal_low_early and (modal_low_early == elem_zone_id.lower() or modal_low_early in zone_sel_low_early))
        or (clean_target and clean_target in vis_set_early)
    )
    if (
        action_type == "click"
        and elem_zone_id.endswith(".modal")
        and not elem_zone_def.get("openTriggerId")
        and not elem_zone_def.get("parentZone")
        and not is_modal_currently_open
    ):
        return {
            "error": "MODAL_NOT_DIRECTLY_CLICKABLE",
            "targetName": clean_target,
            "zone": elem_zone_id,
            "hint": (
                f"Phần tử '{clean_target}' nằm bên trong hộp thoại '{elem_zone_id}' vốn không thể bấm trực tiếp khi hộp thoại chưa mở. "
                "Hãy gọi `lookup_ui_addresses` để tìm nút mở hộp thoại cha hoặc điều hướng tới màn hình chứa chức năng đó trước."
            ),
        }

    if action_type in ("click", "type", "set_value"):
        cur_scr = (current_screen or "").strip().lower()
        exp_scr = (explicit_target_screen or "").strip().lower()
        el_screen = str(elem_zone_def.get("screen") or "").strip().lower()
        is_global_or_nav = (
            el_screen in ("", "*")
            or elem_zone_id.startswith("app.")
            or bool(elem_def.get("href"))
            or (elem_type == "menu_trigger" and not elem_zone_def.get("parentZone"))
        )

        vis_set = {str(x).strip() for x in (visible_test_ids or []) if str(x).strip()}
        if cur_scr and not is_global_or_nav and el_screen != cur_scr:
            if (exp_scr and exp_scr != el_screen) or (vis_set and exp_scr != el_screen):
                return {
                    "error": "UI_ELEMENT_OFF_SCREEN",
                    "targetName": clean_target,
                    "currentScreen": cur_scr,
                    "requiredScreen": el_screen,
                    "hint": (
                        f"Phần tử '{clean_target}' nằm ở màn hình '{el_screen}', không thuộc màn hình hiện tại '{cur_scr}'. "
                        f"Hãy điều hướng sang '{el_screen}' bằng `ui.openView(actionType='navigate', targetScreen='{el_screen}')` trước hoặc báo rõ cho Thầy/Cô biết."
                    ),
                }

        if vis_set and cur_scr and el_screen == cur_scr and not elem_zone_id.startswith("app."):
            modal_low = (open_modal_id or "").strip().lower()
            zone_sel_low = str(elem_zone_def.get("containerSelector") or "").strip().lower()
            modal_open = bool(modal_low and (modal_low == elem_zone_id.lower() or modal_low in zone_sel_low))

            chain_triggers: List[str] = []
            cursor_z = elem_zone_id
            seen_z: set[str] = set()
            while cursor_z and cursor_z in zones and cursor_z not in seen_z:
                seen_z.add(cursor_z)
                z_meta = zones.get(cursor_z) or {}
                trig = str(z_meta.get("openTriggerId") or "").strip()
                if trig:
                    chain_triggers.append(trig)
                cursor_z = str(z_meta.get("parentZone") or "").strip()

            if clean_target not in vis_set and not modal_open and not any(t in vis_set for t in chain_triggers):
                return {
                    "error": "UI_ELEMENT_NOT_VISIBLE",
                    "targetName": clean_target,
                    "zone": elem_zone_id,
                    "currentScreen": cur_scr,
                    "requiredScreen": el_screen,
                    "hint": (
                        f"Phần tử '{clean_target}' hiện chưa hiển thị hoặc vùng/hộp thoại chứa nó đang đóng trên màn hình '{cur_scr}'. "
                        "Không thể bấm trực tiếp lúc này; hãy kiểm tra dữ liệu hiện có hoặc mở đúng thẻ/chế độ chỉnh sửa trước."
                    ),
                }

    return None
