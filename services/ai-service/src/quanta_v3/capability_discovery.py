# -*- coding: utf-8 -*-
"""
Quanta v3 — RBAC-Safe UI & Capability Discovery (`capability_discovery.py`):
- Cung cấp lớp tra cứu khả năng giao diện/chức năng tổng quát bọc quanh
  `ui_whitelist.lookup_ui_addresses` và bộ lọc phân quyền RBAC (`is_restricted_ui_scope`).
- Cung cấp meta-tool chỉ đọc `capabilities.discover` cho Phase 1 Planner: tra cứu
  `V3_TOOLS` còn thiếu, OpenAPI tools và phần tử UI theo vai trò (`user_role`),
  đồng thời nạp động tối đa 5 `FunctionDeclaration` mới vào `planner_tools`
  (tối đa 2 lượt gọi/turn, tuyệt đối không thực thi hành động ghi).
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from google.genai import types

try:
    from .executors.common import strip_accents
    from .tools_catalog import (
        _LECTURER_ONLY_TOOLS,
        V3_TOOLS,
        extract_ui_visibility_and_disabled,
        get_v3_tool_declarations,
    )
    from .ui_whitelist import load_ui_whitelist, lookup_ui_addresses
    from .capability_recipe_rag import search_capability_recipes
except ImportError:
    from src.quanta_v3.executors.common import strip_accents
    from src.quanta_v3.tools_catalog import (
        _LECTURER_ONLY_TOOLS,
        V3_TOOLS,
        extract_ui_visibility_and_disabled,
        get_v3_tool_declarations,
    )
    from src.quanta_v3.ui_whitelist import load_ui_whitelist, lookup_ui_addresses
    from src.quanta_v3.capability_recipe_rag import search_capability_recipes

CAPABILITIES_DISCOVER_NAME = "capabilities.discover"
_MAX_DISCOVER_CALLS_PER_TURN = 2
_MAX_EXPAND_DECLS = 5


def build_capabilities_discover_decl() -> types.FunctionDeclaration:
    """Khai báo FunctionDeclaration chỉ đọc cho meta-tool `capabilities.discover`."""
    return types.FunctionDeclaration(
        name=CAPABILITIES_DISCOVER_NAME,
        description=(
            "Tra cứu công cụ (`tools`), API mở rộng hoặc nút giao diện (`ui`) còn thiếu ngoài phạm vi tool hiện có "
            "(chỉ đọc, tuân thủ chặt phân quyền RBAC; tối đa 2 lần mỗi lượt)."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "query": types.Schema(
                    type=types.Type.STRING,
                    description="Mô tả ngắn chức năng, tên miền hoặc phần tử giao diện cần tìm.",
                ),
                "scope": types.Schema(
                    type=types.Type.STRING,
                    enum=["all", "tools", "ui"],
                    description="Phạm vi tra cứu: all (mặc định) | tools | ui.",
                ),
            },
            required=["query"],
        ),
    )


_LECTURER_ONLY_SCREENS = (
    "upload",
    "generate",
    "review",
    "bank",
    "qgroup",
    "forum",
    "analytics",
)

_DISCOVER_STOPWORDS = frozenset({
    "toi", "cho", "em", "giup", "gup", "minh", "anh", "chi", "thay", "co",
    "ban", "vui", "long", "hay", "duoc", "khong", "voi", "cua", "va", "cac",
    "nay", "kia", "do", "la", "de", "can", "muon", "biet", "xem", "lam",
    "thu", "di", "nha", "nhe", "tao", "mo", "ve", "trong", "len", "xuong",
    "bang", "tai", "nguoi", "dung",
})

_DOMAIN_CONCEPT_EXPANSIONS: Tuple[Tuple[frozenset, Tuple[str, ...]], ...] = (
    (frozenset({"thanh", "toan"}), ("payment", "billing", "plan", "order", "vietqr")),
    (frozenset({"goi", "pro"}), ("payment", "billing", "plan", "upgrade")),
    (frozenset({"pro"}), ("payment", "billing", "plan")),
    (frozenset({"vietqr"}), ("payment", "order")),
    (frozenset({"hoa", "don"}), ("payment", "billing", "order")),
    (frozenset({"cuoc"}), ("billing", "payment", "plan")),
    (frozenset({"cau", "hoi"}), ("exam", "generate", "question")),
    (frozenset({"on", "tap"}), ("exam", "generate", "question")),
    (frozenset({"de", "thi"}), ("exam", "generate", "list", "export")),
    (frozenset({"kiem", "tra"}), ("exam", "generate", "study", "group")),
    (frozenset({"mat", "khau"}), ("account", "manage", "profile", "session")),
    (frozenset({"password"}), ("account", "manage", "profile", "session")),
    (frozenset({"tai", "khoan"}), ("account", "manage", "profile")),
    (frozenset({"ho", "so"}), ("account", "manage", "profile")),
    (frozenset({"tai", "lieu"}), ("doc", "list", "pages", "rag")),
    (frozenset({"giao", "trinh"}), ("doc", "list", "pages", "rag")),
    (frozenset({"dien", "dan"}), ("forum", "post")),
    (frozenset({"ho", "tro"}), ("support", "ticket")),
)


def is_restricted_ui_scope(
    zone_id: str,
    screen_id: str,
    element_id: str,
    current_screen: str,
    user_role: str,
) -> bool:
    """
    Kiểm tra một phần tử UI có nằm ngoài phạm vi RBAC / màn hình được phép của người dùng hiện tại không.
    - Role `admin`: không bị chặn phạm vi UI.
    - Non-admin: chặn vùng `admin*` khi chưa đứng trong không gian `admin*`.
    - Non-student: chặn vùng `student*` khi chưa đứng trong không gian `student*`.
    - Student: chặn các màn hình/zone chỉ dành cho giảng viên (`upload`, `generate`, `review`, `bank`, `qgroup`, `forum`, `analytics`).
    """
    role_low = (user_role or "").strip().lower()
    if role_low == "admin":
        return False
    cur_low = (current_screen or "").strip().lower()
    z_low = (zone_id or "").strip().lower()
    s_low = (screen_id or "").strip().lower()
    e_low = (element_id or "").strip().lower()

    if not cur_low.startswith("admin") and (
        z_low.startswith("admin")
        or s_low in ("admin", "admin_portal")
        or s_low.startswith("admin.")
        or e_low.startswith(("admin-", "topheader-admin-", "nav-admin-"))
    ):
        return True
    if role_low != "student" and not cur_low.startswith("student") and (
        z_low.startswith("student")
        or s_low in ("student", "student_portal")
        or s_low.startswith("student.")
        or e_low.startswith("student-")
    ):
        return True
    if role_low == "student":
        zone_root = z_low.split(".", 1)[0]
        if (
            s_low in _LECTURER_ONLY_SCREENS
            or any(s_low.startswith(f"{scr}.") for scr in _LECTURER_ONLY_SCREENS)
            or zone_root in _LECTURER_ONLY_SCREENS
            or any(z_low.startswith(f"{scr}-") or z_low.startswith(f"{scr}_") for scr in _LECTURER_ONLY_SCREENS)
        ):
            return True
    return False


def discover_ui_capabilities(
    query: str,
    *,
    current_screen: str = "",
    user_role: str = "",
    screen_filter: str = "",
    limit: int = 12,
    include_non_callable: bool = True,
    visible_test_ids: Optional[List[str]] = None,
    disabled_test_ids: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Tra cứu các phần tử/chức năng giao diện hợp lệ theo ngữ nghĩa (`lookup_ui_addresses`)
    và lọc an toàn theo RBAC (`is_restricted_ui_scope`).
    """
    q = (query or "").strip()
    if len(q) < 2:
        return {"query": q, "searchMode": "empty_query", "elements": [], "zones": [], "total": 0}

    vis_ids = visible_test_ids
    dis_map: Dict[str, str] = {}
    if disabled_test_ids is not None:
        _, dis_map = extract_ui_visibility_and_disabled({"disabledTestIds": disabled_test_ids})
        dis_list: Optional[List[str]] = list(dis_map.keys())
    else:
        dis_list = None

    raw_limit = min(50, max(10, int(limit or 12) * 3))
    try:
        res = lookup_ui_addresses(
            query=q,
            screen=screen_filter,
            limit=raw_limit,
            include_non_callable=include_non_callable,
            visible_test_ids=vis_ids,
            disabled_test_ids=dis_list,
        )
        wl = load_ui_whitelist()
        zones_meta = wl.get("zones") or {}
    except Exception:
        return {"query": q, "searchMode": "error", "elements": [], "zones": [], "total": 0}

    cur_low = (current_screen or "").strip().lower()
    filtered_elements: List[Dict[str, Any]] = []
    seen_zones: List[str] = []

    for item in (res.get("elements") or []):
        if not isinstance(item, dict):
            continue
        eid = str(item.get("id") or "").strip()
        ezone = str(item.get("zone") or "").strip()
        zscreen = str(item.get("screen") or (zones_meta.get(ezone) or {}).get("screen") or "").strip()
        if not eid or not ezone:
            continue
        if is_restricted_ui_scope(ezone, zscreen, eid, cur_low, user_role):
            continue

        dis_reason = dis_map.get(eid, "") or str(item.get("disabledReason") or "")
        is_disabled = bool(item.get("disabled")) or (eid in dis_map)
        filtered_elements.append(
            {
                "id": eid,
                "label": str(item.get("label") or "").strip(),
                "zone": ezone,
                "screen": zscreen,
                "type": str(item.get("type") or "button").strip(),
                "href": str(item.get("href") or "").strip(),
                "aiCallable": item.get("aiCallable") is not False,
                "disabled": is_disabled,
                "disabledReason": dis_reason,
                "score": float(item.get("score") or 0.0),
            }
        )
        if ezone not in seen_zones:
            seen_zones.append(ezone)
        if len(filtered_elements) >= max(1, int(limit or 12)):
            break

    return {
        "query": q,
        "searchMode": str(res.get("searchMode") or "keyword_fallback"),
        "elements": filtered_elements,
        "zones": seen_zones,
        "total": len(filtered_elements),
    }


def format_capability_summary(discovery_result: Dict[str, Any], *, max_items: int = 10) -> str:
    """Định dạng danh sách khả năng giao diện tìm được thành chuỗi ngắn gọn cho Planner/Narrator."""
    items = discovery_result.get("elements") if isinstance(discovery_result, dict) else None
    if not isinstance(items, list) or not items:
        return ""
    lines: List[str] = []
    for item in items[: max(1, int(max_items or 10))]:
        if not isinstance(item, dict):
            continue
        lbl = str(item.get("label") or "").strip()
        scr = str(item.get("screen") or "").strip()
        href = str(item.get("href") or "").strip()
        if not lbl:
            continue
        meta_parts: List[str] = []
        if scr:
            meta_parts.append(f"màn {scr}")
        if href:
            meta_parts.append(f"URL: {href}")
        if item.get("disabled"):
            rsn = str(item.get("disabledReason") or "").strip()
            meta_parts.append(f"DISABLED: {rsn}" if rsn else "DISABLED")
        suffix = f" ({', '.join(meta_parts)})" if meta_parts else ""
        lines.append(f"- {lbl}{suffix}")
    return "\n".join(lines)


def _tokenize_search_text(text: str, *, drop_stopwords: bool = False) -> List[str]:
    split_camel = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text or ""))
    norm = strip_accents(split_camel)
    raw = [tok for tok in re.findall(r"[a-z0-9]+", norm) if len(tok) >= 2]
    if not drop_stopwords:
        return raw
    filtered = [tok for tok in raw if tok not in _DISCOVER_STOPWORDS]
    return filtered or raw


def _expand_query_concepts(q_tok_set: Set[str]) -> Set[str]:
    extra: Set[str] = set()
    for trigger_set, expansions in _DOMAIN_CONCEPT_EXPANSIONS:
        if trigger_set.issubset(q_tok_set):
            extra.update(expansions)
    return extra - q_tok_set


def discover_missing_v3_tools(
    query: str,
    *,
    existing_tool_names: Set[str],
    user_role: str = "",
    limit: int = _MAX_EXPAND_DECLS,
) -> List[Dict[str, Any]]:
    """Tìm các Atomic `V3_TOOLS` còn thiếu trong phiên hiện tại, lọc RBAC theo `user_role`."""
    role_low = (user_role or "").strip().lower()
    q_norm = " ".join(re.findall(r"[a-z0-9]+", strip_accents(query or "")))
    q_tokens = _tokenize_search_text(query, drop_stopwords=True)
    if not q_tokens:
        return []
    q_tok_set = set(q_tokens)
    concept_tokens = _expand_query_concepts(q_tok_set)

    scored: List[Tuple[float, str, Dict[str, Any]]] = []
    for tname, spec in V3_TOOLS.items():
        if tname in existing_tool_names:
            continue
        if role_low == "student" and tname in _LECTURER_ONLY_TOOLS:
            continue

        schema = spec.get("schema")
        props = getattr(schema, "properties", None) or {}
        prop_text = " ".join(
            f"{pk} {getattr(pv, 'description', '') or ''} {' '.join(str(x) for x in (getattr(pv, 'enum', None) or []))}"
            for pk, pv in props.items()
        )
        name_toks = set(_tokenize_search_text(tname.replace(".", " ")))
        dom_toks = set(_tokenize_search_text(" ".join(spec.get("domains") or [])))
        desc_toks = set(_tokenize_search_text(f"{spec.get('description') or ''} {prop_text}"))

        hits = 0.0
        for tok in q_tok_set:
            if tok in name_toks:
                hits += 2.4
            elif tok in dom_toks:
                hits += 1.6
            elif tok in desc_toks:
                hits += 1.0
        for ctok in concept_tokens:
            if ctok in name_toks:
                hits += 1.8
            elif ctok in dom_toks:
                hits += 1.2
            elif ctok in desc_toks:
                hits += 0.6
        if len(q_norm) >= 6:
            hay_norm = " ".join(_tokenize_search_text(f"{tname.replace('.', ' ')} {' '.join(spec.get('domains') or [])} {spec.get('description') or ''} {prop_text}"))
            if re.search(rf"(?<![a-z0-9]){re.escape(q_norm)}(?![a-z0-9])", hay_norm):
                hits += 2.0
        if hits > 0.0:
            scored.append((hits, tname, spec))

    scored.sort(key=lambda item: (-item[0], item[1]))
    out: List[Dict[str, Any]] = []
    for score, tname, spec in scored[: max(1, int(limit or _MAX_EXPAND_DECLS))]:
        out.append(
            {
                "name": tname,
                "readOnly": bool(spec.get("readOnly")),
                "description": str(spec.get("description") or "")[:180],
                "score": round(score, 2),
            }
        )
    return out


def _is_openapi_allowed_for_role(spec: Any, user_role: str) -> bool:
    role_low = (user_role or "").strip().lower()
    path_low = str(getattr(spec, "path", "") or "").strip().lower()
    method_up = str(getattr(spec, "method", "") or "GET").strip().upper()
    if role_low != "admin" and path_low.startswith("/admin"):
        return False
    if role_low == "student":
        if any(seg in path_low for seg in ("/exams", "/questions", "/forum")):
            return False
        if "/documents" in path_low and method_up != "GET":
            return False
        if "/student" in path_low:
            if any(
                seg in path_low
                for seg in (
                    "/analytics",
                    "/live-monitor",
                    "/lock",
                    "/grade-manual",
                    "/members/",
                    "/lecturer",
                    "/invite-lecturer",
                    "/export",
                )
            ):
                return False
            if "/assignments" in path_low and method_up != "GET":
                return False
    return True


def _append_decls_to_planner_tools(planner_tools: List[types.Tool], new_decls: Sequence[types.FunctionDeclaration]) -> List[str]:
    if not new_decls:
        return []
    if not planner_tools:
        planner_tools.append(types.Tool(function_declarations=[]))
    target_tool = planner_tools[0]
    existing_decls = list(getattr(target_tool, "function_declarations", None) or [])
    existing_names = {str(getattr(d, "name", "") or "") for d in existing_decls}
    added_names: List[str] = []
    for decl in new_decls:
        dname = str(getattr(decl, "name", "") or "")
        if not dname or dname in existing_names:
            continue
        existing_decls.append(decl)
        existing_names.add(dname)
        added_names.append(dname)
    target_tool.function_declarations = existing_decls
    return added_names


async def run_capability_discover_and_expand(
    args: Dict[str, Any],
    planner_tools: List[types.Tool],
    snapshot: Dict[str, Any],
    ctx: Dict[str, Any],
    bridge: Any,
    discover_count: int,
    *,
    max_discovers: int = _MAX_DISCOVER_CALLS_PER_TURN,
    max_expand: int = _MAX_EXPAND_DECLS,
) -> Dict[str, Any]:
    """Thực thi `capabilities.discover` chỉ đọc, lọc RBAC và nạp động tối đa 5 tool mới vào `planner_tools`."""
    if int(discover_count) > int(max_discovers):
        return {
            "ok": False,
            "error": "CAPABILITY_DISCOVER_LIMIT_REACHED",
            "note": f"Đã đạt giới hạn {max_discovers} lần tra cứu `{CAPABILITIES_DISCOVER_NAME}` trong lượt này.",
            "addedTools": [],
            "discoveredTools": [],
            "uiMatches": [],
            "recipes": [],
        }

    query = str((args or {}).get("query") or "").strip()
    scope = str((args or {}).get("scope") or "all").strip().lower()
    if scope not in ("all", "tools", "ui"):
        scope = "all"
    if len(query) < 2:
        return {
            "ok": False,
            "error": "MISSING_DISCOVER_QUERY",
            "addedTools": [],
            "discoveredTools": [],
            "uiMatches": [],
            "recipes": [],
        }

    user_role = str(
        snapshot.get("role") or ctx.get("verifiedUserRole") or ctx.get("userRole") or ctx.get("role") or "lecturer"
    ).strip().lower()
    current_screen = str(snapshot.get("currentScreen") or ctx.get("currentScreen") or "").strip()
    existing_names = {
        str(getattr(d, "name", "") or "")
        for t in (planner_tools or [])
        for d in (getattr(t, "function_declarations", None) or [])
    }

    discovered_tools_meta: List[Dict[str, Any]] = []
    added_names: List[str] = []

    if scope in ("all", "tools"):
        v3_hits = discover_missing_v3_tools(
            query,
            existing_tool_names=existing_names,
            user_role=user_role,
            limit=max_expand,
        )
        candidate_decls: List[types.FunctionDeclaration] = []
        v3_names = [item["name"] for item in v3_hits]
        if v3_names:
            v3_bundle = get_v3_tool_declarations(allowed_tools=v3_names)
            if v3_bundle and getattr(v3_bundle, "function_declarations", None):
                candidate_decls.extend(list(v3_bundle.function_declarations))
            discovered_tools_meta.extend(v3_hits)

        rem_slots = max(0, max_expand - len(candidate_decls))
        if rem_slots > 0 and bridge is not None and hasattr(bridge, "select_relevant_tools") and hasattr(bridge, "to_genai_declarations"):
            try:
                oa_specs = await bridge.select_relevant_tools(query, top_k=min(3, rem_slots))
                allowed_specs = [
                    sp for sp in (oa_specs or [])
                    if str(getattr(sp, "tool_name", "") or "") not in existing_names and _is_openapi_allowed_for_role(sp, user_role)
                ][:rem_slots]
                if allowed_specs:
                    candidate_decls.extend(list(bridge.to_genai_declarations(specs=allowed_specs)))
                    for sp in allowed_specs:
                        discovered_tools_meta.append(
                            {
                                "name": str(getattr(sp, "tool_name", "") or ""),
                                "readOnly": str(getattr(sp, "method", "") or "").upper() == "GET",
                                "description": str(getattr(sp, "description", "") or "")[:180],
                                "score": 0.5,
                            }
                        )
            except Exception:
                pass

        added_names = _append_decls_to_planner_tools(planner_tools, candidate_decls[:max_expand])

    ui_matches: List[Dict[str, Any]] = []
    if scope in ("all", "ui"):
        ui_res = discover_ui_capabilities(
            query,
            current_screen=current_screen,
            user_role=user_role,
            limit=8,
            include_non_callable=True,
            visible_test_ids=snapshot.get("visibleTestIds"),
            disabled_test_ids=snapshot.get("disabledTestIds"),
        )
        for el in (ui_res.get("elements") or []):
            ui_matches.append(
                {
                    "id": el.get("id"),
                    "label": el.get("label"),
                    "screen": el.get("screen"),
                    "type": el.get("type"),
                    "disabled": bool(el.get("disabled")),
                    "aiCallable": bool(el.get("aiCallable")),
                }
            )

    recipes: List[Dict[str, Any]] = []
    if scope in ("all", "ui"):
        recipes = await asyncio.to_thread(search_capability_recipes, query, current_screen, user_role, 3, use_embed=True)

    return {
        "ok": True,
        "query": query,
        "scope": scope,
        "addedTools": added_names,
        "discoveredTools": discovered_tools_meta[:max_expand],
        "uiMatches": ui_matches,
        "recipes": recipes,
        "note": (
            f"Đã nạp thêm {len(added_names)} tool ({', '.join(added_names)}); hãy gọi trực tiếp ở lượt tiếp theo."
            if added_names
            else "Đã hoàn tất tra cứu khả năng theo phân quyền hiện tại."
        ),
    }


async def handle_planner_discover_turn(
    fn_calls: Sequence[Any],
    plan_resp: Any,
    planner_tools: List[types.Tool],
    snapshot: Dict[str, Any],
    ctx: Dict[str, Any],
    bridge: Any,
    cur_contents: List[Any],
    discover_count: int,
) -> Tuple[bool, int, List[Any]]:
    """Xử lý các lời gọi `capabilities.discover` trong Phase 1 và bảo toàn 1-1 FunctionResponse parity cho mọi `fn_calls`."""
    has_discover = any(
        str(getattr(fc, "name", "") or "").strip() == CAPABILITIES_DISCOVER_NAME
        for fc in fn_calls
    )
    if not has_discover:
        return False, discover_count, cur_contents

    resp_parts: List[types.Part] = []
    text_summaries: List[str] = []
    for fc in fn_calls:
        fc_name = str(getattr(fc, "name", "") or "").strip()
        if fc_name == CAPABILITIES_DISCOVER_NAME:
            discover_count += 1
            fc_args = dict(getattr(fc, "args", None) or {})
            res = await run_capability_discover_and_expand(
                fc_args,
                planner_tools,
                snapshot,
                ctx,
                bridge,
                discover_count=discover_count,
            )
            resp_parts.append(types.Part.from_function_response(name=CAPABILITIES_DISCOVER_NAME, response={"result": res}))
            text_summaries.append(json.dumps(res, ensure_ascii=False))
        else:
            deferred_res = {
                "deferred": True,
                "note": "Đã thực hiện capabilities.discover trước; hãy gọi lại công cụ này ở lượt sau nếu vẫn cần.",
            }
            resp_parts.append(types.Part.from_function_response(name=fc_name or "unknown_tool", response={"result": deferred_res}))

    model_content = getattr(getattr(plan_resp, "candidates", [None])[0], "content", None)
    if model_content is None:
        next_contents = list(cur_contents) + [
            types.Content(
                role="user",
                parts=[types.Part(text=f"KẾT QUẢ `capabilities.discover`:\n{chr(10).join(text_summaries)}\nHãy gọi tiếp Function Tool phù hợp.")],
            )
        ]
    else:
        next_contents = list(cur_contents) + [model_content, types.Content(role="user", parts=resp_parts)]
    return True, discover_count, next_contents
