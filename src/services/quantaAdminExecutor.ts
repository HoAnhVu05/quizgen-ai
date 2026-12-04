/**
 * [SCRUM-210] Quanta Admin Virtual Hands Driver & Executor
 * Thiết kế giống hệt Quanta bên Giảng viên (`QuantaWorkflowRegistry` + `QuantaDirectExecutor` + `QuantaDOMOperator`):
 * - Nhận action chuẩn `{ type: 'virtual_hands', data: { targetScreen, intentSummary, actionType, targetName, payload } }`.
 * - Khi Bàn tay ảo BẬT (`QuantaDOMOperator.isVisualMode()`): Trượt cuộn, viền sáng Spotlight (`#00c49f`), mở Modal, chọn Card, gõ phím & bấm nút THẬT trên DOM!
 * - Khi Bàn tay ảo TẮT (Tốc hành): Thực thi thẳng qua API Admin trong tích tắc.
 * - Đồng bộ 2 chiều qua `quanta:admin-workflow-update` lên Thẻ Song Hành `workflow_live` của `QuantaMarkdownRenderer`.
 */

import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { broadcastSystemConfig, getCachedSystemConfig } from '../utils/systemConfig';

export interface WorkflowLiveStep {
  index: number;
  label: string;
  status: 'pending' | 'running' | 'done' | 'failed';
}

export interface AdminExecCallbacks {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

function getCurrentAdminInfo(): { id: string; email: string; fullName: string } {
  try {
    const raw = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
    if (raw) {
      const u = JSON.parse(raw);
      return {
        id: u.id || 'usr-adm-quizgen',
        email: u.email || 'quizgen.ai.team@gmail.com',
        fullName: u.fullName || 'Quản trị viên',
      };
    }
  } catch {}
  return { id: 'usr-adm-quizgen', email: 'quizgen.ai.team@gmail.com', fullName: 'Quản trị viên' };
}

function emitWorkflowProgress(workflowName: string, steps: WorkflowLiveStep[]): void {
  const running = steps.find((s) => s.status === 'running');
  const allDone = steps.length > 0 && steps.every((s) => s.status === 'done');
  const anyFailed = steps.some((s) => s.status === 'failed');
  const completedCount = steps.filter((s) => s.status === 'done').length;
  const status = allDone ? 'completed' : anyFailed ? 'failed' : 'running';

  window.dispatchEvent(
    new CustomEvent('quanta:admin-workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription: running ? running.label : allDone ? 'Đã hoàn tất toàn bộ các bước!' : 'Đang xử lý...',
        status,
        steps: steps.map((s) => ({ ...s })),
      },
    })
  );
}

const delay = (ms: number) => new Promise((r) => setTimeout(r, QuantaDOMOperator.isVisualMode() ? ms : 30));

async function switchAdminTabAndWait(tab: string): Promise<void> {
  await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab } });
  await delay(280);
}

async function resolveUser(identifier: string): Promise<any | null> {
  const clean = (identifier || '').trim().toLowerCase();
  if (!clean) return null;
  const res = await apiClient.fetch(`${API_BASE}/admin/users`);
  if (!res.ok) return null;
  const list: any[] = await res.json();
  return (
    list.find(
      (u) => String(u.id || '').toLowerCase() === clean || String(u.email || '').toLowerCase() === clean
    ) ||
    list.find(
      (u) =>
        String(u.email || '').toLowerCase().includes(clean) ||
        String(u.fullName || '').toLowerCase().includes(clean)
    ) ||
    null
  );
}

async function findUserRowInUsersTab(email: string): Promise<HTMLElement | null> {
  const cleanEmail = email.trim().toLowerCase();
  let row = document.querySelector<HTMLElement>(`tr[data-user-email="${cleanEmail}"]`);
  if (row && QuantaDOMOperator.isVisible(row)) return row;

  const searchInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-users-search-input"]', {
    timeoutMs: 2500,
    preferModal: false,
  });
  if (searchInput && (searchInput instanceof HTMLInputElement || searchInput instanceof HTMLTextAreaElement)) {
    await QuantaDOMOperator.humanType(searchInput, cleanEmail, { mode: 'replace' });
    await delay(250);
    row = document.querySelector<HTMLElement>(`tr[data-user-email="${cleanEmail}"]`);
    if (row && QuantaDOMOperator.isVisible(row)) return row;
  }
  return null;
}

function mapDurationKey(days: number): '7d' | '30d' | '90d' | '365d' | 'permanent' {
  if (days === 0) return 'permanent';
  if (days <= 10) return '7d';
  if (days <= 45) return '30d';
  if (days <= 120) return '90d';
  return '365d';
}

async function runGrantPlanWorkflow(
  data: any,
  callbacks?: AdminExecCallbacks
): Promise<boolean> {
  const p = data.payload || {};
  const visual = QuantaDOMOperator.isVisualMode();
  const hint = String(p.userEmail || p.userIdOrEmail || data.targetName || '').trim();
  const target = await resolveUser(hint);
  if (!target) {
    callbacks?.onShowToast?.('warning', 'Không tìm thấy tài khoản', `Không có tài khoản khớp "${hint}" trong auth.db.`);
    return false;
  }

  const tier = String(p.planTier || 'PRO_MONTH').toUpperCase();
  const days = Number(p.durationDays ?? (tier === 'PRO_YEAR' ? 365 : 30));
  const durKey = mapDurationKey(days);
  const title = `Bàn tay ảo Admin: Cấp gói ${tier} cho ${target.email}`;

  const steps: WorkflowLiveStep[] = visual
    ? [
        { index: 1, label: 'Mở tab Người dùng & Phân quyền', status: 'running' },
        { index: 2, label: `Trỏ tới "${target.email}" và bấm nút Cấp gói`, status: 'pending' },
        { index: 3, label: `Chọn gói ${tier} (${durKey === 'permanent' ? 'Vĩnh viễn' : `${days} ngày`})`, status: 'pending' },
        { index: 4, label: 'Bấm Xác Nhận Cấp Gói & đồng bộ CSDL', status: 'pending' },
      ]
    : [
        { index: 1, label: `Cấp trực tiếp gói ${tier} (${days} ngày) cho ${target.email}`, status: 'running' },
      ];
  emitWorkflowProgress(title, steps);

  if (!visual) {
    const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/grant-plan`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        plan_tier: tier,
        duration_days: days,
        actor_email: getCurrentAdminInfo().email,
      }),
    });
    if (!res.ok) {
      steps[0].status = 'failed';
      emitWorkflowProgress(title, steps);
      return false;
    }
    await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
    steps[0].status = 'done';
    emitWorkflowProgress(title, steps);
    callbacks?.onShowToast?.('success', 'Quanta đã cấp gói cước', `${target.email} → ${tier}`);
    return true;
  }

  // VISUAL MODE: Thao tác từng bước thật trên DOM như Admin bấm chuột
  await switchAdminTabAndWait('users');
  steps[0].status = 'done';
  steps[1].status = 'running';
  emitWorkflowProgress(title, steps);

  const row = await findUserRowInUsersTab(target.email);
  const grantBtn = row?.querySelector<HTMLElement>('[data-testid="admin-user-grant-plan-btn"]') || null;
  if (!row || !grantBtn) {
    steps[1].status = 'failed';
    emitWorkflowProgress(title, steps);
    return false;
  }

  row.scrollIntoView({ behavior: 'smooth', block: 'center' });
  await QuantaDOMOperator.highlight(row, 260);
  await QuantaDOMOperator.click(grantBtn);
  steps[1].status = 'done';
  steps[2].status = 'running';
  emitWorkflowProgress(title, steps);

  const modal = await QuantaDOMOperator.waitForElement('[data-testid="admin-grant-plan-modal"]', { timeoutMs: 3500 });
  const tierCard = await QuantaDOMOperator.waitForElement(`[data-testid="admin-grant-plan-tier-${tier}-card"]`, {
    timeoutMs: 2500,
    scopeRoot: modal || undefined,
  });
  if (tierCard) await QuantaDOMOperator.click(tierCard);
  await delay(180);

  const durBtn = await QuantaDOMOperator.waitForElement(`[data-testid="admin-grant-plan-dur-${durKey}-btn"]`, {
    timeoutMs: 2000,
    scopeRoot: modal || undefined,
  });
  if (durBtn) await QuantaDOMOperator.click(durBtn);
  await delay(180);

  steps[2].status = 'done';
  steps[3].status = 'running';
  emitWorkflowProgress(title, steps);

  const submitBtn = await QuantaDOMOperator.waitForElement('[data-testid="admin-grant-plan-submit-btn"]', {
    timeoutMs: 2500,
    scopeRoot: modal || undefined,
  });
  if (!submitBtn) {
    steps[3].status = 'failed';
    emitWorkflowProgress(title, steps);
    return false;
  }
  await QuantaDOMOperator.click(submitBtn);
  await delay(350);
  steps[3].status = 'done';
  emitWorkflowProgress(title, steps);
  return true;
}

async function runLockUserWorkflow(data: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
  const p = data.payload || {};
  const visual = QuantaDOMOperator.isVisualMode();
  const hint = String(p.userEmail || p.userIdOrEmail || data.targetName || '').trim();
  const target = await resolveUser(hint);
  if (!target) {
    callbacks?.onShowToast?.('warning', 'Không tìm thấy tài khoản', `Không tìm thấy "${hint}".`);
    return false;
  }
  const lockType = p.lockType === 'permanent' ? 'permanent' : 'temporary';
  const mins = Math.max(5, Number(p.durationMinutes || 60));
  const reasonText = String(p.reason || 'Quanta Admin thực thi lệnh khóa tài khoản');
  const title = `Bàn tay ảo Admin: Khóa tài khoản ${target.email}`;

  const steps: WorkflowLiveStep[] = visual
    ? [
        { index: 1, label: 'Mở tab Người dùng & Phân quyền', status: 'running' },
        { index: 2, label: `Trỏ tới "${target.email}" và mở hộp thoại Khóa`, status: 'pending' },
        { index: 3, label: `Chọn hình thức & điền lý do "${reasonText}"`, status: 'pending' },
        { index: 4, label: 'Bấm Xác Nhận Khóa Tài Khoản', status: 'pending' },
      ]
    : [{ index: 1, label: `Khóa tài khoản ${target.email}`, status: 'running' }];
  emitWorkflowProgress(title, steps);

  if (!visual) {
    const lockedUntil =
      lockType === 'temporary'
        ? new Date(Date.now() + mins * 60_000).toISOString().replace('T', ' ').slice(0, 19)
        : null;
    const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/lock`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lock_type: lockType, lock_reason: reasonText, locked_until: lockedUntil }),
    });
    if (!res.ok) {
      steps[0].status = 'failed';
      emitWorkflowProgress(title, steps);
      return false;
    }
    await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
    steps[0].status = 'done';
    emitWorkflowProgress(title, steps);
    return true;
  }

  await switchAdminTabAndWait('users');
  steps[0].status = 'done';
  steps[1].status = 'running';
  emitWorkflowProgress(title, steps);

  const row = await findUserRowInUsersTab(target.email);
  const lockBtn = row?.querySelector<HTMLElement>('[data-testid="admin-user-lock-btn"]') || null;
  if (!row || !lockBtn) {
    steps[1].status = 'failed';
    emitWorkflowProgress(title, steps);
    return false;
  }
  await QuantaDOMOperator.click(lockBtn);
  steps[1].status = 'done';
  steps[2].status = 'running';
  emitWorkflowProgress(title, steps);

  const modal = await QuantaDOMOperator.waitForElement('[data-testid="admin-lock-user-modal"]', { timeoutMs: 3000 });
  const typeBtn = await QuantaDOMOperator.waitForElement(
    `[data-testid="admin-lock-type-${lockType}-btn"]`,
    { timeoutMs: 2000, scopeRoot: modal || undefined }
  );
  if (typeBtn) await QuantaDOMOperator.click(typeBtn);

  if (lockType === 'temporary') {
    const untilInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-lock-until-input"]', {
      timeoutMs: 2000,
      scopeRoot: modal || undefined,
    });
    if (untilInput && untilInput instanceof HTMLInputElement) {
      const localDt = new Date(Date.now() + mins * 60_000 - new Date().getTimezoneOffset() * 60_000)
        .toISOString()
        .slice(0, 16);
      await QuantaDOMOperator.type(untilInput, localDt);
    }
  }

  const reasonInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-lock-reason-input"]', {
    timeoutMs: 2000,
    scopeRoot: modal || undefined,
  });
  if (reasonInput && reasonInput instanceof HTMLTextAreaElement) {
    await QuantaDOMOperator.humanType(reasonInput, reasonText, { mode: 'replace' });
  }

  steps[2].status = 'done';
  steps[3].status = 'running';
  emitWorkflowProgress(title, steps);

  const submitBtn = await QuantaDOMOperator.waitForElement('[data-testid="admin-lock-submit-btn"]', {
    timeoutMs: 2000,
    scopeRoot: modal || undefined,
  });
  if (!submitBtn) {
    steps[3].status = 'failed';
    emitWorkflowProgress(title, steps);
    return false;
  }
  await QuantaDOMOperator.click(submitBtn);
  steps[3].status = 'done';
  emitWorkflowProgress(title, steps);
  return true;
}

async function runResolveTicketWorkflow(data: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
  const p = data.payload || {};
  const admin = getCurrentAdminInfo();
  const visual = QuantaDOMOperator.isVisualMode();
  const headers = {
    'Content-Type': 'application/json',
    'x-user-role': 'ADMIN',
    'x-user-email': admin.email,
    'x-user-id': admin.id,
  };

  const tRes = await apiClient.fetch(`${API_BASE}/support/tickets`, { headers });
  if (!tRes.ok) {
    callbacks?.onShowToast?.('error', 'Không tải được phiếu hỗ trợ', `HTTP ${tRes.status}`);
    return false;
  }
  const rawData = await tRes.json();
  const tickets: any[] = Array.isArray(rawData) ? rawData : (rawData?.tickets || []);

  const rawKey = String(p.ticketId || p.ticketCode || p.ticketIdOrCode || data.targetName || '')
    .trim()
    .replace(/^#/, '')
    .toLowerCase();

  const tk =
    !rawKey || rawKey === 'latest'
      ? tickets.find((t) => t.status === 'OPEN' || t.status === 'IN_PROGRESS') || tickets[0]
      : tickets.find((t) => {
          const id = String(t.id || '').toLowerCase();
          const code = String(t.ticket_code || '').toLowerCase();
          const email = String(t.user_email || '').toLowerCase();
          const subj = String(t.subject || t.title || '').toLowerCase();
          return (
            id === rawKey ||
            id.startsWith(rawKey) ||
            code === rawKey ||
            email === rawKey ||
            email.includes(rawKey) ||
            subj.includes(rawKey)
          );
        });

  if (!tk) {
    callbacks?.onShowToast?.('warning', 'Không tìm thấy phiếu hỗ trợ', `Không có phiếu nào khớp "${rawKey || 'mới nhất'}".`);
    return false;
  }

  const replyText = String(p.replyMessage || p.reply || p.message || p.content || '').trim();
  const requestedStatus = p.status ? String(p.status).toUpperCase() : '';
  const targetStatus = requestedStatus || (!replyText ? 'RESOLVED' : tk.status === 'OPEN' ? 'IN_PROGRESS' : '');
  const needsReopenBeforeReply = Boolean(replyText && ['CLOSED', 'CANCELLED'].includes(String(tk.status || '').toUpperCase()));
  const shortCode = `#${tk.ticket_code || String(tk.id || '').slice(0, 8)}`;
  const title = `Kế hoạch A–Z: Xử lý phiếu ${shortCode}`;

  const steps: WorkflowLiveStep[] = visual
    ? [
        { index: 1, label: 'Mở tab Hỗ trợ Kỹ thuật (Helpdesk)', status: 'running' },
        { index: 2, label: `Chọn & đọc hồ sơ phiếu ${shortCode} (${tk.user_email || ''})`, status: 'pending' },
        ...(replyText ? [{ index: 3, label: 'Nhập nội dung phản hồi vai trò Admin & bấm Gửi', status: 'pending' as const }] : []),
        ...(targetStatus && targetStatus !== tk.status
          ? [{ index: replyText ? 4 : 3, label: `Đổi trạng thái phiếu -> ${targetStatus} & lưu`, status: 'pending' as const }]
          : []),
      ]
    : [{ index: 1, label: `${replyText ? 'Gửi phản hồi & xử lý' : 'Cập nhật'} phiếu ${shortCode}`, status: 'running' }];

  emitWorkflowProgress(title, steps);

  if (!visual) {
    if (needsReopenBeforeReply) {
      await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/status`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({ status: 'IN_PROGRESS', note: `Mở lại tạm thời để Admin Quanta phản hồi` }),
      });
    }
    if (replyText) {
      const mRes = await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/messages`, {
        method: 'POST',
        headers,
        body: JSON.stringify({
          sender_role: 'ADMIN',
          sender_name: admin.fullName || 'Chuyên viên Hỗ trợ Kỹ thuật QuizGen AI',
          content: replyText,
          message_body: replyText,
        }),
      });
      if (!mRes.ok) {
        steps[0].status = 'failed';
        emitWorkflowProgress(title, steps);
        callbacks?.onShowToast?.('error', 'Gửi phản hồi thất bại', `HTTP ${mRes.status}`);
        return false;
      }
    }
    if (targetStatus && (targetStatus !== tk.status || needsReopenBeforeReply)) {
      const sRes = await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/status`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({ status: targetStatus, note: `Cập nhật bởi Quanta Admin (${admin.fullName})` }),
      });
      if (!sRes.ok) {
        steps[0].status = 'failed';
        emitWorkflowProgress(title, steps);
        return false;
      }
    }
    await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
    steps[0].status = 'done';
    emitWorkflowProgress(title, steps);
    callbacks?.onShowToast?.('success', `Đã xử lý ${shortCode}`, replyText ? 'Đã gửi phản hồi tới giảng viên.' : `Đã chuyển sang ${targetStatus}.`);
    return true;
  }

  // Chế độ Bàn tay ảo trực quan trên DOM Helpdesk thật
  if (needsReopenBeforeReply) {
    await apiClient.fetch(`${API_BASE}/support/tickets/${tk.id}/status`, {
      method: 'PATCH',
      headers,
      body: JSON.stringify({ status: 'IN_PROGRESS', note: `Mở lại tạm thời để Admin Quanta phản hồi` }),
    });
  }
  await switchAdminTabAndWait('support');
  steps[0].status = 'done';
  steps[1].status = 'running';
  emitWorkflowProgress(title, steps);

  let ticketBtn = document.querySelector<HTMLElement>(`[data-ticket-id="${tk.id}"]`);
  if (!ticketBtn || !QuantaDOMOperator.isVisible(ticketBtn)) {
    const searchInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-search-input"]', {
      timeoutMs: 2500,
      preferModal: false,
    });
    if (searchInput && searchInput instanceof HTMLInputElement) {
      await QuantaDOMOperator.humanType(searchInput, String(tk.user_email || tk.id.slice(0, 8)), { mode: 'replace' });
      await delay(250);
      ticketBtn = document.querySelector<HTMLElement>(`[data-ticket-id="${tk.id}"]`);
    }
  }

  if (!ticketBtn) {
    steps[1].status = 'failed';
    emitWorkflowProgress(title, steps);
    return false;
  }
  await QuantaDOMOperator.click(ticketBtn);
  await delay(380);

  let nextIdx = 2;
  steps[1].status = 'done';
  if (steps[nextIdx]) steps[nextIdx].status = 'running';
  emitWorkflowProgress(title, steps);

  if (replyText) {
    const replyInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-reply-input"]', {
      timeoutMs: 3000,
      preferModal: false,
    });
    if (!replyInput || !(replyInput instanceof HTMLTextAreaElement)) {
      steps[nextIdx].status = 'failed';
      emitWorkflowProgress(title, steps);
      return false;
    }
    await QuantaDOMOperator.humanType(replyInput, replyText, { mode: 'replace' });
    await delay(180);

    const sendBtn = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-reply-send-btn"]', {
      timeoutMs: 2000,
      preferModal: false,
    });
    if (!sendBtn) {
      steps[nextIdx].status = 'failed';
      emitWorkflowProgress(title, steps);
      return false;
    }
    await QuantaDOMOperator.click(sendBtn);
    // Chờ AdminSupportTab hoàn tất POST /messages và xóa ô nhập + cập nhật fetchAdminTicketDetail trước khi đổi status
    const tWaitStart = Date.now();
    while (replyInput.value.trim() !== '' && Date.now() - tWaitStart < 3500) {
      await delay(120);
    }
    await delay(350);
    steps[nextIdx].status = 'done';
    nextIdx += 1;
    if (steps[nextIdx]) {
      steps[nextIdx].status = 'running';
      emitWorkflowProgress(title, steps);
    }
  }

  if (targetStatus && (targetStatus !== tk.status || needsReopenBeforeReply) && steps[nextIdx]) {
    const statusSel = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-status-select"]', {
      timeoutMs: 2500,
      preferModal: false,
    });
    if (statusSel && statusSel instanceof HTMLSelectElement) {
      await QuantaDOMOperator.highlight(statusSel, 220);
      const nativeSetter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set;
      nativeSetter?.call(statusSel, targetStatus);
      statusSel.dispatchEvent(new Event('change', { bubbles: true }));
      await delay(220);

      const saveBtn = await QuantaDOMOperator.waitForElement('[data-testid="admin-support-save-status-btn"]', {
        timeoutMs: 2000,
        preferModal: false,
      });
      if (saveBtn && !(saveBtn as HTMLButtonElement).disabled) {
        await QuantaDOMOperator.click(saveBtn);
        await delay(300);
      }
    }
    steps[nextIdx].status = 'done';
  }

  emitWorkflowProgress(title, steps);
  return true;
}

async function runSingleVirtualHand(act: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
  const vh = act?.type === 'virtual_hands' ? act.data : { targetScreen: act?.payload?.tab || 'overview', actionType: act?.type, targetName: act?.label, intentSummary: act?.label, payload: act?.payload || {} };
  if (!vh) return false;

  const actionType = String(vh.actionType || '').replace(/^admin_/, '');
  const targetScreen = String(vh.targetScreen || 'overview');
  const p = vh.payload || {};
  const admin = getCurrentAdminInfo();
  const notify = callbacks?.onShowToast;

  if (actionType === 'grant_plan') return await runGrantPlanWorkflow(vh, callbacks);
  if (actionType === 'lock_user') return await runLockUserWorkflow(vh, callbacks);
  if (actionType === 'resolve_ticket' || actionType === 'reply_ticket') return await runResolveTicketWorkflow(vh, callbacks);

  const steps: WorkflowLiveStep[] = [
    { index: 1, label: vh.intentSummary || `Thực thi ${actionType}`, status: 'running' },
  ];
  const wfTitle = `Bàn tay ảo Admin: ${vh.intentSummary || actionType}`;
  emitWorkflowProgress(wfTitle, steps);

  const finishOk = (msg?: string) => {
    steps[0].status = 'done';
    emitWorkflowProgress(wfTitle, steps);
    if (msg) notify?.('success', 'Quanta Admin hoàn tất', msg);
    return true;
  };
  const finishFail = () => {
    steps[0].status = 'failed';
    emitWorkflowProgress(wfTitle, steps);
    return false;
  };

  switch (actionType) {
    case 'navigate':
    case 'navigate_tab': {
      await switchAdminTabAndWait(String(p.tab || targetScreen || 'overview'));
      if (p.pointToSelector || vh.targetName) {
        const el = await QuantaDOMOperator.waitForElement(String(p.pointToSelector || vh.targetName), { timeoutMs: 2000, preferModal: false });
        if (el) await QuantaDOMOperator.highlight(el, 500);
      }
      return finishOk();
    }

    case 'click':
    case 'point_element': {
      if (targetScreen && targetScreen !== 'overview') await switchAdminTabAndWait(targetScreen);
      const sel = String(p.selector || vh.targetName || '');
      const el = await QuantaDOMOperator.waitForElement(sel, { timeoutMs: 2800, preferModal: true });
      if (!el) return finishFail();
      if (p.inputValue && (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) {
        await QuantaDOMOperator.humanType(el, String(p.inputValue), { mode: 'replace' });
      } else if (p.click !== false) {
        await QuantaDOMOperator.click(el);
      } else {
        await QuantaDOMOperator.highlight(el, 700);
      }
      return finishOk();
    }

    case 'export_excel': {
      await switchAdminTabAndWait('overview');
      const btn = await QuantaDOMOperator.waitForElement('[data-testid="admin-filter-export-excel-btn"]', { timeoutMs: 2500 });
      if (!btn) return finishFail();
      await QuantaDOMOperator.click(btn);
      return finishOk('Đã xuất báo cáo Excel.');
    }

    case 'inspect_user': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      await switchAdminTabAndWait('users');
      const row = await findUserRowInUsersTab(u.email);
      const btn = row?.querySelector<HTMLElement>('[data-testid="admin-user-inspect-btn"]');
      if (btn) await QuantaDOMOperator.click(btn);
      else await quantaUIDispatcher.dispatch({ type: 'ADMIN_INSPECT_USER', payload: { userIdOrEmail: u.id } });
      return finishOk();
    }

    case 'unlock_user': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      if (QuantaDOMOperator.isVisualMode()) {
        await switchAdminTabAndWait('users');
        const row = await findUserRowInUsersTab(u.email);
        const btn = row?.querySelector<HTMLElement>('[data-testid="admin-user-unlock-btn"]');
        if (btn) {
          await QuantaDOMOperator.click(btn);
          return finishOk(`Đã mở khóa ${u.email}`);
        }
      }
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/unlock`, { method: 'POST' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã mở khóa ${u.email}`);
    }

    case 'delete_user': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      if (QuantaDOMOperator.isVisualMode()) {
        await switchAdminTabAndWait('users');
        const row = await findUserRowInUsersTab(u.email);
        if (row) await QuantaDOMOperator.highlight(row, 400);
      }
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}`, { method: 'DELETE' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã xóa tài khoản ${u.email}`);
    }

    case 'create_user': {
      const res = await apiClient.fetch(`${API_BASE}/admin/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: String(p.email || ''),
          full_name: String(p.fullName || 'Người dùng mới'),
          role: String(p.role || 'lecturer'),
          department: String(p.department || 'Khoa Công nghệ Thông tin'),
          password: String(p.password || 'Admin@123456'),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã tạo tài khoản ${p.email}`);
    }

    case 'reset_password': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ new_password: String(p.newPassword || 'QuizGen@2026'), actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã đặt lại mật khẩu ${u.email}`) : finishFail();
    }

    case 'revoke_session': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/revoke-session/${encodeURIComponent(String(p.tokenId || 'all'))}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã thu hồi phiên ${u.email}`) : finishFail();
    }

    case 'change_user_role': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: String(p.role || 'lecturer'), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã đổi quyền ${u.email} → ${p.role}`);
    }

    case 'update_rbac_matrix': {
      await switchAdminTabAndWait('rbac');
      const roleKey = p.role === 'head_of_department' ? 'head_of_department' : 'lecturer';
      const permKey = String(p.permissionKey || '');
      const gRes = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`);
      if (!gRes.ok) return finishFail();
      const mat = (await gRes.json())?.matrix || {};
      const next = { ...mat, [roleKey]: { ...(mat[roleKey] || {}), [permKey]: Boolean(p.enabled) } };
      const pRes = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ matrix: next, actor_email: admin.email }),
      });
      return pRes.ok ? finishOk('Đã cập nhật ma trận RBAC') : finishFail();
    }

    case 'update_user_permissions': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/permissions`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          custom_permissions: p.customPermissions || {},
          custom_quota_exams: p.quotaExams ?? null,
          custom_quota_storage_mb: p.quotaStorageMb ?? null,
          actor_email: admin.email,
        }),
      });
      return res.ok ? finishOk(`Đã cập nhật quyền ${u.email}`) : finishFail();
    }

    case 'adjust_user_tokens': {
      await switchAdminTabAndWait('tokens');
      const id = String(p.userEmail || p.userIdOrEmail || vh.targetName || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/users/${encodeURIComponent(id)}/adjust`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'topup'), amount: Number(p.amount || 0), note: String(p.note || ''), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã điều chỉnh token cho ${id}`);
    }

    case 'update_tier_tokens': {
      await switchAdminTabAndWait('tokens');
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/tier-policies`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tier: String(p.tier || 'FREE'), monthly_token_limit: Number(p.monthlyTokenLimit || 200000), actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã cập nhật định mức token ${p.tier}`) : finishFail();
    }

    case 'approve_order':
    case 'reject_order': {
      const pRes = await apiClient.fetch(`${API_BASE}/admin/payments/overview`);
      if (!pRes.ok) return finishFail();
      const orders: any[] = (await pRes.json())?.recent_orders || [];
      const key = String(p.orderCode || p.orderIdOrCode || vh.targetName || '').toLowerCase();
      const order = (!key || key === 'latest') ? orders.find((o) => o.status === 'PENDING') : orders.find((o) => String(o.order_code || '').toLowerCase() === key || String(o.id || '').toLowerCase() === key || String(o.user_email || '').toLowerCase().includes(key));
      if (!order) return finishFail();
      if (QuantaDOMOperator.isVisualMode()) {
        await switchAdminTabAndWait('payments');
        const tr = document.querySelector<HTMLElement>(`tr[data-order-code="${order.order_code}"]`);
        if (tr) await QuantaDOMOperator.highlight(tr, 400);
      }
      const res = actionType === 'approve_order'
        ? await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/approve`, { method: 'POST' })
        : await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/reject`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ reason: String(p.reason || 'Quanta Admin từ chối') }),
          });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`${actionType === 'approve_order' ? 'Đã duyệt' : 'Đã từ chối'} đơn #${order.order_code}`);
    }

    case 'create_plan': {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: String(p.code || 'NEW_PLAN'), name: String(p.name || 'Gói Mới'),
          price_vnd: Number(p.priceVnd ?? 99000), duration_days: Number(p.durationDays ?? 30),
          max_documents: Number(p.maxDocuments ?? 30), max_questions_month: Number(p.maxQuestionsMonth ?? 1000),
          max_exams_month: Number(p.maxExamsMonth ?? 100), allow_qti_export: true, allow_full_bloom: true,
          is_popular: false, is_active: true,
        }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã tạo gói ${p.name || p.code}`);
    }

    case 'update_plan': {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(String(p.planIdOrCode || vh.targetName || ''))}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: p.name, price_vnd: p.priceVnd, duration_days: p.durationDays, is_active: p.isActive }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã cập nhật gói cước');
    }

    case 'delete_plan': {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(String(p.planIdOrCode || vh.targetName || ''))}`, { method: 'DELETE' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã xóa gói cước');
    }

    case 'create_voucher': {
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: String(p.code || 'QUIZ20'), discount_percent: Number(p.discountPercent || 20), max_uses: Number(p.maxUses || 50), description: String(p.description || ''), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã tạo voucher ${p.code}`);
    }

    case 'delete_voucher': {
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers/${encodeURIComponent(String(p.voucherIdOrCode || vh.targetName || ''))}`, { method: 'DELETE' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã xóa voucher');
    }

    case 'resolve_ticket':
    case 'reply_ticket': {
      return await runResolveTicketWorkflow(vh, callbacks);
    }

    case 'moderate_forum':
    case 'moderate_qgroup':
    case 'moderate_document': {
      if (actionType === 'moderate_forum') await switchAdminTabAndWait('forum');
      else if (actionType === 'moderate_qgroup') await switchAdminTabAndWait('qgroup');
      const id = encodeURIComponent(String(p.postIdOrTitle || p.groupIdOrName || p.docIdOrName || vh.targetName || ''));
      const url =
        actionType === 'moderate_forum'
          ? `${API_BASE}/admin/community/forum/posts/${id}/action`
          : actionType === 'moderate_qgroup'
            ? `${API_BASE}/admin/community/qgroups/${id}/action`
            : `${API_BASE}/admin/moderation/documents/${id}/action`;
      const res = await apiClient.fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'hide'), reason: String(p.reason || ''), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã quản lý ${actionType === 'moderate_forum' ? 'Diễn đàn' : actionType === 'moderate_qgroup' ? 'Q-Group' : 'Giáo trình'}`);
    }

    case 'update_config':
    case 'toggle_feature': {
      await switchAdminTabAndWait('overview');
      const hintSel = actionType === 'toggle_feature' && p.feature
        ? `[data-testid="admin-overview-flag-${p.feature}-btn"]`
        : typeof p.peak_hour_mode === 'boolean'
          ? '[data-testid="admin-overview-peak-mode-btn"]'
          : typeof p.registration_open === 'boolean'
            ? '[data-testid="admin-overview-reg-toggle-btn"]'
            : '';
      if (hintSel && QuantaDOMOperator.isVisualMode()) {
        const btn = await QuantaDOMOperator.waitForElement(hintSel, { timeoutMs: 2500 });
        if (btn) await QuantaDOMOperator.highlight(btn, 450);
      }
      const cur = getCachedSystemConfig();
      const patch: Record<string, any> = { actor_email: admin.email };
      if (actionType === 'toggle_feature' && p.feature) {
        patch.feature_flags = { ...cur.feature_flags, [String(p.feature)]: Boolean(p.enabled) };
      } else {
        if (typeof p.registration_open === 'boolean') patch.registration_open = p.registration_open;
        if (typeof p.peak_hour_mode === 'boolean') patch.peak_hour_mode = p.peak_hour_mode;
        if (p.default_ai_model) patch.default_ai_model = String(p.default_ai_model);
        if (p.max_upload_mb) patch.max_upload_mb = Number(p.max_upload_mb);
      }
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      if (!res.ok) return finishFail();
      const j = await res.json();
      if (j?.config) broadcastSystemConfig(j.config);
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(vh.intentSummary || 'Đã cập nhật cấu hình');
    }

    case 'clear_cache': {
      await switchAdminTabAndWait('overview');
      const btn = await QuantaDOMOperator.waitForElement('[data-testid="admin-overview-clear-cache-btn"]', { timeoutMs: 2500 });
      if (btn && QuantaDOMOperator.isVisualMode()) await QuantaDOMOperator.highlight(btn, 450);
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config/clear-cache`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã dọn sạch bộ nhớ đệm Cache.');
    }

    case 'ping_services': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_PING_SERVICES', payload: { openModal: p.openModal !== false } });
      return finishOk();
    }

    case 'retry_pipeline':
    case 'cancel_pipeline': {
      await switchAdminTabAndWait('pipeline_monitor');
      const op = actionType === 'retry_pipeline' ? 'retry' : 'cancel';
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${encodeURIComponent(String(p.documentId || vh.targetName || ''))}/${op}`, { method: 'POST' });
      return res.ok ? finishOk(`Đã ${op} pipeline`) : finishFail();
    }

    case 'export_audit_logs': {
      await switchAdminTabAndWait('audit');
      window.open(`${API_BASE}/admin/audit/logs/export`, '_blank');
      return finishOk('Đang tải file Audit Logs');
    }

    case 'clear_audit_logs': {
      await switchAdminTabAndWait('audit');
      const res = await apiClient.fetch(`${API_BASE}/admin/audit/logs`, { method: 'DELETE' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã xóa nhật ký kiểm toán.');
    }

    case 'activate_theme': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_ACTIVATE_THEME', payload: { themeId: String(p.themeId || 'default') } });
      return finishOk();
    }

    case 'update_2fa_pin': {
      const res = await apiClient.fetch(`${API_BASE}/admin/security/2fa-pin`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_pin: String(p.currentPin || ''), new_pin: String(p.newPin || '') }),
      });
      return res.ok ? finishOk('Đã cập nhật PIN 2FA') : finishFail();
    }

    default:
      return finishFail();
  }
}

export async function executeAdminVirtualHandsActions(
  actions: any[],
  callbacks?: AdminExecCallbacks
): Promise<boolean> {
  if (!Array.isArray(actions) || actions.length === 0) return false;
  let anyOk = false;
  for (const act of actions) {
    if (act?.type === 'virtual_hands' || String(act?.type || '').startsWith('admin_')) {
      const ok = await runSingleVirtualHand(act, callbacks);
      if (ok) anyOk = true;
    }
  }
  return anyOk;
}
