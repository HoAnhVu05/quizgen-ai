import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { QuantaDOMOperator } from '../../src/services/quantaDOMOperator';
import { QuantaTreeRunner } from '../../src/services/quantaTreeRunner';

describe('Đợt 5C — QuantaTreeRunner nested modal ancestor skip, auto-open chain & datetime-local', () => {
  let origGetRect: typeof HTMLElement.prototype.getBoundingClientRect;
  let origScroll: typeof HTMLElement.prototype.scrollIntoView;
  let prevVisual: boolean;

  beforeEach(() => {
    origGetRect = HTMLElement.prototype.getBoundingClientRect;
    origScroll = HTMLElement.prototype.scrollIntoView;
    prevVisual = QuantaDOMOperator.isVisualMode();
    QuantaDOMOperator.setVisualMode(false);
    HTMLElement.prototype.getBoundingClientRect = () =>
      ({ width: 200, height: 40, top: 0, left: 0, right: 200, bottom: 40, x: 0, y: 0, toJSON: () => ({}) } as DOMRect);
    HTMLElement.prototype.scrollIntoView = () => {};
    document.body.innerHTML = '';
  });

  afterEach(() => {
    QuantaDOMOperator.setVisualMode(prevVisual);
    HTMLElement.prototype.getBoundingClientRect = origGetRect;
    HTMLElement.prototype.scrollIntoView = origScroll;
    document.body.innerHTML = '';
  });

  it('skips closed header_menu ancestor when study_settings_modal is already open and switches to members tab', async () => {
    const sidebar = document.createElement('div');
    sidebar.setAttribute('data-testid', 'qgroup-sidebar');
    document.body.appendChild(sidebar);

    const hdr = document.createElement('div');
    hdr.setAttribute('data-testid', 'qgroup-chat-header');
    hdr.setAttribute('data-group-id', 'sgrp-cap-1');
    const hdrTitle = document.createElement('h3');
    hdrTitle.setAttribute('data-testid', 'chat-header-title');
    hdrTitle.textContent = 'Lớp Học Tập';
    const hdrMenuBtn = document.createElement('button');
    hdrMenuBtn.setAttribute('data-testid', 'chat-header-menu');
    let menuClicks = 0;
    hdrMenuBtn.addEventListener('click', () => { menuClicks += 1; });
    hdr.append(hdrTitle, hdrMenuBtn);
    document.body.appendChild(hdr);

    // Study settings modal is ALREADY open, header menu dropdown is NOT mounted
    const modal = document.createElement('div');
    modal.setAttribute('data-testid', 'qgroup-study-settings-modal');
    const membersTab = document.createElement('button');
    membersTab.setAttribute('data-testid', 'qgroup-study-settings-tab-members-btn');
    let tabClicks = 0;
    membersTab.addEventListener('click', () => {
      tabClicks += 1;
      const inp = document.createElement('input');
      inp.setAttribute('data-testid', 'qgroup-study-member-invite-email-input');
      modal.appendChild(inp);
    });
    modal.appendChild(membersTab);
    document.body.appendChild(modal);

    const res = await QuantaTreeRunner.ensureZoneOpen('qgroup.study_members');
    expect(res.ok).toBe(true);
    expect(menuClicks).toBe(0);
    expect(tabClicks).toBe(1);
    expect(document.querySelector('[data-testid="qgroup-study-member-invite-email-input"]')).not.toBeNull();
  });

  it('auto-opens header_menu -> channel settings modal -> clicks qgroup-settings-save-btn', async () => {
    const sidebar = document.createElement('div');
    sidebar.setAttribute('data-testid', 'qgroup-sidebar');
    document.body.appendChild(sidebar);

    const hdr = document.createElement('div');
    hdr.setAttribute('data-testid', 'qgroup-chat-header');
    hdr.setAttribute('data-group-id', 'qg-cap-1');
    const hdrTitle = document.createElement('h3');
    hdrTitle.setAttribute('data-testid', 'chat-header-title');
    hdrTitle.textContent = 'Nhóm Cài Đặt';
    const menuBtn = document.createElement('button');
    menuBtn.setAttribute('data-testid', 'chat-header-menu');
    hdr.append(hdrTitle, menuBtn);
    document.body.appendChild(hdr);

    let saveClicked = false;
    menuBtn.addEventListener('click', () => {
      if (document.querySelector('[data-testid="qgroup-header-menu-dropdown"]')) return;
      const dropdown = document.createElement('div');
      dropdown.setAttribute('data-testid', 'qgroup-header-menu-dropdown');
      const openSettingsBtn = document.createElement('button');
      openSettingsBtn.setAttribute('data-testid', 'qgroup-menu-channel-settings-btn');
      openSettingsBtn.addEventListener('click', () => {
        dropdown.remove();
        const modal = document.createElement('div');
        modal.setAttribute('role', 'dialog');
        const closeBtn = document.createElement('button');
        closeBtn.setAttribute('data-testid', 'qgroup-settings-close-btn');
        const saveBtn = document.createElement('button');
        saveBtn.setAttribute('data-testid', 'qgroup-settings-save-btn');
        saveBtn.addEventListener('click', () => { saveClicked = true; });
        modal.append(closeBtn, saveBtn);
        document.body.appendChild(modal);
      });
      dropdown.appendChild(openSettingsBtn);
      document.body.appendChild(dropdown);
    });

    const res = await QuantaTreeRunner.clickAddress('qgroup-settings-save-btn');
    expect(res.ok).toBe(true);
    expect(saveClicked).toBe(true);
  });

  it('setAddressValue sets datetime-local atomically and dispatches input + change', async () => {
    const sidebar = document.createElement('div');
    sidebar.setAttribute('data-testid', 'qgroup-sidebar');
    document.body.appendChild(sidebar);

    const modal = document.createElement('div');
    modal.setAttribute('data-testid', 'study-history-modal');
    const titleInp = document.createElement('input');
    titleInp.setAttribute('data-testid', 'study-history-quick-title-input');
    const dtInp = document.createElement('input');
    dtInp.type = 'datetime-local';
    dtInp.setAttribute('data-testid', 'study-history-quick-open-input');
    const events: string[] = [];
    dtInp.addEventListener('input', () => events.push('input'));
    dtInp.addEventListener('change', () => events.push('change'));
    modal.append(titleInp, dtInp);
    document.body.appendChild(modal);

    const res = await QuantaTreeRunner.setAddressValue('study-history-quick-open-input', '2026-12-26T08:30');
    expect(res.ok).toBe(true);
    expect(dtInp.value).toBe('2026-12-26T08:30');
    expect(events).toContain('input');
    expect(events).toContain('change');
  });

  it('treats opacity-0 range slider overlay (audio seek bar) as visible for Quanta interaction', () => {
    const slider = document.createElement('input');
    slider.type = 'range';
    slider.style.opacity = '0';
    slider.setAttribute('data-testid', 'audio-player-seek-input');
    document.body.appendChild(slider);
    expect(QuantaDOMOperator.isVisible(slider)).toBe(true);

    const hiddenBtn = document.createElement('button');
    hiddenBtn.style.opacity = '0';
    document.body.appendChild(hiddenBtn);
    expect(QuantaDOMOperator.isVisible(hiddenBtn)).toBe(false);
  });

  it('matches the visible element in comma-separated openCheckSelector when the first match is hidden (mobile Q-Group)', async () => {
    const hiddenSidebar = document.createElement('div');
    hiddenSidebar.setAttribute('data-testid', 'qgroup-sidebar');
    hiddenSidebar.style.display = 'none';
    document.body.appendChild(hiddenSidebar);

    const hdr = document.createElement('div');
    hdr.setAttribute('data-testid', 'qgroup-chat-header');
    const title = document.createElement('h3');
    title.setAttribute('data-testid', 'chat-header-title');
    title.textContent = 'Phòng Mobile';
    const menu = document.createElement('button');
    menu.setAttribute('data-testid', 'chat-header-menu');
    const backBtn = document.createElement('button');
    backBtn.setAttribute('data-testid', 'qgroup-header-mobile-back-btn');
    let backClicked = false;
    backBtn.addEventListener('click', () => { backClicked = true; });
    hdr.append(title, menu, backBtn);
    document.body.appendChild(hdr);

    const res = await QuantaTreeRunner.clickAddress('qgroup-header-mobile-back-btn');
    expect(res.ok).toBe(true);
    expect(backClicked).toBe(true);
  });
});
