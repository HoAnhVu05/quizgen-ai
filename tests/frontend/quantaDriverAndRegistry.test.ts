import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { buildCopilotErrorMessage } from '../../src/components/copilot/copilotChatHelpers';
import {
  executeVirtualHandActions,
  resolveSafeBankExamTitle as reExportedResolveSafeBankExamTitle,
} from '../../src/components/copilot/copilotUIDriver';
import {
  cleanPostTitleRef,
  cleanTargetName,
  mapVirtualHandToCommand,
  resolveSafeBankExamTitle,
  SingleActionContext,
} from '../../src/components/copilot/copilotVirtualHandMapper';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { ChannelSidebar } from '../../src/components/qgroup/ChannelSidebar';
import { collectVisibleTestIds } from '../../src/components/copilot/copilotDomCollector';
import apiClient from '../../src/services/apiClient';
import {
  ALL_QUANTA_COMMANDS,
  CONSOLIDATED_QUANTA_COMMANDS,
  hasCommand,
  LECTURER_EXTENDED_COMMANDS,
  listCommands,
  registerCommand,
  registerDefaultQuantaCommands,
  runCommand,
  runWithVisualSpotlight,
  V3_DOMAIN_COMMANDS,
} from '../../src/services/quantaCommandRegistry';
import { QuantaDOMOperator } from '../../src/services/quantaDOMOperator';
import { quantaRecoveryBus } from '../../src/services/quantaRecoveryBus';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';
import { quantaUIDispatcher } from '../../src/services/quantaUIDispatcher';
import { QuantaVisualPlayer } from '../../src/services/quantaVisualPlayer';

function makeVisibleElement(el: HTMLElement): HTMLElement {
  el.scrollIntoView = vi.fn();
  el.getBoundingClientRect = () =>
    ({
      top: 100,
      left: 60,
      width: 180,
      height: 40,
      right: 240,
      bottom: 140,
      x: 60,
      y: 100,
      toJSON: () => ({}),
    }) as DOMRect;
  return el;
}

function makeMapperContext(overrides: Partial<SingleActionContext> = {}): SingleActionContext {
  return {
    text: '',
    replyContent: '',
    activeScreen: 'dashboard',
    onScreenChange: vi.fn(),
    onNavigate: vi.fn(),
    isVisual: false,
    isMultiStep: false,
    isFirstStepInChain: true,
    ...overrides,
  };
}

describe('Quanta Driver, Virtual Hand Mapper, Error Helper & Command Registry (Đợt 3)', () => {
  beforeEach(() => {
    registerDefaultQuantaCommands();
    localStorage.clear();
    sessionStorage.clear();
    document.body.innerHTML = '';
    quantaRecoveryBus.clearAbort();
    QuantaDOMOperator.setVisualMode(false);
    vi.restoreAllMocks();
  });

  afterEach(() => {
    quantaRecoveryBus.clearAbort();
    QuantaDOMOperator.setVisualMode(false);
    document.body.innerHTML = '';
    vi.restoreAllMocks();
  });

  describe('quantaCommandRegistry', () => {
    it('registers all 19 default commands and sorts listCommands() via localeCompare', () => {
      expect(CONSOLIDATED_QUANTA_COMMANDS).toHaveLength(11);
      expect(LECTURER_EXTENDED_COMMANDS).toHaveLength(2);
      expect(V3_DOMAIN_COMMANDS).toHaveLength(6);
      expect(ALL_QUANTA_COMMANDS).toHaveLength(19);

      for (const cmdId of ALL_QUANTA_COMMANDS) {
        expect(hasCommand(cmdId)).toBe(true);
      }
      expect(hasCommand('  ui.openView  ')).toBe(true);

      const cmds = listCommands();
      const sorted = [...cmds].sort((a, b) => a.localeCompare(b));
      expect(cmds).toEqual(sorted);
    });

    it('enforces non-empty IDs, safe unregister cleanup, and uniform runCommand error/result normalization', async () => {
      expect(() => registerCommand('   ', () => ({ ok: true, status: 'ok' }))).toThrow(
        'Command ID cannot be empty.'
      );

      const firstUnreg = registerCommand('test.slot', () => ({ ok: true, status: 'first' }));
      expect((await runCommand('test.slot')).status).toBe('first');

      // Overwriting with a new handler prevents stale unregister from removing the newer handler
      const secondUnreg = registerCommand('test.slot', () => ({ ok: true, status: 'second' }));
      firstUnreg();
      expect(hasCommand('test.slot')).toBe(true);
      expect((await runCommand('test.slot')).status).toBe('second');

      secondUnreg();
      expect(hasCommand('test.slot')).toBe(false);

      const missing = await runCommand('test.does.not.exist');
      expect(missing.ok).toBe(false);
      expect(missing.status).toBe('not_found');

      const unregPrimitive = registerCommand('test.primitive', (() => 'raw-value') as any);
      const unregThrow = registerCommand('test.throws', () => {
        throw new Error('Boom handler');
      });

      try {
        expect(await runCommand('test.primitive')).toEqual({
          ok: true,
          status: 'completed',
          data: 'raw-value',
        });

        const errRes = await runCommand('test.throws');
        expect(errRes).toEqual({
          ok: false,
          status: 'error',
          error: 'Boom handler',
        });
      } finally {
        unregPrimitive();
        unregThrow();
      }
    });

    it('runWithVisualSpotlight plays cursor animation when visible and skips when explicit visualSteps exist', async () => {
      const spyCalls: any[] = [];
      const unreg = registerCommand('test.spotlight', (params) => {
        spyCalls.push(params);
        return { ok: true, status: 'done', data: params };
      });
      const unregNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', () => true);

      try {
        QuantaDOMOperator.setVisualMode(true);
        const btn = document.createElement('button');
        btn.setAttribute('data-testid', 'spotlight-target-btn');
        document.body.appendChild(makeVisibleElement(btn));

        vi.spyOn(QuantaDOMOperator, 'waitForElement').mockResolvedValue(btn);
        const playSpy = vi.spyOn(QuantaVisualPlayer, 'playVisualSequence').mockResolvedValue();

        const res1 = await runWithVisualSpotlight({
          testId: 'spotlight-target-btn',
          screen: 'forum',
          label: 'Mở bài viết',
          commandId: 'test.spotlight',
          params: { id: 1 },
        });
        expect(res1.ok).toBe(true);
        expect(playSpy).toHaveBeenCalledTimes(1);
        expect(playSpy).toHaveBeenCalledWith(
          [{ kind: 'cursor', testId: 'spotlight-target-btn', label: 'Mở bài viết', durationMs: 550 }],
          expect.any(Function)
        );

        // Explicit visualSteps already present -> should NOT trigger extra cursor spotlight
        playSpy.mockClear();
        const res2 = await runWithVisualSpotlight({
          testId: 'spotlight-target-btn',
          commandId: 'test.spotlight',
          params: { visualSteps: [{ kind: 'cursor', testId: 'spotlight-target-btn' }] },
        });
        expect(res2.ok).toBe(true);
        expect(playSpy).not.toHaveBeenCalled();
        expect(spyCalls).toHaveLength(2);
      } finally {
        unreg();
        unregNav();
      }
    });
  });

  describe('buildCopilotErrorMessage', () => {
    it.each([
      'Lỗi thanh toán nạp tiền bị trừ tiền nhưng chưa nâng gói',
      'Tôi cần hỗ trợ kỹ thuật qua zalo hoặc hotline',
      'Gặp lỗi hệ thống khi xuất đề',
    ])('emits structured support_ticket action without raw markdown action fence for: %s', (query) => {
      const msg = buildCopilotErrorMessage(query);
      expect(msg.role).toBe('assistant');
      expect(msg.content).not.toContain('```action:');
      expect(msg.actions).toEqual([
        {
          type: 'support_ticket',
          data: {
            title: 'Yêu cầu hỗ trợ kỹ thuật & đối soát',
            category: 'payment',
            description: 'Người dùng gửi yêu cầu hỗ trợ sự cố từ khung chat Quanta Copilot.',
            autoSubmit: false,
          },
        },
      ]);
      expect(msg.suggestedActions).toContain('📞 Zalo: 0364591363');
    });

    it.each([
      'Giải thích định lý Pythagoras giúp tôi',
      'Tóm tắt chương 2 giáo trình đồ họa máy tính',
    ])('returns empty actions array and generic offline fallback for non-support query: %s', (query) => {
      const msg = buildCopilotErrorMessage(query);
      expect(msg.role).toBe('assistant');
      expect(msg.content).not.toContain('```action:');
      expect(msg.actions).toEqual([]);
      expect(msg.suggestedActions).toEqual([
        '💡 Thử lại',
        '📊 Tư vấn ma trận Bloom',
        '🖨️ Xuất đề thi',
      ]);
    });
  });

  describe('copilotVirtualHandMapper', () => {
    it('exports resolveSafeBankExamTitle cleanly (including re-export from copilotUIDriver) and strips generic labels', () => {
      expect(reExportedResolveSafeBankExamTitle).toBe(resolveSafeBankExamTitle);
      expect(resolveSafeBankExamTitle('  Đề Giữa Kỳ Mạng Máy Tính ', 'Bước 4')).toBe(
        'Đề Giữa Kỳ Mạng Máy Tính'
      );
      expect(resolveSafeBankExamTitle(undefined, 'Đề Cuối Kỳ CTDL')).toBe('Đề Cuối Kỳ CTDL');
      expect(resolveSafeBankExamTitle(undefined, 'Bước 4: Ngân hàng đề')).toBeUndefined();
      expect(resolveSafeBankExamTitle(undefined, 'Kho đề đã lưu')).toBeUndefined();
      expect(cleanTargetName('anh Minh giúp em')).toBe('Minh');
      expect(cleanPostTitleRef('bài vừa đăng')).toBe('');
      expect(cleanPostTitleRef('Đề cương Giải tích 1')).toBe('Đề cương Giải tích 1');
    });

    it('maps v3_command wrappers, normalizes visualSteps, skips screen nav for modal actions, and routes unknown api.* to openapi.sync', () => {
      const mappedProfile = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'v3_command',
            targetScreen: 'dashboard',
            syncDomain: 'profile',
            alreadyExecutedByBackend: true,
            v3Command: {
              command: 'ui.openView',
              params: { actionType: 'open_profile', tab: 'security' },
            },
            payload: {
              spotlightTestId: 'profile-tab-security-btn',
              visualSteps: [{ kind: 'cursor', testId: 'profile-tab-security-btn' }],
            },
          },
        },
        makeMapperContext()
      );

      expect(mappedProfile).not.toBeNull();
      expect(mappedProfile?.commandId).toBe('ui.openView');
      expect(mappedProfile?.screen).toBeUndefined(); // open_profile is in SKIP_SCREEN_NAV_ACTIONS
      expect(mappedProfile?.spotlightTestId).toBe('profile-tab-security-btn');
      expect(mappedProfile?.params).toMatchObject({
        actionType: 'open_profile',
        tab: 'security',
        syncDomain: 'profile',
        alreadyExecutedByBackend: true,
      });
      expect(mappedProfile?.params.visualSteps).toHaveLength(1);

      const mappedApi = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'v3_command',
            targetScreen: 'bank',
            v3Command: {
              command: 'api.exams.list',
              params: { keyword: 'CS101' },
            },
            deltaPayload: { refreshed: true },
          },
        },
        makeMapperContext()
      );

      expect(mappedApi).toMatchObject({
        commandId: 'openapi.sync',
        screen: 'bank',
        params: {
          originalCommandId: 'api.exams.list',
          keyword: 'CS101',
          targetScreen: 'bank',
          alreadyExecutedByBackend: true,
          deltaPayload: { refreshed: true },
        },
      });
    });

    it('maps domain & legacy virtual_hands actionTypes consistently', () => {
      const ctx = makeMapperContext({
        text: 'Mở bảo mật tài khoản và tắt hạt nền',
        replyContent: 'Nội dung chi tiết bài viết học thuật hơn năm mươi ký tự để test mapper.',
      });

      const muteMapped = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: { actionType: 'set_qgroup_mute', targetId: 'qg-1', payload: { muted: true } },
        },
        ctx
      );
      expect(muteMapped).toMatchObject({
        commandId: 'qgroup.setPreference',
        screen: 'qgroup',
        spotlightTestId: 'qgroup-header-mute-btn',
        params: { action: 'mute', groupId: 'qg-1', value: true },
      });

      const reviewBankMapped = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'review_workspace_action',
            payload: { reviewAction: 'proceed_to_bank' },
          },
        },
        ctx
      );
      expect(reviewBankMapped).toMatchObject({
        commandId: 'exam.review',
        screen: 'bank',
        spotlightTestId: 'qbank-studio-header',
      });

      const bankMapped = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'manage_question_bank',
            targetName: 'Bước 4',
            payload: { bankAction: 'export', format: 'pdf' },
          },
        },
        ctx
      );
      expect(bankMapped?.commandId).toBe('exam.export');
      expect(bankMapped?.params.examTitle).toBeUndefined();
      expect(bankMapped?.params.format).toBe('pdf');

      const profileMapped = mapVirtualHandToCommand(
        { type: 'virtual_hands', data: { actionType: 'open_profile', payload: {} } },
        ctx
      );
      expect(profileMapped).toMatchObject({
        commandId: 'ui.openView',
        screen: undefined,
        params: { actionType: 'open_profile', tab: 'security' },
      });

      const particlesMapped = mapVirtualHandToCommand(
        { type: 'virtual_hands', data: { actionType: 'toggle_particles', payload: {} } },
        ctx
      );
      expect(particlesMapped).toMatchObject({
        commandId: 'ui.openView',
        params: { actionType: 'toggle_particles', enabled: false },
      });

      const waitMapped = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'wait_for',
            targetScreen: 'review',
            payload: { waitZone: 'review.main', timeoutMs: 2500 },
          },
        },
        ctx
      );
      expect(waitMapped).toMatchObject({
        commandId: 'ui.interact',
        screen: undefined,
        params: { actionType: 'wait_for', waitScreen: 'review', waitZone: 'review.main', timeoutMs: 2500 },
      });
    });
  });

  describe('executeVirtualHandActions & workflow runner', () => {
    it('executes multi-step workflows, updates screen after wait_for, and emits quanta:workflow-update', async () => {
      vi.spyOn(QuantaTreeRunner, 'preloadMap').mockResolvedValue();
      vi.spyOn(QuantaTreeRunner, 'getElementDef').mockReturnValue(null);

      const events: any[] = [];
      const onWorkflow = (ev: Event) => events.push((ev as CustomEvent).detail);
      const modalCloses: any[] = [];
      const onModalClose = (ev: Event) => modalCloses.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:workflow-update', onWorkflow);
      window.addEventListener('quanta:close-global-modals', onModalClose);

      const waitSpy = vi.spyOn(QuantaTreeRunner, 'waitForTarget').mockResolvedValue({ ok: true });
      const calls: Array<{ cmd: string; params: any }> = [];
      const unregEcho = registerCommand('test.stepA', (params) => {
        calls.push({ cmd: 'test.stepA', params });
        params?.onStatus?.('Đã mở màn hình');
        return { ok: true, status: 'ok' };
      });
      const unregStepB = registerCommand('test.stepB', (params) => {
        calls.push({ cmd: 'test.stepB', params });
        return { ok: true, status: 'done' };
      });

      try {
        const ok = await executeVirtualHandActions({
          userText: 'Thực hiện chuỗi 3 bước',
          currentScreen: 'dashboard',
          structuredActions: [
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                targetScreen: 'generate',
                intentSummary: 'Mở Bước 2',
                v3Command: { command: 'test.stepA', params: { targetScreen: 'generate' } },
              },
            },
            {
              type: 'virtual_hands',
              data: {
                actionType: 'wait_for',
                targetScreen: 'review',
                intentSummary: 'Chờ Bước 3 sẵn sàng',
                payload: { waitScreen: 'review' },
              },
            },
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                intentSummary: 'Hoàn tất Bước 3',
                v3Command: { command: 'test.stepB', params: {} },
              },
            },
          ],
        });

        expect(ok).toBe(true);
        expect(calls.map((c) => c.cmd)).toEqual(['test.stepA', 'test.stepB']);
        expect(waitSpy).toHaveBeenCalledWith(expect.objectContaining({ waitScreen: 'review' }));
        expect(events.length).toBeGreaterThanOrEqual(4);
        expect(events[events.length - 1]).toMatchObject({
          status: 'completed',
          totalSteps: 3,
        });
        expect(events[events.length - 1].steps.map((s: any) => s.status)).toEqual([
          'done',
          'done',
          'done',
        ]);
        // Only first step (navigate to generate) closes modals; wait_for is exempt & same screen doesn't repeat
        expect(modalCloses).toHaveLength(1);
      } finally {
        window.removeEventListener('quanta:workflow-update', onWorkflow);
        window.removeEventListener('quanta:close-global-modals', onModalClose);
        unregEcho();
        unregStepB();
      }
    });

    it('halts multi-step chain on failure, emits failed status, and reports incident to quantaRecoveryBus', async () => {
      vi.spyOn(QuantaTreeRunner, 'preloadMap').mockResolvedValue();
      vi.spyOn(QuantaTreeRunner, 'getElementDef').mockReturnValue(null);
      const incidentSpy = vi.spyOn(quantaRecoveryBus, 'reportIncident').mockImplementation(() => {});

      const events: any[] = [];
      const onWorkflow = (ev: Event) => events.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:workflow-update', onWorkflow);

      const step2Ran = vi.fn();
      const unregFail = registerCommand('test.failStep', () => ({
        ok: false,
        status: 'failed',
        error: 'Không tìm thấy nút mục tiêu',
      }));
      const unregNext = registerCommand('test.neverRuns', () => {
        step2Ran();
        return { ok: true, status: 'ok' };
      });

      try {
        const ok = await executeVirtualHandActions({
          userText: 'Chạy chuỗi lỗi',
          currentScreen: 'forum',
          structuredActions: [
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                intentSummary: 'Bước 1 bị lỗi',
                v3Command: { command: 'test.failStep', params: {} },
              },
            },
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                intentSummary: 'Bước 2 không được chạy',
                v3Command: { command: 'test.neverRuns', params: {} },
              },
            },
          ],
        });

        expect(ok).toBe(false);
        expect(step2Ran).not.toHaveBeenCalled();
        expect(events[events.length - 1]).toMatchObject({
          status: 'failed',
          totalSteps: 2,
        });
        expect(events[events.length - 1].steps.map((s: any) => s.status)).toEqual([
          'failed',
          'pending',
        ]);
        expect(incidentSpy).toHaveBeenCalledWith(
          expect.objectContaining({
            source: 'virtual_hands',
            errorMessage: 'Không tìm thấy nút mục tiêu',
            screen: 'forum',
            failedStep: 'Bước 1 bị lỗi',
            remainingSteps: ['Bước 2 không được chạy'],
          })
        );
      } finally {
        window.removeEventListener('quanta:workflow-update', onWorkflow);
        unregFail();
        unregNext();
      }
    });

    it('stops cleanly when aborted via quantaRecoveryBus and emits aborted workflow status', async () => {
      vi.spyOn(QuantaTreeRunner, 'preloadMap').mockResolvedValue();
      const events: any[] = [];
      const onWorkflow = (ev: Event) => events.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:workflow-update', onWorkflow);

      const step2Spy = vi.fn();
      const unregStep1 = registerCommand('test.abortedStep1', () => {
        quantaRecoveryBus.requestAbort();
        return { ok: true, status: 'ok' };
      });
      const unregStep2 = registerCommand('test.abortedStep2', () => {
        step2Spy();
        return { ok: true, status: 'ok' };
      });

      try {
        const ok = await executeVirtualHandActions({
          userText: 'Hủy workflow',
          currentScreen: 'qgroup',
          structuredActions: [
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                intentSummary: 'Bước 1 kích hoạt hủy',
                v3Command: { command: 'test.abortedStep1', params: {} },
              },
            },
            {
              type: 'virtual_hands',
              data: {
                actionType: 'v3_command',
                intentSummary: 'Bước 2 bị hủy',
                v3Command: { command: 'test.abortedStep2', params: {} },
              },
            },
          ],
        });

        expect(ok).toBe(false);
        expect(step2Spy).not.toHaveBeenCalled();
        expect(events[events.length - 1]).toMatchObject({
          status: 'aborted',
          stepDescription: 'Đã dừng theo yêu cầu.',
        });
      } finally {
        window.removeEventListener('quanta:workflow-update', onWorkflow);
        unregStep1();
        unregStep2();
      }
    });

    it.each([
      'xóa kết bạn với Nguyễn Văn A',
      'đăng bài lên diễn đàn ngay đi',
      'bắt đầu sinh đề 20 câu hỏi',
      'ma trận bloom: 5 5 5 5',
    ])('does NOT run legacy regex fallback when structuredActions is empty for: %s', async (legacyText) => {
      vi.spyOn(QuantaTreeRunner, 'preloadMap').mockResolvedValue();
      const dispatchSpy = vi.spyOn(quantaUIDispatcher, 'dispatch');

      const ok = await executeVirtualHandActions({
        userText: legacyText,
        currentScreen: 'dashboard',
        structuredActions: [],
      });

      expect(ok).toBe(false);
      expect(dispatchSpy).not.toHaveBeenCalled();
    });
  });

  describe('Pha A DOM Collector, ChannelSidebar empty state & V3 Domain Commands', () => {
    it('collectVisibleTestIds ignores copilot panel, tracks disabledTestIds, and respects caps', () => {
      const visibleBtn = makeVisibleElement(document.createElement('button'));
      visibleBtn.setAttribute('data-testid', 'qgroup-sidebar-create-study-btn');

      const disabledBtn = makeVisibleElement(document.createElement('button'));
      disabledBtn.setAttribute('data-testid', 'qbank-header-export-pdf-btn');
      disabledBtn.disabled = true;

      const hiddenBtn = document.createElement('button');
      hiddenBtn.setAttribute('data-testid', 'hidden-zero-rect-btn');
      hiddenBtn.style.display = 'none';

      const copilotWrap = document.createElement('div');
      copilotWrap.setAttribute('data-quanta-copilot-panel', 'true');
      const copilotBtn = makeVisibleElement(document.createElement('button'));
      copilotBtn.setAttribute('data-testid', 'copilot-send-btn');
      copilotWrap.appendChild(copilotBtn);

      document.body.append(visibleBtn, disabledBtn, hiddenBtn, copilotWrap);

      const res = collectVisibleTestIds(120, 60);
      expect(res.visibleTestIds).toContain('qgroup-sidebar-create-study-btn');
      expect(res.visibleTestIds).toContain('qbank-header-export-pdf-btn');
      expect(res.visibleTestIds).not.toContain('hidden-zero-rect-btn');
      expect(res.visibleTestIds).not.toContain('copilot-send-btn');
      expect(res.disabledTestIds).toEqual(['qbank-header-export-pdf-btn']);

      const capped = collectVisibleTestIds(1, 0);
      expect(capped.visibleTestIds).toHaveLength(1);
    });

    it('ChannelSidebar keeps create channel & create study group + buttons visible when lists are empty', () => {
      const noop = () => {};
      const html = renderToStaticMarkup(
        React.createElement(ChannelSidebar, {
          sortedGroups: [],
          selectedGroupId: '',
          myEmail: 'gv@uth.edu.vn',
          menuGroupId: null,
          filterTab: 'all',
          setFilterTab: noop,
          searchQuery: '',
          setSearchQuery: noop,
          totalInvitations: 0,
          friendRequests: [],
          sentFriendRequests: [],
          groupInvitations: [],
          onAcceptFriend: noop,
          onRejectFriend: noop,
          onCancelFriend: noop,
          onAcceptGroup: noop,
          onRejectGroup: noop,
          onOpenAddFriend: noop,
          onOpenCreateGroup: noop,
          onSelectGroup: noop,
          onToggleMenu: noop,
          onViewProfile: noop,
          onViewDetails: noop,
          onMute: noop,
          onTogglePin: noop,
          onDeleteChat: noop,
          onUnfriend: noop,
          onLeaveGroup: noop,
          onTransferOwner: noop,
          onDisbandGroup: noop,
          onCopyCode: noop,
          studyGroups: [],
          selectedStudyGroupId: '',
          onSelectStudyGroup: noop,
          onOpenCreateStudyGroup: noop,
          isStudent: false,
        })
      );
      expect(html).toContain('data-testid="qgroup-sidebar-create-channel-btn"');
      expect(html).toContain('data-testid="qgroup-sidebar-create-study-btn"');
      expect(html).toContain('data-testid="qgroup-sidebar-add-dm-btn"');
    });

    it('studyGroup.list and studyGroup.manage support alreadyExecutedByBackend and emit sync events', async () => {
      const syncEvents: any[] = [];
      const qgroupEvents: any[] = [];
      const onStudySync = (ev: Event) => syncEvents.push((ev as CustomEvent).detail);
      const onQGroupSync = (ev: Event) => qgroupEvents.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:study-groups-sync', onStudySync);
      window.addEventListener('quanta:qgroup-sync', onQGroupSync);

      try {
        const fetchSpy = vi.spyOn(apiClient, 'fetch');
        const listRes = await runCommand('studyGroup.list', {
          alreadyExecutedByBackend: true,
          skipVisual: true,
          skipNavigate: true,
          deltaPayload: { groups: [{ id: 'sg-1', name: 'Lớp CTDL' }] },
        });
        expect(listRes.ok).toBe(true);
        expect(listRes.data.total).toBe(1);
        expect(fetchSpy).not.toHaveBeenCalled();

        const manageRes = await runCommand('studyGroup.manage', {
          action: 'create',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          skipNavigate: true,
          deltaPayload: { group: { id: 'sg-2', name: 'Lớp AI 2026' } },
        });
        expect(manageRes.ok).toBe(true);
        expect(manageRes.status).toBe('created');
        expect(fetchSpy).not.toHaveBeenCalled();
        expect(syncEvents.some((e) => e.groupId === 'sg-2')).toBe(true);
        expect(qgroupEvents.some((e) => e.domain === 'study_groups')).toBe(false);
      } finally {
        window.removeEventListener('quanta:study-groups-sync', onStudySync);
        window.removeEventListener('quanta:qgroup-sync', onQGroupSync);
      }
    });

    it('billing.read and qgroup.chatManage/group/friend execute cleanly with alreadyExecutedByBackend', async () => {
      const paymentEvents: any[] = [];
      const qgroupEvents: any[] = [];
      const onPay = (ev: Event) => paymentEvents.push((ev as CustomEvent).detail);
      const onQg = (ev: Event) => qgroupEvents.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:payment-sync', onPay);
      window.addEventListener('quanta:qgroup-sync', onQg);

      try {
        sessionStorage.setItem('quizgen_user', JSON.stringify({ email: 'gv@uth.edu.vn', fullName: 'GV' }));
        const fetchSpy = vi.spyOn(apiClient, 'fetch');

        const billRes = await runCommand('billing.read', {
          action: 'plans',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          openModal: false,
          deltaPayload: { plans: [{ code: 'PRO_MONTH' }] },
        });
        expect(billRes.ok).toBe(true);
        expect(billRes.data.plans).toHaveLength(1);
        expect(paymentEvents).toHaveLength(1);

        const chatRes = await runCommand('qgroup.chatManage', {
          action: 'clear_messages',
          groupId: 'qg-1',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(chatRes.ok).toBe(true);

        const grpRes = await runCommand('qgroup.group', {
          action: 'disband',
          groupId: 'qg-1',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(grpRes.ok).toBe(true);

        const friendRes = await runCommand('qgroup.friend', {
          action: 'accept',
          requestId: 'fr-1',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(friendRes.ok).toBe(true);
        expect(fetchSpy).not.toHaveBeenCalled();
        expect(qgroupEvents.length).toBeGreaterThanOrEqual(3);
      } finally {
        window.removeEventListener('quanta:payment-sync', onPay);
        window.removeEventListener('quanta:qgroup-sync', onQg);
      }
    });

    it('Round 3 FE parity: targetScreen injection, invite_member/respond_request/cancel_request aliases, mark_read alreadyExecuted, delete_group sync, and billing.read scopes', async () => {
      const mapped = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'v3_command',
            v3Command: {
              commandId: 'studyGroup.manage',
              targetScreen: 'study_groups',
              params: { action: 'create_group', groupName: 'Lớp CTDL' },
            },
          },
        },
        makeMapperContext()
      );
      expect(mapped?.commandId).toBe('studyGroup.manage');
      expect(mapped?.params?.targetScreen).toBe('study_groups');

      const fetchSpy = vi.spyOn(apiClient, 'fetch');
      const studyEvents: any[] = [];
      const qgroupEvents: any[] = [];
      const supportEvents: any[] = [];
      const profileEvents: any[] = [];
      const onStudy = (ev: Event) => studyEvents.push((ev as CustomEvent).detail);
      const onQg = (ev: Event) => qgroupEvents.push((ev as CustomEvent).detail);
      const onSup = (ev: Event) => supportEvents.push((ev as CustomEvent).detail);
      const onProf = (ev: Event) => profileEvents.push((ev as CustomEvent).detail);
      window.addEventListener('quanta:study-groups-sync', onStudy);
      window.addEventListener('quanta:qgroup-sync', onQg);
      window.addEventListener('quanta:support-sync', onSup);
      window.addEventListener('quanta:profile-sync', onProf);

      try {
        // qgroup.chatManage mark_read with alreadyExecutedByBackend (no userEmail required, no POST)
        const mrRes = await runCommand('qgroup.chatManage', {
          action: 'mark_read',
          groupId: 'qg-read-1',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(mrRes.ok).toBe(true);
        expect(mrRes.status).toBe('marked_read');

        // qgroup.group invite_member alias
        const invRes = await runCommand('qgroup.group', {
          action: 'invite_member',
          groupId: 'qg-1',
          targetEmail: 'colleague@uth.edu.vn',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(invRes.ok).toBe(true);

        // qgroup.friend respond_request & cancel_request aliases
        const respRes = await runCommand('qgroup.friend', {
          action: 'respond_request',
          requestId: 'fr-10',
          decision: 'accept',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(respRes.ok).toBe(true);
        const cancRes = await runCommand('qgroup.friend', {
          action: 'cancel_request',
          requestId: 'fr-11',
          alreadyExecutedByBackend: true,
          skipVisual: true,
        });
        expect(cancRes.ok).toBe(true);

        // studyGroup.manage delete_group emits deletedGroupId
        const delSg = await runCommand('studyGroup.manage', {
          action: 'delete_group',
          groupId: 'sg-del-9',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          skipNavigate: true,
        });
        expect(delSg.ok).toBe(true);
        expect(studyEvents.some((e) => e.deletedGroupId === 'sg-del-9')).toBe(true);

        // billing.read quota, list_tickets, get_profile
        const qRes = await runCommand('billing.read', {
          action: 'quota',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          deltaPayload: { tokenQuota: { remainingTokens: 120000 } },
        });
        expect(qRes.ok).toBe(true);
        expect(qRes.data.tokenQuota.remainingTokens).toBe(120000);

        const tkRes = await runCommand('billing.read', {
          action: 'list_tickets',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          deltaPayload: { tickets: [{ id: 'tk-99' }] },
        });
        expect(tkRes.ok).toBe(true);
        expect(tkRes.data.tickets).toHaveLength(1);
        expect(supportEvents).toHaveLength(1);

        const pfRes = await runCommand('billing.read', {
          action: 'get_profile',
          alreadyExecutedByBackend: true,
          skipVisual: true,
          openModal: false,
          deltaPayload: { profile: { email: 'gv@uth.edu.vn', fullName: 'TS. An' } },
        });
        expect(pfRes.ok).toBe(true);
        expect(profileEvents).toHaveLength(1);

        expect(fetchSpy).not.toHaveBeenCalled();
        expect(qgroupEvents.some((e) => e.action === 'mark_read' && e.groupId === 'qg-read-1')).toBe(true);
      } finally {
        window.removeEventListener('quanta:study-groups-sync', onStudy);
        window.removeEventListener('quanta:qgroup-sync', onQg);
        window.removeEventListener('quanta:support-sync', onSup);
        window.removeEventListener('quanta:profile-sync', onProf);
      }
    });

    it('xử lý qgroup.chatManage / qgroup.group action=hide_chat qua localStorage + quanta:qgroup-sync mà không gọi POST /hide 404', async () => {
      localStorage.setItem('quizgen_user', JSON.stringify({ id: 'u-gv', email: 'gv@uth.edu.vn', fullName: 'TS. An' }));
      localStorage.removeItem('quizgen_hidden_qgroups_gv@uth.edu.vn');
      const fetchSpy = vi.spyOn(globalThis, 'fetch');
      const qgroupEvents: any[] = [];
      const onQg = (e: Event) => qgroupEvents.push((e as CustomEvent).detail);
      window.addEventListener('quanta:qgroup-sync', onQg);

      try {
        const hideRes = await runCommand('qgroup.chatManage', {
          action: 'hide_chat',
          groupId: 'qg-hide-1',
          skipVisual: true,
        });
        expect(hideRes.ok).toBe(true);
        expect(hideRes.status).toBe('hidden');
        expect(JSON.parse(localStorage.getItem('quizgen_hidden_qgroups_gv@uth.edu.vn') || '[]')).toContain('qg-hide-1');
        expect(qgroupEvents.some((ev) => ev.action === 'hide_chat' && ev.hiddenGroupId === 'qg-hide-1' && ev.hidden === true)).toBe(true);

        const unhideRes = await runCommand('qgroup.group', {
          action: 'hide_chat',
          groupId: 'qg-hide-1',
          hidden: false,
          skipVisual: true,
        });
        expect(unhideRes.ok).toBe(true);
        expect(unhideRes.status).toBe('unhidden');
        expect(JSON.parse(localStorage.getItem('quizgen_hidden_qgroups_gv@uth.edu.vn') || '[]')).not.toContain('qg-hide-1');
        expect(qgroupEvents.some((ev) => ev.action === 'hide_chat' && ev.hiddenGroupId === 'qg-hide-1' && ev.hidden === false)).toBe(true);

        expect(fetchSpy).not.toHaveBeenCalled();
      } finally {
        window.removeEventListener('quanta:qgroup-sync', onQg);
      }
    });

    it('bảo toàn đủ trường mixed blueprint ở exam_generation và lọc bỏ placeholder $IMAGE_0$ ở forum imageUrl', () => {
      const mappedMix = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'exam_generation',
            targetScreen: 'generate',
            payload: {
              bookId: 'tb-089',
              bookName: 'Giải tích 1',
              questionCount: 10,
              mcqCount: 5,
              essayCount: 3,
              matchingCount: 2,
              know: 30,
              understand: 40,
              apply: 20,
              analyze: 10,
              sections: [{ questionType: 'SINGLE_CHOICE', totalQuestions: 5 }],
            },
          },
        },
        { text: 'tạo đề trộn 3 loại câu', replyContent: '' } as any
      );
      expect(mappedMix?.commandId).toBe('exam.generate');
      expect(mappedMix?.params?.mcqCount).toBe(5);
      expect(mappedMix?.params?.essayCount).toBe(3);
      expect(mappedMix?.params?.matchingCount).toBe(2);
      expect(mappedMix?.params?.know).toBe(30);
      expect(mappedMix?.params?.sections).toHaveLength(1);

      const mappedForum = mapVirtualHandToCommand(
        {
          type: 'virtual_hands',
          data: {
            actionType: 'post_forum',
            payload: { title: 'Bài viết mới', content: 'Nội dung', imageUrl: '$IMAGE_0$' },
          },
        },
        { text: 'đăng bài', replyContent: '' } as any
      );
      expect(mappedForum?.commandId).toBe('forum.managePost');
      expect(mappedForum?.params?.imageUrl).toBeUndefined();
    });
  });
});
