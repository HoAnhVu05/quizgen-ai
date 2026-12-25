# -*- coding: utf-8 -*-
"""
Đợt 10B — Thang mở khóa 4 tầng theo phân phối xác suất ONNX (`router_escalation.py`).
- Hoàn toàn dựa trên xác suất / margin / số miền ứng viên / `max(write_tool_probs)`.
- TUYỆT ĐỐI KHÔNG hardcode regex hoặc từ khóa câu chat lẻ.
- Bảo toàn lọc RBAC theo `user_role` trên mọi tầng.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

TIER_0_CASUAL = "tier_0_casual"
TIER_1_FOCUSED = "tier_1_focused"
TIER_2_MULTI_DOMAIN = "tier_2_multi_domain"
TIER_3_FULL_23 = "tier_3_full_23"


def _as_float_map(raw: Any) -> Dict[str, float]:
    if not isinstance(raw, Mapping):
        return {}
    out: Dict[str, float] = {}
    for k, v in raw.items():
        try:
            out[str(k)] = float(v)
        except (TypeError, ValueError):
            continue
    return out


def _mode_stats(mode_probs: Dict[str, float], fallback_mode: str = "") -> Tuple[str, float, float, float]:
    """Trả về `(top_mode, top1_p, mode_margin, p_action)` từ phân phối xác suất mode."""
    if not mode_probs:
        return fallback_mode, 0.0, 0.0, 1.0
    ordered = sorted(mode_probs.items(), key=lambda kv: kv[1], reverse=True)
    top_mode = fallback_mode or ordered[0][0]
    top1_p = ordered[0][1]
    top2_p = ordered[1][1] if len(ordered) >= 2 else 0.0
    p_action = mode_probs.get("action_command", 0.0)
    return top_mode, top1_p, top1_p - top2_p, p_action


def resolve_router_escalation_tier(
    route_info: Optional[Mapping[str, Any]],
    *,
    current_screen: Optional[str],
    message: str,
    user_role: Optional[str],
    has_attachments: bool = False,
    v3_tools: Mapping[str, Dict[str, Any]],
    domain_tool_map: Mapping[str, Set[str]],
    screen_to_domain: Mapping[str, str],
    write_tool_names: Set[str],
    normalize_tool_fn: Callable[[str], str],
    role_filter_fn: Callable[[Dict[str, Dict[str, Any]], Optional[str]], Dict[str, Dict[str, Any]]],
    predicted_tools: Optional[Iterable[str]] = None,
) -> Tuple[Dict[str, Dict[str, Any]], str, Dict[str, Any]]:
    """
    Quyết định tầng mở khóa tool (Tầng 0 / 1 / 2 / 3) từ xác suất ONNX.
    Trả về `(selected_tools_dict, tier_name, diag_meta)`.
    """
    r_info = route_info if isinstance(route_info, Mapping) else {}
    msg = (message or "").strip()
    is_incident = "[QUANTA_INCIDENT_RECOVERY]" in msg
    route_mode = str(r_info.get("route_mode") or "").strip().lower()

    full_filtered = role_filter_fn(dict(v3_tools), user_role)

    def _full(reason: str, **extra: Any) -> Tuple[Dict[str, Dict[str, Any]], str, Dict[str, Any]]:
        diag = {"tier": TIER_3_FULL_23, "reason": reason, **extra}
        return full_filtered, TIER_3_FULL_23, diag

    if is_incident:
        return _full("incident_recovery")
    if route_mode in ("", "fallback_all"):
        return _full("onnx_unavailable_or_fallback_all")

    domain_probs = _as_float_map(r_info.get("domain_probs") or r_info.get("domainProbs") or r_info.get("scores"))
    mode_probs = _as_float_map(r_info.get("mode_probs") or r_info.get("modeProbs"))
    raw_tool_probs = _as_float_map(r_info.get("tool_probs") or r_info.get("toolProbs"))
    tool_probs: Dict[str, float] = {}
    for tk, tv in raw_tool_probs.items():
        norm_t = normalize_tool_fn(tk)
        if norm_t in v3_tools:
            tool_probs[norm_t] = max(tool_probs.get(norm_t, 0.0), tv)

    if not domain_probs:
        return _full("missing_domain_probs")

    # Chuẩn hóa mode & margin
    raw_mode = str(r_info.get("mode") or r_info.get("executionMode") or "").strip().lower()
    mode, _, mode_margin, p_action = _mode_stats(mode_probs, fallback_mode=raw_mode)
    p_casual = mode_probs.get("casual", 0.0)
    max_tool_p = max(tool_probs.values(), default=0.0)
    max_write_p = max((tool_probs.get(t, 0.0) for t in write_tool_names), default=0.0)

    # TẦNG 0 — Casual chắc chắn (0 tool)
    if (
        mode == "casual"
        and p_casual >= 0.82
        and p_action < 0.12
        and max_tool_p < 0.25
        and not has_attachments
    ):
        diag = {
            "tier": TIER_0_CASUAL,
            "reason": "high_conf_casual",
            "p_casual": round(p_casual, 4),
            "p_action": round(p_action, 4),
            "max_tool_p": round(max_tool_p, 4),
        }
        return {}, TIER_0_CASUAL, diag

    # Lọc các miền hợp lệ được map trong domain_tool_map
    valid_dom_probs = [(d, p) for d, p in domain_probs.items() if d in domain_tool_map]
    valid_dom_probs.sort(key=lambda kv: kv[1], reverse=True)
    if not valid_dom_probs:
        return _full("no_mapped_domain_probs")

    top_dom, top_dom_p = valid_dom_probs[0]
    doms_ge_28 = [d for d, p in valid_dom_probs if p >= 0.28]
    doms_ge_30 = [d for d, p in valid_dom_probs if p >= 0.30]
    non_gen_ge_35 = [d for d, p in valid_dom_probs if d != "general" and p >= 0.35]

    diag_base: Dict[str, Any] = {
        "top_domain": top_dom,
        "top_domain_p": round(top_dom_p, 4),
        "mode": mode,
        "mode_margin": round(mode_margin, 4),
        "max_write_p": round(max_write_p, 4),
        "n_dom_ge_28": len(doms_ge_28),
        "n_non_gen_ge_35": len(non_gen_ge_35),
    }

    # TẦNG 3 — Các điều kiện bất định -> mở khóa đủ 23 tool (sau lọc RBAC)
    if top_dom_p < 0.50:
        return _full("low_top_domain_prob", **diag_base)
    if len(doms_ge_28) >= 4:
        return _full("broad_multi_domain_ge4", **diag_base)
    if mode_probs and mode_margin < 0.15:
        return _full("narrow_mode_margin", **diag_base)
    if mode == "action_command" and tool_probs and max_write_p < 0.35:
        return _full("uncertain_write_tool", **diag_base)

    pred_tool_set: Set[str] = {
        norm_t
        for raw_t in (predicted_tools if predicted_tools is not None else (r_info.get("predicted_tools") or ()))
        if (norm_t := normalize_tool_fn(str(raw_t).strip())) in v3_tools
    }

    # TẦNG 1 — 1 ý rõ ràng (1 miền + predicted_tools + core ui.openView/doc.searchRag)
    if top_dom_p >= 0.72 and len(non_gen_ge_35) <= 1 and (not mode_probs or mode_margin >= 0.25):
        focused_dom = non_gen_ge_35[0] if non_gen_ge_35 else top_dom
        selected: Set[str] = {"ui.openView", "doc.searchRag"}
        selected.update(domain_tool_map.get(focused_dom, set()))
        selected.update(pred_tool_set)
        picked = role_filter_fn({k: v3_tools[k] for k in v3_tools if k in selected}, user_role)
        return picked, TIER_1_FOCUSED, {
            **diag_base,
            "tier": TIER_1_FOCUSED,
            "reason": "single_confident_domain",
            "selected_domains": [focused_dom],
        }

    # TẦNG 2 — Đa ý 2-3 miền + predicted_tools + miền màn hình hiện tại
    chosen_doms: List[str] = []
    for d in doms_ge_30[:3]:
        if d not in chosen_doms:
            chosen_doms.append(d)
    if not chosen_doms:
        chosen_doms.append(top_dom)
    if len(chosen_doms) < 2 and len(valid_dom_probs) >= 2 and valid_dom_probs[1][1] >= 0.20:
        chosen_doms.append(valid_dom_probs[1][0])

    selected = {"ui.openView", "doc.searchRag"}
    selected.update(pred_tool_set)
    for d in chosen_doms:
        selected.update(domain_tool_map.get(d, set()))

    screen_key = str(current_screen or "").strip().lower()
    if screen_key:
        inferred = screen_to_domain.get(screen_key)
        if not inferred and screen_key in domain_tool_map:
            inferred = screen_key
        if inferred and inferred != "general":
            selected.update(domain_tool_map.get(inferred, set()))
            if inferred not in chosen_doms:
                chosen_doms.append(inferred)

    picked = role_filter_fn({k: v3_tools[k] for k in v3_tools if k in selected}, user_role)
    return picked, TIER_2_MULTI_DOMAIN, {
        **diag_base,
        "tier": TIER_2_MULTI_DOMAIN,
        "reason": "multi_domain_or_moderate_conf",
        "selected_domains": chosen_doms,
    }
