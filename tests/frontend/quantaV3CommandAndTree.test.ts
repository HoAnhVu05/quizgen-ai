import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';
import { QuantaDOMOperator } from '../../src/services/quantaDOMOperator';
import { quantaUIDispatcher } from '../../src/services/quantaUIDispatcher';
import apiClient from '../../src/services/apiClient';
import {
  CONSOLIDATED_QUANTA_COMMANDS,
  hasCommand,
  listCommands,
  registerCommand,
  runCommand,
  runWithVisualSpotlight,
} from '../../src/services/quantaCommandRegistry';
import { executeVirtualHandActions } from '../../src/components/copilot/copilotUIDriver';
import {
  isConversationPinned,
  isGroupMuted,
  setConversationPinned,
  setGroupMuted,
} from '../../src/utils/notificationPrefs';

describe('Quanta v3 Consolidated Commands, TreeRunner & UIDriver', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    document.body.innerHTML = '';
  });

  afterEach(() => {
    vi.restoreAllMocks();
    QuantaDOMOperator.setVisualMode(true);
    document.body.innerHTML = '';
  });

  it('registers all 11 consolidated shared commands plus backward-compatible aliases', () => {
    const cmds = listCommands();
    for (const expectedId of CONSOLIDATED_QUANTA_COMMANDS) {
      expect(hasCommand(expectedId)).toBe(true);
      expect(cmds).toContain(expectedId);
    }
    expect(CONSOLIDATED_QUANTA_COMMANDS).toHaveLength(11);
    expect(hasCommand('ui.navigate')).toBe(true);
    expect(hasCommand('qgroup.setMute')).toBe(true);
    expect(hasCommand('qgroup.setPin')).toBe(true);
  });

  it('lazy-loads quantaUIAddressMap.json via QuantaTreeRunner.preloadMap() and supports ensureZoneOpen/getElementDef', async () => {
    await QuantaTreeRunner.preloadMap();

    expect(QuantaTreeRunner.isMapLoaded()).toBe(true);
    const muteDef = QuantaTreeRunner.getElementDef('qgroup-header-mute-btn');
    expect(muteDef).not.toBeNull();
    expect(muteDef?.selector).toContain('qgroup-header-mute-btn');

    const asyncDef = await QuantaTreeRunner.getElementDefAsync('qgroup-header-mute-btn');
    expect(asyncDef).toEqual(muteDef);

    const forumZone = QuantaTreeRunner.getZoneDef('forum.main');
    expect(forumZone).not.toBeNull();
    expect(forumZone?.screen).toBe('forum');

    const feedEl = document.createElement('div');
    feedEl.setAttribute('data-testid', 'forum-main-feed');
    document.body.appendChild(feedEl);
    vi.spyOn(QuantaDOMOperator, 'isVisible').mockReturnValue(true);

    const zoneResult = await QuantaTreeRunner.ensureZoneOpen('forum.main');
    expect(zoneResult.ok).toBe(true);
    expect(zoneResult.scopeRoot).toBe(feedEl);
  });

  it('makes qgroup.setPreference (and aliases qgroup.setMute/setPin) idempotent without toggling back', async () => {
    const email = 'gv.test@uth.edu.vn';
    sessionStorage.setItem('quizgen_user', JSON.stringify({ email }));
    const groupId = 'grp-alpha-1';

    const r1 = await runCommand('qgroup.setPreference', { action: 'mute', groupId, value: true });
    expect(r1).toEqual({ ok: true, status: 'updated', data: { groupId, isMuted: true, changed: true } });
    expect(isGroupMuted(groupId, email)).toBe(true);

    const r2 = await runCommand('qgroup.setPreference', { action: 'mute', groupId, value: true });
    expect(r2).toEqual({ ok: true, status: 'unchanged', data: { groupId, isMuted: true, changed: false } });
    expect(isGroupMuted(groupId, email)).toBe(true);

    const r3 = await runCommand('qgroup.setMute', { groupId, muted: false });
    expect(r3).toEqual({ ok: true, status: 'updated', data: { groupId, isMuted: false, changed: true } });
    expect(isGroupMuted(groupId, email)).toBe(false);

    const p1 = await runCommand('qgroup.setPreference', { action: 'pin', groupId, value: true });
    const p2 = await runCommand('qgroup.setPin', { groupId, pinned: true });
    expect(p1).toEqual({ ok: true, status: 'updated', data: { groupId, isPinned: true, changed: true } });
    expect(p2).toEqual({ ok: true, status: 'unchanged', data: { groupId, isPinned: true, changed: false } });
    expect(isConversationPinned(groupId, email)).toBe(true);

    // Direct helper idempotency sanity check (already unmuted via qgroup.setMute, still pinned)
    expect(setGroupMuted(groupId, false, email)).toEqual({ changed: false, isMuted: false });
    expect(setConversationPinned(groupId, false, email)).toEqual({ changed: true, isPinned: false });
  });

  it('ui.openView jumps screens via quantaUIDispatcher and dispatches modal/tab/particle events', async () => {
    const navigated: string[] = [];
    const unregNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', (payload) => {
      navigated.push(payload?.screen);
      return true;
    });

    const events: string[] = [];
    const onProfile = () => events.push('profile');
    const onPricing = () => events.push('pricing');
    const onBilling = () => events.push('billing');
    const onSupport = () => events.push('support');
    const onParticles = () => events.push('particles');
    window.addEventListener('quanta:open-profile', onProfile);
    window.addEventListener('quanta:open-pricing', onPricing);
    window.addEventListener('quanta:open-billing', onBilling);
    window.addEventListener('quanta:open-support-tab', onSupport);
    window.addEventListener('quanta:toggle-particles', onParticles);

    try {
      const navRes = await runCommand('ui.openView', { targetScreen: 'forum' });
      expect(navRes.ok).toBe(true);
      expect(navigated).toContain('forum');

      expect((await runCommand('ui.openView', { actionType: 'open_profile', tab: 'security' })).ok).toBe(true);
      expect((await runCommand('ui.openView', { actionType: 'open_pricing' })).ok).toBe(true);
      expect((await runCommand('ui.openView', { actionType: 'open_billing' })).ok).toBe(true);
      expect((await runCommand('ui.openView', { actionType: 'open_support_tab', tab: 'faq' })).ok).toBe(true);
      expect((await runCommand('ui.openView', { actionType: 'toggle_particles', enabled: false })).ok).toBe(true);

      expect(events).toEqual(['profile', 'pricing', 'billing', 'support', 'particles']);
      expect(navigated).toContain('support');
    } finally {
      unregNav();
      window.removeEventListener('quanta:open-profile', onProfile);
      window.removeEventListener('quanta:open-pricing', onPricing);
      window.removeEventListener('quanta:open-billing', onBilling);
      window.removeEventListener('quanta:open-support-tab', onSupport);
      window.removeEventListener('quanta:toggle-particles', onParticles);
    }
  });

  it('ui.interact delegates click, type, set_value, select_item and wait_for to QuantaTreeRunner', async () => {
    await QuantaTreeRunner.preloadMap();
    const clickSpy = vi.spyOn(QuantaTreeRunner, 'clickAddress').mockResolvedValue({ ok: true });
    const typeSpy = vi.spyOn(QuantaTreeRunner, 'typeAddress').mockResolvedValue({ ok: true });
    const setSpy = vi.spyOn(QuantaTreeRunner, 'setAddressValue').mockResolvedValue({ ok: true });
    const selectSpy = vi.spyOn(QuantaTreeRunner, 'selectDynamicItem').mockResolvedValue({ ok: true });
    const waitSpy = vi.spyOn(QuantaTreeRunner, 'waitForTarget').mockResolvedValue({ ok: true });

    const rClick = await runCommand('ui.interact', { actionType: 'click', elementId: 'qgroup-header-mute-btn' });
    const rType = await runCommand('ui.interact', { actionType: 'type', elementId: 'qgroup-composer-message-input', text: 'Chào thầy' });
    const rSet = await runCommand('ui.interact', { actionType: 'set_value', elementId: 'aigen-config-bloom-nhanbiet-slider', value: '5' });
    const rSelect = await runCommand('ui.interact', { actionType: 'select_item', selector: 'qgroup-conversation-item', itemId: 'grp-1' });
    const rWait = await runCommand('ui.interact', { actionType: 'wait_for', waitScreen: 'review', selector: '[data-testid="review-main-workspace"]' });

    expect(rClick.ok && rType.ok && rSet.ok && rSelect.ok && rWait.ok).toBe(true);
    expect(clickSpy).toHaveBeenCalledWith('qgroup-header-mute-btn', expect.any(Object));
    expect(typeSpy).toHaveBeenCalledWith('qgroup-composer-message-input', 'Chào thầy', expect.objectContaining({ mode: 'replace' }));
    expect(setSpy).toHaveBeenCalledWith('aigen-config-bloom-nhanbiet-slider', '5', expect.any(Object));
    expect(selectSpy).toHaveBeenCalledWith('qgroup-conversation-item', 'grp-1', expect.any(Object));
    expect(waitSpy).toHaveBeenCalledWith(expect.objectContaining({ waitScreen: 'review' }));
  });

  it('keeps runWithVisualSpotlight non-blocking and executes v3_command & virtual_hands cleanly via copilotUIDriver', async () => {
    const unregister = registerCommand('test.echo', (params) => ({
      ok: true,
      status: 'echoed',
      data: { value: params?.msg ?? 'none' },
    }));

    const unregNav = quantaUIDispatcher.register('NAVIGATE_SCREEN', () => true);

    try {
      const directRes = await runCommand('test.echo', { msg: 'hello' });
      expect(directRes).toEqual({ ok: true, status: 'echoed', data: { value: 'hello' } });

      // Visual Mode ON, target element missing -> waitForElement returns null, warns, and STILL executes command
      QuantaDOMOperator.setVisualMode(true);
      const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
      vi.spyOn(QuantaDOMOperator, 'waitForElement').mockResolvedValue(null);

      sessionStorage.setItem('quizgen_user', JSON.stringify({ email: 'gv@uth.edu.vn' }));
      const spotlightRes = await runWithVisualSpotlight({
        testId: 'non-existent-btn',
        commandId: 'qgroup.setMute',
        params: { groupId: 'grp-spotlight-1', muted: true },
      });

      expect(spotlightRes.ok).toBe(true);
      expect(isGroupMuted('grp-spotlight-1', 'gv@uth.edu.vn')).toBe(true);
      expect(warnSpy).toHaveBeenCalled();

      // Visual Mode OFF -> copilotUIDriver executes v3_command & legacy virtual_hands through consolidated commands
      QuantaDOMOperator.setVisualMode(false);
      const waitSpy = vi.spyOn(QuantaDOMOperator, 'waitForElement');
      waitSpy.mockClear();

      const turboOk = await executeVirtualHandActions({
        userText: 'Tắt thông báo nhóm grp-spotlight-1',
        currentScreen: 'qgroup',
        structuredActions: [
          {
            type: 'virtual_hands',
            data: {
              actionType: 'v3_command',
              payload: {
                commandId: 'qgroup.setPreference',
                params: { action: 'mute', groupId: 'grp-spotlight-1', value: false },
                spotlightTestId: 'qgroup-header-mute-btn',
              },
            },
          },
        ],
      });
      expect(turboOk).toBe(true);
      expect(waitSpy).not.toHaveBeenCalled();
      expect(isGroupMuted('grp-spotlight-1', 'gv@uth.edu.vn')).toBe(false);

      // Virtual hands API-backed flow (forum post + qgroup unfriend + exam review)
      const fetchSpy = vi.spyOn(apiClient, 'fetch').mockResolvedValue(
        new Response(JSON.stringify({ ok: true, id: 'post-1', status: 'success' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        })
      );

      const vhOk = await executeVirtualHandActions({
        userText: 'Đăng bài diễn đàn và hủy kết bạn',
        currentScreen: 'forum',
        structuredActions: [
          {
            type: 'virtual_hands',
            data: {
              targetScreen: 'forum',
              actionType: 'post_forum',
              payload: { title: 'Bài viết mới', content: 'Nội dung học thuật chi tiết' },
            },
          },
          {
            type: 'virtual_hands',
            data: {
              targetScreen: 'qgroup',
              actionType: 'unfriend',
              payload: { targetEmail: 'ban@uth.edu.vn', targetName: 'Bạn A' },
            },
          },
          {
            type: 'virtual_hands',
            data: {
              targetScreen: 'review',
              actionType: 'review_workspace_action',
              payload: { reviewAction: 'proceed_to_bank' },
            },
          },
        ],
      });
      expect(vhOk).toBe(true);
      expect(fetchSpy).toHaveBeenCalledTimes(2);

      // Exact Backend v3Command wrapper shape (`ui.openView` -> `toggle_particles` inside `v3Command.params`)
      const particleEvents: boolean[] = [];
      const onParticleToggle = (ev: Event) => {
        const d = (ev as CustomEvent)?.detail;
        if (typeof d?.enabled === 'boolean') particleEvents.push(d.enabled);
      };
      window.addEventListener('quanta:set-particles', onParticleToggle);
      try {
        const toggleOk = await executeVirtualHandActions({
          userText: 'Tắt hiệu ứng hạt nền giúp thầy',
          currentScreen: 'bank',
          structuredActions: [
            {
              type: 'virtual_hands',
              data: {
                targetScreen: 'bank',
                actionType: 'toggle_particles',
                payload: { enabled: false },
                v3Command: {
                  command: 'ui.openView',
                  commandId: 'ui.openView',
                  targetScreen: 'bank',
                  params: { actionType: 'toggle_particles', targetScreen: 'bank', enabled: false },
                },
              },
            },
          ],
        });
        expect(toggleOk).toBe(true);
        expect(particleEvents).toEqual([false]);
      } finally {
        window.removeEventListener('quanta:set-particles', onParticleToggle);
      }
    } finally {
      unregister();
      unregNav();
    }
  });
});
