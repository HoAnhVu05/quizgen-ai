# -*- coding: utf-8 -*-
"""
Quanta v3.2 — Plan Healer & Confirmation Gate (`plan_healer.py`):
- Tự động chèn bước lookup bị thiếu (`_auto_heal_missing_lookup_steps`) & khóa nguồn sách thật cho `exam.generate`.
- Tự động đồng bộ pipeline giao diện `exam.generate -> wait_for -> reviewAction -> wait_for -> exam.export`.
- Cổng xác nhận bắt buộc `PAUSED_CONFIRM` (`_detect_confirmation_requirement`) cho thao tác nhạy cảm.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Optional

try:
    from .capability_registry import detect_confirm_from_registry
    from .executors.common import strip_accents
    from .openapi_bridge import get_openapi_bridge
    from .working_memory import resolve_exam_book_from_memory
except ImportError:
    from src.quanta_v3.capability_registry import detect_confirm_from_registry
    from src.quanta_v3.executors.common import strip_accents
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.working_memory import resolve_exam_book_from_memory


def _has_downstream_item_ref(steps: List[Dict[str, Any]], start_idx: int, step_id: str) -> bool:
    needle = f"${step_id}."
    for later in steps[start_idx + 1 :]:
        if str(later.get("tool") or "").strip() == "doc.searchRag":
            continue
        try:
            blob = json.dumps(later.get("args") or {}, ensure_ascii=False)
        except Exception:
            blob = str(later.get("args") or "")
        if needle in blob:
            return True
    return False


def _make_wait_review_step(step_id: str = "s3") -> Dict[str, Any]:
    return {"id": step_id, "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "review", "selector": '[data-testid="review-proceed-export-btn"]', "timeoutMs": 0, "intentSummary": "Chờ AI sinh câu hỏi xong và mở Bước 3 Duyệt đề"}}


def _make_wait_bank_step(fmt: str, step_id: str = "s6") -> Dict[str, Any]:
    sel = {"pdf": "qbank-header-export-pdf-btn", "qti": "qbank-header-export-qti-btn", "print": "qbank-preview-print-btn"}.get(fmt, "qbank-header-export-docx-btn")
    return {"id": step_id, "tool": "ui.openView", "args": {"actionType": "wait_for", "targetScreen": "bank", "selector": f'[data-testid="{sel}"]', "timeoutMs": 120000, "intentSummary": "Chờ mở Bước 4 Ngân hàng Đề & nút Xuất đề"}}


def _detect_export_fmt(raw_fmt: Any, _user_message: str = "") -> str:
    fmt = str(raw_fmt or "").strip().lower()
    if fmt in ("docx", "pdf", "qti", "bundle", "print"):
        return fmt
    return "qti" if fmt == "zip" else "docx"


def _is_book_grounded_in_message(book_id: str, book_name: str, user_message: str) -> bool:
    """Kiểm tra tên/ID giáo trình có thực sự xuất hiện trong câu hỏi không để tránh Planner tự bốc `recentBooks` hay lịch sử cũ."""
    msg_norm = strip_accents(user_message or "")
    if not msg_norm:
        return False
    if book_id and strip_accents(book_id) in msg_norm:
        return True
    bn_clean = re.sub(r"\.(?:pdf|docx?|pptx?|txt)\b", "", strip_accents(book_name or ""))
    tokens = [t for t in re.split(r"[^a-z0-9]+", bn_clean) if len(t) >= 2 and t not in ("giao", "trinh", "sach", "tai", "lieu")]
    return any(tok in msg_norm for tok in tokens)


_QG_TARGET_OPS = {"mute", "pin", "clear_messages", "mark_read", "pin_message", "recall_message", "delete_message", "edit_message", "react_message", "hide_chat", "invite", "add_member", "kick_member", "leave", "disband", "transfer_owner", "respond_join"}


def _heal_qgroup_target_step(idx: int, tname: str, sargs: Dict[str, Any], quoted_hint: str, healed: List[Dict[str, Any]], known_ids: set) -> Dict[str, Any]:
    act_val = str(sargs.get("action") or sargs.get("operation") or ("mute" if tname == "qgroup.setMute" else "")).strip().lower()
    if (tname != "qgroup.setMute" and act_val not in _QG_TARGET_OPS) or str(sargs.get("targetId") or sargs.get("groupId") or "").strip():
        return sargs
    q_hint = str(sargs.get("targetName") or sargs.get("groupName") or sargs.get("targetEmail") or quoted_hint or "").strip()
    if not q_hint:
        return sargs
    ex_qg = next((hs for hs in reversed(healed) if isinstance(hs, dict) and hs.get("tool") == "qgroup.findContacts"), None)
    l_id = str(ex_qg.get("id")) if ex_qg is not None else f"qg_lookup_{idx}"
    if ex_qg is None:
        healed.append({"id": l_id, "tool": "qgroup.findContacts", "args": {"query": q_hint, "kind": "all"}, "disambiguate": True, "entityType": "qgroup_contact", "queryLabel": q_hint})
        known_ids.add(l_id)
    else:
        ex_qg["disambiguate"] = True
    return {**sargs, **({"groupId": f"${l_id}.items[0].id"} if tname == "qgroup.group" else {"targetId": f"${l_id}.items[0].id"}), "targetName": f"${l_id}.items[0].name"}


def _detect_confirmation_requirement(
    tool_name: str,
    args: Dict[str, Any],
    bridge_getter: Optional[Callable[[], Any]] = None,
) -> Optional[Dict[str, str]]:
    """Kiểm tra thao tác nhạy cảm cần Mandatory Confirmation Gate (`PAUSED_CONFIRM`) từ `CapabilitySpec` registry."""
    return detect_confirm_from_registry(tool_name, args, bridge_getter=bridge_getter)


_LOOKUP_SPECS = {
    "forum_post": ("forum.listPosts", lambda q: {"query": q, "limit": 10}),
    "qgroup_contact": ("qgroup.findContacts", lambda q: {"query": q, "kind": "all"}),
    "book": ("doc.list", lambda q: {"keyword": q, "include_shared": True}),
    "exam": ("exam.list", lambda q: {"keyword": q, "limit": 10}),
    "study_group": ("studyGroup.list", lambda q: {"search": q, "limit": 10}),
}


def _make_lookup_step(kind: str, ref_id: str, q_val: str) -> Dict[str, Any]:
    tool_name, args_fn = _LOOKUP_SPECS[kind]
    return {"id": ref_id, "tool": tool_name, "args": args_fn(q_val), "disambiguate": True, "entityType": kind, "queryLabel": q_val}


def _build_lookup_step(ref_id: str, eff_tname: str, eff_args: Dict[str, Any], quoted_hint: str) -> Optional[Dict[str, Any]]:
    if eff_tname == "forum.managePost":
        return _make_lookup_step("forum_post", ref_id, str(eff_args.get("title") or quoted_hint or "").strip())
    if eff_tname in ("qgroup.setMute", "qgroup.sendMessage", "qgroup.membership", "qgroup.setPreference", "qgroup.chatManage", "qgroup.group", "qgroup.friend"):
        return _make_lookup_step("qgroup_contact", ref_id, str(eff_args.get("targetName") or eff_args.get("groupName") or quoted_hint or "").strip())
    if eff_tname in ("exam.generate", "doc.readPages", "doc.manage"):
        return _make_lookup_step("book", ref_id, str(eff_args.get("bookName") or eff_args.get("documentName") or quoted_hint or "").strip())
    if eff_tname == "studyGroup.manage":
        if f"${ref_id}." in str(eff_args.get("examId") or eff_args.get("exam_id") or ""):
            return _make_lookup_step("exam", ref_id, str(eff_args.get("examTitle") or eff_args.get("exam_title") or quoted_hint or "").strip())
        return _make_lookup_step("study_group", ref_id, str(eff_args.get("groupName") or eff_args.get("name") or quoted_hint or "").strip())
    if eff_tname in ("exam.export", "exam.reviewAction", "exam.inspect"):
        return _make_lookup_step("exam", ref_id, str(eff_args.get("examTitle") or quoted_hint or "").strip())
    if eff_tname == "payment.manage":
        pay_act = str(eff_args.get("action") or "").strip().lower()
        if pay_act not in ("create_order", "validate_voucher"):
            return None
        raw_pcode = str(eff_args.get("plan_code") or eff_args.get("planCode") or "").strip()
        plan_args: Dict[str, Any] = {"action": "list_plans", **({"plan_code": raw_pcode} if raw_pcode else {})}
        return {"id": ref_id, "tool": "payment.manage", "args": plan_args, "disambiguate": True, "entityType": "plan", "queryLabel": raw_pcode or "PRO"}
    if eff_tname.startswith("api."):
        api_low = eff_tname.lower()
        q_val = str(eff_args.get("targetName") or eff_args.get("name") or eff_args.get("query") or quoted_hint or "").strip()
        for kws, kind in ((("qgroup", "friend", "member", "message"), "qgroup_contact"), (("forum", "post", "comment"), "forum_post"), (("doc", "book"), "book"), (("exam", "bank"), "exam")):
            if any(k in api_low for k in kws):
                return _make_lookup_step(kind, ref_id, q_val)
    return None


def _heal_exam_generate_book(
    sargs: Dict[str, Any],
    idx: int,
    healed: List[Dict[str, Any]],
    known_ids: set,
    user_message: str,
    snap: Dict[str, Any],
) -> Dict[str, Any]:
    raw_bid = str(sargs.get("bookId") or sargs.get("documentId") or "").strip()
    raw_bname = str(sargs.get("bookName") or sargs.get("documentName") or "").strip()
    if "$" in raw_bid or "$" in raw_bname:
        mem_book_ref = resolve_exam_book_from_memory(sargs, snap, user_message)
        if mem_book_ref is not None:
            ref_m = re.search(r"\$([a-zA-Z0-9_]+)\.", f"{raw_bid} {raw_bname}")
            ref_id = ref_m.group(1) if ref_m else ""
            ref_step = next((hs for hs in healed if isinstance(hs, dict) and str(hs.get("id") or "") == ref_id), None) if ref_id else None
            is_generic_lookup = (
                ref_step is None
                or (
                    str(ref_step.get("tool") or "") == "doc.list"
                    and not str((ref_step.get("args") or {}).get("keyword") or "").strip()
                )
            )
            if is_generic_lookup:
                sargs["bookId"], sargs["bookName"] = mem_book_ref
                sargs.pop("documentId", None)
                sargs.pop("documentName", None)
                if ref_step is not None:
                    healed.remove(ref_step)
                return sargs
        return sargs
    snap_book_id = str(snap.get("activeBookId") or "").strip()
    snap_book_name = str(snap.get("activeBookName") or "").strip()
    explicit_grounded = _is_book_grounded_in_message(raw_bid, raw_bname, user_message)
    docs_sum = snap.get("documentsSummary") if isinstance(snap.get("documentsSummary"), dict) else {}
    docs_avail = int(docs_sum.get("count") or 0)

    def _bind_doc_step(l_id: str) -> None:
        sargs["bookId"] = f"${l_id}.items[0].id"
        sargs["bookName"] = f"${l_id}.items[0].name"
        sargs.pop("documentId", None)
        sargs.pop("documentName", None)

    if explicit_grounded and not raw_bid and raw_bname:
        same_as_active = bool(
            snap_book_id and snap_book_name
            and (raw_bname.lower() in snap_book_name.lower() or snap_book_name.lower() in raw_bname.lower())
        )
        if same_as_active:
            sargs["bookId"] = snap_book_id
            sargs["bookName"] = snap_book_name
        else:
            l_id = f"doc_lookup_{idx}"
            healed.append({"id": l_id, "tool": "doc.list", "args": {"keyword": raw_bname, "include_shared": True}, "disambiguate": True, "entityType": "document", "queryLabel": raw_bname})
            known_ids.add(l_id)
            _bind_doc_step(l_id)
    elif not explicit_grounded:
        mem_book = resolve_exam_book_from_memory(sargs, snap, user_message)
        if mem_book is not None:
            sargs["bookId"], sargs["bookName"] = mem_book
            sargs.pop("documentId", None)
            sargs.pop("documentName", None)
        elif snap_book_id:
            sargs["bookId"] = snap_book_id
            if snap_book_name:
                sargs["bookName"] = snap_book_name
            sargs.pop("documentId", None)
            sargs.pop("documentName", None)
        else:
            existing_doc_step = next((hs for hs in reversed(healed) if isinstance(hs, dict) and hs.get("tool") == "doc.list"), None)
            if existing_doc_step is not None:
                existing_doc_step["disambiguate"] = True
                existing_doc_step.setdefault("entityType", "document")
                l_id = str(existing_doc_step.get("id") or f"doc_lookup_{idx}")
                existing_doc_step["id"] = l_id
                _bind_doc_step(l_id)
            elif docs_avail > 0 or raw_bid or raw_bname:
                l_id = f"doc_lookup_{idx}"
                healed.append({"id": l_id, "tool": "doc.list", "args": {"keyword": "", "include_shared": True}, "disambiguate": True, "entityType": "document", "queryLabel": "Giáo trình nguồn"})
                known_ids.add(l_id)
                _bind_doc_step(l_id)
    return sargs


def _auto_heal_missing_lookup_steps(
    steps: List[Dict[str, Any]],
    initial_step_outputs: Dict[str, Any],
    user_message: str,
    snapshot: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Tự động chuẩn hóa kế hoạch Dynamic Plan trước khi thực thi:
    1) Chèn bước lookup bị thiếu nếu LLM quên lookup trước khi bind `$s1.*`
    2) Khóa nguồn sách thật cho `exam.generate`
    3) Chèn các bước chờ giao diện (`wait_for`) & chuyển bước khi ghép `exam.generate` + `exam.export`.
    """
    if not steps:
        return steps
    snap = snapshot if isinstance(snapshot, dict) else {}
    known_ids = set(initial_step_outputs.keys())
    healed: List[Dict[str, Any]] = []
    quoted_m = re.search(r"[\"“']([^\"”']{2,100})[\"”']", user_message or "")
    quoted_hint = quoted_m.group(1).strip() if quoted_m else ""

    for idx, raw_step in enumerate(steps):
        if not isinstance(raw_step, dict):
            continue
        step_copy = dict(raw_step)
        sid = str(step_copy.get("id") or f"s{idx + 1}").strip()
        tname = str(step_copy.get("tool") or "").strip()
        sargs = dict(step_copy.get("args") or {})
        try:
            blob = json.dumps(sargs, ensure_ascii=False)
        except Exception:
            blob = str(sargs)

        missing_refs: List[str] = []
        for m in re.finditer(r"\$([a-zA-Z0-9_]+)\.", blob):
            ref_id = m.group(1)
            if ref_id not in known_ids and ref_id not in missing_refs:
                missing_refs.append(ref_id)

        for ref_id in missing_refs:
            eff_tname, eff_args = tname, sargs
            if tname == "ui.openView" and isinstance(sargs.get("command"), dict):
                nc = sargs["command"]
                nc_id = str(nc.get("commandId") or nc.get("command") or "").strip()
                if nc_id:
                    eff_tname = nc_id
                    eff_args = dict(nc.get("args") or nc.get("params") or {})
            lookup_step = _build_lookup_step(ref_id, eff_tname, eff_args, quoted_hint)
            if lookup_step is not None:
                healed.append(lookup_step)
                known_ids.add(ref_id)
                if sid == ref_id:
                    sid = f"{ref_id}_exec"
                    step_copy["id"] = sid

        if tname == "exam.generate":
            step_copy["args"] = _heal_exam_generate_book(sargs, idx, healed, known_ids, user_message, snap)
        elif tname in ("qgroup.chatManage", "qgroup.setMute", "qgroup.group"):
            step_copy["args"] = _heal_qgroup_target_step(idx, tname, sargs, quoted_hint, healed, known_ids)

        healed.append(step_copy)
        known_ids.add(sid)

    return _auto_heal_exam_ui_pipeline(healed, user_message)


def _auto_heal_exam_ui_pipeline(steps: List[Dict[str, Any]], user_message: str) -> List[Dict[str, Any]]:
    """
    Tự động chèn các bước đồng bộ giao diện bất đồng bộ (`wait_for` Bước 3 / Bước 4, `approve_all`,
    `proceed_to_bank`) khi Planner ghép tuần tự `exam.generate` với `exam.reviewAction`/`exam.export`.
    """
    if not steps:
        return steps
    has_ui_gen = any(
        isinstance(s, dict)
        and s.get("tool") == "exam.generate"
        and str((s.get("args") or {}).get("mode") or "ui_workflow").strip().lower() != "blueprint"
        for s in steps
    )
    if not has_ui_gen:
        return steps

    def _is_wait_for(s: Dict[str, Any], scr: str) -> bool:
        a = s.get("args") or {}
        return s.get("tool") == "ui.openView" and str(a.get("actionType") or "").strip() == "wait_for" and str(a.get("targetScreen") or a.get("waitScreen") or "").strip().lower() == scr

    out: List[Dict[str, Any]] = []
    seen_ui_gen = seen_review_action = seen_proceed_bank = seen_wait_review = seen_wait_bank = False

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        tname, sargs = str(step.get("tool") or "").strip(), dict(step.get("args") or {})
        if tname == "exam.generate" and str(sargs.get("mode") or "ui_workflow").strip().lower() != "blueprint":
            seen_ui_gen = True
        elif _is_wait_for(step, "review"):
            seen_wait_review = True
        elif _is_wait_for(step, "bank"):
            seen_wait_bank = True
        elif tname == "exam.reviewAction" and seen_ui_gen:
            if not seen_wait_review:
                out.append(_make_wait_review_step(f"auto_wait_review_{idx}"))
                seen_wait_review = True
            seen_review_action = True
            if str(sargs.get("reviewAction") or "").strip().lower() == "proceed_to_bank":
                seen_proceed_bank = True
        elif tname == "exam.export" and seen_ui_gen:
            if not (bool(str(sargs.get("examId") or "").strip()) and not bool(sargs.get("useWorkspace"))):
                if not seen_wait_review:
                    out.append(_make_wait_review_step(f"auto_wait_review_{idx}"))
                    seen_wait_review = True
                if not seen_review_action:
                    out.append({"id": f"auto_approve_{idx}", "tool": "exam.reviewAction", "args": {"reviewAction": "approve_all"}})
                    seen_review_action = True
                if not seen_proceed_bank:
                    out.append({"id": f"auto_bank_{idx}", "tool": "exam.reviewAction", "args": {"reviewAction": "proceed_to_bank"}})
                    seen_proceed_bank = True
                fmt = _detect_export_fmt(sargs.get("format"), user_message)
                if not seen_wait_bank:
                    out.append(_make_wait_bank_step(fmt, f"auto_wait_bank_{idx}"))
                    seen_wait_bank = True
                step = {**step, "args": {**sargs, "format": fmt, "viaUi": True, "useWorkspace": True}}
        out.append(step)

    return out
