import apiClient, { API_BASE } from '../apiClient';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  spotlightIfVisible,
} from './helpers';
import { normalizeProfileDelta, type RegisterFn } from './accountCommandsProfile';

export function registerBillingReadCommand(register: RegisterFn): void {
  register('billing.read', async (params: any = {}) => {
    const rawAction = String(params?.action || params?.subAction || params?.operation || 'summary')
      .trim()
      .toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const silentSync = Boolean(params?.silentSync);
    const openModal = params?.openModal !== false;
    const user = getCurrentUserFromStorage();
    const delta = params?.deltaPayload;

    if (rawAction === 'get_profile' || rawAction === 'profile' || rawAction === 'list_prefs' || rawAction === 'prefs' || rawAction === 'preferences') {
      let profile = delta?.profile || params?.profile || null;
      let preferences = delta?.preferences || params?.preferences || null;
      if (!alreadyExecuted) {
        if (rawAction === 'get_profile' || rawAction === 'profile') {
          const res = await apiClient.fetch(`${API_BASE}/auth/me`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
          if (res && res.ok) profile = await res.json().catch(() => null);
        } else {
          const res = await apiClient.fetch(`${API_BASE}/auth/preferences`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
          if (res && res.ok) preferences = await res.json().catch(() => null);
        }
      }
      if (!silentSync) {
        dispatchWindowEvent('quanta:profile-sync', {
          action: rawAction,
          ...(profile ? { updatedProfile: normalizeProfileDelta(profile) } : {}),
          ...(preferences ? { preferences } : {}),
        });
        if (openModal && (rawAction === 'get_profile' || rawAction === 'profile')) {
          dispatchWindowEvent('quanta:open-profile', { tab: params?.tab || 'profile' });
        }
      }
      if (!skipVisual && (rawAction === 'get_profile' || rawAction === 'profile')) {
        await spotlightIfVisible('profile-avatar-upload-btn', 'Hồ sơ cá nhân', 800, { skipVisual });
      }
      return {
        ok: true,
        status: 'read',
        data: { action: rawAction, profile: profile || user, preferences, ...(delta || {}) },
      };
    }

    if (rawAction === 'quota') {
      let subscription = delta?.subscription || params?.subscription || null;
      let tokenQuota = delta?.tokenQuota || params?.tokenQuota || subscription?.tokenQuota || null;
      if (!alreadyExecuted && !tokenQuota) {
        const uid = String(params?.userId || user.id || '').trim();
        const email = String(params?.userEmail || user.email || '').trim();
        const qs = new URLSearchParams();
        if (uid) qs.set('user_id', uid);
        if (email) qs.set('email', email);
        const qStr = qs.toString() ? `?${qs.toString()}` : '';
        const res = await apiClient.fetch(`${API_BASE}/payment/subscription/my${qStr}`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
        if (res && res.ok) {
          subscription = await res.json().catch(() => null);
          tokenQuota = subscription?.tokenQuota || subscription;
        }
      }
      if (!silentSync) {
        dispatchWindowEvent('quanta:payment-sync', { action: 'quota', subscription, tokenQuota });
      }
      return {
        ok: true,
        status: 'read',
        data: { action: 'quota', subscription, tokenQuota, ...(delta || {}) },
      };
    }

    if (rawAction === 'list_tickets' || rawAction === 'tickets' || rawAction === 'ticket_detail') {
      let tickets = delta?.tickets || params?.tickets || null;
      let ticket = delta?.ticket || params?.ticket || null;
      const tid = String(params?.ticketId || params?.ticket_id || params?.id || '').trim();
      if (!alreadyExecuted) {
        if (rawAction === 'ticket_detail' && tid) {
          const res = await apiClient.fetch(`${API_BASE}/support/tickets/${encodeURIComponent(tid)}`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
          if (res && res.ok) ticket = await res.json().catch(() => null);
        } else {
          const res = await apiClient.fetch(`${API_BASE}/support/tickets`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null);
          if (res && res.ok) {
            const j = await res.json().catch(() => null);
            tickets = Array.isArray(j) ? j : j?.tickets || [];
          }
        }
      }
      if (!silentSync) {
        dispatchWindowEvent('quanta:support-sync', { action: rawAction, tickets, ticket });
      }
      return {
        ok: true,
        status: 'read',
        data: { action: rawAction, tickets, ticket, ...(delta || {}) },
      };
    }

    if (rawAction === 'plans' || rawAction === 'list_plans' || rawAction === 'open_pricing') {
      let plans = delta?.plans || params?.plans;
      if (!alreadyExecuted && !plans) {
        const res = await apiClient.fetch(`${API_BASE}/payment/plans`, { headers: { 'X-Quanta-Silent': '1' } });
        const resJson = await res.json().catch(() => null);
        if (!res.ok) {
          return { ok: false, status: 'failed', error: resJson?.detail || `Không tải được bảng giá (${res.status}).` };
        }
        plans = resJson?.plans || [];
      }
      if (openModal && !silentSync) {
        dispatchWindowEvent('quanta:open-pricing', { plans });
        dispatchWindowEvent('quizgen:open-pricing-modal', { plans });
      }
      if (!silentSync) {
        dispatchWindowEvent('quanta:payment-sync', { action: rawAction, plans });
      }
      if (!skipVisual) {
        await spotlightIfVisible('pricing-modal', 'Bảng giá gói cước', 800, { skipVisual });
      }
      return { ok: true, status: 'read', data: { action: rawAction, plans, ...(delta || {}) } };
    }

    let subData = delta?.subscription || params?.subscription || null;
    let ordersData = delta?.orders || params?.orders || null;
    if (!alreadyExecuted && (!subData || !ordersData)) {
      const uid = String(params?.userId || user.id || '').trim();
      const email = String(params?.userEmail || user.email || '').trim();
      const qs = new URLSearchParams();
      if (uid) qs.set('user_id', uid);
      if (email) qs.set('email', email);
      const qStr = qs.toString() ? `?${qs.toString()}` : '';
      const [subRes, ordRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/payment/subscription/my${qStr}`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null),
        apiClient.fetch(`${API_BASE}/payment/orders/history${qStr}`, { headers: { 'X-Quanta-Silent': '1' } }).catch(() => null),
      ]);
      if (subRes && subRes.ok) subData = await subRes.json().catch(() => null);
      if (ordRes && ordRes.ok) ordersData = (await ordRes.json().catch(() => null))?.orders || [];
    }

    if (openModal && !silentSync) {
      dispatchWindowEvent('quanta:open-billing', { tab: rawAction, subscription: subData, orders: ordersData });
    }
    if (!silentSync) {
      dispatchWindowEvent('quanta:payment-sync', { action: rawAction, subscription: subData, orders: ordersData });
    }
    if (!skipVisual) {
      await spotlightIfVisible('sidebar-account-modal', 'Thông tin gói cước & Lịch sử thanh toán', 800, { skipVisual });
    }
    return {
      ok: true,
      status: 'read',
      data: {
        action: rawAction,
        subscription: subData,
        orders: ordersData,
        ...(delta && typeof delta === 'object' ? delta : {}),
      },
    };
  });
}
