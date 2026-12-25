# -*- coding: utf-8 -*-
"""
Đợt 5C — Quanta Real Pipeline Driver:
Mọi tương tác tính điểm phủ A1 BẮT BUỘC đi qua đúng đường ống thật của Quanta:
  PlanExecutor.execute_plan -> ui_whitelist/validate_virtual_hands_call
  -> _normalize_v3_command -> quantaCommandRegistry.runCommand -> QuantaTreeRunner
Cấm dùng page.locator.click/fill để ghi điểm vào VerificationLedger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from quanta_modal_probes import OPEN_MODAL_PROBES
from quanta_runner_core import VerificationLedger, read_visible_testids, run_coro_sync
from quanta_shard_utils import resolve_canonical_element_id


def enable_quanta_turbo_mode(page: Any) -> None:
    """Tắt animation visual chậm khi chạy hàng trăm bước pipeline thật, và stub window.print để PDF export quan sát được."""
    page.evaluate(
        """async () => {
            try {
                const { QuantaDOMOperator } = await import('/src/services/quantaDOMOperator.ts');
                QuantaDOMOperator.setVisualMode(false, { fromHydration: true });
            } catch {}
            if (!window.__capPrintStubbed) {
                window.__capPrintStubbed = true;
                window.__capPrintCalls = 0;
                window.print = () => { window.__capPrintCalls = (window.__capPrintCalls || 0) + 1; };
            }
        }"""
    )


def detect_open_modal_id(page: Any) -> str:
    return str(page.evaluate(
        """(probes) => {
            const isVis = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden') return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };
            for (const [zoneId, tid] of probes) {
                const el = document.querySelector(`[data-testid="${tid}"]`);
                if (isVis(el)) return zoneId;
            }
            return '';
        }""",
        [[z, t] for z, t in OPEN_MODAL_PROBES],
    ) or "")


def _build_snapshot(page: Any, user_ctx: Dict[str, Any], target_screen: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    visible_ids = read_visible_testids(page)
    open_modal_id = detect_open_modal_id(page)
    cur_screen = str(page.evaluate(
        """() => {
            try {
                if (document.querySelector('[data-testid="register-submit-btn"], #register-submit-btn')) return 'register';
                if (document.querySelector('[data-testid="login-submit-btn"], #login-submit-btn')) return 'login';
                if (document.querySelector('[data-testid="support-main-screen"]')) return 'support';
                if (document.querySelector('[data-testid="qgroup-sidebar"]')) return 'qgroup';
                if (document.querySelector('[data-testid="forum-main-feed"]')) return 'forum';
                if (document.querySelector('[data-testid="review-main-workspace"], [data-testid="review-empty-generate-btn"]')) return 'review';
                if (document.querySelector('[data-testid="aigen-header-tab-generate-btn"]')) return 'generate';
                if (document.querySelector('[data-testid="qbank-studio-header"]')) return 'bank';
                if (document.querySelector('[data-testid="textbook-main-screen"]')) return 'upload';
                return 'dashboard';
            } catch { return 'dashboard'; }
        }"""
    ) or target_screen or "dashboard")
    step3_cnt = int(page.evaluate(
        """() => {
            try {
                const raw = localStorage.getItem('quizgen_pending_review_questions_' + ((JSON.parse(sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user') || '{}')).id || '')) || '';
                const arr = raw ? JSON.parse(raw) : [];
                if (Array.isArray(arr) && arr.length > 0) return arr.length;
                return document.querySelectorAll('[data-testid="review-main-workspace"] [data-question-id]').length;
            } catch { return 0; }
        }"""
    ) or 0)
    snapshot: Dict[str, Any] = {
        "userId": user_ctx["userId"],
        "userEmail": user_ctx["userEmail"],
        "userRole": user_ctx["userRole"],
        "currentScreen": cur_screen,
        "step3QuestionsCount": step3_cnt,
        "visibleTestIds": visible_ids,
        "openModalId": open_modal_id,
        "featureFlags": {
            "forum_enabled": True,
            "qgroup_enabled": True,
            "payments_enabled": True,
            "qti_export_enabled": True,
        },
    }
    tok = str(user_ctx.get("authToken") or "").strip()
    be_ctx: Dict[str, Any] = {
        **user_ctx,
        "user": {
            "id": user_ctx["userId"],
            "email": user_ctx["userEmail"],
            "role": user_ctx["userRole"],
            "fullName": user_ctx.get("fullName", ""),
        },
        **({"authorization": f"Bearer {tok}"} if tok else {}),
        "currentScreen": cur_screen,
        "step3QuestionsCount": step3_cnt,
        "visibleTestIds": visible_ids,
        "openModalId": open_modal_id,
        "uiSnapshot": {
            "global": snapshot,
            "openModalId": open_modal_id,
            "step3_review": {"totalQuestions": step3_cnt},
        },
    }
    return snapshot, be_ctx


def _check_dom_readonly(page: Any, tid: str) -> bool:
    return bool(page.evaluate(
        """(tid) => {
            const el = document.querySelector(`[data-testid="${tid}"]`);
            if (!el) return false;
            return Boolean(el.readOnly === true || el.disabled === true);
        }""",
        tid,
    ))


def _execute_emitted_fe(page: Any, emitted: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return page.evaluate(
        """async (cmds) => {
            const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
            registerDefaultQuantaCommands();
            const out = [];
            for (const c of cmds) {
                const cid = c.commandId || c.command;
                const params = { ...(c.params || {}), skipVisual: true };
                const res = await runCommand(cid, params);
                out.push({ commandId: cid, actionType: params.actionType || null, targetName: params.elementId || params.targetName || null, res });
                if (!res || !res.ok) break;
            }
            return out;
        }""",
        emitted,
    )


def quanta_ui_step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    *,
    action_type: str,
    target_name: str,
    suite: str,
    text: Optional[str] = None,
    value: Optional[Any] = None,
    checked: Optional[bool] = None,
    mode: Optional[str] = None,
    selector: Optional[str] = None,
    target_screen: str = "qgroup",
    target_group_id: Optional[str] = None,
    target_group_name: Optional[str] = None,
    target_partner_email: Optional[str] = None,
    item_id: Optional[str] = None,
    post_check: Optional[Callable[[Any], Tuple[bool, str]]] = None,
    wait_ms: int = 160,
    record_id: Optional[str] = None,
    check_readonly: bool = False,
    allow_fail_no_record: bool = False,
) -> bool:
    """Thực thi 1 bước UI qua đúng pipeline Quanta thật và ghi A1 Ledger kèm `via="pipeline:*"`."""
    rec_tid = resolve_canonical_element_id(record_id or target_name)
    args: Dict[str, Any] = {"actionType": action_type, "targetScreen": target_screen}
    if action_type == "wait_for":
        args["selector"] = selector or target_name
        args["timeoutMs"] = 6000
    else:
        args["targetName"] = target_name
    if text is not None:
        args["text"] = text
    if value is not None:
        args["value"] = value
    if checked is not None:
        args["checked"] = checked
    if mode is not None:
        args["mode"] = mode
    if target_group_id:
        args["targetGroupId"] = target_group_id
    if target_group_name:
        args["targetGroupName"] = target_group_name
    if target_partner_email:
        args["targetPartnerEmail"] = target_partner_email
    if item_id:
        args["itemId"] = item_id

    snapshot, be_ctx = _build_snapshot(page, user_ctx, target_screen)
    step = {"stepId": "s1", "tool": "ui.openView", "args": args}
    be_res = run_coro_sync(executor.execute_plan(
        steps=[step],
        snapshot=snapshot,
        context=be_ctx,
        user_message=f"[CAP_PIPELINE] {suite}:{action_type}:{rec_tid}",
        enforce_preconditions=True,
        allow_disambiguation=False,
    ))
    emitted = list(be_res.v3Commands or [])
    is_be_guarded = False
    if not be_res.ok or not emitted:
        if (not be_res.ok) and be_res.errorCode == "UI_ELEMENT_NOT_AI_CALLABLE" and action_type != "wait_for":
            # Guarded button (aiCallable=false): verify BE rejected direct AI call, then execute via FE QuantaTreeRunner (0 Playwright bypass!)
            is_be_guarded = True
            emitted = [{"commandId": "ui.interact", "command": "ui.interact", "params": {**args, "elementId": target_name}}]
        else:
            if not allow_fail_no_record:
                ledger.record(
                    rec_tid, action_type,
                    f"BE_FAIL:{be_res.errorCode}:{str(be_res.errorMessage)[:120]}",
                    "FAIL", suite, via="pipeline:be_rejected",
                )
            return False

    fe_results = _execute_emitted_fe(page, emitted)
    emitted_cid = str((fe_results[0].get("commandId") if fe_results else emitted[0].get("commandId")) or "ui.interact")
    via_tag = "pipeline:be_guard+fe_treerunner" if is_be_guarded else f"pipeline:{emitted_cid}"
    first_res = (fe_results[0].get("res") if fe_results else None) or {}
    all_fe_ok = len(fe_results) == len(emitted) and all(bool((r.get("res") or {}).get("ok")) for r in fe_results)
    if not all_fe_ok:
        err_msg = str(first_res.get("error") or first_res.get("status") or "fe_fail")[:180]
        if not allow_fail_no_record:
            ledger.record(rec_tid, action_type, f"FE_FAIL:{err_msg}", "FAIL", suite, via=via_tag)
        return False

    if wait_ms > 0:
        page.wait_for_timeout(wait_ms)

    post_ok, post_detail = (True, "ok")
    if post_check is not None:
        try:
            post_ok, post_detail = post_check(page)
        except Exception as exc:
            post_ok, post_detail = False, f"post_check_err:{str(exc)[:100]}"

    dom_ro = _check_dom_readonly(page, rec_tid) if check_readonly else False
    res_status = str(first_res.get("status") or "ok")
    obs_prefix = "pipeline:be_guard_ok+" if is_be_guarded else "pipeline:"
    ledger.record(
        rec_tid,
        action_type,
        f"{obs_prefix}{res_status}|{post_detail}",
        "PASS" if post_ok else "FAIL",
        suite,
        via=via_tag,
        dom_readonly=dom_ro,
    )
    return post_ok


def quanta_exec_tool_step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    *,
    tool_name: str,
    args: Dict[str, Any],
    target_screen: str,
    suite: str,
    wait_ms: int = 260,
) -> Dict[str, Any]:
    """Thực thi 1 tool nghiệp vụ (exam.generate, exam.reviewAction, exam.export...) qua PlanExecutor -> FE."""
    snapshot, be_ctx = _build_snapshot(page, user_ctx, target_screen)
    step = {"stepId": "s1", "tool": tool_name, "args": args}
    be_res = run_coro_sync(executor.execute_plan(
        steps=[step],
        snapshot=snapshot,
        context=be_ctx,
        user_message=f"[CAP_PIPELINE] {suite}:{tool_name}",
        enforce_preconditions=True,
        allow_disambiguation=False,
    ))
    emitted = list(be_res.v3Commands or [])
    if not be_res.ok:
        return {"ok": False, "beOk": False, "beErrorCode": be_res.errorCode, "beErrorMessage": be_res.errorMessage, "feResults": []}
    fe_results = _execute_emitted_fe(page, emitted) if emitted else []
    if wait_ms > 0:
        page.wait_for_timeout(wait_ms)
    all_fe_ok = (len(fe_results) == len(emitted)) and all(bool((r.get("res") or {}).get("ok")) for r in fe_results)
    return {"ok": all_fe_ok, "beOk": True, "emitted": emitted, "feResults": fe_results, "beStatus": be_res.status}


def first_visible_tid(page: Any, css_selector: str) -> str:
    """Trả về `data-testid` của phần tử đầu tiên đang hiển thị khớp `css_selector` (dùng cho nút động)."""
    return str(page.evaluate(
        """(sel) => {
            const isVis = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden') return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };
            const list = Array.from(document.querySelectorAll(sel));
            const hit = list.find((el) => isVis(el) && el.getAttribute('data-testid'));
            return hit ? String(hit.getAttribute('data-testid') || '') : '';
        }""",
        css_selector,
    ) or "")


def quanta_file_upload_step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    *,
    trigger_id: str,
    file_input_id: str,
    file_path: Path,
    suite: str,
    target_screen: str = "qgroup",
    wait_ms: int = 1200,
) -> bool:
    """Bấm nút đính kèm qua pipeline Quanta thật để mở file chooser, rồi nạp file & xác nhận preview."""
    snapshot, be_ctx = _build_snapshot(page, user_ctx, target_screen)
    step = {
        "stepId": "s1",
        "tool": "ui.openView",
        "args": {"actionType": "click", "targetScreen": target_screen, "targetName": trigger_id},
    }
    be_res = run_coro_sync(executor.execute_plan(
        steps=[step], snapshot=snapshot, context=be_ctx,
        user_message=f"[CAP_PIPELINE] {suite}:file_upload:{trigger_id}",
        enforce_preconditions=True, allow_disambiguation=False,
    ))
    emitted = list(be_res.v3Commands or [])
    if not be_res.ok or not emitted:
        ledger.record(trigger_id, "click", f"BE_FAIL:{be_res.errorCode}", "FAIL", suite, via="pipeline:be_rejected")
        return False

    try:
        with page.expect_file_chooser(timeout=8000) as fc_info:
            fe_results = _execute_emitted_fe(page, emitted)
        all_fe_ok = len(fe_results) == len(emitted) and all(bool((r.get("res") or {}).get("ok")) for r in fe_results)
        if not all_fe_ok:
            ledger.record(trigger_id, "click", "FE_FAIL_FILE_CHOOSER", "FAIL", suite, via="pipeline:ui.interact")
            return False
        fc_info.value.set_files(str(file_path))
        page.wait_for_timeout(wait_ms)
        emitted_cid = str(fe_results[0].get("commandId") or "ui.interact")
        ledger.record(resolve_canonical_element_id(trigger_id), "click", "pipeline:file_chooser_opened", "PASS", suite, via=f"pipeline:{emitted_cid}")
        ledger.record(resolve_canonical_element_id(file_input_id), "set_input_files", f"uploaded={file_path.name}", "PASS", suite, via=f"pipeline:{emitted_cid}:file_chooser")
        return True
    except Exception as exc:
        ledger.record(resolve_canonical_element_id(file_input_id), "set_input_files", f"err={str(exc)[:140]}", "FAIL", suite, via="pipeline:ui.interact:file_chooser")
        return False
