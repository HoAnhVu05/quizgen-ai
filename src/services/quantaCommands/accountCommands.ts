import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler } from '../quantaCommandRegistry';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import type { VisualStep } from '../quantaVisualPlayer';
import { hydrateNotificationPrefsFromServer } from '../../utils/notificationPrefs';
import { pushUserPreferencesToServer } from '../../utils/userPreferencesSync';
import { clearUserAvatarSync, saveUserAvatarSync } from '../../utils/avatarHelper';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;

export function normalizeProfileDelta(raw: any): Record<string, any> {
  if (!raw || typeof raw !== 'object') return {};
  const mapped: Record<string, any> = {
    email: raw.email,
    fullName: raw.fullName ?? raw.full_name,
    academicTitle: raw.academicTitle ?? raw.academic_title,
    staffId:
      raw.staffId ??
      raw.staff_id ??
      raw.lecturerId ??
      raw.lecturer_id ??
      raw.lecturerCode ??
      raw.lecturer_code ??
      raw.teacherId ??
      raw.teacherCode,
    academicPosition: raw.academicPosition ?? raw.academic_position,
    university: raw.university,
    faculty: raw.faculty,
    department: raw.department,
    phoneNumber: raw.phoneNumber ?? raw.phone_number ?? raw.phone,
    officeRoom: raw.officeRoom ?? raw.office_room ?? raw.office,
    primarySubjects: raw.primarySubjects ?? raw.primary_subjects ?? raw.subjects,
    researchInterests: raw.researchInterests ?? raw.research_interests ?? raw.researchFocus,
    bio: raw.bio,
    avatarUrl: raw.avatarUrl ?? raw.avatar_url,
  };
  const clean: Record<string, any> = {};
  for (const [k, v] of Object.entries(mapped)) {
    if (v !== undefined) clean[k] = v;
  }
  return clean;
}

function persistLocalProfilePatch(patch: Record<string, any>, fallbackEmail?: string): void {
  if (Object.keys(patch).length === 0) return;
  for (const store of [
    typeof sessionStorage !== 'undefined' ? sessionStorage : null,
    typeof localStorage !== 'undefined' ? localStorage : null,
  ]) {
    if (!store) continue;
    try {
      const raw = store.getItem('quizgen_user');
      if (!raw) continue;
      const prev = JSON.parse(raw);
      store.setItem('quizgen_user', JSON.stringify({ ...prev, ...patch }));
    } catch {}
  }
  const targetEmail = String(patch.email || fallbackEmail || '').trim().toLowerCase();
  if (targetEmail && patch.avatarUrl !== undefined) {
    if (patch.avatarUrl) {
      saveUserAvatarSync(targetEmail, String(patch.avatarUrl));
    } else {
      clearUserAvatarSync(targetEmail);
    }
  }
}

function buildProfileReplaySteps(profile: Record<string, any>): VisualStep[] {
  const steps: VisualStep[] = [
    {
      kind: 'open_modal',
      triggerTestId: 'sidebar-profile-btn',
      modalTestId: 'profile-modal',
      label: 'Mở Hồ sơ cá nhân',
    },
  ];
  if (profile.fullName) {
    steps.push({ kind: 'type', testId: 'profile-name-input', text: String(profile.fullName), mode: 'replace', label: 'Cập nhật họ tên' });
  }
  if (profile.staffId) {
    steps.push({ kind: 'type', testId: 'profile-staffid-input', text: String(profile.staffId), mode: 'replace', label: 'Cập nhật mã cán bộ' });
  }
  if (profile.academicPosition) {
    steps.push({ kind: 'type', testId: 'profile-position-input', text: String(profile.academicPosition), mode: 'replace', label: 'Cập nhật chức vụ' });
  }
  if (profile.phoneNumber) {
    steps.push({ kind: 'type', testId: 'profile-phone-input', text: String(profile.phoneNumber), mode: 'replace', label: 'Cập nhật số điện thoại' });
  }
  if (profile.bio) {
    steps.push({ kind: 'type', testId: 'profile-bio-input', text: String(profile.bio), mode: 'replace', label: 'Cập nhật tiểu sử' });
  }

  const hasAcademic = Boolean(
    profile.university || profile.faculty || profile.department || profile.officeRoom || profile.primarySubjects || profile.researchInterests
  );
  if (hasAcademic) {
    steps.push({
      kind: 'open_modal',
      triggerTestId: 'profile-tab-academic-btn',
      modalTestId: 'profile-dept-input',
      label: 'Chuyển tab Học thuật',
    });
    if (profile.university) {
      steps.push({ kind: 'type', testId: 'profile-univ-input', text: String(profile.university), mode: 'replace', label: 'Cập nhật trường' });
    }
    if (profile.faculty) {
      steps.push({ kind: 'type', testId: 'profile-faculty-input', text: String(profile.faculty), mode: 'replace', label: 'Cập nhật khoa' });
    }
    if (profile.department) {
      steps.push({ kind: 'type', testId: 'profile-dept-input', text: String(profile.department), mode: 'replace', label: 'Cập nhật bộ môn' });
    }
    if (profile.officeRoom) {
      steps.push({ kind: 'type', testId: 'profile-office-input', text: String(profile.officeRoom), mode: 'replace', label: 'Cập nhật phòng làm việc' });
    }
  }

  steps.push({
    kind: 'fake_click',
    testId: 'profile-save-btn',
    closeTestId: 'profile-modal-close-btn',
    label: 'Lưu thay đổi hồ sơ',
  });
  return steps;
}

/**
 * Đăng ký nhóm lệnh Tài khoản & Thanh toán (`account.manage`, `payment.manage`).
 */
export function registerAccountCommands(register: RegisterFn): void {
  register('account.manage', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const rawAction = String(params?.action || params?.subAction || params?.operation || 'get_profile')
      .trim()
      .toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);

    if (rawAction === 'get_profile' || rawAction === 'open_profile' || rawAction === 'open_change_password') {
      const tab = rawAction === 'open_change_password'
        ? 'security'
        : params?.tab === 'security' || params?.tab === 'academic'
        ? params.tab
        : 'profile';
      if (!skipNavigate) {
        dispatchWindowEvent('quanta:open-profile', { tab });
      }
      if (!skipVisual && QuantaDOMOperator.isVisualMode()) {
        await spotlightIfVisible(
          tab === 'security' ? 'profile-tab-security-btn' : 'profile-avatar-upload-btn',
          rawAction === 'open_change_password'
            ? 'Mục Đổi mật khẩu'
            : tab === 'security'
            ? 'Tab Bảo mật Hồ sơ'
            : 'Hồ sơ cá nhân',
          800,
          { skipVisual }
        );
      }
      return { ok: true, status: 'opened', data: { action: rawAction, tab, user } };
    }

    if (rawAction === 'update_profile') {
      const rawSource = params?.deltaPayload || params?.updatedProfile || params?.updates || params;
      const unwrappedSource =
        rawSource && typeof rawSource === 'object' && rawSource.user && typeof rawSource.user === 'object'
          ? { ...rawSource, ...rawSource.user }
          : rawSource;
      const normalizedProfile = normalizeProfileDelta(unwrappedSource);
      if (!skipVisual && !skipNavigate && QuantaDOMOperator.isVisualMode() && !params?.visualSteps) {
        dispatchWindowEvent('quanta:open-profile', { tab: 'profile' });
      }
      const steps = params?.visualSteps || buildProfileReplaySteps(normalizedProfile);

      return await playCommandWithReplay(
        steps,
        async () => {
          let finalProfile = { ...normalizedProfile };
          const email = finalProfile.email || user.email;
          if (!alreadyExecuted) {
            if (!email) {
              return { ok: false, status: 'unauthorized', error: 'Không xác định được email tài khoản để cập nhật hồ sơ.' };
            }
            const bodyPayload: Record<string, any> = {
              email,
              ...(finalProfile.fullName !== undefined ? { full_name: finalProfile.fullName } : {}),
              ...(finalProfile.academicTitle !== undefined ? { academic_title: finalProfile.academicTitle } : {}),
              ...(finalProfile.staffId !== undefined ? { staff_id: finalProfile.staffId } : {}),
              ...(finalProfile.academicPosition !== undefined ? { academic_position: finalProfile.academicPosition } : {}),
              ...(finalProfile.university !== undefined ? { university: finalProfile.university } : {}),
              ...(finalProfile.faculty !== undefined ? { faculty: finalProfile.faculty } : {}),
              ...(finalProfile.department !== undefined ? { department: finalProfile.department } : {}),
              ...(finalProfile.phoneNumber !== undefined ? { phone_number: finalProfile.phoneNumber } : {}),
              ...(finalProfile.officeRoom !== undefined ? { office_room: finalProfile.officeRoom } : {}),
              ...(finalProfile.primarySubjects !== undefined ? { primary_subjects: finalProfile.primarySubjects } : {}),
              ...(finalProfile.researchInterests !== undefined ? { research_interests: finalProfile.researchInterests } : {}),
              ...(finalProfile.bio !== undefined ? { bio: finalProfile.bio } : {}),
              ...(finalProfile.avatarUrl !== undefined ? { avatar_url: finalProfile.avatarUrl } : {}),
            };
            const res = await apiClient.fetch(`${API_BASE}/auth/profile`, {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(bodyPayload),
            });
            if (!res.ok) {
              const errJson = await res.json().catch(() => null);
              return {
                ok: false,
                status: 'failed',
                error: errJson?.detail || `Cập nhật hồ sơ thất bại (${res.status}).`,
                data: { httpStatus: res.status },
              };
            }
            const resJson = await res.json().catch(() => null);
            if (resJson && typeof resJson === 'object') {
              finalProfile = { ...finalProfile, ...normalizeProfileDelta(resJson.user || resJson) };
            }
          }

          persistLocalProfilePatch(finalProfile, email);
          if (email && ('avatarUrl' in finalProfile)) {
            const nextAv = String(finalProfile.avatarUrl || '').trim();
            if (nextAv) saveUserAvatarSync(email, nextAv);
            else clearUserAvatarSync(email);
          }
          dispatchWindowEvent('quanta:profile-sync', { updatedProfile: finalProfile });
          return { ok: true, status: 'updated', data: { action: 'update_profile', updatedProfile: finalProfile } };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'toggle_particles' || rawAction === 'set_prefs' || rawAction === 'set_preferences') {
      let nextParticles: boolean | undefined =
        typeof params?.showParticles === 'boolean'
          ? params.showParticles
          : typeof params?.enabled === 'boolean'
          ? params.enabled
          : undefined;
      if (nextParticles === undefined && rawAction === 'toggle_particles' && typeof localStorage !== 'undefined') {
        try {
          nextParticles = localStorage.getItem('quizgen_show_particles') === 'false';
        } catch {}
      }
      if (typeof nextParticles === 'boolean') {
        if (typeof localStorage !== 'undefined') {
          try {
            localStorage.setItem('quizgen_show_particles', String(nextParticles));
          } catch {}
        }
        dispatchWindowEvent('quanta:toggle-particles', { enabled: nextParticles });
        dispatchWindowEvent('quanta:set-particles', { enabled: nextParticles });
        if (!alreadyExecuted) {
          await pushUserPreferencesToServer({ showParticles: nextParticles });
        }
        if (!skipVisual) {
          await spotlightIfVisible('topheader-particle-toggle-btn', 'Hiệu ứng hạt nền', 800, { skipVisual });
        }
      }
      if (typeof params?.visualMode === 'boolean') {
        QuantaDOMOperator.setVisualMode(params.visualMode);
      }
      if (Array.isArray(params?.mutedGroups) || Array.isArray(params?.pinnedGroups)) {
        hydrateNotificationPrefsFromServer(params.mutedGroups, params.pinnedGroups, user.email);
        if (!alreadyExecuted) {
          await pushUserPreferencesToServer({
            ...(Array.isArray(params.mutedGroups) ? { mutedGroups: params.mutedGroups } : {}),
            ...(Array.isArray(params.pinnedGroups) ? { pinnedGroups: params.pinnedGroups } : {}),
          });
        }
      }
      return {
        ok: true,
        status: 'updated',
        data: { action: rawAction, showParticles: nextParticles, visualMode: params?.visualMode },
      };
    }

    if (rawAction === 'revoke_sessions') {
      if (!skipVisual && !skipNavigate && QuantaDOMOperator.isVisualMode() && !params?.visualSteps) {
        dispatchWindowEvent('quanta:open-profile', { tab: 'security' });
      }
      const steps: VisualStep[] = params?.visualSteps || [
        { kind: 'open_modal', triggerTestId: 'sidebar-profile-btn', modalTestId: 'profile-modal', label: 'Mở tab Bảo mật' },
        { kind: 'cursor', testId: 'profile-tab-security-btn', label: 'Chọn tab Bảo mật' },
        { kind: 'fake_click', testId: 'profile-revoke-sessions-btn', closeTestId: 'profile-modal-close-btn', label: 'Thu hồi phiên thiết bị khác' },
      ];
      return await playCommandWithReplay(
        steps,
        async () => {
          let serverData: Record<string, any> = {};
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/auth/revoke-other-sessions`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ refresh_token: apiClient.getRefreshToken() || '' }),
            });
            if (!res.ok) {
              const errJson = await res.json().catch(() => null);
              return {
                ok: false,
                status: 'failed',
                error: errJson?.detail || `Không thể đăng xuất các thiết bị khác (${res.status}).`,
              };
            }
            const resJson = await res.json().catch(() => null);
            if (resJson && typeof resJson === 'object') {
              serverData = resJson;
            }
          }
          dispatchWindowEvent('quanta:profile-sync', { revokedOtherSessions: true, ...(params?.deltaPayload || {}) });
          return {
            ok: true,
            status: 'revoked',
            data: { action: 'revoke_sessions', ...serverData, ...(params?.deltaPayload || {}) },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    return { ok: false, status: 'invalid_params', error: `Hành động account.manage không hợp lệ: "${rawAction}".` };
  });

  register('payment.manage', async (params: any = {}) => {
    const rawAction = String(params?.action || params?.subAction || params?.operation || 'open_pricing')
      .trim()
      .toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const silentSync = Boolean(params?.silentSync);
    const user = getCurrentUserFromStorage();

    if (rawAction === 'open_pricing' || rawAction === 'list_plans') {
      const planCode = params?.planCode ? String(params.planCode).trim().toUpperCase() : undefined;
      dispatchWindowEvent('quanta:open-pricing', { planCode, plans: params?.deltaPayload?.plans || params?.plans });
      dispatchWindowEvent('quizgen:open-pricing-modal', { planCode });
      if (!skipVisual) {
        if (planCode) {
          await spotlightIfVisible(`pricing-select-${planCode.toLowerCase()}-btn`, `Gói ${planCode}`, 800, { skipVisual });
        } else {
          await spotlightIfVisible('pricing-modal', 'Bảng giá & Gói cước', 800, { skipVisual });
        }
      }
      return { ok: true, status: 'opened', data: { action: rawAction, view: 'pricing', planCode } };
    }

    if (rawAction === 'open_billing' || rawAction === 'my_subscription' || rawAction === 'order_history') {
      dispatchWindowEvent('quanta:open-billing', { tab: rawAction, ...(params?.deltaPayload || {}) });
      dispatchWindowEvent('quanta:payment-sync', { action: rawAction, ...(params?.deltaPayload || {}) });
      if (!skipVisual) {
        await spotlightIfVisible('sidebar-account-modal', 'Gói cước & Lịch sử thanh toán', 800, { skipVisual });
      }
      return { ok: true, status: 'opened', data: { action: rawAction, view: 'billing', ...(params?.deltaPayload || {}) } };
    }

    if (rawAction === 'validate_voucher') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let voucherInfo = params?.deltaPayload || null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const code = String(params?.voucherCode || params?.code || '').trim();
            if (!code) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu mã ưu đãi để kiểm tra.' };
            }
            const res = await apiClient.fetch(`${API_BASE}/payment/vouchers/validate`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                code,
                ...(params?.planId !== undefined ? { plan_id: params.planId } : {}),
                ...(params?.planCode !== undefined ? { plan_code: params.planCode } : {}),
              }),
            });
            httpStatus = res.status;
            const resJson = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: resJson?.detail || `Kiểm tra mã ưu đãi thất bại (${res.status}).`,
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
            voucherInfo = resJson || { code };
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', { action: 'validate_voucher', voucher: voucherInfo });
          }
          return { ok: true, status: 'validated', data: { action: 'validate_voucher', voucher: voucherInfo, httpStatus } };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'create_order') {
      let order =
        params?.order ||
        params?.orderData ||
        (params?.deltaPayload?.order_id ? params.deltaPayload : params?.deltaPayload?.order) ||
        null;
      let httpStatus = 200;

      if (!order && !alreadyExecuted) {
        if (params?.confirmed !== true) {
          return {
            ok: false,
            status: 'confirmation_required',
            error: 'Cần xác nhận của người dùng trước khi tạo đơn thanh toán.',
          };
        }
        const res = await apiClient.fetch(`${API_BASE}/payment/orders/create`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...(params?.planCode !== undefined ? { plan_code: params.planCode } : {}),
            ...(params?.planId !== undefined ? { plan_id: params.planId } : {}),
            ...(params?.voucherCode !== undefined ? { voucher_code: params.voucherCode } : {}),
            user_id: params?.userId || user.id,
            user_email: params?.userEmail || user.email,
            user_name: params?.userName || user.fullName,
            payment_method: params?.paymentMethod || 'VIETQR',
          }),
        });
        httpStatus = res.status;
        const resJson = await res.json().catch(() => null);
        if (!res.ok) {
          return {
            ok: false,
            status: 'failed',
            error: resJson?.detail || `Không thể tạo đơn thanh toán (${res.status}).`,
            data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
          };
        }
        order = resJson;
      }

      if (!order) {
        return { ok: false, status: 'not_found', error: 'Không có thông tin đơn thanh toán để hiển thị mã QR.' };
      }

      const isInstantActivated = Boolean(
        params?.instantActivated ||
          order?.instantActivated ||
          order?.instant_activated ||
          String(order?.status || '').toUpperCase() === 'COMPLETED' ||
          (Number(order?.amount_vnd ?? order?.final_amount ?? -1) === 0 && !order?.qr_url)
      );
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!silentSync) {
            if (!isInstantActivated) {
              dispatchWindowEvent('quanta:open-payment-qr', { order });
            }
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'create_order',
              order,
              ...(isInstantActivated ? { refreshSubscription: true, instantActivated: true } : {}),
            });
          }
          if (!skipVisual && !isInstantActivated) {
            await spotlightIfVisible('payment-qr-modal', 'Thanh toán VietQR', 800, { skipVisual });
          }
          return {
            ok: true,
            status: isInstantActivated ? 'instant_activated' : 'order_ready',
            data: { action: 'create_order', order, ...(isInstantActivated ? { instantActivated: true } : {}), httpStatus },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'confirm_order' || rawAction === 'demo_confirm') {
      const orderId = String(
        params?.orderId || params?.order_id || params?.orderCode || params?.deltaPayload?.order_id || ''
      ).trim();
      if (!orderId && !alreadyExecuted) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã đơn hàng để xác nhận thanh toán.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resultData: any = params?.deltaPayload || {};
          let httpStatus = 200;
          if (!alreadyExecuted) {
            if (params?.tryAutoDetect !== false) {
              const autoRes = await apiClient.fetch(
                `${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/auto-detect`,
                { method: 'POST' }
              );
              if (autoRes.ok) {
                const autoJson = await autoRes.json().catch(() => null);
                if (autoJson?.status === 'COMPLETED') {
                  if (!silentSync) {
                    dispatchWindowEvent('quanta:payment-sync', {
                      action: 'confirm_order',
                      orderId,
                      order: autoJson,
                      refreshSubscription: true,
                    });
                  }
                  return {
                    ok: true,
                    status: 'confirmed',
                    data: { action: 'confirm_order', orderId, httpStatus: autoRes.status, ...autoJson },
                  };
                }
              }
            }
            const confirmRes = await apiClient.fetch(
              `${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/confirm`,
              { method: 'POST' }
            );
            httpStatus = confirmRes.status;
            const confirmJson = await confirmRes.json().catch(() => null);
            if (!confirmRes.ok) {
              return {
                ok: false,
                status: 'failed',
                error: confirmJson?.detail || 'Chưa nhận diện được số dư. Vui lòng thử lại sau 3-5 giây.',
                data: {
                  httpStatus: confirmRes.status,
                  detail: confirmJson?.detail,
                  ...(confirmJson && typeof confirmJson === 'object' ? confirmJson : {}),
                },
              };
            }
            resultData = confirmJson || {};
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'confirm_order',
              orderId,
              order: resultData,
              refreshSubscription: true,
            });
          }
          return {
            ok: true,
            status: 'confirmed',
            data: {
              action: 'confirm_order',
              orderId,
              httpStatus,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'cancel_order') {
      const orderId = String(
        params?.orderId || params?.order_id || params?.orderCode || params?.deltaPayload?.order_id || ''
      ).trim();
      if (!orderId && !alreadyExecuted) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã đơn hàng để hủy thanh toán.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resultData: any = params?.deltaPayload || {};
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/cancel`, {
              method: 'POST',
            });
            httpStatus = res.status;
            const resJson = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: resJson?.detail || `Không thể hủy đơn hàng (${res.status}).`,
                data: {
                  httpStatus: res.status,
                  detail: resJson?.detail,
                  ...(resJson && typeof resJson === 'object' ? resJson : {}),
                },
              };
            }
            resultData = resJson || {};
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'cancel_order',
              orderId,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            });
          }
          return {
            ok: true,
            status: 'cancelled',
            data: {
              action: 'cancel_order',
              orderId,
              httpStatus,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    return { ok: false, status: 'invalid_params', error: `Hành động payment.manage không hợp lệ: "${rawAction}".` };
  });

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
