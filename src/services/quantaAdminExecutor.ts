/**
 * Quanta Admin Executor - Quyền can thiệp & Bàn tay ảo Quanta trong toàn bộ Admin Portal
 *
 * Cho phép Quanta AI:
 * - Di chuyển sang bất kỳ tab Admin nào (overview, users, payments, support, exams, services, themes, audit...)
 * - Trỏ con trỏ & vòng sáng Spotlight trực tiếp tới nút/vùng/bảng trên giao diện Admin
 * - Thực thi các thao tác quản trị thật qua Backend API (khóa/mở khóa, đổi quyền, duyệt/từ chối đơn VietQR,
 *   xử lý ticket hỗ trợ, bật/tắt phân hệ, dọn cache, kích hoạt theme, kiểm tra 9 microservices)
 */

import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { broadcastSystemConfig, getCachedSystemConfig } from '../utils/systemConfig';

export interface AdminQuantaAction {
  type: string;
  label?: string;
  payload?: Record<string, any>;
  autoExecute?: boolean;
}

export interface AdminExecCallbacks {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onBeforeVisualPoint?: () => void;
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

function findAdminDomTarget(selectorOrText: string): HTMLElement | null {
  if (!selectorOrText) return null;
  const clean = selectorOrText.trim();
  const byOp = QuantaDOMOperator.findInteractiveElement(clean, { preferModal: false });
  if (byOp && QuantaDOMOperator.isVisible(byOp)) return byOp;

  // Tìm mở rộng trong heading, card, tr, button, span trong main viewport
  const normTarget = QuantaDOMOperator.normalizeStr(clean);
  const candidates = Array.from(
    document.querySelectorAll<HTMLElement>(
      '[data-testid], button, a, input, select, [role="button"], h2, h3, h4, tr, .rounded-2xl, .rounded-\\[20px\\]'
    )
  );
  let best: HTMLElement | null = null;
  let bestScore = -1;

  for (const el of candidates) {
    if (!QuantaDOMOperator.isVisible(el)) continue;
    const testId = QuantaDOMOperator.normalizeStr(el.getAttribute('data-testid') || '');
    const txt = QuantaDOMOperator.normalizeStr(el.innerText || el.getAttribute('aria-label') || '');
    if (!txt && !testId) continue;

    let score = 0;
    if (testId === normTarget) score = 120;
    else if (testId && testId.includes(normTarget)) score = 95;
    else if (txt === normTarget) score = 100;
    else {
      const m = QuantaDOMOperator.matchTokenSet(clean, txt);
      if (m.matched) score = 50 + m.score * 35;
      else if (txt.includes(normTarget)) score = 25;
    }

    if (score > bestScore) {
      bestScore = score;
      best = el;
    }
  }
  return best;
}

/**
 * Hiển thị vòng sáng Spotlight + Nhãn con trỏ "Quanta đang trỏ vào..." nổi trên phần tử thật
 */
export async function pointToAdminElement(
  selectorOrLabel: string,
  options: { label?: string; click?: boolean; inputValue?: string } = {}
): Promise<boolean> {
  let targetEl: HTMLElement | null = null;
  for (let attempt = 0; attempt < 12; attempt++) {
    targetEl = findAdminDomTarget(selectorOrLabel);
    if (targetEl) break;
    await new Promise((r) => setTimeout(r, 150));
  }
  if (!targetEl) return false;

  targetEl.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
  await new Promise((r) => setTimeout(r, 280));

  const rect = targetEl.getBoundingClientRect();
  const prevOutline = targetEl.style.outline;
  const prevShadow = targetEl.style.boxShadow;
  const prevTransition = targetEl.style.transition;

  targetEl.style.transition = 'all 0.25s cubic-bezier(0.4, 0, 0.2, 1)';
  targetEl.style.outline = '3px solid #00c49f';
  targetEl.style.boxShadow = '0 0 0 6px rgba(0, 196, 159, 0.22), 0 0 28px rgba(0, 134, 137, 0.45)';

  // Badge con trỏ ảo nổi ngay cạnh phần tử
  const badge = document.createElement('div');
  badge.style.position = 'fixed';
  badge.style.zIndex = '99999';
  badge.style.top = `${Math.max(12, rect.top - 36)}px`;
  badge.style.left = `${Math.min(window.innerWidth - 260, Math.max(12, rect.left))}px`;
  badge.style.pointerEvents = 'none';
  badge.className =
    'px-3 py-1.5 rounded-full bg-slate-900 text-white text-xs font-bold shadow-2xl border border-teal-400 flex items-center gap-1.5 animate-bounce';
  badge.innerHTML = `<span style="color:#2dd4bf">✦</span><span>Quanta đang trỏ: ${options.label || selectorOrLabel}</span>`;
  document.body.appendChild(badge);

  await new Promise((r) => setTimeout(r, 950));

  if (options.inputValue && (targetEl instanceof HTMLInputElement || targetEl instanceof HTMLTextAreaElement)) {
    await QuantaDOMOperator.humanType(targetEl, String(options.inputValue), { mode: 'replace' });
  } else if (options.click) {
    await QuantaDOMOperator.click(targetEl, { highlightFirst: false });
  }

  await new Promise((r) => setTimeout(r, 1100));
  badge.remove();
  targetEl.style.outline = prevOutline;
  targetEl.style.boxShadow = prevShadow;
  targetEl.style.transition = prevTransition;
  return true;
}

async function resolveTargetUser(userIdOrEmail: string): Promise<any | null> {
  const clean = (userIdOrEmail || '').trim().toLowerCase();
  if (!clean) return null;
  const res = await apiClient.fetch(`${API_BASE}/admin/users`);
  if (!res.ok) return null;
  const users: any[] = await res.json();
  return (
    users.find(
      (u) =>
        String(u.id || '').toLowerCase() === clean ||
        String(u.email || '').toLowerCase() === clean ||
        String(u.fullName || '').toLowerCase().includes(clean)
    ) || null
  );
}

async function resolvePendingOrder(orderIdOrCode: string): Promise<any | null> {
  const clean = (orderIdOrCode || '').trim().toLowerCase();
  const res = await apiClient.fetch(`${API_BASE}/admin/payments/overview`);
  if (!res.ok) return null;
  const data = await res.json();
  const orders: any[] = data?.recent_orders || data?.orders || [];
  if (!clean || clean === 'latest' || clean === 'newest') {
    return orders.find((o) => o.status === 'PENDING') || null;
  }
  return (
    orders.find(
      (o) =>
        String(o.id || '').toLowerCase() === clean ||
        String(o.order_code || '').toLowerCase() === clean ||
        String(o.user_email || '').toLowerCase() === clean
    ) || null
  );
}

async function resolveTicket(ticketIdOrCode: string): Promise<any | null> {
  const clean = (ticketIdOrCode || '').trim().toLowerCase();
  const admin = getCurrentAdminInfo();
  const res = await apiClient.fetch(`${API_BASE}/support/tickets`, {
    headers: { 'x-user-role': 'ADMIN', 'x-user-email': admin.email, 'x-user-id': admin.id },
  });
  if (!res.ok) return null;
  const data = await res.json();
  const list: any[] = Array.isArray(data) ? data : data?.tickets || data?.items || [];
  if (!clean || clean === 'latest') {
    return list.find((t) => t.status === 'OPEN' || t.status === 'IN_PROGRESS') || list[0] || null;
  }
  return (
    list.find(
      (t) =>
        String(t.id || '').toLowerCase() === clean ||
        String(t.ticket_code || '').toLowerCase() === clean ||
        String(t.user_email || '').toLowerCase() === clean
    ) || null
  );
}

export async function executeSingleAdminAction(
  action: AdminQuantaAction,
  callbacks?: AdminExecCallbacks
): Promise<{ ok: boolean; message: string }> {
  const p = action.payload || {};
  const admin = getCurrentAdminInfo();
  const notify = callbacks?.onShowToast;

  switch (action.type) {
    case 'admin_navigate_tab': {
      const tab = String(p.tab || 'overview');
      callbacks?.onBeforeVisualPoint?.();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab } });
      if (p.pointToSelector) {
        await pointToAdminElement(String(p.pointToSelector), { label: action.label || tab });
      }
      return { ok: true, message: `Đã chuyển sang mục ${tab}` };
    }

    case 'admin_point_element': {
      callbacks?.onBeforeVisualPoint?.();
      if (p.targetTab) {
        await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: p.targetTab } });
      }
      const selector = String(p.selector || action.label || '');
      const ok = await pointToAdminElement(selector, {
        label: p.label || action.label || selector,
        click: Boolean(p.click),
        inputValue: p.inputValue,
      });
      if (!ok) {
        notify?.('warning', 'Quanta không tìm thấy vùng trên màn hình', `Không tìm thấy "${selector}" đang hiển thị.`);
        return { ok: false, message: `Không tìm thấy phần tử ${selector}` };
      }
      return { ok: true, message: `Quanta đã trỏ tới ${p.label || selector}` };
    }

    case 'admin_inspect_user': {
      callbacks?.onBeforeVisualPoint?.();
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await quantaUIDispatcher.dispatch({
        type: 'ADMIN_INSPECT_USER',
        payload: { userIdOrEmail: String(p.userIdOrEmail || '') },
      });
      return { ok: true, message: `Đã mở hồ sơ 360° của ${p.userIdOrEmail}` };
    }

    case 'admin_lock_user': {
      const target = await resolveTargetUser(String(p.userIdOrEmail || ''));
      if (!target) {
        notify?.('warning', 'Không tìm thấy tài khoản', `Không tìm thấy "${p.userIdOrEmail}" để khóa.`);
        return { ok: false, message: 'Không tìm thấy tài khoản' };
      }
      const lockType = p.lockType === 'permanent' ? 'permanent' : 'temporary';
      const mins = Math.max(5, Number(p.durationMinutes || 60));
      const lockedUntil =
        lockType === 'temporary'
          ? new Date(Date.now() + mins * 60_000).toISOString().replace('T', ' ').slice(0, 19)
          : null;
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/lock`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lock_type: lockType,
          lock_reason: String(p.reason || 'Quanta AI thực thi lệnh khóa theo chỉ đạo Admin'),
          locked_until: lockedUntil,
        }),
      });
      if (!res.ok) return { ok: false, message: `Khóa tài khoản thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã khóa tài khoản', `${target.email} (${lockType === 'temporary' ? `${mins} phút` : 'vĩnh viễn'})`);
      return { ok: true, message: `Đã khóa ${target.email}` };
    }

    case 'admin_unlock_user': {
      const target = await resolveTargetUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/unlock`, { method: 'POST' });
      if (!res.ok) return { ok: false, message: `Mở khóa thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã mở khóa tài khoản', target.email);
      return { ok: true, message: `Đã mở khóa ${target.email}` };
    }

    case 'admin_change_user_role': {
      const target = await resolveTargetUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: String(p.role || 'lecturer'), actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `Đổi quyền thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('info', 'Quanta đã cập nhật vai trò', `${target.email} → ${p.role}`);
      return { ok: true, message: `Đã đổi quyền ${target.email}` };
    }

    case 'admin_approve_order': {
      const order = await resolvePendingOrder(String(p.orderIdOrCode || ''));
      if (!order) {
        notify?.('warning', 'Không có đơn chờ duyệt', 'Không tìm thấy đơn hàng PENDING phù hợp.');
        return { ok: false, message: 'Không tìm thấy đơn hàng chờ duyệt' };
      }
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/approve`, { method: 'POST' });
      if (!res.ok) return { ok: false, message: `Duyệt đơn thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã duyệt đơn VietQR', `#${order.order_code} (${order.user_email})`);
      return { ok: true, message: `Đã duyệt đơn #${order.order_code}` };
    }

    case 'admin_reject_order': {
      const order = await resolvePendingOrder(String(p.orderIdOrCode || ''));
      if (!order) return { ok: false, message: 'Không tìm thấy đơn hàng chờ duyệt' };
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: String(p.reason || 'Quanta AI từ chối theo lệnh Admin') }),
      });
      if (!res.ok) return { ok: false, message: `Từ chối đơn thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('info', 'Quanta đã từ chối đơn VietQR', `#${order.order_code}`);
      return { ok: true, message: `Đã từ chối đơn #${order.order_code}` };
    }

    case 'admin_resolve_ticket': {
      const ticket = await resolveTicket(String(p.ticketIdOrCode || ''));
      if (!ticket) {
        notify?.('warning', 'Không tìm thấy Ticket', 'Không tìm thấy phiếu hỗ trợ cần xử lý.');
        return { ok: false, message: 'Không tìm thấy ticket' };
      }
      const headers = {
        'Content-Type': 'application/json',
        'x-user-role': 'ADMIN',
        'x-user-email': admin.email,
        'x-user-id': admin.id,
      };
      if (p.replyMessage) {
        await apiClient.fetch(`${API_BASE}/support/tickets/${ticket.id}/messages`, {
          method: 'POST',
          headers,
          body: JSON.stringify({ message: String(p.replyMessage), is_internal: false }),
        });
      }
      const nextStatus = String(p.status || 'RESOLVED');
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${ticket.id}/status`, {
        method: 'PATCH',
        headers,
        body: JSON.stringify({ status: nextStatus, note: `Cập nhật bởi Quanta AI theo lệnh ${admin.fullName}` }),
      });
      if (!res.ok) return { ok: false, message: `Cập nhật ticket thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã xử lý Ticket', `#${ticket.ticket_code} → ${nextStatus}`);
      return { ok: true, message: `Đã chuyển ticket #${ticket.ticket_code} sang ${nextStatus}` };
    }

    case 'admin_update_config':
    case 'admin_toggle_feature': {
      const current = getCachedSystemConfig();
      const patch: Record<string, any> = { actor_email: admin.email };
      if (action.type === 'admin_toggle_feature' && p.feature) {
        patch.feature_flags = {
          ...current.feature_flags,
          [String(p.feature)]: Boolean(p.enabled),
        };
      } else {
        if (typeof p.registration_open === 'boolean') patch.registration_open = p.registration_open;
        if (typeof p.peak_hour_mode === 'boolean') patch.peak_hour_mode = p.peak_hour_mode;
        if (p.default_ai_model) patch.default_ai_model = String(p.default_ai_model);
        if (p.max_upload_mb) patch.max_upload_mb = Number(p.max_upload_mb);
        if (p.feature_flags && typeof p.feature_flags === 'object') {
          patch.feature_flags = { ...current.feature_flags, ...p.feature_flags };
        }
      }
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch),
      });
      if (!res.ok) return { ok: false, message: `Cập nhật cấu hình thất bại (HTTP ${res.status})` };
      const json = await res.json();
      if (json?.config) broadcastSystemConfig(json.config);
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã cập nhật cấu hình', action.label || 'Cấu hình vận hành đã được áp dụng');
      return { ok: true, message: 'Đã cập nhật cấu hình hệ thống' };
    }

    case 'admin_clear_cache': {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config/clear-cache`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `Dọn cache thất bại (HTTP ${res.status})` };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
      notify?.('success', 'Quanta đã dọn sạch Cache', 'Số liệu toàn hệ thống đã đồng bộ lại từ CSDL.');
      return { ok: true, message: 'Đã dọn sạch bộ nhớ đệm' };
    }

    case 'admin_activate_theme': {
      await quantaUIDispatcher.dispatch({
        type: 'ADMIN_ACTIVATE_THEME',
        payload: { themeId: String(p.themeId || 'default') },
      });
      return { ok: true, message: `Đã kích hoạt giao diện ${p.themeId}` };
    }

    case 'admin_ping_services': {
      callbacks?.onBeforeVisualPoint?.();
      await quantaUIDispatcher.dispatch({
        type: 'ADMIN_PING_SERVICES',
        payload: { openModal: p.openModal !== false },
      });
      return { ok: true, message: 'Đã kiểm tra 9 Microservices' };
    }

    default:
      return { ok: false, message: `Chưa hỗ trợ action ${action.type}` };
  }
}

export async function executeAdminQuantaActions(
  actions: AdminQuantaAction[],
  callbacks?: AdminExecCallbacks
): Promise<void> {
  if (!Array.isArray(actions) || actions.length === 0) return;

  const steps = actions.map((a, idx) => ({
    index: idx + 1,
    label: a.label || a.type,
    status: idx === 0 ? 'running' : 'pending',
  }));

  const emitHud = (status: 'running' | 'completed' | 'failed') => {
    const running = steps.find((s) => s.status === 'running');
    window.dispatchEvent(
      new CustomEvent('quanta:workflow-update', {
        detail: {
          workflowName: 'Quanta Admin Virtual Hands',
          currentStepIndex: Math.min(steps.length, steps.filter((s) => s.status === 'done').length + 1),
          totalSteps: steps.length,
          stepDescription: running ? running.label : 'Đã hoàn tất tác vụ Admin!',
          status,
          steps: steps.map((s) => ({ ...s })),
        },
      })
    );
  };

  emitHud('running');
  let allOk = true;
  for (let i = 0; i < actions.length; i++) {
    steps[i].status = 'running';
    emitHud('running');
    const res = await executeSingleAdminAction(actions[i], callbacks);
    steps[i].status = res.ok ? 'done' : 'failed';
    if (!res.ok) allOk = false;
  }
  emitHud(allOk ? 'completed' : 'failed');
}
