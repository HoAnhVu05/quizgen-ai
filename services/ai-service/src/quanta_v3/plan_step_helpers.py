# -*- coding: utf-8 -*-
"""
Đợt 3 — Helper bước thực thi cho `PlanExecutor` (`plan_step_helpers.py`):
- 3A.2: Cập nhật `active_screen` sau bước `ui.openView(navigate)` và loại bỏ `visibleTestIds` cũ
  để các bước tiếp theo (`select_item` / `click`) trong cùng plan không bị `UI_ELEMENT_OFF_SCREEN` giả.
- 3A.4: Tổng hợp đầy đủ mọi bước ghi cần xác nhận trong cùng plan (vd `qgroup.sendMessage` + `studyGroup.manage`)
  vào `summary` / `targetLabel` của hộp thoại `PAUSED_CONFIRM`.
- Tách context-building cho `exam.generate` / `exam.export` / `exam.reviewAction` để giữ `plan_executor.py < 400` dòng.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

try:
    from .group_and_workflow_guard import enrich_confirm_args_from_context
except ImportError:
    from src.quanta_v3.group_and_workflow_guard import enrich_confirm_args_from_context  # type: ignore

try:
    from ..copilot_system_rag import _resolve_ui_map_path
except ImportError:
    from src.copilot_system_rag import _resolve_ui_map_path  # type: ignore

_DOM_MUTATING_UI_ACTIONS = frozenset({"click", "select_item", "set_value", "navigate", "open_modal", "open_tab"})
_UI_OPENING_TOOLS = frozenset({"doc.manage", "exam.generate", "exam.reviewAction", "payment.manage", "support.prepareTicket", "forum.managePost"})
_MODAL_DISMISS_RE = re.compile(r"(?:^|-)(?:close|cancel|dismiss|back)(?:-|$)", re.IGNORECASE)
_UI_ZONES_CACHE: Dict[str, Any] = {"mtime": -1.0, "zones": {}}


def _get_ui_zones_cached() -> Dict[str, Any]:
    path = _resolve_ui_map_path() if callable(_resolve_ui_map_path) else None
    if path is None or not path.exists():
        return {}
    try:
        mt = path.stat().st_mtime
        if mt != _UI_ZONES_CACHE["mtime"]:
            data = json.loads(path.read_text(encoding="utf-8"))
            _UI_ZONES_CACHE["zones"] = data.get("zones") or {}
            _UI_ZONES_CACHE["mtime"] = mt
        return _UI_ZONES_CACHE["zones"]
    except Exception:
        return {}


def _infer_dom_mutation_updates(
    steps: List[Dict[str, Any]],
    idx: int,
    step_outputs: Dict[str, Any],
    base_context: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Khi có bước trước trên cùng màn hình đã đổi DOM (click/tab/modal/tool mở UI), xóa `visibleTestIds` cũ và suy/xóa `openModalId`."""
    mutated = False
    inferred_modal = ""
    modal_cleared = False
    ui_snap = (base_context or {}).get("uiSnapshot")
    base_modal = str((base_context or {}).get("openModalId") or (ui_snap.get("openModalId") if isinstance(ui_snap, dict) else "") or "").strip()
    zones = _get_ui_zones_cached()

    for prior_idx, prior in enumerate(steps[:idx]):
        if not isinstance(prior, dict):
            continue
        sid = str(prior.get("id") or f"s{prior_idx + 1}").strip()
        pout = step_outputs.get(sid)
        if not (isinstance(pout, dict) and pout.get("ok")):
            continue
        ptool = str(prior.get("tool") or "").strip()
        pargs = prior.get("args") if isinstance(prior.get("args"), dict) else {}
        if ptool == "ui.openView":
            act_t = str(pargs.get("actionType") or "navigate").strip().lower()
            if act_t in _DOM_MUTATING_UI_ACTIONS:
                mutated = True
                if act_t == "navigate":
                    if inferred_modal or base_modal:
                        inferred_modal = ""
                        modal_cleared = True
                elif act_t == "click":
                    trig_id = str(pargs.get("targetName") or pargs.get("elementId") or "").strip()
                    if trig_id:
                        opened_zone = ""
                        for zname, zdef in zones.items():
                            if isinstance(zdef, dict) and str(zdef.get("openTriggerId") or "").strip() == trig_id:
                                opened_zone = str(zname)
                                break
                        if opened_zone:
                            inferred_modal = opened_zone
                            modal_cleared = False
                        elif (inferred_modal or base_modal) and _MODAL_DISMISS_RE.search(trig_id):
                            inferred_modal = ""
                            modal_cleared = True
        elif ptool in _UI_OPENING_TOOLS:
            mutated = True

    if not mutated:
        return {}
    out: Dict[str, Any] = {"visibleTestIds": []}
    if inferred_modal:
        out["openModalId"] = inferred_modal
    elif modal_cleared:
        out["openModalId"] = ""
    if isinstance(ui_snap, dict):
        next_snap = dict(ui_snap)
        if isinstance(next_snap.get("global"), dict):
            next_snap["global"] = {**next_snap["global"], "visibleTestIds": []}
        if inferred_modal:
            next_snap["openModalId"] = inferred_modal
        elif modal_cleared:
            next_snap["openModalId"] = ""
        out["uiSnapshot"] = next_snap
    return out


def build_step_execution_context(
    base_context: Optional[Dict[str, Any]],
    *,
    tool_name: str,
    steps: List[Dict[str, Any]],
    idx: int,
    step_outputs: Dict[str, Any],
    initial_executed: Optional[List[Dict[str, Any]]],
    rag_sources: List[Dict[str, Any]],
    active_screen: str,
    initial_screen: str,
) -> Optional[Dict[str, Any]]:
    """Dựng context cho từng bước, giữ đúng màn hình mới sau `navigate`, xóa snapshot cũ sau bước đổi DOM và gắn cờ xác minh sách/đề."""
    updates: Dict[str, Any] = {}
    if active_screen and active_screen != initial_screen:
        updates["currentScreen"] = active_screen
        updates["visibleTestIds"] = []
    if idx > 0:
        mut_updates = _infer_dom_mutation_updates(steps, idx, step_outputs, base_context)
        if mut_updates:
            updates.update(mut_updates)

    if tool_name == "exam.generate":
        sel_bid = next(
            (str(v.get("id") or "").strip() for v in step_outputs.values() if isinstance(v, dict) and v.get("resolvedByUser") and v.get("id")),
            "",
        )
        verified_bids = list(
            dict.fromkeys(
                [
                    str(it.get("id") or it.get("documentId") or it.get("document_id") or "").strip()
                    for v in step_outputs.values()
                    if isinstance(v, dict) and v.get("ok")
                    for it in (v.get("items") or [])
                    if isinstance(it, dict)
                    and (
                        it.get("matchSource") in ("chapter_title", "content_rag", "chunk_lexical")
                        or v.get("matchSource") == "topic_rag"
                        or v.get("rag_sources")
                    )
                ]
                + [str(s.get("documentId") or s.get("document_id") or "").strip() for s in rag_sources if isinstance(s, dict)]
            )
        )
        verified_bids = [b for b in verified_bids if b]
        if sel_bid:
            updates["_userSelectedBookId"] = sel_bid
        if verified_bids:
            updates["_contentVerifiedBookIds"] = verified_bids
    elif tool_name in ("exam.export", "exam.reviewAction"):
        earlier_tools = [str(s.get("tool") or "") for s in (initial_executed or []) if isinstance(s, dict)] + [
            str(s.get("tool") or "") for s in steps[:idx] if isinstance(s, dict)
        ]
        if "exam.generate" in earlier_tools:
            updates["_hasEarlierExamGen"] = True
    elif tool_name == "ui.openView":
        for nxt in steps[idx + 1 :]:
            if isinstance(nxt, dict) and str(nxt.get("tool") or "").strip() == "ui.openView":
                nargs = nxt.get("args") if isinstance(nxt.get("args"), dict) else {}
                n_act = str(nargs.get("actionType") or "").strip().lower()
                n_tgt = str(nargs.get("targetName") or nargs.get("elementId") or "").strip()
                if n_act == "click" and n_tgt in ("qgroup-header-huddle-btn", "qgroup-menu-huddle-btn"):
                    updates["_plannedHuddleFollowup"] = True
                    break
        for prior in reversed(steps[:idx]):
            if isinstance(prior, dict) and str(prior.get("tool") or "").strip() == "ui.openView":
                pargs = prior.get("args") if isinstance(prior.get("args"), dict) else {}
                p_act = str(pargs.get("actionType") or "").strip().lower()
                p_tgt = str(pargs.get("targetName") or "").strip()
                p_item = str(pargs.get("itemId") or pargs.get("targetGroupId") or "").strip()
                if p_act == "select_item" and p_item and (
                    p_tgt == "qgroup-conversation-item"
                    or p_item.lower().startswith(("dm-", "qg-", "usr-"))
                ):
                    updates["_priorSelectedQGroupId"] = p_item
                    break

    if not updates:
        return base_context
    return {**(base_context or {}), **updates}


def advance_active_screen(
    active_screen: str,
    tool_name: str,
    resolved_args: Dict[str, Any],
    out: Dict[str, Any],
    normalized_cmd: Optional[Dict[str, Any]],
) -> str:
    """Cập nhật màn hình hiện hành sau khi bước điều hướng (`ui.openView` / `navigate`) thành công."""
    if not isinstance(out, dict) or not out.get("ok"):
        return active_screen
    if tool_name == "ui.openView":
        act_t = str(resolved_args.get("actionType") or "navigate").strip().lower()
        if act_t == "navigate":
            cmd_scr = str((normalized_cmd or {}).get("targetScreen") or "").strip()
            arg_scr = str(resolved_args.get("targetScreen") or "").strip()
            next_scr = cmd_scr or arg_scr
            if next_scr:
                return next_scr
    elif isinstance(normalized_cmd, dict):
        cmd_id = str(normalized_cmd.get("commandId") or normalized_cmd.get("command") or "")
        if cmd_id == "ui.openView":
            next_scr = str(normalized_cmd.get("targetScreen") or "").strip()
            if next_scr:
                return next_scr
    return active_screen


def enrich_multi_step_confirm_meta(
    confirm_meta: Dict[str, str],
    remaining_steps: List[Dict[str, Any]],
    step_outputs: Dict[str, Any],
    snapshot: Dict[str, Any],
    detect_fn: Callable[[str, Dict[str, Any]], Optional[Dict[str, str]]],
    resolve_args_fn: Optional[Callable[[Dict[str, Any], Dict[str, Any]], Dict[str, Any]]] = None,
) -> Dict[str, str]:
    """
    3A.4: Nếu cùng một plan có >= 2 bước ghi cần xác nhận (vd `qgroup.sendMessage` + `studyGroup.manage`),
    tổng hợp đầy đủ các đối tượng đích vào `summary` và `targetLabel` để người dùng biết hết tác động.
    """
    if not remaining_steps or len(remaining_steps) <= 1:
        return confirm_meta
    targets: List[str] = []
    summaries: List[str] = []
    base_target = str(confirm_meta.get("targetLabel") or "").strip()
    base_sum = str(confirm_meta.get("summary") or "").strip()
    if base_target:
        targets.append(base_target)
    if base_sum:
        summaries.append(base_sum)

    for nxt in remaining_steps[1:]:
        if not isinstance(nxt, dict):
            continue
        nxt_tool = str(nxt.get("tool") or "").strip()
        nxt_args = dict(nxt.get("args") or {})
        try:
            nxt_resolved = resolve_args_fn(nxt_args, step_outputs) if resolve_args_fn else nxt_args
        except Exception:
            nxt_resolved = nxt_args
        nxt_resolved = enrich_confirm_args_from_context(nxt_tool, nxt_resolved, step_outputs, snapshot)
        nxt_meta = detect_fn(nxt_tool, nxt_resolved)
        if not nxt_meta:
            continue
        nt = str(nxt_meta.get("targetLabel") or "").strip()
        ns = str(nxt_meta.get("summary") or "").strip()
        if nt and nt not in targets:
            targets.append(nt)
        if ns and ns not in summaries:
            summaries.append(ns)

    if len(targets) <= 1 and len(summaries) <= 1:
        return confirm_meta
    out = dict(confirm_meta)
    if len(targets) > 1:
        out["targetLabel"] = " và ".join(targets)
    if len(summaries) > 1:
        out["summary"] = "Đồng thời: " + " | ".join(summaries)
    return out
