/**
 * [SCRUM-210] Quanta Admin Virtual Hands Driver & Executor
 */

import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { broadcastSystemConfig, getCachedSystemConfig } from '../utils/systemConfig';
import {
  type AdminExecCallbacks,
  delay,
  emitWorkflowProgress,
  findUserRowInUsersTab,
  getCurrentAdminInfo,
  resolveUser,
  switchAdminTabAndWait,
  type WorkflowLiveStep,
} from './quantaAdminExecutorHelpers';
import {
  runGrantPlanWorkflow,
  runLockUserWorkflow,
  runResolveTicketWorkflow,
} from './quantaAdminExecutorWorkflows';
import { runCommunityModerationAction } from './quantaAdminExecutorCommunity';
import { ADMIN_ACTION_TYPE_ALIAS_MAP, resolveAdminThemeId } from './quantaAdminExecutorAliases';

export type { AdminExecCallbacks, WorkflowLiveStep };

async function runSingleVirtualHand(act: any, callbacks?: AdminExecCallbacks): Promise<boolean> {
  const vh = act?.type === 'virtual_hands' ? act.data : { targetScreen: act?.payload?.tab || 'overview', actionType: act?.type, targetName: act?.label, intentSummary: act?.label, payload: act?.payload || {} };
  if (!vh) return false;

  const rawActionType = String(vh.actionType || '').replace(/^admin_/, '').trim();
  const mappedAction = ADMIN_ACTION_TYPE_ALIAS_MAP[rawActionType.toLowerCase()];
  const actionType = mappedAction ? mappedAction.type : rawActionType;
  const targetScreen = String(vh.targetScreen || 'overview');
  const p = { ...(vh.payload || {}) };
  if (mappedAction?.subAct && !p.action) p.action = mappedAction.subAct;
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
    case 'type':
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
      const initPassword = String(p.password || '').trim();
      if (!initPassword || initPassword.length < 8) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: String(p.email || ''), full_name: String(p.fullName || 'Người dùng mới'),
          role: String(p.role || 'lecturer'), department: String(p.department || 'Khoa Công nghệ Thông tin'),
          password: initPassword, actor_email: admin.email,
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
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ new_password: String(p.newPassword || 'QuizGen@2026'), actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã đặt lại mật khẩu ${u.email}`) : finishFail();
    }
    case 'revoke_session': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/revoke-session/${encodeURIComponent(String(p.tokenId || 'all'))}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã thu hồi phiên ${u.email}`) : finishFail();
    }
    case 'change_user_role': {
      await switchAdminTabAndWait('users');
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const rawRole = String(p.role || 'lecturer').trim().toLowerCase();
      const targetRole =
        rawRole === 'head_of_department' || rawRole === 'hod' || rawRole.includes('trưởng')
          ? 'head_of_department' : rawRole === 'admin' || rawRole.includes('quản trị') ? 'admin' : 'lecturer';
      if (!p.alreadyExecuted) {
        const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/role`, {
          method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ role: targetRole, actor_email: admin.email }),
        });
        if (!res.ok) return finishFail();
      }
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      await delay(250);
      if (QuantaDOMOperator.isVisualMode()) {
        const row = await findUserRowInUsersTab(u.email);
        if (row) await QuantaDOMOperator.highlight(row, 600);
      }
      return finishOk(`Đã đổi quyền ${u.email} → ${targetRole}`);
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
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ matrix: next, actor_email: admin.email }),
      });
      return pRes.ok ? finishOk('Đã cập nhật ma trận RBAC') : finishFail();
    }
    case 'update_user_permissions': {
      const u = await resolveUser(String(p.userEmail || p.userIdOrEmail || vh.targetName || ''));
      if (!u) return finishFail();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${u.id}/permissions`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ custom_permissions: p.customPermissions || {}, custom_quota_exams: p.quotaExams ?? null, custom_quota_storage_mb: p.quotaStorageMb ?? null, actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã cập nhật quyền ${u.email}`) : finishFail();
    }
    case 'adjust_user_tokens': {
      await switchAdminTabAndWait('tokens');
      const id = String(p.userEmail || p.userIdOrEmail || vh.targetName || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/users/${encodeURIComponent(id)}/adjust`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'topup'), amount: Number(p.amount || 0), note: String(p.note || ''), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã điều chỉnh token cho ${id}`);
    }
    case 'update_tier_tokens': {
      await switchAdminTabAndWait('tokens');
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/tier-policies`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tier: String(p.tier || 'FREE'), monthly_token_limit: Number(p.monthlyTokenLimit || 200000), actor_email: admin.email }),
      });
      return res.ok ? finishOk(`Đã cập nhật định mức token ${p.tier}`) : finishFail();
    }
    case 'approve_order':
    case 'reject_order': {
      const pRes = await apiClient.fetch(`${API_BASE}/payment/admin/overview`);
      if (!pRes.ok) return finishFail();
      const orders: any[] = (await pRes.json())?.orders || [];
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
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reason: String(p.reason || 'Quanta Admin từ chối') }),
          });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`${actionType === 'approve_order' ? 'Đã duyệt' : 'Đã từ chối'} đơn #${order.order_code}`);
    }
    case 'create_plan': {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: String(p.code || 'NEW_PLAN'), name: String(p.name || 'Gói Mới'), price_vnd: Number(p.priceVnd ?? 99000),
          duration_days: Number(p.durationDays ?? 30), max_documents: Number(p.maxDocuments ?? 30),
          max_questions_month: Number(p.maxQuestionsMonth ?? 1000), max_exams_month: Number(p.maxExamsMonth ?? 100),
          token_limit: Number(p.tokenLimit ?? 200000), allow_qti_export: true, allow_full_bloom: true, is_popular: false, is_active: true,
        }),
      });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk(`Đã tạo gói ${p.name || p.code}`);
    }
    case 'update_plan': {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(String(p.planIdOrCode || vh.targetName || ''))}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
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
        method: 'POST', headers: { 'Content-Type': 'application/json' },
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
    case 'create_qgroup': case 'moderate_qgroup': case 'qgroup_member': case 'qgroup_message':
    case 'create_forum_post': case 'moderate_forum': case 'forum_comment': case 'moderate_document':
      return await runCommunityModerationAction({ actionType, p, vh, admin, notify, finishOk, finishFail });
    case 'update_config':
    case 'toggle_feature': {
      const featureKey = String(p.feature || '');
      if (featureKey === 'forum_enabled') await switchAdminTabAndWait('forum');
      else if (featureKey === 'qgroup_enabled') await switchAdminTabAndWait('qgroup');
      else await switchAdminTabAndWait('overview');
      const hintSel = actionType === 'toggle_feature' && p.feature
        ? featureKey === 'forum_enabled' ? '[data-testid="admin-forum-feature-toggle-btn"]'
          : featureKey === 'qgroup_enabled' ? '[data-testid="admin-qgroup-feature-toggle-btn"]'
          : `[data-testid="admin-overview-flag-${p.feature}-btn"]`
        : typeof (p.peak_exam_mode ?? p.peak_hour_mode) === 'boolean' ? '[data-testid="admin-overview-peak-mode-btn"]'
        : typeof (p.allow_registration ?? p.registration_open) === 'boolean' ? '[data-testid="admin-overview-reg-toggle-btn"]' : '';
      if (hintSel && QuantaDOMOperator.isVisualMode()) {
        const btn = await QuantaDOMOperator.waitForElement(hintSel, { timeoutMs: 2500, preferModal: false });
        if (btn) await QuantaDOMOperator.highlight(btn, 450);
      }
      const cur = getCachedSystemConfig();
      const patch: Record<string, any> = { actor_email: admin.email };
      if (actionType === 'toggle_feature' && p.feature) patch.feature_flags = { ...cur.feature_flags, [String(p.feature)]: Boolean(p.enabled) };
      else {
        if (typeof (p.allow_registration ?? p.registration_open) === 'boolean') patch.allow_registration = Boolean(p.allow_registration ?? p.registration_open);
        if (typeof (p.peak_exam_mode ?? p.peak_hour_mode) === 'boolean') patch.peak_exam_mode = Boolean(p.peak_exam_mode ?? p.peak_hour_mode);
        if (p.default_ai_model) patch.default_ai_model = String(p.default_ai_model);
        if (p.max_upload_mb) patch.max_upload_mb = Number(p.max_upload_mb);
      }
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) });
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
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config/clear-cache`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ actor_email: admin.email }) });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã dọn sạch bộ nhớ đệm Cache.');
    }
    case 'ping_services':
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_PING_SERVICES', payload: { openModal: p.openModal !== false } });
      return finishOk();
    case 'retry_pipeline':
    case 'cancel_pipeline': {
      await switchAdminTabAndWait('pipeline_monitor');
      const op = actionType === 'retry_pipeline' ? 'retry' : 'cancel';
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${encodeURIComponent(String(p.documentId || vh.targetName || ''))}/${op}`, { method: 'POST' });
      return res.ok ? finishOk(`Đã ${op} pipeline`) : finishFail();
    }
    case 'export_audit_logs':
      await switchAdminTabAndWait('audit');
      window.open(`${API_BASE}/admin/audit/logs/export`, '_blank');
      return finishOk('Đang tải file Audit Logs');
    case 'clear_audit_logs': {
      await switchAdminTabAndWait('audit');
      const res = await apiClient.fetch(`${API_BASE}/admin/audit/logs`, { method: 'DELETE' });
      if (!res.ok) return finishFail();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      return finishOk('Đã xóa nhật ký kiểm toán.');
    }
    case 'activate_theme': {
      const resolvedTheme = resolveAdminThemeId(p.themeId || p.theme_id || p.theme || p.id || vh?.targetName || act?.data?.targetName);
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_ACTIVATE_THEME', payload: { themeId: resolvedTheme } });
      return finishOk();
    }
    case 'update_2fa_pin': {
      const res = await apiClient.fetch(`${API_BASE}/admin/security/2fa-pin`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_pin: String(p.currentPin || ''), new_pin: String(p.newPin || '') }),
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
