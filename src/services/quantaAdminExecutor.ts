/**
 * [SCRUM-210] Quanta Admin Executor — Thực thi 11 nhóm / 38+ nghiệp vụ Admin + Bàn tay ảo Tự Trỏ.
 * Tách biệt 100% khỏi Quanta Giảng viên (`quantaDirectExecutor.ts` / `AIChatCopilot.tsx`).
 */

import apiClient, { API_BASE } from './apiClient';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { broadcastSystemConfig, getCachedSystemConfig } from '../utils/systemConfig';
import { hideAdminCursor, isAdminVisualMode, waitAndPointAdminElement } from './quantaAdminCursor';

export interface AdminQuantaAction {
  type: string;
  label?: string;
  payload?: Record<string, any>;
  autoExecute?: boolean;
}

export interface AdminWorkflowStep {
  index: number;
  label: string;
  status: 'pending' | 'running' | 'done' | 'failed';
}

export interface AdminExecCallbacks {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onStepUpdate?: (steps: AdminWorkflowStep[], status: 'running' | 'completed' | 'failed') => void;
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

async function resolveUser(identifier: string): Promise<any | null> {
  const clean = (identifier || '').trim().toLowerCase();
  if (!clean) return null;
  const res = await apiClient.fetch(`${API_BASE}/admin/users`);
  if (!res.ok) return null;
  const list: any[] = await res.json();
  return (
    list.find(
      (u) =>
        String(u.id || '').toLowerCase() === clean ||
        String(u.email || '').toLowerCase() === clean
    ) ||
    list.find(
      (u) =>
        String(u.email || '').toLowerCase().includes(clean) ||
        String(u.fullName || '').toLowerCase().includes(clean)
    ) ||
    null
  );
}

async function resolveOrder(identifier: string): Promise<any | null> {
  const clean = (identifier || '').trim().toLowerCase();
  const res = await apiClient.fetch(`${API_BASE}/admin/payments/overview`);
  if (!res.ok) return null;
  const data = await res.json();
  const orders: any[] = data?.recent_orders || data?.orders || [];
  if (!clean || clean === 'latest' || clean === 'newest') {
    return orders.find((o) => o.status === 'PENDING') || orders[0] || null;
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

async function resolveTicket(identifier: string): Promise<any | null> {
  const clean = (identifier || '').trim().toLowerCase();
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

async function reloadAllAdminViews(): Promise<void> {
  await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
}

export async function executeSingleAdminAction(
  action: AdminQuantaAction,
  callbacks?: AdminExecCallbacks
): Promise<{ ok: boolean; message: string }> {
  const p = action.payload || {};
  const admin = getCurrentAdminInfo();
  const notify = callbacks?.onShowToast;

  switch (action.type) {
    // 1. ĐIỀU HƯỚNG & TRỎ GIAO DIỆN
    case 'admin_navigate_tab': {
      const tab = String(p.tab || 'overview');
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab } });
      if (p.pointToSelector) {
        await waitAndPointAdminElement(String(p.pointToSelector), {
          label: action.label || tab,
          forceVisual: true,
        });
      }
      return { ok: true, message: `Đã chuyển tab ${tab}` };
    }

    case 'admin_point_element': {
      if (p.targetTab) {
        await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: String(p.targetTab) } });
      }
      const selector = String(p.selector || action.label || '');
      const el = await waitAndPointAdminElement(selector, {
        label: p.label || action.label || selector,
        click: Boolean(p.click),
        inputValue: p.inputValue,
        forceVisual: true,
      });
      if (!el) {
        notify?.('warning', 'Không tìm thấy vùng giao diện', `Quanta không thấy "${selector}" đang hiển thị.`);
        return { ok: false, message: `Không tìm thấy ${selector}` };
      }
      return { ok: true, message: `Đã trỏ tới ${p.label || selector}` };
    }

    case 'admin_export_excel': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'overview' } });
      const btn = await waitAndPointAdminElement('[data-testid="admin-filter-export-excel-btn"]', {
        label: 'Xuất báo cáo Excel',
        click: true,
      });
      return { ok: Boolean(btn), message: btn ? 'Đã xuất báo cáo Excel' : 'Không thấy nút Xuất Excel' };
    }

    // 2. VẬN HÀNH HỆ THỐNG & PHÂN HỆ
    case 'admin_update_config':
    case 'admin_toggle_feature': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'overview' } });
      if (isAdminVisualMode()) {
        const hintSel =
          action.type === 'admin_toggle_feature' && p.feature
            ? `[data-testid="admin-overview-flag-${p.feature}-btn"]`
            : typeof p.peak_hour_mode === 'boolean'
              ? '[data-testid="admin-overview-peak-mode-btn"]'
              : typeof p.registration_open === 'boolean'
                ? '[data-testid="admin-overview-reg-toggle-btn"]'
                : 'Cài đặt vận hành hệ thống';
        await waitAndPointAdminElement(hintSel, { label: action.label || 'Cấu hình vận hành' });
      }

      const current = getCachedSystemConfig();
      const patch: Record<string, any> = { actor_email: admin.email };
      if (action.type === 'admin_toggle_feature' && p.feature) {
        patch.feature_flags = { ...current.feature_flags, [String(p.feature)]: Boolean(p.enabled) };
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
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      const json = await res.json();
      if (json?.config) broadcastSystemConfig(json.config);
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã cập nhật cấu hình', action.label || 'Đã đồng bộ system_config');
      return { ok: true, message: 'Đã cập nhật cấu hình' };
    }

    case 'admin_clear_cache': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'overview' } });
      await waitAndPointAdminElement('[data-testid="admin-overview-clear-cache-btn"]', { label: 'Dọn dẹp bộ nhớ đệm' });
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config/clear-cache`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã dọn sạch Cache', 'Toàn bộ chỉ số CSDL đã được làm mới.');
      return { ok: true, message: 'Đã dọn cache' };
    }

    // 3. QUẢN LÝ NGƯỜI DÙNG
    case 'admin_inspect_user': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${String(p.userIdOrEmail || '').toLowerCase()}"]`, {
        label: `Hồ sơ ${p.userIdOrEmail}`,
      });
      await quantaUIDispatcher.dispatch({
        type: 'ADMIN_INSPECT_USER',
        payload: { userIdOrEmail: String(p.userIdOrEmail || '') },
      });
      return { ok: true, message: `Đã mở hồ sơ ${p.userIdOrEmail}` };
    }

    case 'admin_create_user': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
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
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã tạo tài khoản', `${p.email}`);
      return { ok: true, message: `Đã tạo ${p.email}` };
    }

    case 'admin_lock_user': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${target.email.toLowerCase()}"]`, {
        label: `Khóa ${target.email}`,
      });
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
          lock_reason: String(p.reason || 'Quanta Admin thực thi lệnh khóa'),
          locked_until: lockedUntil,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã khóa tài khoản', `${target.email} (${lockType === 'temporary' ? `${mins} phút` : 'vĩnh viễn'})`);
      return { ok: true, message: `Đã khóa ${target.email}` };
    }

    case 'admin_unlock_user': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${target.email.toLowerCase()}"]`, {
        label: `Mở khóa ${target.email}`,
      });
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/unlock`, { method: 'POST' });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã mở khóa tài khoản', target.email);
      return { ok: true, message: `Đã mở khóa ${target.email}` };
    }

    case 'admin_bulk_lock_unlock': {
      const emails: string[] = Array.isArray(p.emails) ? p.emails : [];
      const userIds: string[] = [];
      for (const em of emails) {
        const u = await resolveUser(em);
        if (u) userIds.push(u.id);
      }
      if (userIds.length === 0) return { ok: false, message: 'Không tìm thấy tài khoản phù hợp' };
      const isLock = p.action !== 'unlock';
      const url = isLock ? `${API_BASE}/admin/users/bulk-lock` : `${API_BASE}/admin/users/bulk-unlock`;
      const body = isLock
        ? {
            user_ids: userIds,
            lock_type: p.lockType === 'permanent' ? 'permanent' : 'temporary',
            lock_reason: String(p.reason || 'Quanta Admin khóa hàng loạt'),
            locked_until:
              p.lockType === 'permanent'
                ? null
                : new Date(Date.now() + Number(p.durationMinutes || 60) * 60_000).toISOString().replace('T', ' ').slice(0, 19),
            actor_email: admin.email,
          }
        : { user_ids: userIds, actor_email: admin.email };
      const res = await apiClient.fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', `Quanta đã ${isLock ? 'khóa' : 'mở khóa'} ${userIds.length} tài khoản`, emails.join(', '));
      return { ok: true, message: `Hoàn tất hàng loạt (${userIds.length})` };
    }

    case 'admin_reset_password': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          new_password: String(p.newPassword || 'QuizGen@2026'),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('success', 'Quanta đã đặt lại mật khẩu', `Tài khoản: ${target.email}`);
      return { ok: true, message: `Đã reset mật khẩu ${target.email}` };
    }

    case 'admin_revoke_session': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      const res = await apiClient.fetch(
        `${API_BASE}/admin/users/${target.id}/revoke-session/${encodeURIComponent(String(p.tokenId || 'all'))}`,
        { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ actor_email: admin.email }) }
      );
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('info', 'Quanta đã thu hồi phiên đăng nhập', target.email);
      return { ok: true, message: `Đã thu hồi phiên của ${target.email}` };
    }

    case 'admin_delete_user': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${target.email.toLowerCase()}"]`, {
        label: `Xóa ${target.email}`,
      });
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}`, { method: 'DELETE' });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã xóa tài khoản', target.email);
      return { ok: true, message: `Đã xóa ${target.email}` };
    }

    // 4. PHÂN QUYỀN RBAC & HẠN MỨC CÁ NHÂN
    case 'admin_change_user_role': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${target.email.toLowerCase()}"]`, {
        label: `Đổi vai trò ${target.email}`,
      });
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: String(p.role || 'lecturer'), actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã đổi vai trò', `${target.email} → ${p.role}`);
      return { ok: true, message: `Đã đổi vai trò ${target.email}` };
    }

    case 'admin_update_rbac_matrix': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'rbac' } });
      const roleKey = p.role === 'head_of_department' ? 'head_of_department' : 'lecturer';
      const permKey = String(p.permissionKey || '');
      const getRes = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`);
      if (!getRes.ok) return { ok: false, message: `HTTP ${getRes.status}` };
      const current = (await getRes.json())?.matrix || {};
      const nextMatrix = {
        ...current,
        [roleKey]: { ...(current[roleKey] || {}), [permKey]: Boolean(p.enabled) },
      };
      const putRes = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ matrix: nextMatrix, actor_email: admin.email }),
      });
      if (!putRes.ok) return { ok: false, message: `HTTP ${putRes.status}` };
      notify?.('success', 'Quanta đã cập nhật Ma trận RBAC', `${roleKey}.${permKey} = ${Boolean(p.enabled)}`);
      return { ok: true, message: 'Đã cập nhật ma trận RBAC' };
    }

    case 'admin_update_user_permissions': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) return { ok: false, message: 'Không tìm thấy tài khoản' };
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/permissions`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          custom_permissions: p.customPermissions || {},
          custom_quota_exams: p.quotaExams ?? null,
          custom_quota_storage_mb: p.quotaStorageMb ?? null,
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('success', 'Quanta đã cập nhật quyền riêng', target.email);
      return { ok: true, message: `Đã lưu quyền riêng cho ${target.email}` };
    }

    // 5. QUẢN TRỊ TOKEN AI
    case 'admin_adjust_user_tokens': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'tokens' } });
      const uidOrEmail = String(p.userIdOrEmail || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/users/${encodeURIComponent(uidOrEmail)}/adjust`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: String(p.action || 'topup'),
          amount: Number(p.amount || 0),
          note: String(p.note || 'Quanta Admin điều chỉnh token'),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã điều chỉnh Token AI', `${uidOrEmail} (${p.action}: ${p.amount})`);
      return { ok: true, message: 'Đã điều chỉnh Token' };
    }

    case 'admin_update_tier_tokens': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'tokens' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/tokens/tier-policies`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tier: String(p.tier || 'FREE'),
          monthly_token_limit: Number(p.monthlyTokenLimit || 200000),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('success', 'Quanta đã cập nhật định mức Token gói', `${p.tier}`);
      return { ok: true, message: 'Đã cập nhật định mức gói' };
    }

    // 6. GÓI CƯỚC, VIETQR & VOUCHER
    case 'admin_approve_order': {
      const order = await resolveOrder(String(p.orderIdOrCode || 'latest'));
      if (!order) return { ok: false, message: 'Không tìm thấy đơn hàng PENDING' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      await waitAndPointAdminElement(`[data-order-code="${order.order_code}"]`, { label: `Duyệt #${order.order_code}` });
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/approve`, { method: 'POST' });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã duyệt đơn VietQR', `#${order.order_code} (${order.user_email})`);
      return { ok: true, message: `Đã duyệt #${order.order_code}` };
    }

    case 'admin_reject_order': {
      const order = await resolveOrder(String(p.orderIdOrCode || 'latest'));
      if (!order) return { ok: false, message: 'Không tìm thấy đơn hàng' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      await waitAndPointAdminElement(`[data-order-code="${order.order_code}"]`, { label: `Từ chối #${order.order_code}` });
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason: String(p.reason || 'Quanta Admin từ chối theo lệnh Admin') }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('info', 'Quanta đã từ chối đơn VietQR', `#${order.order_code}`);
      return { ok: true, message: `Đã từ chối #${order.order_code}` };
    }

    case 'admin_grant_plan': {
      const target = await resolveUser(String(p.userIdOrEmail || ''));
      if (!target) {
        notify?.('warning', 'Không tìm thấy tài khoản', `Không tìm thấy "${p.userIdOrEmail}" để cấp gói.`);
        return { ok: false, message: 'Không tìm thấy tài khoản' };
      }
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'users' } });
      await waitAndPointAdminElement(`[data-user-email="${target.email.toLowerCase()}"]`, {
        label: `Cấp gói ${p.planTier || 'PRO'} cho ${target.email}`,
      });
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/grant-plan`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plan_tier: String(p.planTier || 'PRO_MONTH'),
          duration_days: Number(p.durationDays || 30),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã cấp gói cước', `${target.email} → ${p.planTier}`);
      return { ok: true, message: `Đã cấp gói cho ${target.email}` };
    }

    case 'admin_create_plan': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      const res = await apiClient.fetch(`${API_BASE}/payment/plans`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: String(p.code || 'PRO_CUSTOM'),
          name: String(p.name || 'Gói Cước Mới'),
          price_vnd: Number(p.priceVnd ?? 99000),
          duration_days: Number(p.durationDays ?? 30),
          max_documents: Number(p.maxDocuments ?? 30),
          max_questions_month: Number(p.maxQuestionsMonth ?? 1000),
          max_exams_month: Number(p.maxExamsMonth ?? 100),
          allow_qti_export: true,
          allow_full_bloom: true,
          is_popular: false,
          is_active: true,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã tạo gói cước mới', `${p.name || p.code}`);
      return { ok: true, message: 'Đã tạo gói cước' };
    }

    case 'admin_update_plan': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(String(p.planIdOrCode || ''))}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: p.name,
          price_vnd: p.priceVnd,
          duration_days: p.durationDays,
          is_active: p.isActive,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã cập nhật gói cước', String(p.planIdOrCode || ''));
      return { ok: true, message: 'Đã cập nhật gói' };
    }

    case 'admin_delete_plan': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${encodeURIComponent(String(p.planIdOrCode || ''))}`, {
        method: 'DELETE',
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã xóa gói cước', String(p.planIdOrCode || ''));
      return { ok: true, message: 'Đã xóa gói' };
    }

    case 'admin_create_voucher': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: String(p.code || 'QUIZGEN20'),
          discount_percent: Number(p.discountPercent || 20),
          max_uses: Number(p.maxUses || 50),
          description: String(p.description || 'Voucher tạo bởi Quanta Admin'),
          actor_email: admin.email,
        }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã tạo mã Voucher', `${p.code} (-${p.discountPercent}%)`);
      return { ok: true, message: `Đã tạo voucher ${p.code}` };
    }

    case 'admin_delete_voucher': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'payments' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers/${encodeURIComponent(String(p.voucherIdOrCode || ''))}`, {
        method: 'DELETE',
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('info', 'Quanta đã xóa Voucher', String(p.voucherIdOrCode || ''));
      return { ok: true, message: 'Đã xóa voucher' };
    }

    // 7. ĐỀ THI & KIỂM DUYỆT NỘI DUNG
    case 'admin_inspect_exam': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'exams' } });
      if (p.examIdOrTitle) {
        await waitAndPointAdminElement(String(p.examIdOrTitle), { label: `Đề thi ${p.examIdOrTitle}` });
      }
      return { ok: true, message: 'Đã chuyển sang mục Đề thi' };
    }

    case 'admin_moderate_forum': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'exams' } });
      const postId = String(p.postIdOrTitle || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/forum/${encodeURIComponent(postId)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'hide'), reason: String(p.reason || ''), actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã kiểm duyệt Diễn đàn', `${p.action} bài ${postId}`);
      return { ok: true, message: `Đã ${p.action} bài viết` };
    }

    case 'admin_moderate_qgroup': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'exams' } });
      const gid = String(p.groupIdOrName || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/qgroups/${encodeURIComponent(gid)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'lock'), actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã kiểm duyệt Q-Group', `${p.action} nhóm ${gid}`);
      return { ok: true, message: `Đã ${p.action} nhóm Q-Group` };
    }

    case 'admin_moderate_document': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'exams' } });
      const did = String(p.docIdOrName || '');
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/documents/${encodeURIComponent(did)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: String(p.action || 'approve'), actor_email: admin.email }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã kiểm duyệt Giáo trình', `${p.action} tài liệu ${did}`);
      return { ok: true, message: `Đã ${p.action} giáo trình` };
    }

    // 8. HỖ TRỢ KỸ THUẬT HELPDESK
    case 'admin_resolve_ticket': {
      const ticket = await resolveTicket(String(p.ticketIdOrCode || 'latest'));
      if (!ticket) return { ok: false, message: 'Không tìm thấy ticket' };
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'support' } });
      await waitAndPointAdminElement(`[data-ticket-code="${ticket.ticket_code}"]`, { label: `Ticket #${ticket.ticket_code}` });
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
        body: JSON.stringify({ status: nextStatus, note: `Cập nhật bởi Quanta Admin AI (${admin.fullName})` }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã xử lý Ticket', `#${ticket.ticket_code} → ${nextStatus}`);
      return { ok: true, message: `Đã chuyển ticket #${ticket.ticket_code} sang ${nextStatus}` };
    }

    // 9. DỊCH VỤ & TIẾN TRÌNH NOC
    case 'admin_ping_services': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_PING_SERVICES', payload: { openModal: p.openModal !== false } });
      return { ok: true, message: 'Đã kiểm tra 9 microservices' };
    }

    case 'admin_retry_pipeline': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'pipeline_monitor' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${encodeURIComponent(String(p.documentId || ''))}/retry`, {
        method: 'POST',
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('success', 'Quanta đã chạy lại Pipeline', String(p.documentId || ''));
      return { ok: true, message: 'Đã kích hoạt chạy lại pipeline' };
    }

    case 'admin_cancel_pipeline': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'pipeline_monitor' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${encodeURIComponent(String(p.documentId || ''))}/cancel`, {
        method: 'POST',
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('info', 'Quanta đã hủy Pipeline', String(p.documentId || ''));
      return { ok: true, message: 'Đã hủy pipeline' };
    }

    // 10. AUDIT LOGS
    case 'admin_export_audit_logs': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'audit' } });
      window.open(`${API_BASE}/admin/audit/logs/export`, '_blank');
      notify?.('info', 'Quanta đã mở tải Audit Logs', 'Đang tải xuống tệp nhật ký kiểm toán.');
      return { ok: true, message: 'Đã xuất nhật ký kiểm toán' };
    }

    case 'admin_clear_audit_logs': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab: 'audit' } });
      const res = await apiClient.fetch(`${API_BASE}/admin/audit/logs`, { method: 'DELETE' });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      await reloadAllAdminViews();
      notify?.('success', 'Quanta đã dọn Nhật ký kiểm toán', 'Đã xóa nhật ký cũ theo lệnh Admin.');
      return { ok: true, message: 'Đã xóa nhật ký kiểm toán' };
    }

    // 11. GIAO DIỆN & BẢO MẬT 2FA
    case 'admin_activate_theme': {
      await quantaUIDispatcher.dispatch({ type: 'ADMIN_ACTIVATE_THEME', payload: { themeId: String(p.themeId || 'default') } });
      return { ok: true, message: `Đã kích hoạt giao diện ${p.themeId}` };
    }

    case 'admin_update_2fa_pin': {
      const res = await apiClient.fetch(`${API_BASE}/admin/security/2fa-pin`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_pin: String(p.currentPin || ''), new_pin: String(p.newPin || '') }),
      });
      if (!res.ok) return { ok: false, message: `HTTP ${res.status}` };
      notify?.('success', 'Quanta đã cập nhật mã PIN 2FA', 'Mã bảo mật Secret Command Center đã được thay đổi.');
      return { ok: true, message: 'Đã đổi PIN 2FA' };
    }

    default:
      return { ok: false, message: `Không hỗ trợ hành động ${action.type}` };
  }
}

export async function executeAdminQuantaActions(
  actions: AdminQuantaAction[],
  callbacks?: AdminExecCallbacks
): Promise<AdminWorkflowStep[]> {
  const steps: AdminWorkflowStep[] = actions.map((a, idx) => ({
    index: idx + 1,
    label: a.label || a.type,
    status: idx === 0 ? 'running' : 'pending',
  }));
  if (steps.length === 0) return steps;

  callbacks?.onStepUpdate?.([...steps], 'running');
  let allOk = true;
  for (let i = 0; i < actions.length; i++) {
    steps[i].status = 'running';
    callbacks?.onStepUpdate?.([...steps], 'running');
    const res = await executeSingleAdminAction(actions[i], callbacks);
    steps[i].status = res.ok ? 'done' : 'failed';
    if (!res.ok) allOk = false;
    callbacks?.onStepUpdate?.([...steps], i === actions.length - 1 ? (allOk ? 'completed' : 'failed') : 'running');
  }
  setTimeout(() => hideAdminCursor(), 1400);
  return steps;
}
