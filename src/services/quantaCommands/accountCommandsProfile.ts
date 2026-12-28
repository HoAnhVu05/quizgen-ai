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

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;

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

export function registerAccountManageCommand(register: RegisterFn): void {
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
}
