import type { CommandHandler, CommandResult } from '../quantaCommandRegistry';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { QuantaTreeRunner } from '../quantaTreeRunner';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import { ScreenId } from '../../types';
import {
  dispatchWindowEvent,
  navigateToScreen,
  playCommandWithReplay,
  resolveSafeScreenTarget,
  spotlightIfVisible,
  waitForScreenReady,
} from './helpers';
import { normalizeProfileDelta } from './accountCommands';
import { saveUserAvatarSync, clearUserAvatarSync } from '../../utils/avatarHelper';
import uiVerbs from '../../config/quantaUIVerbs.json';

const INTERACT_VERB_SET = new Set<string>(uiVerbs.interactVerbs || []);

const SYNC_DOMAIN_EVENT_MAP: Record<string, string> = {
  forum: 'quanta:forum-sync',
  qgroup: 'quanta:qgroup-sync',
  textbook: 'quanta:textbook-sync',
  doc: 'quanta:textbook-sync',
  exam: 'quanta:qbank-action',
  qbank: 'quanta:qbank-action',
  support: 'quanta:support-sync',
  profile: 'quanta:profile-sync',
  account: 'quanta:profile-sync',
  payment: 'quanta:payment-sync',
  billing: 'quanta:payment-sync',
  study_groups: 'quanta:study-groups-sync',
  studyGroup: 'quanta:study-groups-sync',
  study_group: 'quanta:study-groups-sync',
  theme: 'quanta:set-particles',
  dashboard: 'quanta:dashboard-sync',
};

type RegisterFn = (id: string, handler: CommandHandler) => () => void;
type RunFn = (id: string, params?: any) => Promise<CommandResult>;

/**
 * Đăng ký nhóm lệnh điều hướng bề mặt & tương tác DOM phổ quát (`ui.openView`, `ui.navigate`, `ui.interact`).
 */
export function registerUiCommands(register: RegisterFn, run: RunFn): void {
  const openViewHandler: CommandHandler = async (params: any = {}) => {
    const opts = typeof params === 'string' ? { targetScreen: params } : params || {};
    const actionType = String(opts.actionType || opts.action || 'navigate').trim();
    if (INTERACT_VERB_SET.has(actionType)) {
      return await run('ui.interact', { ...opts, actionType });
    }
    const screen = (opts.screen || opts.targetScreen) as ScreenId | undefined;
    const step = opts.step !== undefined ? Number(opts.step) : undefined;

    if (actionType === 'open_document_preview' || actionType === 'delete_document') {
      return run('doc.manage', {
        action: actionType === 'delete_document' ? 'delete' : 'preview',
        documentId: opts.documentId,
        documentName: opts.documentName || opts.targetName,
        pageNumber: opts.pageNumber,
      });
    }

    if (actionType === 'wait_for') {
      return run('ui.interact', { ...opts, actionType: 'wait_for' });
    }

    if (actionType === 'click' && (opts.elementId || opts.targetName || opts.selector)) {
      return run('ui.interact', { ...opts, actionType: 'click' });
    }

    if (actionType === 'open_profile') {
      const tab = opts.tab === 'security' || opts.tab === 'academic' ? opts.tab : 'profile';
      dispatchWindowEvent('quanta:open-profile', { tab });
      if (QuantaDOMOperator.isVisualMode()) {
        await spotlightIfVisible(
          tab === 'security' ? 'profile-tab-security-btn' : 'profile-avatar-upload-btn',
          tab === 'security' ? 'Tab Bảo mật Hồ sơ' : 'Hồ sơ cá nhân'
        );
      }
      return { ok: true, status: 'opened', data: { view: 'profile', tab } };
    }

    if (actionType === 'open_pricing') {
      const planCode = opts.planCode ? String(opts.planCode).trim().toUpperCase() : undefined;
      dispatchWindowEvent('quanta:open-pricing', { planCode });
      dispatchWindowEvent('quizgen:open-pricing-modal', { planCode });
      if (planCode && ['PRO_MONTH', 'PRO_YEAR', 'ENTERPRISE'].includes(planCode)) {
        const planBtnId = `pricing-select-${planCode.toLowerCase()}-btn`;
        if (typeof document !== 'undefined' && document.querySelector(`[data-testid="${planBtnId}"]`)) {
          await QuantaTreeRunner.clickAddress(planBtnId);
        }
      }
      return { ok: true, status: 'opened', data: { view: 'pricing', planCode } };
    }

    if (actionType === 'open_billing') {
      dispatchWindowEvent('quanta:open-billing', {});
      await spotlightIfVisible('sidebar-account-modal', 'Gói cước & Lịch sử thanh toán');
      return { ok: true, status: 'opened', data: { view: 'billing' } };
    }

    if (actionType === 'open_support_tab') {
      await navigateToScreen('support');
      const tab = opts.tab || (opts.title || opts.description ? 'create_ticket' : 'faq');
      dispatchWindowEvent('quanta:open-support-tab', {
        tab,
        keyword: opts.keyword || opts.text,
        title: opts.title,
        description: opts.description,
        category: opts.category,
      });
      return { ok: true, status: 'opened', data: { view: 'support', tab } };
    }

    if (actionType === 'toggle_particles') {
      let desired: boolean | undefined =
        typeof opts.enabled === 'boolean' ? opts.enabled : undefined;
      if (desired === undefined && typeof localStorage !== 'undefined') {
        try {
          desired = localStorage.getItem('quizgen_show_particles') === 'false';
        } catch {}
      }
      dispatchWindowEvent('quanta:toggle-particles', { enabled: desired });
      dispatchWindowEvent('quanta:set-particles', { enabled: desired });
      await spotlightIfVisible('topheader-particle-toggle-btn', 'Hiệu ứng hạt nền');
      return { ok: true, status: 'toggled', data: { view: 'particles', enabled: desired } };
    }

    if (actionType === 'open_textbook_snipper') {
      const current = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
      const preferred = resolveSafeScreenTarget(opts.targetScreen) || (current === 'review' || current === 'bank' ? current : 'upload');
      await navigateToScreen(preferred);
      if (typeof document !== 'undefined') {
        const snipperBtn = document.querySelector<HTMLElement>(
          '[data-testid$="-snipper-btn"], [data-testid*="-snipper-"][data-testid$="-btn"]'
        );
        if (snipperBtn && QuantaDOMOperator.isVisible(snipperBtn) && !QuantaDOMOperator.isElementDisabled(snipperBtn)) {
          await QuantaDOMOperator.click(snipperBtn, { label: 'Mở công cụ cắt ảnh giáo trình' });
        } else {
          await spotlightIfVisible(
            preferred === 'bank'
              ? 'qbank-studio-header'
              : preferred === 'review'
              ? 'review-main-workspace'
              : 'textbook-main-screen',
            'Cắt ảnh giáo trình'
          );
        }
      }
      return { ok: true, status: 'opened', data: { view: 'textbook_snipper', documentId: opts.documentId } };
    }

    if (actionType === 'refresh_dashboard') {
      await navigateToScreen('dashboard');
      dispatchWindowEvent('quanta:dashboard-sync', { ...(opts.deltaPayload || {}) });
      await spotlightIfVisible('dashboard-hero-generate-btn', 'Làm mới Bảng điều khiển');
      return { ok: true, status: 'refreshed', data: { view: 'dashboard' } };
    }

    if (step && Number.isFinite(step)) {
      const okStep = await quantaUIDispatcher.dispatch({
        type: 'NAVIGATE_STEP',
        payload: { step },
      });
      return {
        ok: Boolean(okStep),
        status: okStep ? 'navigated' : 'no_handler',
        data: { step },
        ...(okStep ? {} : { error: `Không thể chuyển sang Bước ${step}.` }),
      };
    }

    if (!screen) {
      return {
        ok: false,
        status: 'invalid_params',
        error: 'Thiếu tên màn hình đích (screen).',
      };
    }

    if (['profile.modal', 'profile', 'pricing.modal', 'pricing', 'billing.modal', 'billing'].includes(String(screen).trim())) {
      resolveSafeScreenTarget(String(screen));
      return { ok: true, status: 'opened', data: { modal: screen } };
    }

    const safeScreen = resolveSafeScreenTarget(String(screen));
    if (!safeScreen) {
      return {
        ok: false,
        status: 'invalid_params',
        error: `Màn hình đích "${screen}" không hợp lệ.`,
      };
    }

    const tab = opts.tab ? String(opts.tab).trim().toLowerCase() : '';
    if (safeScreen === 'upload' && (tab === 'my' || tab === 'library' || tab === 'qgroup') && typeof localStorage !== 'undefined') {
      try {
        localStorage.setItem('quizgen_textbook_tab', tab);
      } catch {}
    }

    dispatchWindowEvent('quanta:close-global-modals', { targetScreen: safeScreen });
    const dispatched = await quantaUIDispatcher.dispatch({
      type: 'NAVIGATE_SCREEN',
      payload: { screen: safeScreen },
    });
    if (dispatched && tab) {
      dispatchWindowEvent('quanta:switch-screen-tab', { screen: safeScreen, tab });
      if (safeScreen === 'support') {
        dispatchWindowEvent('quanta:open-support-tab', { tab });
      }
    }
    return {
      ok: Boolean(dispatched),
      status: dispatched ? 'navigated' : 'no_handler',
      data: { screen: safeScreen, ...(tab ? { tab } : {}) },
      ...(dispatched ? {} : { error: `Không thể điều hướng tới màn hình "${safeScreen}".` }),
    };
  };

  register('ui.openView', openViewHandler);
  register('ui.navigate', openViewHandler);

  register('openapi.sync', async (params: any = {}) => {
    const syncDomain = String(params?.syncDomain || params?.domain || '').trim().toLowerCase();
    const deltaPayload = params?.deltaPayload ?? params?.delta ?? {};
    const safeScreen = resolveSafeScreenTarget(params?.targetScreen || params?.screen);
    if (safeScreen) {
      await navigateToScreen(safeScreen);
    }

    return await playCommandWithReplay(params?.visualSteps || [], () => {
      const eventName = SYNC_DOMAIN_EVENT_MAP[syncDomain];
      if (syncDomain === 'profile' || syncDomain === 'account') {
        const rawDelta =
          deltaPayload && typeof deltaPayload === 'object' && deltaPayload.user && typeof deltaPayload.user === 'object'
            ? { ...deltaPayload, ...deltaPayload.user }
            : deltaPayload;
        const normalized = normalizeProfileDelta(rawDelta);
        const targetEmail = String(normalized.email || rawDelta?.email || '').trim().toLowerCase();
        if (targetEmail && ('avatarUrl' in normalized || 'avatarUrl' in (rawDelta || {}) || 'avatar_url' in (rawDelta || {}))) {
          const nextAv = String(normalized.avatarUrl || '').trim();
          if (nextAv) saveUserAvatarSync(targetEmail, nextAv);
          else clearUserAvatarSync(targetEmail);
        }
        dispatchWindowEvent('quanta:profile-sync', {
          updatedProfile: normalized,
          ...(deltaPayload && typeof deltaPayload === 'object' ? deltaPayload : {}),
        });
      } else if (syncDomain === 'payment') {
        const orderObj = deltaPayload?.order_id ? deltaPayload : deltaPayload?.order;
        if (orderObj) {
          dispatchWindowEvent('quanta:open-payment-qr', { order: orderObj });
        }
        dispatchWindowEvent('quanta:payment-sync', deltaPayload || {});
      } else if (eventName) {
        dispatchWindowEvent(eventName, deltaPayload || {});
      }

      return {
        ok: true,
        status: 'synced',
        data: {
          syncDomain,
          eventName: eventName || null,
          alreadyExecutedByBackend: params?.alreadyExecutedByBackend ?? true,
          deltaPayload,
        },
      };
    });
  });

  register('ui.interact', async (params: any = {}) => {
    await QuantaTreeRunner.preloadMap();
    const actionType = String(params?.actionType || params?.action || 'click').trim();
    const targetScreen = params?.targetScreen as ScreenId | undefined;
    const preResolvedId = String(
      params?.elementId || params?.target || params?.selector || params?.targetName || params?.label || ''
    ).trim();
    const preDef = preResolvedId ? QuantaTreeRunner.getElementDef(preResolvedId) : undefined;
    const isGlobalOrModalZone = Boolean(
      preDef?.zone?.startsWith('app.') ||
        preDef?.zone?.startsWith('copilot.') ||
        preDef?.zone?.startsWith('profile.') ||
        preDef?.zone?.startsWith('public_profile.') ||
        preDef?.zone?.startsWith('billing.') ||
        preDef?.zone?.startsWith('pricing.') ||
        preDef?.zone?.startsWith('payment_qr.') ||
        preDef?.zone?.startsWith('docpreview.') ||
        preDef?.zone?.startsWith('lightbox.')
    );

    if (targetScreen && actionType !== 'wait_for' && !isGlobalOrModalZone) {
      await navigateToScreen(targetScreen);
    }

    if (actionType === 'wait_for') {
      const res = await QuantaTreeRunner.waitForTarget({
        waitScreen: params?.waitScreen || targetScreen,
        waitZone: params?.waitZone,
        selector: params?.selector,
        text: params?.text,
        timeoutMs: params?.timeoutMs,
        onStatus: params?.onStatus,
      });
      return {
        ok: res.ok,
        status: res.ok ? 'ready' : 'timeout',
        data: { selector: params?.selector, waitScreen: params?.waitScreen || targetScreen },
        ...(res.error ? { error: res.error } : {}),
      };
    }

    if (actionType === 'select_item') {
      const itemTarget = String(
        params?.elementId ||
          params?.selector ||
          params?.targetName ||
          params?.documentName ||
          params?.kind ||
          ''
      ).trim();
      const matchQuery = String(
        params?.itemId ||
          params?.targetId ||
          params?.targetGroupId ||
          params?.targetPartnerEmail ||
          params?.targetGroupName ||
          params?.targetName ||
          params?.label ||
          params?.text ||
          ''
      ).trim();
      const res = await QuantaTreeRunner.selectDynamicItem(itemTarget, matchQuery, {
        currentScreen: targetScreen,
        targetGroupId: params?.targetGroupId,
        targetPartnerEmail: params?.targetPartnerEmail,
        targetGroupName: params?.targetGroupName,
        targetPostId: params?.targetPostId,
        targetPostTitle: params?.targetPostTitle,
        onStatus: params?.onStatus,
      });
      return {
        ok: res.ok,
        status: res.ok ? 'selected' : 'failed',
        data: { itemTarget, matchQuery },
        ...(res.error ? { error: res.error } : {}),
      };
    }

    const resolvedTarget = String(
      params?.elementId ||
        params?.target ||
        params?.selector ||
        params?.targetName ||
        params?.label ||
        ''
    ).trim();

    if (!resolvedTarget) {
      return {
        ok: false,
        status: 'invalid_params',
        error: 'Thiếu elementId/selector/target để thực thi ui.interact.',
      };
    }

    const def = QuantaTreeRunner.getElementDef(resolvedTarget);

    if (actionType === 'set_value') {
      const val = params?.value !== undefined ? params.value : params?.text ?? '';
      if (def) {
        const res = await QuantaTreeRunner.setAddressValue(resolvedTarget, val, {
          checked: params?.checked,
          targetGroupId: params?.targetGroupId,
          targetPartnerEmail: params?.targetPartnerEmail,
          targetGroupName: params?.targetGroupName,
          targetPostId: params?.targetPostId,
          targetPostTitle: params?.targetPostTitle,
          onStatus: params?.onStatus,
        });
        return {
          ok: res.ok,
          status: res.ok ? 'updated' : 'failed',
          data: { elementId: resolvedTarget, value: val },
          ...(res.error ? { error: res.error } : {}),
        };
      }
      const typed = await quantaUIDispatcher.dispatch({
        type: 'DOM_TYPE',
        payload: { label: resolvedTarget, text: String(val ?? '') },
      });
      return {
        ok: Boolean(typed),
        status: typed ? 'updated' : 'failed',
        data: { target: resolvedTarget, value: val },
        ...(typed ? {} : { error: `Không thể đặt giá trị cho "${resolvedTarget}".` }),
      };
    }

    if (actionType === 'type') {
      const text = String(params?.text ?? params?.value ?? '');
      if (def) {
        const res = await QuantaTreeRunner.typeAddress(resolvedTarget, text, {
          mode: params?.mode === 'append' ? 'append' : 'replace',
          targetGroupId: params?.targetGroupId,
          targetPartnerEmail: params?.targetPartnerEmail,
          targetGroupName: params?.targetGroupName,
          targetPostId: params?.targetPostId,
          targetPostTitle: params?.targetPostTitle,
          onStatus: params?.onStatus,
        });
        return {
          ok: res.ok,
          status: res.ok ? 'typed' : 'failed',
          data: { elementId: resolvedTarget, text },
          ...(res.error ? { error: res.error } : {}),
        };
      }
      const typed = await quantaUIDispatcher.dispatch({
        type: 'DOM_TYPE',
        payload: { label: resolvedTarget, text },
      });
      return {
        ok: Boolean(typed),
        status: typed ? 'typed' : 'failed',
        data: { target: resolvedTarget, text },
        ...(typed ? {} : { error: `Không tìm thấy ô nhập "${resolvedTarget}".` }),
      };
    }

    // Default: click
    if (def) {
      const domEl =
        typeof document !== 'undefined' ? document.querySelector<HTMLElement>(def.selector) : null;
      const anchorHref =
        domEl instanceof HTMLAnchorElement && domEl.href ? domEl.href : undefined;
      const res = await QuantaTreeRunner.clickAddress(resolvedTarget, {
        targetGroupId: params?.targetGroupId,
        targetPartnerEmail: params?.targetPartnerEmail,
        targetGroupName: params?.targetGroupName,
        targetPostId: params?.targetPostId,
        targetPostTitle: params?.targetPostTitle,
        onStatus: params?.onStatus,
      });
      const finalHref = res.href || anchorHref || (typeof params?.href === 'string' ? params.href : undefined);
      if (res.popupBlocked && finalHref) {
        void quantaUIDispatcher.dispatch({
          type: 'SHOW_TOAST',
          payload: {
            type: 'warning',
            title: 'Trình duyệt chặn mở tab tự động',
            message: 'Hãy bấm trực tiếp vào nút liên kết ngay dưới tin nhắn Quanta để mở trang.',
          },
        });
        return {
          ok: true,
          status: 'popup_blocked',
          data: { elementId: resolvedTarget, href: finalHref, popupBlocked: true },
        };
      }
      return {
        ok: res.ok,
        status: res.ok ? 'clicked' : 'failed',
        data: { elementId: resolvedTarget, ...(finalHref ? { href: finalHref } : {}) },
        ...(res.error ? { error: res.error } : {}),
      };
    }

    const clicked = await quantaUIDispatcher.dispatch({
      type: 'DOM_CLICK',
      payload: { label: resolvedTarget },
    });
    return {
      ok: Boolean(clicked),
      status: clicked ? 'clicked' : 'failed',
      data: { target: resolvedTarget },
      ...(clicked ? {} : { error: `Không tìm thấy phần tử "${resolvedTarget}" để bấm.` }),
    };
  });
}
