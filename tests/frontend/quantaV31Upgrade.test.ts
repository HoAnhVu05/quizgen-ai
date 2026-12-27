import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { act } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

import { QuantaConfirmModal } from '../../src/components/copilot/QuantaConfirmModal';
import { QuantaVisualOverlay } from '../../src/components/copilot/QuantaVisualOverlay';
import { executeVirtualHandActions } from '../../src/components/copilot/copilotUIDriver';
import { apiClient } from '../../src/services/apiClient';
import {
  registerDefaultQuantaCommands,
  runCommand,
} from '../../src/services/quantaCommandRegistry';
import { playCommandWithReplay } from '../../src/services/quantaCommands/helpers';
import { QuantaDOMOperator } from '../../src/services/quantaDOMOperator';
import { QuantaNetworkMonitor } from '../../src/services/quantaNetworkMonitor';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';
import { QuantaVisualPlayer, VisualStep } from '../../src/services/quantaVisualPlayer';
import {
  quantaUIDispatcher,
} from '../../src/services/quantaUIDispatcher';
import { isGroupMuted, isConversationPinned } from '../../src/utils/notificationPrefs';
import {
  requestQuantaConfirmation,
  resolveQuantaConfirmation,
  subscribeQuantaConfirm,
} from '../../src/utils/quantaConfirmBus';
import { isQuantaReplayActive, setQuantaReplayActive } from '../../src/utils/quantaReplayState';
import {
  hydrateUserPreferencesFromServer,
  pushUserPreferencesToServer,
} from '../../src/utils/userPreferencesSync';

function makeVisibleElement(el: HTMLElement): HTMLElement {
  el.scrollIntoView = vi.fn();
  el.getBoundingClientRect = () =>
    ({
      top: 120,
      left: 80,
      width: 220,
      height: 44,
      right: 300,
      bottom: 164,
      x: 80,
      y: 120,
      toJSON: () => ({}),
    }) as DOMRect;
  return el;
}

describe('Quanta v3.1 Dual-Mode Visual Engine, Confirm Modal, Account/Payment & Prefs Sync', () => {
  beforeEach(() => {
    registerDefaultQuantaCommands();
    document.body.innerHTML = '';
    sessionStorage.clear();
    localStorage.clear();
    setQuantaReplayActive(false);
    QuantaDOMOperator.setVisualMode(false);
    QuantaVisualPlayer.abort();
    resolveQuantaConfirmation(false);
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
    QuantaVisualPlayer.abort();
    setQuantaReplayActive(false);
    document.body.innerHTML = '';
    resolveQuantaConfirmation(false);
  });

  it('Huong B (Visual Mode OFF) skips replay steps cleanly and invokes onSync immediately', async () => {
    QuantaDOMOperator.setVisualMode(false);
    const input = document.createElement('input');
    input.setAttribute('data-testid', 'forum-composer-title-input');
    document.body.appendChild(makeVisibleElement(input));

    const submitBtn = document.createElement('button');
    submitBtn.setAttribute('data-testid', 'forum-composer-submit-btn');
    const submitSpy = vi.fn();
    submitBtn.addEventListener('click', submitSpy);
    document.body.appendChild(makeVisibleElement(submitBtn));

    const steps: VisualStep[] = [
      { kind: 'type', testId: 'forum-composer-title-input', text: 'Bài viết mới' },
      { kind: 'fake_click', testId: 'forum-composer-submit-btn' },
      { kind: 'sync_spotlight', testId: 'forum-main-feed' },
    ];

    const onSync = vi.fn();
    const start = Date.now();
    await QuantaVisualPlayer.playVisualSequence(steps, onSync);
    const elapsed = Date.now() - start;

    expect(onSync).toHaveBeenCalledTimes(1);
    expect(submitSpy).not.toHaveBeenCalled();
    expect(input.value).toBe('');
    expect(isQuantaReplayActive()).toBe(false);
    expect(elapsed).toBeLessThan(150);
  });

  it('Huong D (Visual Mode ON) animates type + fake_click ripple without real submit click, emits replay-reset, and runs onSync', async () => {
    QuantaDOMOperator.setVisualMode(true);

    const input = document.createElement('input');
    input.setAttribute('data-testid', 'forum-composer-title-input');
    document.body.appendChild(makeVisibleElement(input));

    const submitBtn = document.createElement('button');
    submitBtn.setAttribute('data-testid', 'forum-composer-submit-btn');
    const realSubmitClick = vi.fn();
    submitBtn.addEventListener('click', realSubmitClick);
    document.body.appendChild(makeVisibleElement(submitBtn));

    const closeBtn = document.createElement('button');
    closeBtn.setAttribute('data-testid', 'forum-composer-close-btn');
    const closeClick = vi.fn();
    closeBtn.addEventListener('click', closeClick);
    document.body.appendChild(makeVisibleElement(closeBtn));

    const replayTransitions: boolean[] = [];
    const resetEvents: CustomEvent[] = [];
    const onReplayChanged = (ev: Event) => {
      replayTransitions.push(Boolean((ev as CustomEvent).detail?.active));
    };
    const onReplayReset = (ev: Event) => {
      resetEvents.push(ev as CustomEvent);
    };
    window.addEventListener('quanta:replay-changed', onReplayChanged);
    window.addEventListener('quanta:replay-reset', onReplayReset);

    const orderLog: string[] = [];
    const onSync = vi.fn(() => {
      orderLog.push('sync');
    });

    try {
      const steps: VisualStep[] = [
        { kind: 'type', testId: 'forum-composer-title-input', text: 'Demo', label: 'Đang nhập tiêu đề' },
        {
          kind: 'fake_click',
          testId: 'forum-composer-submit-btn',
          closeTestId: 'forum-composer-close-btn',
          label: 'Hoàn tất đăng bài',
        },
        { kind: 'sync_spotlight', testId: 'forum-composer-submit-btn', durationMs: 20 },
      ];

      await QuantaVisualPlayer.playVisualSequence(steps, onSync);

      expect(replayTransitions).toContain(true);
      expect(isQuantaReplayActive()).toBe(false);
      expect(input.value).toBe('Demo');
      expect(realSubmitClick).not.toHaveBeenCalled();
      expect(closeClick).toHaveBeenCalledTimes(1);
      expect(resetEvents.length).toBeGreaterThanOrEqual(1);
      expect(onSync).toHaveBeenCalledTimes(1);
      expect(orderLog).toEqual(['sync']);
    } finally {
      window.removeEventListener('quanta:replay-changed', onReplayChanged);
      window.removeEventListener('quanta:replay-reset', onReplayReset);
    }
  });

  it('QuantaConfirmModal + quantaConfirmBus resolves danger & payment prompts accurately on Proceed, Cancel, and Escape', async () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    const root: Root = createRoot(container);

    let currentReq: any = null;
    const renderModal = (req: any) => {
      act(() => {
        root.render(
          React.createElement(QuantaConfirmModal, {
            request: req,
            onProceed: () => resolveQuantaConfirmation(true),
            onCancel: () => resolveQuantaConfirmation(false),
          })
        );
      });
    };

    const unsub = subscribeQuantaConfirm((req) => {
      currentReq = req;
      renderModal(req);
    });

    try {
      // Case 1: danger modal -> click proceed
      const dangerPromise = requestQuantaConfirmation({
        sessionId: 'sess-danger-1',
        title: 'Xác nhận xóa bài viết',
        summary: 'Bài viết sẽ bị xóa khỏi Diễn đàn.',
        dangerLevel: 'danger',
        targetLabel: 'Bài viết mẫu',
      });
      expect(currentReq?.dangerLevel).toBe('danger');
      const modalEl = document.querySelector('[data-testid="quanta-confirm-modal"]');
      expect(modalEl).not.toBeNull();

      const proceedBtn = document.querySelector<HTMLButtonElement>(
        '[data-testid="quanta-confirm-proceed-btn"]'
      );
      expect(proceedBtn).not.toBeNull();
      act(() => {
        proceedBtn!.click();
      });
      expect(await dangerPromise).toBe(true);
      expect(document.querySelector('[data-testid="quanta-confirm-modal"]')).toBeNull();

      // Case 2: payment modal -> click cancel
      const paymentCancelPromise = requestQuantaConfirmation({
        sessionId: 'sess-pay-1',
        title: 'Xác nhận tạo đơn nâng cấp gói',
        summary: 'Gói Pro 199.000đ/tháng',
        dangerLevel: 'payment',
      });
      const cancelBtn = document.querySelector<HTMLButtonElement>(
        '[data-testid="quanta-confirm-cancel-btn"]'
      );
      expect(cancelBtn).not.toBeNull();
      act(() => {
        cancelBtn!.click();
      });
      expect(await paymentCancelPromise).toBe(false);

      // Case 3: Escape key cancels
      const escapePromise = requestQuantaConfirmation({
        sessionId: 'sess-pay-2',
        title: 'Xác nhận thanh toán',
        summary: 'Gói Enterprise',
        dangerLevel: 'payment',
      });
      act(() => {
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      });
      expect(await escapePromise).toBe(false);
    } finally {
      unsub();
      act(() => {
        root.unmount();
      });
    }
  });

  it('payment.manage enforces confirmation guard on create_order and opens QR when alreadyExecutedByBackend is true', async () => {
    const blocked = await runCommand('payment.manage', {
      action: 'create_order',
      planCode: 'PRO_MONTHLY',
    });
    expect(blocked.ok).toBe(false);
    expect(blocked.status).toBe('confirmation_required');

    const qrEvents: any[] = [];
    const paymentEvents: any[] = [];
    const onQr = (ev: Event) => qrEvents.push((ev as CustomEvent).detail);
    const onPayment = (ev: Event) => paymentEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:open-payment-qr', onQr);
    window.addEventListener('quanta:payment-sync', onPayment);

    try {
      const orderPayload = { orderId: 'ORD-3101', planCode: 'PRO_MONTHLY', amount: 199000 };
      const allowed = await runCommand('payment.manage', {
        action: 'create_order',
        alreadyExecutedByBackend: true,
        order: orderPayload,
      });
      expect(allowed.ok).toBe(true);
      expect(allowed.status).toBe('order_ready');
      expect(qrEvents).toEqual([{ order: orderPayload }]);
      expect(paymentEvents[0]).toMatchObject({ action: 'create_order', order: orderPayload });
    } finally {
      window.removeEventListener('quanta:open-payment-qr', onQr);
      window.removeEventListener('quanta:payment-sync', onPayment);
    }
  });

  it('account.manage handles alreadyExecutedByBackend profile updates without redundant HTTP PUT', async () => {
    const fetchSpy = vi.spyOn(apiClient, 'fetch');
    const profileEvents: any[] = [];
    const onProfileSync = (ev: Event) => profileEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:profile-sync', onProfileSync);

    try {
      const res = await runCommand('account.manage', {
        action: 'update_profile',
        alreadyExecutedByBackend: true,
        updatedProfile: { fullName: 'Thầy Nguyễn Văn A', phone: '0901234567' },
      });
      expect(res.ok).toBe(true);
      expect(res.status).toBe('updated');
      expect(fetchSpy).not.toHaveBeenCalled();
      expect(profileEvents[0]).toMatchObject({
        updatedProfile: { fullName: 'Thầy Nguyễn Văn A', phoneNumber: '0901234567' },
      });
    } finally {
      window.removeEventListener('quanta:profile-sync', onProfileSync);
    }
  });

  it('openapi.sync maps every Lecturer syncDomain to its corresponding delta sync window event', async () => {
    const unregNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', () => true);
    const domainToEvent: Array<[string, string]> = [
      ['forum', 'quanta:forum-sync'],
      ['qgroup', 'quanta:qgroup-sync'],
      ['textbook', 'quanta:textbook-sync'],
      ['qbank', 'quanta:qbank-action'],
      ['support', 'quanta:support-sync'],
      ['profile', 'quanta:profile-sync'],
      ['payment', 'quanta:payment-sync'],
      ['dashboard', 'quanta:dashboard-sync'],
    ];

    const fired: Record<string, any> = {};
    const listeners: Array<[string, EventListener]> = domainToEvent.map(([, eventName]) => {
      const fn: EventListener = (ev) => {
        fired[eventName] = (ev as CustomEvent).detail;
      };
      window.addEventListener(eventName, fn);
      return [eventName, fn];
    });

    try {
      for (const [domain, eventName] of domainToEvent) {
        const res = await runCommand('openapi.sync', {
          syncDomain: domain,
          deltaPayload: { marker: domain },
          alreadyExecutedByBackend: true,
        });
        expect(res.ok).toBe(true);
        expect(fired[eventName]).toBeDefined();
      }
    } finally {
      unregNav();
      for (const [eventName, fn] of listeners) {
        window.removeEventListener(eventName, fn);
      }
    }
  });

  it('userPreferencesSync hydrates DB preferences and debounces PUT updates except during replay', async () => {
    sessionStorage.setItem('quizgen_user', JSON.stringify({ email: 'gv@uth.edu.vn' }));
    apiClient.setTokens('test-access-token', 'test-refresh-token');

    const visualModeEvents: boolean[] = [];
    const onVisualHydrate = (ev: Event) => {
      visualModeEvents.push(Boolean((ev as CustomEvent).detail?.visualMode));
    };
    window.addEventListener('quanta:hydrate-visual-mode', onVisualHydrate);

    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (_url, init) => {
      if (!init || !init.method || init.method === 'GET') {
        return new Response(
          JSON.stringify({
            mutedGroups: ['grp-muted-1'],
            pinnedGroups: ['grp-pinned-1'],
            showParticles: false,
            visualMode: true,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    try {
      const hydrated = await hydrateUserPreferencesFromServer();
      expect(hydrated).toEqual({
        mutedGroups: ['grp-muted-1'],
        pinnedGroups: ['grp-pinned-1'],
        showParticles: false,
        visualMode: true,
      });
      expect(isGroupMuted('grp-muted-1', 'gv@uth.edu.vn')).toBe(true);
      expect(isConversationPinned('grp-pinned-1', 'gv@uth.edu.vn')).toBe(true);
      expect(localStorage.getItem('quizgen_show_particles')).toBe('false');
      expect(visualModeEvents).toEqual([true]);

      // During replay -> push must NOT call PUT
      vi.useFakeTimers();
      setQuantaReplayActive(true);
      pushUserPreferencesToServer({ showParticles: true });
      await vi.advanceTimersByTimeAsync(250);
      expect(fetchSpy).toHaveBeenCalledTimes(1);

      // Normal mode -> debounces PUT after 180ms
      setQuantaReplayActive(false);
      pushUserPreferencesToServer({ showParticles: true, visualMode: false });
      await vi.advanceTimersByTimeAsync(220);
      expect(fetchSpy).toHaveBeenCalledTimes(2);
      const putCall = fetchSpy.mock.calls[1];
      expect(String(putCall[0])).toContain('/auth/preferences');
      expect(putCall[1]?.method).toBe('PUT');
    } finally {
      window.removeEventListener('quanta:hydrate-visual-mode', onVisualHydrate);
    }
  });

  it('forum.managePost delete_comment deletes target comment and dispatches delta sync event', async () => {
    const syncEvents: any[] = [];
    const onForumSync = (ev: Event) => syncEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:forum-sync', onForumSync);

    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (url, init) => {
      const u = String(url);
      if (u.endsWith('/documents/forum/posts') && (!init?.method || init.method === 'GET')) {
        return new Response(
          JSON.stringify([
            {
              id: 'post-101',
              title: 'Bài mẫu',
              content: 'Nội dung mẫu',
              comments: [{ id: 'cmt-9', content: 'Cần xóa', authorEmail: 'gv@uth.edu.vn' }],
            },
          ]),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (u.includes('/comments/') && init?.method === 'DELETE') {
        return new Response(JSON.stringify({ status: 'success', deletedCommentId: 'cmt-9' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    try {
      const res = await runCommand('forum.managePost', {
        action: 'delete_comment',
        postId: 'post-101',
        commentId: 'cmt-9',
        alreadyExecutedByBackend: false,
      });
      expect(res.ok).toBe(true);
      expect(res.status).toBe('deleted_comment');
      expect(fetchSpy).toHaveBeenCalledTimes(2);
      expect(String(fetchSpy.mock.calls[1][0])).toContain('/documents/forum/posts/post-101/comments/cmt-9');
      expect(fetchSpy.mock.calls[1][1]?.method).toBe('DELETE');
      expect(syncEvents[0]).toEqual({ deletedCommentId: 'cmt-9', postId: 'post-101' });
    } finally {
      window.removeEventListener('quanta:forum-sync', onForumSync);
    }
  });

  it('FE quantaCommands visualSteps and spotlightTestIds all match registered IDs in quantaUIAddressMap.json', () => {
    const root = process.cwd();
    const uiMap = JSON.parse(
      fs.readFileSync(path.join(root, 'src', 'config', 'quantaUIAddressMap.json'), 'utf8')
    );
    const knownIds = new Set<string>(Object.keys(uiMap.elements || {}));
    const cmdDir = path.join(root, 'src', 'services', 'quantaCommands');
    const files = fs.readdirSync(cmdDir).filter((f) => f.endsWith('.ts'));
    const tidRegex = /\b(?:testId|triggerTestId|modalTestId|closeTestId|spotlightTestId)\s*:\s*'([a-z0-9-]+)'/g;

    const missing: string[] = [];
    for (const file of files) {
      const content = fs.readFileSync(path.join(cmdDir, file), 'utf8');
      for (const m of content.matchAll(tidRegex)) {
        const id = m[1];
        if (!knownIds.has(id)) {
          missing.push(`${file}: ${id}`);
        }
      }
    }
      expect(missing).toEqual([]);
  });

  it('playCommandWithReplay with skipVisual=true bypasses QuantaVisualPlayer even when Visual Mode is ON', async () => {
    QuantaDOMOperator.setVisualMode(true);
    const visualSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence');
    const onExecute = vi.fn(async () => ({ ok: true, marker: 'direct' }));

    const steps: VisualStep[] = [
      { kind: 'navigate', screen: 'forum', label: 'Mở Diễn đàn' },
      { kind: 'type', testId: 'forum-composer-title-input', text: 'Demo', mode: 'replace' },
      { kind: 'fake_click', testId: 'forum-post-submit' },
    ];

    const res = await playCommandWithReplay(steps, onExecute, { skipVisual: true });
    expect(res).toEqual({ ok: true, marker: 'direct' });
    expect(onExecute).toHaveBeenCalledTimes(1);
    expect(visualSpy).not.toHaveBeenCalled();
  });

  it('forum.managePost UI invocation (skipVisual=true, skipNavigate=true) creates post with attachments/tags/category and toggles like without visual replay', async () => {
    QuantaDOMOperator.setVisualMode(true);
    sessionStorage.setItem(
      'quizgen_user',
      JSON.stringify({ email: 'gv@uth.edu.vn', fullName: 'TS. Nguyễn Văn A', academicTitle: 'TS.' })
    );
    const visualSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence');
    const syncEvents: any[] = [];
    const onForumSync = (ev: Event) => syncEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:forum-sync', onForumSync);

    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (url, init) => {
      const u = String(url);
      if (u.endsWith('/documents/forum/posts') && init?.method === 'POST') {
        const body = JSON.parse(String(init.body || '{}'));
        return new Response(
          JSON.stringify({ id: body.id, status: 'success', likes: 0 }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (u.endsWith('/like') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({ likes: 1, hasLiked: true }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    try {
      const createRes = await runCommand('forum.managePost', {
        action: 'create',
        id: 'post-ui-1',
        title: 'Đề cương môn Cấu trúc dữ liệu',
        content: 'Chia sẻ đề cương và bài tập lớn học kỳ mới.',
        category: 'textbook',
        tags: ['CS102', 'DeCuong'],
        attachments: {
          attachmentFileName: 'decuong.pdf',
          attachmentFileSize: '1.2 MB',
          attachmentUrl: '/uploads/decuong.pdf',
        },
        skipVisual: true,
        skipNavigate: true,
      });

      expect(createRes.ok).toBe(true);
      expect(createRes.data?.createdPost).toMatchObject({
        id: 'post-ui-1',
        title: 'Đề cương môn Cấu trúc dữ liệu',
        category: 'textbook',
        tags: ['CS102', 'DeCuong'],
        attachmentFileName: 'decuong.pdf',
        attachmentFileSize: '1.2 MB',
        attachmentUrl: '/uploads/decuong.pdf',
      });
      expect(visualSpy).not.toHaveBeenCalled();
      expect(fetchSpy).toHaveBeenCalledTimes(1);
      const sentBody = JSON.parse(String(fetchSpy.mock.calls[0][1]?.body || '{}'));
      expect(sentBody.content).toContain('<!--FORUM_META:');
      expect(syncEvents[0]?.createdPostId).toBe('post-ui-1');

      const likeRes = await runCommand('forum.managePost', {
        action: 'like',
        postId: 'post-ui-1',
        post: createRes.data.createdPost,
        toggleLike: true,
        doLike: true,
        skipVisual: true,
        skipNavigate: true,
        fromUi: true,
      });
      expect(likeRes.ok).toBe(true);
      expect(likeRes.data).toMatchObject({ postId: 'post-ui-1', likes: 1, hasLiked: true });
      expect(visualSpy).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener('quanta:forum-sync', onForumSync);
    }
  });

  it('account.manage UI invocation (skipVisual=true, skipNavigate=true) updates profile & particle prefs without visual replay or modal navigation', async () => {
    QuantaDOMOperator.setVisualMode(true);
    sessionStorage.setItem('quizgen_user', JSON.stringify({ email: 'gv@uth.edu.vn', fullName: 'Giảng viên' }));
    apiClient.setTokens('access-token-1', 'refresh-token-1');

    const visualSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence');
    const openProfileEvents: any[] = [];
    const profileSyncEvents: any[] = [];
    const particleEvents: any[] = [];
    const onOpenProfile = (ev: Event) => openProfileEvents.push((ev as CustomEvent).detail);
    const onProfileSync = (ev: Event) => profileSyncEvents.push((ev as CustomEvent).detail);
    const onParticle = (ev: Event) => particleEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:open-profile', onOpenProfile);
    window.addEventListener('quanta:profile-sync', onProfileSync);
    window.addEventListener('quanta:set-particles', onParticle);

    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (url, init) => {
      const u = String(url);
      if (u.endsWith('/auth/profile') && init?.method === 'PUT') {
        return new Response(
          JSON.stringify({ user: { full_name: 'PGS. TS. Trần Thị B', department: 'Khoa CNTT' } }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        );
      }
      if (u.endsWith('/auth/preferences') && init?.method === 'PUT') {
        return new Response(JSON.stringify({ ok: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    try {
      const profRes = await runCommand('account.manage', {
        action: 'update_profile',
        email: 'gv@uth.edu.vn',
        fullName: 'PGS. TS. Trần Thị B',
        department: 'Khoa CNTT',
        skipVisual: true,
        skipNavigate: true,
      });
      expect(profRes.ok).toBe(true);
      expect(visualSpy).not.toHaveBeenCalled();
      expect(openProfileEvents).toEqual([]);
      expect(profileSyncEvents[0]?.updatedProfile).toMatchObject({
        fullName: 'PGS. TS. Trần Thị B',
        department: 'Khoa CNTT',
      });
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining('/auth/profile'),
        expect.objectContaining({ method: 'PUT' })
      );

      vi.useFakeTimers();
      const partRes = await runCommand('account.manage', {
        action: 'toggle_particles',
        enabled: false,
        skipVisual: true,
        skipNavigate: true,
      });
      expect(partRes.ok).toBe(true);
      expect(localStorage.getItem('quizgen_show_particles')).toBe('false');
      expect(particleEvents).toEqual([{ enabled: false }]);
      await vi.advanceTimersByTimeAsync(220);
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining('/auth/preferences'),
        expect.objectContaining({ method: 'PUT' })
      );
      expect(visualSpy).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener('quanta:open-profile', onOpenProfile);
      window.removeEventListener('quanta:profile-sync', onProfileSync);
      window.removeEventListener('quanta:set-particles', onParticle);
    }
  });

  it('support.ticket UI invocation (autoSubmit=true, skipVisual=true, skipNavigate=true) submits ticket and emits quanta:support-sync without visual replay or navigation', async () => {
    QuantaDOMOperator.setVisualMode(true);
    const visualSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence');
    const navSpy = vi.spyOn(quantaUIDispatcher, 'dispatch');
    const supportSyncEvents: any[] = [];
    const onSupportSync = (ev: Event) => supportSyncEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:support-sync', onSupportSync);

    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (url, init) => {
      if (String(url).endsWith('/support/tickets') && init?.method === 'POST') {
        const body = JSON.parse(String(init.body || '{}'));
        return new Response(
          JSON.stringify({ id: 'tk-ui-99', subject: body.subject, description: body.description, status: 'OPEN' }),
          { status: 201, headers: { 'Content-Type': 'application/json' } }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    try {
      const res = await runCommand('support.ticket', {
        subject: 'Lỗi xuất PDF đề thi',
        description: 'Xuất PDF bị lỗi font tiếng Việt ở câu 12.',
        category: 'EXAM_EXPORT_ERROR',
        priority: 'HIGH',
        autoSubmit: true,
        skipVisual: true,
        skipNavigate: true,
      });

      expect(res.ok).toBe(true);
      expect(res.status).toBe('submitted');
      expect(res.data?.createdTicket).toMatchObject({ id: 'tk-ui-99', subject: 'Lỗi xuất PDF đề thi' });
      expect(visualSpy).not.toHaveBeenCalled();
      expect(navSpy).not.toHaveBeenCalled();
      expect(fetchSpy).toHaveBeenCalledTimes(1);
      expect(supportSyncEvents[0]?.createdTicket?.id).toBe('tk-ui-99');
    } finally {
      window.removeEventListener('quanta:support-sync', onSupportSync);
    }
  });

  it('Unified shared commands (Q-Group, Docs, Support reply/feedback, Payment confirm, Exam generate/review/export) execute API mutations cleanly with skipVisual + skipNavigate + silentSync', async () => {
    QuantaDOMOperator.setVisualMode(true);
    const visualSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence');
    const navSpy = vi.spyOn(quantaUIDispatcher, 'dispatch');

    const calls: Array<{ url: string; method: string; body: any }> = [];
    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockImplementation(async (url, init) => {
      const u = String(url);
      const method = String(init?.method || 'GET').toUpperCase();
      let parsedBody: any = null;
      if (typeof init?.body === 'string') {
        try {
          parsedBody = JSON.parse(init.body);
        } catch {}
      }
      calls.push({ url: u, method, body: parsedBody });

      if (u.endsWith('/documents/qgroups/qg-1/messages/msg-1/pin') && method === 'POST') {
        return new Response(JSON.stringify({ ok: true, pinned: true }), { status: 200 });
      }
      if (u.endsWith('/documents/qgroups/CODE123/join-by-code') && method === 'POST') {
        return new Response(JSON.stringify({ status: 'joined', group: { id: 'qg-code', name: 'Nhóm ABC' } }), { status: 200 });
      }
      if (u.endsWith('/documents/doc-7/set-default-version') && method === 'POST') {
        return new Response(JSON.stringify({ ok: true, version_id: 'doc-7' }), { status: 200 });
      }
      if (u.endsWith('/support/tickets/tk-9/messages') && method === 'POST') {
        return new Response(JSON.stringify({ id: 'smsg-1', message: parsedBody?.message || '' }), { status: 201 });
      }
      if (u.endsWith('/payment/orders/ord-1/auto-detect') && method === 'POST') {
        return new Response(JSON.stringify({ status: 'COMPLETED', order_id: 'ord-1' }), { status: 200 });
      }
      if (u.endsWith('/ai/generate-async') && method === 'POST') {
        return new Response(JSON.stringify({ jobId: 'job-42', status: 'queued' }), { status: 202 });
      }
      if (u.endsWith('/documents/questions/upload-image') && method === 'POST') {
        return new Response(JSON.stringify({ imageUrl: '/uploads/q-img.png' }), { status: 200 });
      }
      if (u.endsWith('/exams/save') && method === 'POST') {
        return new Response(JSON.stringify({ id: 'ex-101', title: parsedBody?.title || 'Đề 1' }), { status: 200 });
      }
      if (u.endsWith('/exams/export') && method === 'POST') {
        return new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), {
          status: 200,
          headers: { 'Content-Type': 'application/pdf' },
        });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    const opts = { skipVisual: true, skipNavigate: true, silentSync: true };

    const pinMsg = await runCommand('qgroup.sendMessage', {
      action: 'pin_message',
      groupId: 'qg-1',
      messageId: 'msg-1',
      ...opts,
    });
    expect(pinMsg.ok).toBe(true);
    expect(pinMsg.status).toBe('pinned');

    const joinRes = await runCommand('qgroup.membership', {
      action: 'join_by_code',
      code: 'CODE123',
      userEmail: 'gv@uth.edu.vn',
      userName: 'TS. A',
      ...opts,
    });
    expect(joinRes.ok).toBe(true);
    expect(joinRes.data?.response?.group?.id).toBe('qg-code');

    const verRes = await runCommand('doc.manage', {
      action: 'set_default_version',
      documentId: 'doc-7',
      ...opts,
    });
    expect(verRes.ok).toBe(true);

    const replyRes = await runCommand('support.ticket', {
      action: 'reply',
      ticketId: 'tk-9',
      message: 'Em gửi lại ảnh chụp màn hình ạ.',
      ...opts,
    });
    expect(replyRes.ok).toBe(true);
    expect(replyRes.status).toBe('replied');

    const payRes = await runCommand('payment.manage', {
      action: 'confirm_order',
      orderId: 'ord-1',
      tryAutoDetect: true,
      ...opts,
    });
    expect(payRes.ok).toBe(true);

    const genRes = await runCommand('exam.generate', {
      mode: 'api',
      action: 'generate_api',
      payload: { documentId: 'doc-7', bloomMatrix: { remember: 5 } },
      ...opts,
    });
    expect(genRes.ok).toBe(true);
    expect(genRes.data?.jobId).toBe('job-42');

    const file = new File(['img-bytes'], 'diagram.png', { type: 'image/png' });
    const imgRes = await runCommand('exam.review', {
      action: 'upload_image',
      file,
      ...opts,
    });
    expect(imgRes.ok).toBe(true);
    expect(imgRes.data?.imageUrl).toBe('/uploads/q-img.png');

    const saveRes = await runCommand('exam.export', {
      bankAction: 'save',
      mode: 'api',
      executeApi: true,
      payload: { title: 'Đề kiểm tra Giữa kỳ', questions: [{ id: 'q1' }] },
      ...opts,
    });
    expect(saveRes.ok).toBe(true);

    const exportRes = await runCommand('exam.export', {
      bankAction: 'export',
      mode: 'api',
      executeApi: true,
      format: 'pdf',
      payload: { examTitle: 'Đề kiểm tra Giữa kỳ', format: 'pdf', questions: [{ id: 'q1' }] },
      ...opts,
    });
    expect(exportRes.ok).toBe(true);
    expect(exportRes.data?.blob).toBeInstanceOf(Blob);

    expect(fetchSpy).toHaveBeenCalledTimes(9);
    expect(visualSpy).not.toHaveBeenCalled();
    expect(navSpy).not.toHaveBeenCalled();
    expect(calls.map((c) => c.method)).toEqual(Array(9).fill('POST'));
  });

  it('ui.openView switches sub-tabs (upload/library) cleanly and ui.interact clicks global sidebar links without forced screen change', async () => {
    const tabEvents: any[] = [];
    const onSwitchTab = (ev: Event) => tabEvents.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:switch-screen-tab', onSwitchTab);
    const navCalls: string[] = [];
    const unregisterNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', (p) => {
      navCalls.push(String(p?.screen || ''));
      return true;
    });

    const link = document.createElement('a');
    link.setAttribute('data-testid', 'sidebar-social-tiktok-link');
    link.href = 'https://www.tiktok.com/@quizgen.ai.team';
    const clickSpy = vi.fn((e: MouseEvent) => e.preventDefault());
    link.addEventListener('click', clickSpy);
    document.body.appendChild(makeVisibleElement(link));

    try {
      const openLib = await runCommand('ui.openView', {
        actionType: 'navigate',
        targetScreen: 'upload',
        tab: 'library',
      });
      expect(openLib.ok).toBe(true);
      expect(localStorage.getItem('quizgen_textbook_tab')).toBe('library');
      expect(tabEvents).toEqual([{ screen: 'upload', tab: 'library' }]);
      expect(navCalls).toEqual(['upload']);

      const clickRes = await runCommand('ui.interact', {
        actionType: 'click',
        targetScreen: 'forum',
        targetName: 'sidebar-social-tiktok-link',
      });
      expect(clickRes.ok).toBe(true);
      expect(clickRes.data?.href).toBe('https://www.tiktok.com/@quizgen.ai.team');
      expect(clickSpy).toHaveBeenCalledTimes(1);
      // Global app.sidebar element must NOT force navigating away to targetScreen
      expect(navCalls).toEqual(['upload']);
    } finally {
      window.removeEventListener('quanta:switch-screen-tab', onSwitchTab);
      unregisterNav();
    }
  });

  it('waitForTarget keeps waiting while step2_generate.isGenerating is true and resolves only after generation finishes', async () => {
    let curScreen = 'generate';
    let isGenerating = true;
    const unregGlobal = quantaUIDispatcher.registerStateGetter('global', () => ({
      currentScreen: curScreen,
    }));
    const unregStep2 = quantaUIDispatcher.registerStateGetter('step2_generate', () => ({
      isGenerating,
      generationError: null,
      generationRunSeq: 1,
    }));

    const reviewBtn = document.createElement('button');
    reviewBtn.setAttribute('data-testid', 'review-proceed-export-btn');
    reviewBtn.textContent = 'Sang Bước 4';
    document.body.appendChild(makeVisibleElement(reviewBtn));

    try {
      let resolved = false;
      const waitPromise = QuantaTreeRunner.waitForTarget({
        waitScreen: 'review',
        selector: '[data-testid="review-proceed-export-btn"]',
        timeoutMs: 0,
        stallTimeoutMs: 400,
      }).then((res) => {
        resolved = true;
        return res;
      });

      // Even though review-proceed-export-btn exists in DOM & stallTimeoutMs=400ms, active generation prevents early resolve
      await new Promise((r) => setTimeout(r, 550));
      expect(resolved).toBe(false);

      // Now finish Step 2 generation and transition to review
      isGenerating = false;
      curScreen = 'review';

      const result = await waitPromise;
      expect(result.ok).toBe(true);
      expect(resolved).toBe(true);

      // Verify QuantaNetworkMonitor.isActiveWork also prevents false stall timeouts
      let keepWorking = true;
      const marker = { done: false };
      setTimeout(() => {
        keepWorking = false;
        marker.done = true;
      }, 320);
      const monRes = await QuantaNetworkMonitor.waitForCondition(
        () => (marker.done ? reviewBtn : null),
        {
          timeoutMs: 0,
          stallTimeoutMs: 120,
          isActiveWork: () => keepWorking,
          label: 'active test work',
        }
      );
      expect(monRes.element).toBe(reviewBtn);
    } finally {
      unregGlobal();
      unregStep2();
      reviewBtn.remove();
    }
  });

  it('v3Command wait_for never triggers premature NAVIGATE_SCREEN before generation completes', async () => {
    registerDefaultQuantaCommands();
    const prevVisual = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(true);
    let curScreen: 'generate' | 'review' = 'generate';
    let isGenerating = true;
    const navCalls: string[] = [];

    const unregGlobal = quantaUIDispatcher.registerStateGetter('global', () => ({
      currentScreen: curScreen,
    }));
    const unregStep2 = quantaUIDispatcher.registerStateGetter('step2_generate', () => ({
      isGenerating,
      generationError: null,
      generationRunSeq: 1,
    }));
    const unregNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', (p: any) => {
      navCalls.push(String(p?.screen || ''));
      if (p?.screen === 'review') curScreen = 'review';
    });

    const reviewBtn = document.createElement('button');
    reviewBtn.setAttribute('data-testid', 'review-proceed-export-btn');
    reviewBtn.textContent = 'Sang Bước 4';
    document.body.appendChild(makeVisibleElement(reviewBtn));

    try {
      let finished = false;
      const runPromise = executeVirtualHandActions({
        userText: 'sinh đề rồi xuất pdf',
        currentScreen: 'generate',
        onNavigate: (s) => navCalls.push(String(s)),
        structuredActions: [
          {
            type: 'virtual_hands',
            data: {
              actionType: 'wait_for',
              targetScreen: 'review',
              payload: { waitScreen: 'review', selector: '[data-testid="review-proceed-export-btn"]', timeoutMs: 0 },
              v3Command: {
                command: 'ui.interact',
                targetScreen: 'review',
                params: {
                  actionType: 'wait_for',
                  waitScreen: 'review',
                  selector: '[data-testid="review-proceed-export-btn"]',
                  timeoutMs: 0,
                },
              },
            },
          },
        ],
      }).then((ok) => {
        finished = true;
        return ok;
      });

      await new Promise((r) => setTimeout(r, 250));
      expect(navCalls).toEqual([]);
      expect(finished).toBe(false);

      isGenerating = false;
      curScreen = 'review';
      const ok = await runPromise;
      expect(ok).toBe(true);
      expect(navCalls).toEqual([]);
    } finally {
      QuantaDOMOperator.setVisualMode(prevVisual);
      unregGlobal();
      unregStep2();
      unregNav();
      reviewBtn.remove();
    }
  });

  it('clickAddress extracts native DOM title reason when button is disabled', async () => {
    const unregGlobal = quantaUIDispatcher.registerStateGetter('global', () => ({ currentScreen: 'bank' }));
    const studioHeader = document.createElement('div');
    studioHeader.setAttribute('data-testid', 'qbank-studio-header');
    const exportMenu = document.createElement('div');
    exportMenu.setAttribute('data-testid', 'qbank-export-menu');
    const qtiBtn = document.createElement('button');
    qtiBtn.setAttribute('data-testid', 'qbank-header-export-qti-btn');
    qtiBtn.setAttribute('title', 'Chưa có câu hỏi để xuất gói LMS');
    qtiBtn.disabled = true;
    qtiBtn.textContent = 'Xuất Gói LMS';
    exportMenu.appendChild(makeVisibleElement(qtiBtn));
    studioHeader.appendChild(makeVisibleElement(exportMenu));
    document.body.appendChild(makeVisibleElement(studioHeader));
    try {
      const res = await QuantaTreeRunner.clickAddress('qbank-header-export-qti-btn');
      expect(res.ok).toBe(false);
      expect(res.error || '').toContain('Chưa có câu hỏi để xuất gói LMS');
    } finally {
      unregGlobal();
      studioHeader.remove();
    }
  });

  it('Stage 1 P0: aborting Visual Replay stops onExecute(), empty stored skips SET_QUESTIONS [], approve_all respects questionIds, and forum target does not blind-pick posts[0]', async () => {
    const prevVisual = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(true);
    try {
      // 1. Aborted Visual Replay must NOT execute side-effect callback
      vi.spyOn(QuantaVisualPlayer, 'playVisualSequence').mockResolvedValueOnce({ aborted: true });
      const sideEffectFn = vi.fn(async () => ({ ok: true, status: 'done' }));
      const cancelledRes = await runCommand('support.ticket', {
        subject: 'Kiểm tra hủy replay',
        description: 'Không được gọi execute nếu vừa abort',
        autoSubmit: true,
        visualSteps: [{ kind: 'navigate', screen: 'support' }],
      }).catch(() => null);
      // Direct playCommandWithReplay guard check
      const { playCommandWithReplay, resolveForumPostTarget } = await import('../../src/services/quantaCommands/helpers');
      vi.spyOn(QuantaVisualPlayer, 'playVisualSequence').mockResolvedValueOnce({ aborted: true });
      const abortRes: any = await playCommandWithReplay(
        [{ kind: 'cursor', testId: 'forum-main-feed' }],
        sideEffectFn
      );
      expect(sideEffectFn).not.toHaveBeenCalled();
      expect(abortRes.ok).toBe(false);
      expect(abortRes.status).toBe('cancelled');
      void cancelledRes;

      // 2. approve_all with skipStorageSync=true & empty localStorage must NOT dispatch empty SET_QUESTIONS []
      const dispatches: any[] = [];
      const dispatchSpy = vi.spyOn(quantaUIDispatcher, 'dispatch').mockImplementation(async (evt: any) => {
        dispatches.push(evt);
        return true;
      });
      const fetchSpy = vi.spyOn(apiClient, 'fetch').mockResolvedValue(
        new Response(JSON.stringify({ ok: true }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      );
      try {
        localStorage.removeItem('quizgen_questions_lec-p0');
        const apRes = await runCommand('exam.review', {
          action: 'approve_all',
          questionIds: ['q-101'],
          alreadyExecutedByBackend: true,
          skipStorageSync: true,
          skipVisual: true,
          skipNavigate: true,
        });
        expect(apRes.ok).toBe(true);
        const setEmpty = dispatches.filter((d) => d.type === 'SET_QUESTIONS' && Array.isArray(d.payload) && d.payload.length === 0);
        expect(setEmpty).toEqual([]);
      } finally {
        dispatchSpy.mockRestore();
        fetchSpy.mockRestore();
      }

      // 3. resolveForumPostTarget with missing/unknown title must return null (NOT fallback posts[0])
      const postFetchSpy = vi.spyOn(apiClient, 'fetch').mockResolvedValue(
        new Response(JSON.stringify([{ id: 'p-1', title: 'Bài viết thật', createdAt: '2026-12-22T10:00:00Z' }]), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      );
      try {
        const missBlank = await resolveForumPostTarget('', '');
        expect(missBlank).toBeNull();
        const missUnknown = await resolveForumPostTarget('', 'Tiêu đề không tồn tại XYZ999');
        expect(missUnknown).toBeNull();
      } finally {
        postFetchSpy.mockRestore();
      }
    } finally {
      QuantaDOMOperator.setVisualMode(prevVisual);
    }
  });

  it('Chặng 2A Ghost Glass overlay renders over targetRect without mutating real <input>, truncates at 72 chars, and auto-dismisses on pointerdown', async () => {
    const prevVisual = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(true);
    const input = document.createElement('input');
    input.setAttribute('data-testid', 'forum-composer-title-input');
    input.value = '';
    document.body.appendChild(makeVisibleElement(input));

    const closeBtn = document.createElement('button');
    closeBtn.setAttribute('data-testid', 'forum-composer-close-btn');
    const closeClicks: number[] = [];
    closeBtn.addEventListener('click', () => closeClicks.push(1));
    document.body.appendChild(makeVisibleElement(closeBtn));

    const submitBtn = document.createElement('button');
    submitBtn.setAttribute('data-testid', 'forum-post-submit');
    const submitClicks: number[] = [];
    submitBtn.addEventListener('click', () => submitClicks.push(1));
    document.body.appendChild(makeVisibleElement(submitBtn));

    const mount = document.createElement('div');
    document.body.appendChild(mount);
    const root: Root = createRoot(mount);
    act(() => {
      root.render(React.createElement(QuantaVisualOverlay));
    });

    const ghostSnapshots: string[] = [];
    const ghostOverlaySeen: string[] = [];
    const unsub = QuantaVisualPlayer.subscribe((st) => {
      if (st.ghost?.text) {
        ghostSnapshots.push(st.ghost.text);
        const ghostNode = document.querySelector('[data-quanta-ghost-overlay="true"]');
        if (ghostNode) {
          ghostOverlaySeen.push(ghostNode.textContent || '');
        }
      }
    });

    const longText = 'Nội dung bài viết diễn đàn rất dài vượt quá bảy mươi hai ký tự để kiểm tra dấu ba chấm tự động trên ô kính giả';
    let replayResetCount = 0;
    const onReset = () => {
      replayResetCount += 1;
    };
    window.addEventListener('quanta:replay-reset', onReset);

    try {
      const steps: VisualStep[] = [
        { kind: 'type', testId: 'forum-composer-title-input', text: longText, label: 'Nhập tiêu đề' },
        { kind: 'fake_click', testId: 'forum-post-submit', closeTestId: 'forum-composer-close-btn', label: 'Đăng bài' },
      ];
      let syncCount = 0;
      const res = await QuantaVisualPlayer.playVisualSequence(
        steps,
        () => {
          syncCount += 1;
        },
        { mode: 'ghost' }
      );
      expect(res.aborted).toBe(false);
      expect(syncCount).toBe(1);
      // Real DOM <input> must stay untouched in ghost mode
      expect(input.value).toBe('');
      expect(submitClicks.length).toBe(0);
      expect(closeClicks.length).toBe(1);
      expect(replayResetCount).toBe(0);
      // 72 Unicode chars + '...' = 75 chars
      const lastGhost = ghostSnapshots[ghostSnapshots.length - 1] || '';
      expect(lastGhost.endsWith('...')).toBe(true);
      expect(Array.from(lastGhost).length).toBe(75);
      expect(ghostOverlaySeen.length).toBeGreaterThan(0);

      // Pointerdown auto-dismisses Ghost typing loop after 360ms scroll grace without aborting overall sync
      let dismissedAtLeastEarly = false;
      const dismissSteps: VisualStep[] = [
        { kind: 'type', testId: 'forum-composer-title-input', text: longText, label: 'Kiểm tra tắt kính khi click' },
      ];
      const seqPromise = QuantaVisualPlayer.playVisualSequence(
        dismissSteps,
        () => {
          dismissedAtLeastEarly = true;
        },
        { mode: 'ghost' }
      );
      await new Promise((r) => setTimeout(r, 420));
      window.dispatchEvent(new Event('pointerdown', { bubbles: true }));
      const dismissRes = await seqPromise;
      expect(dismissRes.aborted).toBe(false);
      expect(dismissedAtLeastEarly).toBe(true);
      expect(QuantaVisualPlayer.getState().ghost).toBeNull();
    } finally {
      window.removeEventListener('quanta:replay-reset', onReset);
      unsub();
      act(() => {
        root.unmount();
      });
      QuantaDOMOperator.setVisualMode(prevVisual);
    }
  });

  it('Chặng 2A React draft mode emits state events without DOM valueSetter or backend POST, and doc.manage(preview) returns not_found when missing', async () => {
    const fetchSpy = vi.spyOn(apiClient, 'fetch').mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200, headers: { 'Content-Type': 'application/json' } })
    );
    const forumDrafts: any[] = [];
    const supportTabs: any[] = [];
    const onForumDraft = (ev: Event) => forumDrafts.push((ev as CustomEvent).detail);
    const onSupportTab = (ev: Event) => supportTabs.push((ev as CustomEvent).detail);
    window.addEventListener('quanta:forum-draft', onForumDraft);
    window.addEventListener('quanta:open-support-tab', onSupportTab);

    try {
      const fRes = await runCommand('forum.managePost', {
        action: 'create',
        title: 'Nháp bài thảo luận',
        content: 'Nội dung nháp gửi để giảng viên rà soát lại.',
        category: 'qa',
        draftOnly: true,
        skipVisual: true,
        skipNavigate: true,
      });
      expect(fRes.ok).toBe(true);
      expect(fRes.status).toBe('draft_ready');
      expect(forumDrafts).toHaveLength(1);
      expect(forumDrafts[0]).toMatchObject({ title: 'Nháp bài thảo luận', category: 'qa' });

      const sRes = await runCommand('support.ticket', {
        subject: 'Nháp phiếu hỗ trợ',
        description: 'Mô tả nháp để giảng viên kiểm tra lại trước khi gửi.',
        autoSubmit: false,
        skipVisual: true,
        skipNavigate: true,
      });
      expect(sRes.ok).toBe(true);
      expect(sRes.status).toBe('prepared');
      expect(supportTabs.length).toBeGreaterThanOrEqual(1);
      expect(fetchSpy).not.toHaveBeenCalled();

      // doc.manage(preview) returns not_found cleanly when document does not exist
      const prevRes = await runCommand('doc.manage', {
        action: 'preview',
        documentId: 'missing-doc-999',
        skipVisual: true,
        skipNavigate: true,
      });
      expect(prevRes.ok).toBe(false);
      expect(prevRes.status).toBe('not_found');

      // waitForScreenReady resolves only when screen testId mounts, and studyGroup sync uses single canonical event
      const sgEvents: string[] = [];
      const recSg = (name: string) => () => sgEvents.push(name);
      const onCanon = recSg('quanta:study-groups-sync');
      const onLegacy1 = recSg('quanta:study-group-sync');
      const onLegacy2 = recSg('quizgen:study-groups-updated');
      window.addEventListener('quanta:study-groups-sync', onCanon);
      window.addEventListener('quanta:study-group-sync', onLegacy1);
      window.addEventListener('quizgen:study-groups-updated', onLegacy2);
      try {
        await runCommand('studyGroup.list', {
          alreadyExecutedByBackend: true,
          groups: [{ id: 'sg-1', name: 'Nhóm CNTT' }],
          skipVisual: true,
        });
        expect(sgEvents).toEqual(['quanta:study-groups-sync']);
      } finally {
        window.removeEventListener('quanta:study-groups-sync', onCanon);
        window.removeEventListener('quanta:study-group-sync', onLegacy1);
        window.removeEventListener('quizgen:study-groups-updated', onLegacy2);
      }
    } finally {
      window.removeEventListener('quanta:forum-draft', onForumDraft);
      window.removeEventListener('quanta:open-support-tab', onSupportTab);
      fetchSpy.mockRestore();
    }
  });

  it('WP2: forum.managePost(alreadyExecutedByBackend=true) skips open_modal/type/fake_click and exam.export honors empty ack', async () => {
    const prevVisual = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(true);
    const capturedSeqs: VisualStep[][] = [];
    const playSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence').mockImplementation(async (steps, onExec) => {
      capturedSeqs.push(steps);
      await onExec();
      return { aborted: false };
    });

    const onEmptyBank = (ev: Event) => {
      const detail = (ev as CustomEvent).detail || {};
      if (detail.bankAction === 'export' && typeof detail.ack === 'function') {
        detail.ack({ ok: false, status: 'empty', error: 'Ngân hàng Đề hiện chưa có câu hỏi nào đã duyệt để xuất.' });
      }
    };
    window.addEventListener('quanta:qbank-action', onEmptyBank);

    try {
      const fRes = await runCommand('forum.managePost', {
        action: 'create',
        postId: 'post-be-1',
        title: 'Bài BE',
        content: 'Nội dung đã lưu trên BE',
        alreadyExecutedByBackend: true,
        silentSync: true,
      });
      expect(fRes.ok).toBe(true);
      expect(capturedSeqs.length).toBeGreaterThanOrEqual(1);
      const kinds = capturedSeqs[0].map((s) => s.kind);
      expect(kinds).toEqual(['navigate', 'sync_spotlight']);
      expect(kinds).not.toContain('open_modal');
      expect(kinds).not.toContain('type');
      expect(kinds).not.toContain('fake_click');

      const expRes = await runCommand('exam.export', {
        format: 'docx',
        viaUi: true,
        skipVisual: true,
      });
      expect(expRes.ok).toBe(false);
      expect(expRes.status).toBe('empty');
    } finally {
      window.removeEventListener('quanta:qbank-action', onEmptyBank);
      playSpy.mockRestore();
      QuantaDOMOperator.setVisualMode(prevVisual);
    }
  });

  it('Batch A/B: exam.export 2-phase claim/ack, instantActivated skips QR modal, feedback requires rating', async () => {
    // 1) No listener -> screen_not_ready
    const noListenerRes = await runCommand('exam.export', {
      format: 'docx',
      viaUi: true,
      skipVisual: true,
      skipNavigate: true,
    });
    expect(noListenerRes.ok).toBe(false);
    expect(noListenerRes.status).toBe('screen_not_ready');

    // 2) Claimed async ack resolving false -> ok:false failed
    const onClaimFail = (ev: Event) => {
      const detail = (ev as CustomEvent).detail || {};
      detail.claim?.();
      setTimeout(() => detail.ack?.({ ok: false, status: 'failed', error: 'Export failed' }), 15);
    };
    window.addEventListener('quanta:qbank-action', onClaimFail);
    try {
      const asyncFailRes = await runCommand('exam.export', {
        format: 'pdf',
        viaUi: true,
        skipVisual: true,
        skipNavigate: true,
      });
      expect(asyncFailRes.ok).toBe(false);
      expect(asyncFailRes.status).toBe('failed');
    } finally {
      window.removeEventListener('quanta:qbank-action', onClaimFail);
    }

    // 3) 100%-voucher instantActivated order skips quanta:open-payment-qr
    const qrOpened = vi.fn();
    const paySynced = vi.fn();
    window.addEventListener('quanta:open-payment-qr', qrOpened);
    window.addEventListener('quanta:payment-sync', paySynced);
    try {
      const payRes = await runCommand('payment.manage', {
        action: 'create_order',
        alreadyExecutedByBackend: true,
        instantActivated: true,
        order: { order_id: 'ord-free', status: 'COMPLETED', amount_vnd: 0, qr_url: '' },
        skipVisual: true,
      });
      expect(payRes.ok).toBe(true);
      expect(payRes.status).toBe('instant_activated');
      expect(qrOpened).not.toHaveBeenCalled();
      expect(paySynced).toHaveBeenCalledTimes(1);
    } finally {
      window.removeEventListener('quanta:open-payment-qr', qrOpened);
      window.removeEventListener('quanta:payment-sync', paySynced);
    }

    // 4) support.ticket feedback rejects missing rating
    const fbInvalid = await runCommand('support.ticket', {
      action: 'feedback',
      ticketId: 'tk-1',
      skipVisual: true,
    });
    expect(fbInvalid.ok).toBe(false);
    expect(fbInvalid.status).toBe('invalid_params');
  });
});
