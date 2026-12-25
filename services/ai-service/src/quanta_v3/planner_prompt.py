# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Phase 1 Planner Prompt, Closed-World UI Facts & Clarify Helpers (`planner_prompt.py`):
- Xây dựng prompt tối giản cho Phase 1 Planner từ State Snapshot, Episodic Memory,
  UI_CANDIDATES và tập công cụ đã tỉa theo ONNX Router.
- Tạo `SỰ THẬT GIAO DIỆN ĐÓNG` (`_build_closed_world_ui_facts`) lọc phạm vi `admin`/`student`
  và mở rộng toàn bộ phần tử thuộc 1–3 zone khớp nhất.
- Chuẩn hóa JSON parser và `mode: "clarify"` option chips.
"""

from __future__ import annotations

import inspect
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import json_repair  # type: ignore
except ImportError:
    json_repair = None  # type: ignore

try:
    from ..vn_lunar_calendar import format_vietnam_time_context
except (ImportError, ValueError):
    try:
        from src.vn_lunar_calendar import format_vietnam_time_context
    except ImportError:
        from vn_lunar_calendar import format_vietnam_time_context

try:
    from .capability_discovery import is_restricted_ui_scope as _is_restricted_ui_scope
    from .planner_recovery import save_clarify_session_if_ready
    from .tools_catalog import build_planner_tool_rules, extract_ui_visibility_and_disabled, select_planner_tools
    from .capability_recipe_rag import format_capability_recipes_block, search_capability_recipes
    from .ui_whitelist import build_planner_ui_candidates, load_ui_whitelist, lookup_ui_addresses
    from .working_memory import format_working_memory_for_prompt
except ImportError:
    from src.quanta_v3.capability_discovery import is_restricted_ui_scope as _is_restricted_ui_scope
    from src.quanta_v3.planner_recovery import save_clarify_session_if_ready
    from src.quanta_v3.tools_catalog import build_planner_tool_rules, extract_ui_visibility_and_disabled, select_planner_tools
    from src.quanta_v3.capability_recipe_rag import format_capability_recipes_block, search_capability_recipes
    from src.quanta_v3.ui_whitelist import build_planner_ui_candidates, load_ui_whitelist, lookup_ui_addresses
    from src.quanta_v3.working_memory import format_working_memory_for_prompt


def _parse_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    txt = (raw_text or "").strip()
    if not txt:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", txt, re.DOTALL | re.IGNORECASE)
    if fenced:
        txt = fenced.group(1).strip()
    else:
        brace_m = re.search(r"\{.*\}", txt, re.DOTALL)
        if brace_m:
            txt = brace_m.group(0).strip()
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        if json_repair is not None:
            try:
                repaired = json_repair.loads(txt)
                return repaired if isinstance(repaired, dict) else None
            except Exception:
                return None
        return None


def _format_tool_params(spec: Dict[str, Any]) -> str:
    schema = spec.get("schema")
    props = getattr(schema, "properties", None) if schema is not None else None
    if not props:
        return ""
    req = set(getattr(schema, "required", None) or [])
    items: List[str] = []
    for k, pschema in props.items():
        mark = "*" if k in req else ""
        penum = getattr(pschema, "enum", None)
        pdesc = str(getattr(pschema, "description", "") or "").strip()
        if penum and len(penum) <= 12:
            items.append(f"{k}{mark}({'|'.join(str(x) for x in penum)})")
        elif "|" in pdesc and len(pdesc) <= 180 and "(" not in pdesc:
            compact_opts = re.sub(r"\s*\|\s*", "|", pdesc)
            items.append(f"{k}{mark}({compact_opts})")
        else:
            items.append(f"{k}{mark}")
    return f" | Tham số: [{', '.join(items)}]"


def _format_openapi_params(spec: Dict[str, Any]) -> str:
    props = spec.get("properties") if isinstance(spec.get("properties"), dict) else {}
    if not props:
        return ""
    req = set(spec.get("required") or [])
    return f" | Tham số: [{', '.join(f'{k}* '[:-1] if k in req else k for k in props)}]"


def _prune_empty_snap_values(data: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in data.items() if v is not None and v != "" and v is not False and v != [] and v != {}}


def _call_ui_candidates(user_message: str, current_screen: str, visible_ids: List[str], disabled_map: Dict[str, str], limit: int = 8) -> str:
    kwargs: Dict[str, Any] = {"current_screen": current_screen, "limit": limit}
    try:
        params = inspect.signature(build_planner_ui_candidates).parameters
        has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if (has_kw or "visible_test_ids" in params) and visible_ids:
            kwargs["visible_test_ids"] = visible_ids
        if (has_kw or "disabled_test_ids" in params) and disabled_map:
            kwargs["disabled_test_ids"] = disabled_map
    except Exception:
        pass
    return build_planner_ui_candidates(user_message, **kwargs)


def _build_closed_world_ui_facts(message: str, screen: str, user_role: str = "", disabled_test_ids: Any = None) -> str:
    """Truy vấn ngữ nghĩa xuyên màn hình trên `quantaUIAddressMap.json`; giữ đủ mọi phần tử (kể cả `aiCallable: false`) cho Q&A trung thực."""
    q = (message or "").strip()
    if len(q) < 2:
        return ""
    try:
        search_res = lookup_ui_addresses(query=q, screen="", limit=35, user_role=user_role or "lecturer")
        wl = load_ui_whitelist()
        elements, zones = wl.get("elements") or {}, wl.get("zones") or {}
    except Exception:
        return ""

    _, disabled_map = extract_ui_visibility_and_disabled({"disabledTestIds": disabled_test_ids} if disabled_test_ids is not None else {})
    raw_matches = search_res.get("elements") or []
    score_gate = 0.50 if str(search_res.get("searchMode") or "keyword_fallback") == "hybrid_e5_keyword" else 0.40
    screen_low = (screen or "").strip().lower()

    zone_stats: Dict[str, Tuple[float, int, int]] = {}
    for idx, item in enumerate(raw_matches):
        if not isinstance(item, dict):
            continue
        eid, ezone, zscreen = str(item.get("id") or ""), str(item.get("zone") or ""), str(item.get("screen") or "")
        score = float(item.get("score") or 0.0)
        if not ezone or score < score_gate or _is_restricted_ui_scope(ezone, zscreen, eid, screen_low, user_role):
            continue
        is_active = 1 if zscreen.lower() in (screen_low, "*") else 0
        prev = zone_stats.get(ezone)
        zone_stats[ezone] = (score, is_active, -idx) if prev is None else (max(prev[0], score), max(prev[1], is_active), max(prev[2], -idx))

    if not zone_stats:
        return ""

    ranked_zones = [z for z, _ in sorted(zone_stats.items(), key=lambda kv: (round(kv[1][0], 4), kv[1][1], kv[1][2]), reverse=True)][:3]
    labels: List[str] = []
    seen: Set[str] = set()
    for target_zone in ranked_zones:
        for eid, el in elements.items():
            if not isinstance(el, dict) or str(el.get("type") or "button") == "heading":
                continue
            z = str(el.get("zone") or "")
            if z != target_zone and not z.startswith(target_zone + "."):
                continue
            z_screen = str((zones.get(z) or {}).get("screen") or "")
            if _is_restricted_ui_scope(z, z_screen, str(eid), screen_low, user_role):
                continue
            lbl, href_val = str(el.get("label") or "").strip(), str(el.get("href") or "").strip()
            dis_note = ""
            if str(eid) in disabled_map:
                rsn = disabled_map[str(eid)]
                dis_note = f" [DISABLED: {rsn}]" if rsn else " [DISABLED]"
            fact_line = f"{lbl} (URL thật: {href_val}){dis_note}" if href_val else f"{lbl}{dis_note}"
            if lbl and fact_line not in seen:
                seen.add(fact_line)
                labels.append(fact_line)
                if len(labels) >= 45:
                    break
        if len(labels) >= 45:
            break

    if not labels:
        return ""
    return (
        "SỰ THẬT GIAO DIỆN ĐÓNG (CLOSED-WORLD — CHỈ ĐƯỢC XÁC NHẬN CÓ CÁC NÚT/Ô SAU ĐÂY TRONG VÙNG ĐƯỢC HỎI; "
        "NẾU MỘT NÚT/CHỨC NĂNG KHÔNG CÓ TRONG DANH SÁCH NÀY THÌ PHẢI TRẢ LỜI TRUNG THỰC LÀ KHÔNG CÓ / CHƯA HỖ TRỢ TRỰC TIẾP TẠI ĐÓ):\n- "
        + "\n- ".join(labels)
        + "\n"
    )


def _build_planner_prompt_with_count(
    snapshot: Dict[str, Any],
    episodic_block: str,
    openapi_tools: List[Dict[str, Any]],
    route_info: Optional[Dict[str, Any]] = None,
    user_message: str = "",
    native_tool_calling: bool = False,
    user_role: Optional[str] = None,
) -> Tuple[str, int]:
    r_info = route_info if isinstance(route_info, dict) else {}
    domains = None if r_info.get("route_mode") == "fallback_all" else r_info.get("domains")
    eff_role = user_role if user_role is not None else snapshot.get("role")
    selected_tools = select_planner_tools(
        domains=domains,
        current_screen=snapshot.get("currentScreen"),
        message=user_message,
        route_mode=r_info.get("route_mode"),
        predicted_tools=r_info.get("predicted_tools"),
        user_role=eff_role,
        route_info=r_info,
    )
    selected_names = set(selected_tools.keys())
    tools_desc = "\n".join(
        f"- `{name}` ({'R' if spec['readOnly'] else 'W'}): {spec['description']}{_format_tool_params(spec)}"
        for name, spec in selected_tools.items()
    )
    openapi_desc = ""
    if openapi_tools:
        openapi_desc = "\nOPENAPI TOOLS (`quanta_tool` — dùng đúng `[Tham số]`, chỉ dùng khi chưa có Atomic Tool tương ứng):\n" + "\n".join(
            f"- `{t['toolName']}` ({t['method']} {t['path']}): {t['description']}{_format_openapi_params(t)}"
            for t in openapi_tools[:5]
        )

    doc_sum, exam_sum = snapshot.get("documentsSummary") or {}, snapshot.get("examsSummary") or {}
    quota_sum = _prune_empty_snap_values(dict(snapshot.get("quotaSummary") or {}))
    visible_ids, disabled_map = extract_ui_visibility_and_disabled(snapshot)
    compact_snap = _prune_empty_snap_values({
        "userId": snapshot.get("userId"),
        "userEmail": snapshot.get("userEmail"),
        "role": snapshot.get("role"),
        "currentScreen": snapshot.get("currentScreen"),
        "activeBookId": snapshot.get("activeBookId"),
        "activeBookName": snapshot.get("activeBookName"),
        "step3QuestionsCount": snapshot.get("step3QuestionsCount"),
        "step4QuestionsCount": snapshot.get("step4QuestionsCount"),
        "openModalId": snapshot.get("openModalId"),
        "visibleTestIds": visible_ids[:30] if visible_ids else None,
        "disabledTestIds": (
            {k: disabled_map[k] for k in list(disabled_map.keys())[:20]} if any(disabled_map.values())
            else list(disabled_map.keys())[:20]
        ) if disabled_map else None,
        "documentsCount": doc_sum.get("count"),
        "examsCount": exam_sum.get("count"),
        "recentBooks": [
            _prune_empty_snap_values({"id": b.get("id"), "name": b.get("name")})
            for b in (doc_sum.get("items") or [])[:5] if isinstance(b, dict) and (b.get("id") or b.get("name"))
        ],
        "recentExams": [
            _prune_empty_snap_values({"id": e.get("id"), "title": e.get("title")})
            for e in (exam_sum.get("items") or [])[:4] if isinstance(e, dict) and (e.get("id") or e.get("title"))
        ],
        "quotaSummary": quota_sum,
        "quotaExhausted": bool(quota_sum.get("exhausted")),
        "workingMemory": format_working_memory_for_prompt(snapshot.get("workingMemory")),
        "chatAttachments": snapshot.get("chatAttachments") or [],
        "timeContext": format_vietnam_time_context().get("promptLine", ""),
    })

    ui_candidates_block = _call_ui_candidates(user_message, str(compact_snap.get("currentScreen") or ""), visible_ids, disabled_map, limit=8)
    ui_candidates_section = f"{ui_candidates_block}\n\n" if ui_candidates_block else ""
    recipes_block = format_capability_recipes_block(search_capability_recipes(user_message, str(compact_snap.get("currentScreen") or ""), str(eff_role or "lecturer"), limit=3, use_embed=False), max_chars=850)
    recipes_section = f"{recipes_block}\n\n" if recipes_block else ""
    episodic_section = f"{episodic_block}\n\n" if episodic_block else ""
    rules_lines = list(build_planner_tool_rules(selected_names, openapi_tools, user_message))
    rules_lines.append("- Việc không có tool chuyên biệt -> dùng Bàn tay ảo hoặc báo rõ giới hạn; CẤM mượn tool ghi có hậu quả thật (nhắn tin, đăng bài, giao đề) để xấp xỉ ý định khác (vd gọi điện/Huddle CẤM gọi `qgroup.sendMessage`). Với lệnh gộp nhiều mục tiêu (vd mở A và B), PHẢI phát đủ bước cho từng mục tiêu.")
    if compact_snap.get("workingMemory"):
        rules_lines.append("- Khi người dùng nhắc đối tượng vừa bàn ('vừa tóm tắt', 'vừa đăng', 'vừa nhắn', 'vừa xem', 'ở trên'), ưu tiên `SNAPSHOT.workingMemory`; nếu `workingMemory.lastDoc` khác `activeBookId` và ý định chưa rõ thì gọi `__planner_clarify__` thay vì đoán.")
        try:
            from .group_and_workflow_guard import format_pending_workflow_prompt_line
        except ImportError:
            from src.quanta_v3.group_and_workflow_guard import format_pending_workflow_prompt_line
        pw_line = format_pending_workflow_prompt_line(compact_snap.get("workingMemory"))
        if pw_line:
            rules_lines.append(pw_line)

    if native_tool_calling:
        prompt = (
            "Phase 1 Planner Quanta v3.3 (Native Function Calling): gọi FunctionDeclaration chính xác từ danh sách tools được cung cấp.\n"
            "CẤM bịa ID (`bookId`, `targetId`, `examId`, `postId`, `groupId`, `plan_id`) hay URL; nếu thiếu trong SNAPSHOT, gọi tool lookup trước.\n"
            "UI_CANDIDATES chỉ liệt kê phần tử hợp lệ ở màn hình hiện tại (`currentScreen`) hoặc nút điều hướng chung: "
            "KHÔNG click nút UI của màn hình khác khi chưa `navigate` tới màn đó.\n\n"
            f"SNAPSHOT:{json.dumps(compact_snap, ensure_ascii=False, separators=(',', ':'))}\n\n"
            f"{ui_candidates_section}{recipes_section}{episodic_section}"
            f"QUY TẮC:\n{chr(10).join(rules_lines)}"
        )
    else:
        prompt = (
            "Phase 1 Planner Quanta v3.3: xuất DUY NHẤT 1 JSON Plan chính xác (không text ngoài JSON).\n"
            "CẤM bịa ID (`bookId`, `targetId`, `examId`, `postId`, `groupId`, `plan_id`) hay URL; nếu thiếu trong SNAPSHOT, lookup trước rồi bind `$s1.items[0].id`.\n"
            "UI_CANDIDATES chỉ liệt kê phần tử hợp lệ ở màn hình hiện tại (`currentScreen`) hoặc nút điều hướng chung: "
            "KHÔNG click nút UI của màn hình khác khi chưa `navigate` tới màn đó.\n\n"
            f"SNAPSHOT:{json.dumps(compact_snap, ensure_ascii=False, separators=(',', ':'))}\n\n"
            f"TOOLS ({len(selected_tools)}):\n{tools_desc}{openapi_desc}\n\n"
            f"{ui_candidates_section}{recipes_section}{episodic_section}"
            "JSON OUTPUT:\n"
            '1) Plan (chuẩn duy nhất): {"mode":"plan","steps":[{"id":"s1","tool":"...","args":{...}}]}\n'
            '2) Đọc trước (chỉ Read Tools): {"mode":"read_then_plan","steps":[...]}\n'
            '3) Hỏi đáp RAG/chỉ đọc: {"mode":"react_readonly","reason":"..."}\n'
            '4) Hỏi làm rõ: {"mode":"clarify","question":"...","options":[{"label":"...","replyText":"..."}]}\n'
            f"QUY TẮC:\n{chr(10).join(rules_lines)}"
        )
    return prompt, len(selected_tools)


def _build_planner_prompt(
    snapshot: Dict[str, Any], episodic_block: str, openapi_tools: List[Dict[str, Any]],
    route_info: Optional[Dict[str, Any]] = None, user_message: str = "",
    native_tool_calling: bool = False, user_role: Optional[str] = None,
) -> str:
    return _build_planner_prompt_with_count(
        snapshot, episodic_block, openapi_tools,
        route_info=route_info, user_message=user_message,
        native_tool_calling=native_tool_calling, user_role=user_role,
    )[0]


async def _prepare_clarify_turn(
    plan_obj: Dict[str, Any],
    message: str,
    user_key: str,
    session_store: Any,
    *,
    read_res: Any = None,
    route_info: Optional[Dict[str, Any]] = None,
    ctx: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, Any]]]:
    """Chuẩn hóa question + option chips và lưu phiên `clarify_intent` kèm ngữ cảnh đã đọc."""
    return await save_clarify_session_if_ready(
        plan_obj, message, user_key, session_store, read_res=read_res, route_info=route_info, ctx=ctx,
    )


def _compact_read_observations(step_outputs: Dict[str, Any], max_chars: int = 3500) -> str:
    """Nén có cấu trúc toàn bộ `stepOutputs` trong giới hạn ký tự mà LUÔN trả về JSON hợp lệ."""
    if not isinstance(step_outputs, dict) or not step_outputs:
        return "{}"
    try:
        from .phase3_narrator import _compact_step_item
    except ImportError:
        from src.quanta_v3.phase3_narrator import _compact_step_item
    keys = list(step_outputs.keys())

    def _build(item_cap: int, str_cap: int, active_keys: List[str], summarize_before: int = 0) -> Dict[str, Any]:
        out_map: Dict[str, Any] = {}
        for idx, sid in enumerate(active_keys):
            raw = step_outputs.get(sid)
            if not isinstance(raw, dict):
                out_map[sid] = str(raw)[:str_cap]
                continue
            items = raw.get("items") if isinstance(raw.get("items"), list) else []
            if idx < summarize_before:
                out_map[sid] = {"ok": bool(raw.get("ok")), "id": str(raw.get("id") or "")[:80], "itemCount": len(items), "truncated": True}
                continue
            entry: Dict[str, Any] = {
                "ok": bool(raw.get("ok")), "id": str(raw.get("id") or "")[:120],
                "url": str(raw.get("url") or "")[:240], "error": str(raw.get("error") or "")[:160], "itemCount": len(items),
            }
            if item_cap > 0 and items:
                comp_items = []
                for it in items[:item_cap]:
                    cit = _compact_step_item(it)
                    if isinstance(cit, dict):
                        cit = {k: (v[:str_cap] if isinstance(v, str) else v) for k, v in cit.items()}
                    elif isinstance(cit, str):
                        cit = cit[:str_cap]
                    comp_items.append(cit)
                entry["items"] = comp_items
            for extra_k in ("matchSource", "note", "totalAvailable", "profile", "subscription", "tokenQuota", "order"):
                if raw.get(extra_k) not in (None, "", [], {}):
                    val = raw[extra_k]
                    entry[extra_k] = val[:str_cap] if isinstance(val, str) else val
            out_map[sid] = {k: v for k, v in entry.items() if v not in (None, "", [], {}) or k in ("ok", "itemCount")}
        return out_map

    for item_cap, str_cap in ((5, 500), (3, 280), (1, 140), (0, 80)):
        txt = json.dumps(_build(item_cap, str_cap, keys), ensure_ascii=False)
        if len(txt) <= max_chars:
            return txt
    for cut in range(1, len(keys) + 1):
        txt = json.dumps(_build(1, 120, keys, summarize_before=cut), ensure_ascii=False)
        if len(txt) <= max_chars:
            return txt
    for keep_n in range(min(len(keys), 6), 0, -1):
        txt = json.dumps(_build(0, 60, keys[-keep_n:]), ensure_ascii=False)
        if len(txt) <= max_chars:
            return txt
    return json.dumps({"truncated": True, "stepCount": len(keys)}, ensure_ascii=False)
