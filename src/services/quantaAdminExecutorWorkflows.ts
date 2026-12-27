import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import {
  type AdminExecCallbacks,
  delay,
  emitWorkflowProgress,
  findUserRowInUsersTab,
  getCurrentAdminInfo,
  mapDurationKey,
  resolveUser,
  switchAdminTabAndWait,
  type WorkflowLiveStep,
} from './quantaAdminExecutorHelpers';

export async function runGrantPlanWorkflow(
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

export async function runLockUserWorkflow(data: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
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

export { runResolveTicketWorkflow } from './quantaAdminExecutorTicket';
