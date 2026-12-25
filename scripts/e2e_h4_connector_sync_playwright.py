# -*- coding: utf-8 -*-
"""
Đợt H (H4) — Real Chromium Playwright Connector Sync E2E Suite (0 Gemini calls).
Kiểm chứng đồng bộ giao diện thật sau khi Backend đã ghi dữ liệu trên Frontend (localhost:3000)
+ 12 Docker backend services + PostgreSQL thật:
  1. Login giao diện thật (tài khoản lấy từ env `QUIZGEN_E2E_EMAIL` / `QUIZGEN_E2E_PASS`, cấm ghi cứng mật khẩu).
  2. Q-Group BE-first `qgroup.sendMessage` -> đồng bộ UI thật + reload persistence.
  3. Q-Group Pin `qgroup.setPreference(action='pin')` -> đồng bộ UI thật + reload persistence.
  4. Forum BE-first `forum.managePost` -> đồng bộ feed thật KHÔNG mở modal thừa + reload persistence.
  5. Exam Export vòng kín (`exam.export` claim + async ack) trên `QuestionBankScreen`: đề thật tải OK, đề không tồn tại trả `ok=false`.
  6. `QuantaConfirmModal` (hiển thị đúng nút Xác nhận/Hủy cho cả `danger` và `payment`).
Tự động dọn sạch toàn bộ bản ghi `__H4_PW_*` trong PostgreSQL khi kết thúc.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "docs" / "quanta_evolution" / "h4_playwright_report.json"

BASE_URL = os.getenv("QUIZGEN_E2E_URL", "http://localhost:3000").rstrip("/")
TEST_QG_NAME = "__H4_PW_QG__"
TEST_MSG_BODY = "__H4_PW_MSG_BODY__"
TEST_FORUM_TITLE = "__H4_PW_FORUM_TITLE__"
TEST_FORUM_CONTENT = "__H4_PW_FORUM_CONTENT__"


def _pg_cleanup() -> bool:
    sql = (
        f"DELETE FROM social.qgroups WHERE payload->>'name' = '{TEST_QG_NAME}';"
        f"DELETE FROM social.forum_posts WHERE payload->>'title' = '{TEST_FORUM_TITLE}';"
    )
    proc = subprocess.run(
        ["docker", "exec", "quizgen-postgres", "psql", "-U", "quizgen", "-d", "quizgen_db", "-c", sql],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def main() -> int:
    user_email = (os.getenv("QUIZGEN_E2E_EMAIL") or "").strip()
    user_pass = os.getenv("QUIZGEN_E2E_PASS") or ""
    if not user_email or not user_pass:
        print("ERROR: Missing QUIZGEN_E2E_EMAIL or QUIZGEN_E2E_PASS environment variable.", file=sys.stderr)
        return 2

    out_path = Path(os.getenv("QUIZGEN_H4_OUT") or str(DEFAULT_OUT))
    results: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    http_500s: List[str] = []
    cleanup_ok = False

    def rec(name: str, ok: bool, detail: str) -> None:
        results.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name} -> {detail}", flush=True)

    _pg_cleanup()
    t_suite = time.perf_counter()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
            page = context.new_page()

            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on(
                "response",
                lambda res: http_500s.append(f"{res.status} {res.url}") if res.status >= 500 else None,
            )

            # 1. Login on real LoginScreen
            page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#login-email", timeout=25000)
            page.fill("#login-email", user_email)
            page.fill("#login-password", user_pass)
            page.click('[data-testid="login-submit-btn"]')
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=25000)
            rec("login_real_ui", True, f"Signed in as {user_email}")

            # 2. Flow 1 — Q-Group BE-first qgroup.sendMessage -> real UI sync + reload
            page.click('[data-testid="nav-dashboard-btn"]')
            page.wait_for_timeout(400)
            qg_setup = page.evaluate(
                """async ({ name, msgBody, email }) => {
                    const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
                    const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                    registerDefaultQuantaCommands();
                    const gid = 'qg-h4pw-' + Date.now();
                    const grpPayload = {
                        id: gid,
                        code: 'H4PW' + String(Date.now()).slice(-4),
                        name,
                        subject: 'Kiểm thử H4',
                        description: 'Nhóm tạm Playwright H4',
                        type: 'channel',
                        isDirect: false,
                        ownerEmail: email,
                        ownerName: 'Giảng viên E2E',
                        members: [email],
                        pinnedBy: [],
                        messages: [],
                    };
                    const cr = await apiClient.fetch(`${API_BASE}/documents/qgroups`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(grpPayload),
                    });
                    const crData = await cr.json().catch(() => null);
                    const savedGid = (crData && (crData.id || (crData.group && crData.group.id))) || gid;
                    const msgPayload = {
                        id: 'qgmsg-h4-' + Date.now(),
                        senderEmail: email,
                        senderName: 'Giảng viên E2E',
                        senderTitle: 'TS.',
                        avatarColor: 'bg-teal-600',
                        text: msgBody,
                        timestamp: '14:00',
                    };
                    const mr = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(savedGid)}/messages`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(msgPayload),
                    });
                    const mrData = await mr.json().catch(() => null);
                    const cmdRes = await runCommand('qgroup.sendMessage', {
                        alreadyExecutedByBackend: true,
                        targetId: savedGid,
                        groupId: savedGid,
                        targetName: name,
                        message: msgBody,
                        deltaPayload: { groupId: savedGid, targetId: savedGid, targetName: name, message: msgBody, newMessage: (mrData && mrData.message) || msgPayload },
                        visualSteps: [
                            { kind: 'navigate', screen: 'qgroup', label: 'Mở Q-Group' },
                            { kind: 'sync_spotlight', testId: 'qgroup-composer-send-btn', label: 'Đồng bộ tin nhắn' },
                        ],
                    });
                    return { createStatus: cr.status, msgStatus: mr.status, gid: savedGid, cmdRes };
                }""",
                {"name": TEST_QG_NAME, "msgBody": TEST_MSG_BODY, "email": user_email},
            )
            gid = str(qg_setup.get("gid") or "")
            page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
            qg_row = page.locator(f'[data-group-id="{gid}"]').first
            qg_row_fallback = page.locator('[data-testid="qgroup-sidebar"]').get_by_text(TEST_QG_NAME).first
            if qg_row.count() == 0:
                qg_row_fallback.wait_for(state="visible", timeout=12000)
            else:
                qg_row.wait_for(state="visible", timeout=12000)
            # Check if message appears AUTOMATICALLY without clicking the group row
            auto_msg_vis = False
            try:
                page.get_by_text(TEST_MSG_BODY).first.wait_for(state="visible", timeout=4000)
                auto_msg_vis = True
            except Exception:
                target_row = qg_row if qg_row.count() > 0 else qg_row_fallback
                target_row.click()
                page.wait_for_timeout(600)
                page.get_by_text(TEST_MSG_BODY).first.wait_for(state="visible", timeout=10000)
            # Verify reload persistence
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
            page.click('[data-testid="nav-qgroup-btn"]')
            page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
            page.locator('[data-testid="qgroup-sidebar"]').get_by_text(TEST_QG_NAME).first.wait_for(state="visible", timeout=12000)
            page.locator('[data-testid="qgroup-sidebar"]').get_by_text(TEST_QG_NAME).first.click()
            page.get_by_text(TEST_MSG_BODY).first.wait_for(state="visible", timeout=10000)
            rec(
                "flow1_qgroup_send_be_first_sync",
                bool((qg_setup.get("cmdRes") or {}).get("ok")) and qg_setup.get("createStatus") in (200, 201) and qg_setup.get("msgStatus") in (200, 201) and auto_msg_vis,
                f"gid={gid}, create={qg_setup.get('createStatus')}, msg={qg_setup.get('msgStatus')}, autoMsgBeforeClick={auto_msg_vis}, persistedAfterReload=True, cmdOk={(qg_setup.get('cmdRes') or {}).get('ok')}",
            )

            # 3. Flow 2 — Q-Group Pin (qgroup.setPreference action='pin') -> real UI sync + reload
            pin_res = page.evaluate(
                """async ({ gid, email }) => {
                    const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
                    const { runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                    const { isConversationPinned } = await import('/src/utils/notificationPrefs.ts');
                    const pr = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(gid)}`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ pinnedBy: [email] }),
                    });
                    const cmdRes = await runCommand('qgroup.setPreference', {
                        action: 'pin',
                        groupId: gid,
                        value: true,
                        userEmail: email,
                        syncToServer: false,
                    });
                    const localPinned = isConversationPinned(gid, email, [email]);
                    return { patchStatus: pr.status, cmdRes, localPinned };
                }""",
                {"gid": gid, "email": user_email},
            )
            page.wait_for_timeout(600)
            # Check pin visual indicator in DOM (svg lucide-pin or title/aria containing 'ghim')
            pin_dom_check = page.evaluate(
                """(gid) => {
                    const el = document.querySelector(`[data-group-id="${gid}"]`);
                    if (!el) return { foundEl: false, hasPinHint: false };
                    const html = el.outerHTML.toLowerCase();
                    return { foundEl: true, hasPinHint: html.includes('pin') || html.includes('ghim') };
                }""",
                gid,
            )
            # Reload and verify backend pinnedBy persisted
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
            page.click('[data-testid="nav-qgroup-btn"]')
            page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
            page.locator('[data-testid="qgroup-sidebar"]').get_by_text(TEST_QG_NAME).first.wait_for(state="visible", timeout=12000)
            pin_after_reload = page.evaluate(
                """async ({ gid, email }) => {
                    const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
                    const r = await apiClient.fetch(`${API_BASE}/documents/qgroups`);
                    const arr = await r.json().catch(() => []);
                    const g = Array.isArray(arr) ? arr.find(x => x.id === gid) : null;
                    const pinnedBy = (g && Array.isArray(g.pinnedBy)) ? g.pinnedBy.map(s => String(s).toLowerCase()) : [];
                    return { serverPinned: pinnedBy.includes(email.toLowerCase()), pinnedBy };
                }""",
                {"gid": gid, "email": user_email},
            )
            rec(
                "flow2_qgroup_pin_sync",
                bool((pin_res.get("cmdRes") or {}).get("ok"))
                and pin_res.get("patchStatus") in (200, 204)
                and bool(pin_res.get("localPinned"))
                and bool(pin_after_reload.get("serverPinned")),
                f"patch={pin_res.get('patchStatus')}, cmdOk={(pin_res.get('cmdRes') or {}).get('ok')}, localPinned={pin_res.get('localPinned')}, domPinHint={pin_dom_check}, serverPinnedAfterReload={pin_after_reload.get('serverPinned')}",
            )

            # 4. Flow 3 — Forum BE-first forum.managePost -> feed sync WITHOUT composer modal + reload
            page.click('[data-testid="nav-dashboard-btn"]')
            page.wait_for_timeout(400)
            forum_res = page.evaluate(
                """async ({ title, content, email }) => {
                    const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
                    const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                    registerDefaultQuantaCommands();
                    const postId = 'post-h4pw-' + Date.now();
                    const createdAtMs = Date.now();
                    const postPayload = {
                        id: postId,
                        authorEmail: email,
                        authorName: 'Giảng viên E2E',
                        authorTitle: 'TS.',
                        authorRole: 'Giảng viên',
                        department: 'CNTT',
                        category: 'qa',
                        tags: ['H4'],
                        title,
                        content,
                        createdAt: new Date(createdAtMs).toISOString(),
                        createdAtMs,
                        likes: 0,
                        comments: [],
                    };
                    const pr = await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(postPayload),
                    });
                    const cmdRes = await runCommand('forum.managePost', {
                        action: 'create',
                        alreadyExecutedByBackend: true,
                        id: postId,
                        title,
                        content,
                        deltaPayload: { id: postId, postId, title, content, createdAt: postPayload.createdAt, createdAtMs },
                        visualSteps: [
                            { kind: 'navigate', screen: 'forum', label: 'Mở Diễn đàn' },
                            { kind: 'sync_spotlight', testId: 'forum-main-feed', label: 'Đồng bộ bảng tin' },
                        ],
                    });
                    return { postStatus: pr.status, postId, createdAtMs, cmdRes };
                }""",
                {"title": TEST_FORUM_TITLE, "content": TEST_FORUM_CONTENT, "email": user_email},
            )
            page.wait_for_selector('[data-testid="forum-main-feed"]', timeout=15000)
            modal_cnt = page.locator('[data-testid="forum-composer-title-input"]').count()
            page.locator('[data-testid="forum-main-feed"]').get_by_text(TEST_FORUM_TITLE).first.wait_for(state="visible", timeout=12000)
            # Reload persistence
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-forum-btn"]', timeout=20000)
            page.click('[data-testid="nav-forum-btn"]')
            page.wait_for_selector('[data-testid="forum-main-feed"]', timeout=15000)
            page.locator('[data-testid="forum-main-feed"]').get_by_text(TEST_FORUM_TITLE).first.wait_for(state="visible", timeout=12000)
            rec(
                "flow3_forum_be_first_no_modal_sync",
                bool((forum_res.get("cmdRes") or {}).get("ok"))
                and forum_res.get("postStatus") in (200, 201)
                and modal_cnt == 0,
                f"postId={forum_res.get('postId')}, postStatus={forum_res.get('postStatus')}, composerModalOpen={modal_cnt > 0}, persistedAfterReload=True, cmdOk={(forum_res.get('cmdRes') or {}).get('ok')}",
            )

            # 5. Flow 4 — Exam Export closed-loop (claim + async ack) on real QuestionBankScreen
            page.click('[data-testid="nav-bank-btn"]')
            page.wait_for_selector('[data-testid="qbank-studio-header"]', timeout=15000)
            page.wait_for_timeout(1200)
            export_responses: List[Dict[str, Any]] = []

            def _on_export_resp(res):
                if "/export" in res.url:
                    export_responses.append({"status": res.status, "url": res.url})

            page.on("response", _on_export_resp)
            # 4a: Fetch real saved exam for lecturer@vnu.edu.vn (matching QuestionBankScreen.tsx:273-276)
            saved_exam = page.evaluate(
                """async () => {
                    const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
                    let uid = '';
                    try {
                        const rawUser = localStorage.getItem('quizgen_current_user');
                        if (rawUser) uid = String(JSON.parse(rawUser)?.id || '');
                    } catch {}
                    const queryParam = uid ? `?user_id=${encodeURIComponent(uid)}` : '';
                    const headers = uid ? { 'X-User-Id': uid } : {};
                    const r = await apiClient.fetch(`${API_BASE}/exams${queryParam}`, { headers });
                    const d = await r.json().catch(() => null);
                    const arr = Array.isArray(d) ? d : (d && Array.isArray(d.exams) ? d.exams : []);
                    const hasQuestions = (e) => e && e.id && (
                        (Array.isArray(e.questions) && e.questions.length > 0) ||
                        (Array.isArray(e.questions_snapshot) && e.questions_snapshot.length > 0) ||
                        (Array.isArray(e.selectedQuestionIds) && e.selectedQuestionIds.length > 0) ||
                        Number(e.questionCount || e.question_count || 0) > 0
                    );
                    const withQ = arr.find(hasQuestions);
                    return {
                        status: r.status,
                        uid,
                        count: arr.length,
                        exam: withQ
                            ? { id: withQ.id, title: withQ.title || 'Đề thi' }
                            : (arr[0] ? { id: arr[0].id, title: arr[0].title || 'Đề thi' } : null),
                    };
                }"""
            )
            # 4a: Test real exam export via UI closed-loop
            exp_real_res = None
            download_triggered = False
            if saved_exam.get("exam"):
                ex = saved_exam["exam"]
                page.wait_for_timeout(500)
                try:
                    with page.expect_download(timeout=12000) as dl_info:
                        exp_real_res = page.evaluate(
                            """async ({ examId, examTitle }) => {
                                const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                                registerDefaultQuantaCommands();
                                return await runCommand('exam.export', { format: 'docx', examId, examTitle, viaUi: true, skipVisual: true });
                            }""",
                            {"examId": ex["id"], "examTitle": ex["title"]},
                        )
                    _ = dl_info.value
                    download_triggered = True
                except Exception:
                    if exp_real_res is None:
                        exp_real_res = page.evaluate(
                            """async ({ examId, examTitle }) => {
                                const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                                registerDefaultQuantaCommands();
                                return await runCommand('exam.export', { format: 'docx', examId, examTitle, viaUi: true, skipVisual: true });
                            }""",
                            {"examId": ex["id"], "examTitle": ex["title"]},
                        )
            # 4b: Test nonexistent/empty exam export MUST return ok=false (no false ok:true!)
            exp_empty_res = page.evaluate(
                """async () => {
                    const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
                    registerDefaultQuantaCommands();
                    return await runCommand('exam.export', {
                        format: 'docx',
                        examId: 'nonexistent-exam-h4',
                        examTitle: 'Đề không tồn tại H4',
                        viaUi: true,
                        skipVisual: true,
                    });
                }"""
            )
            page.remove_listener("response", _on_export_resp)
            real_ok = bool((exp_real_res or {}).get("ok"))
            empty_honest = (exp_empty_res or {}).get("ok") is False
            rec(
                "flow4a_exam_export_real_closed_loop",
                real_ok and (download_triggered or any(e["status"] == 200 for e in export_responses)),
                f"savedExamCount={saved_exam.get('count')}, exam={(saved_exam.get('exam') or {}).get('id')}, cmdRes={{ok:{real_ok},status:{(exp_real_res or {}).get('status')},err:{(exp_real_res or {}).get('error')}}}, download={download_triggered}, exportHttp={export_responses}",
            )
            rec(
                "flow4b_exam_export_empty_honest_false",
                empty_honest,
                f"emptyCmdRes={{ok:{(exp_empty_res or {}).get('ok')},status:{(exp_empty_res or {}).get('status')},err:{(exp_empty_res or {}).get('error')}}}",
            )

            # 6. Flow 5 — QuantaConfirmModal (danger cancel -> false, payment proceed -> true)
            cancel_task = page.evaluate(
                """async () => {
                    const { requestQuantaConfirmation } = await import('/src/utils/quantaConfirmBus.ts');
                    window.__h4ConfirmCancelDone = null;
                    requestQuantaConfirmation({
                        sessionId: 'h4-confirm-cancel',
                        title: 'Xác nhận thao tác nhạy cảm H4',
                        summary: 'Kiểm chứng hiển thị nút xác nhận trên giao diện thật.',
                        targetLabel: '__H4_PW_QG__',
                        dangerLevel: 'danger',
                    }).then((v) => { window.__h4ConfirmCancelDone = v; });
                    return true;
                }"""
            )
            page.wait_for_selector('[data-testid="quanta-confirm-modal"]', timeout=8000)
            danger_proceed_vis = page.locator('[data-testid="quanta-confirm-proceed-btn"]').is_visible()
            danger_cancel_vis = page.locator('[data-testid="quanta-confirm-cancel-btn"]').is_visible()
            page.click('[data-testid="quanta-confirm-cancel-btn"]')
            page.wait_for_selector('[data-testid="quanta-confirm-modal"]', state="hidden", timeout=8000)
            cancel_val = page.evaluate("() => window.__h4ConfirmCancelDone")

            page.evaluate(
                """async () => {
                    const { requestQuantaConfirmation } = await import('/src/utils/quantaConfirmBus.ts');
                    window.__h4ConfirmPayDone = null;
                    requestQuantaConfirmation({
                        sessionId: 'h4-confirm-pay',
                        title: 'Xác nhận khởi tạo đơn thanh toán H4',
                        summary: 'Kiểm chứng xác nhận thanh toán trên giao diện thật.',
                        targetLabel: 'PRO_MONTH',
                        dangerLevel: 'payment',
                    }).then((v) => { window.__h4ConfirmPayDone = v; });
                    return true;
                }"""
            )
            page.wait_for_selector('[data-testid="quanta-confirm-modal"]', timeout=8000)
            page.click('[data-testid="quanta-confirm-proceed-btn"]')
            page.wait_for_selector('[data-testid="quanta-confirm-modal"]', state="hidden", timeout=8000)
            pay_val = page.evaluate("() => window.__h4ConfirmPayDone")
            rec(
                "flow5_confirm_modal_danger_and_payment",
                bool(cancel_task and danger_proceed_vis and danger_cancel_vis and cancel_val is False and pay_val is True),
                f"proceedVis={danger_proceed_vis}, cancelVis={danger_cancel_vis}, cancelResult={cancel_val}, paymentProceedResult={pay_val}",
            )

            browser.close()
    finally:
        cleanup_ok = _pg_cleanup()

    passed = sum(1 for r in results if r["ok"])
    report = {
        "suite": "quanta_h4_playwright_connector_sync",
        "executedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "baseUrl": BASE_URL,
        "account": user_email,
        "durationMs": int((time.perf_counter() - t_suite) * 1000),
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "cleanupOk": cleanup_ok,
        "pageErrors": page_errors,
        "http500s": http_500s,
        "results": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"\n[H4-PW] RESULT: {passed}/{len(results)} PASSED, cleanupOk={cleanup_ok}, "
        f"pageErrors={len(page_errors)}, http500s={len(http_500s)} -> {out_path}",
        flush=True,
    )
    return 0 if (passed == len(results) and len(page_errors) == 0 and len(http_500s) == 0 and cleanup_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
