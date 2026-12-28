import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import {
  ensureTreeMapLoaded,
  getElementsRef,
  type TreeExecOptions,
  type ZoneDef,
} from './quantaTreeRunnerMap';

export interface ZoneOpenDeps {
  resolveZoneChain: (zoneId: string) => Array<{ id: string; def: ZoneDef }>;
  findForumPostCard: (opts: TreeExecOptions) => HTMLElement | null;
  findQGroupConversationItem: (opts: TreeExecOptions) => HTMLElement | null;
}

export async function ensureZoneOpenImpl(
  deps: ZoneOpenDeps,
  zoneId: string,
  opts: TreeExecOptions = {}
): Promise<{ ok: boolean; scopeRoot?: HTMLElement | null; error?: string }> {
  await ensureTreeMapLoaded();
  const chain = deps.resolveZoneChain(zoneId);
  if (chain.length === 0) return { ok: true, scopeRoot: null };

  const isOverlayZoneId = (zid: string) =>
    zid.endsWith('_modal') || zid.endsWith('.modal') || zid.endsWith('_drawer') || zid.endsWith('_mini_bar');
  const chatHdrNow = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
  const hdrGroupNow = (chatHdrNow?.getAttribute('data-group-id') || '').trim();
  const hdrPartnerNow = (chatHdrNow?.getAttribute('data-partner-email') || '').trim().toLowerCase();
  const hdrTitleNow = (document.querySelector<HTMLElement>('[data-testid="chat-header-title"]')?.innerText || '').trim();
  const wantsDifferentRoom = Boolean(
    (opts.targetGroupId && hdrGroupNow && opts.targetGroupId.trim() !== hdrGroupNow) ||
    (opts.targetPartnerEmail && hdrPartnerNow && opts.targetPartnerEmail.trim().toLowerCase() !== hdrPartnerNow) ||
    (opts.targetGroupName && hdrTitleNow && !QuantaDOMOperator.matchTokenSet(opts.targetGroupName.trim(), hdrTitleNow).matched)
  );

  const resolveOverlayScope = (def: ZoneDef, fallbackEl: HTMLElement): HTMLElement | null => {
    const rawContainer = def.containerSelector
      ? document.querySelector<HTMLElement>(def.containerSelector)
      : fallbackEl;
    const candidate = rawContainer && QuantaDOMOperator.isVisible(rawContainer) ? rawContainer : fallbackEl;
    const dialogScope = ['BUTTON', 'INPUT', 'TEXTAREA', 'SELECT'].includes(candidate.tagName)
      ? candidate.closest<HTMLElement>('[role="dialog"], [aria-modal="true"], .fixed.inset-0')
      : candidate;
    return dialogScope && QuantaDOMOperator.isVisible(dialogScope) ? dialogScope : null;
  };

  let currentScope: HTMLElement | null = null;
  let startIndex = 0;

  const findVisibleSelector = (root: ParentNode, selector: string): HTMLElement | null => {
    if (!selector) return null;
    const matches = Array.from(root.querySelectorAll<HTMLElement>(selector));
    return matches.find((el) => QuantaDOMOperator.isVisible(el)) || null;
  };

  if (!wantsDifferentRoom) {
    for (let k = chain.length - 1; k >= 1; k -= 1) {
      const candStep = chain[k];
      if (!isOverlayZoneId(candStep.id) || !candStep.def.openCheckSelector) continue;
      const { element: openOverlayEl } = await QuantaNetworkMonitor.waitForCondition(
        () => findVisibleSelector(document, candStep.def.openCheckSelector),
        { timeoutMs: k === chain.length - 1 ? 250 : 60, label: candStep.def.label }
      );
      if (openOverlayEl) {
        const resolved = resolveOverlayScope(candStep.def, openOverlayEl);
        if (k === chain.length - 1) {
          return { ok: true, scopeRoot: resolved };
        }
        currentScope = resolved;
        startIndex = k + 1;
        break;
      }
    }
  }

  const leafStep = chain[chain.length - 1];
  const targetScreen = leafStep.def.screen;
  if (startIndex === 0 && targetScreen && targetScreen !== '*') {
    const rootDef = chain[0].def;
    const alreadyOnScreen = Boolean(findVisibleSelector(document, rootDef.openCheckSelector));
    if (!alreadyOnScreen) {
      await quantaUIDispatcher.dispatch({
        type: 'NAVIGATE_SCREEN',
        payload: { screen: targetScreen },
      });
      const { element: mounted, reason } = await QuantaNetworkMonitor.waitForCondition(
        () => findVisibleSelector(document, rootDef.openCheckSelector),
        { timeoutMs: 8000, label: rootDef.label, onStatus: opts.onStatus }
      );
      if (!mounted) {
        return { ok: false, error: reason || `Không thể mở màn hình ${targetScreen}.` };
      }
    }
  }

  const elements = getElementsRef();
  for (let i = startIndex; i < chain.length; i += 1) {
    const step = chain[i];
    if (step.id === 'forum.post_card') {
      const { element: card, reason } = await QuantaNetworkMonitor.waitForCondition(
        () => deps.findForumPostCard(opts),
        { timeoutMs: 7000, label: opts.targetPostTitle || 'bài viết Diễn đàn', onStatus: opts.onStatus }
      );
      if (!card) {
        return { ok: false, error: reason || 'Không tìm thấy bài viết Diễn đàn mục tiêu.' };
      }
      currentScope = card;
      continue;
    }

    if (step.id === 'qgroup.chat_header') {
      const targetTitle = opts.targetGroupName || '';
      const chatHdrEl = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
      const headerGroupId = (chatHdrEl?.getAttribute('data-group-id') || '').trim();
      const headerPartnerEmail = (chatHdrEl?.getAttribute('data-partner-email') || '').trim().toLowerCase();
      const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');

      let alreadyInTarget = false;
      if (chatHdrEl && QuantaDOMOperator.isVisible(chatHdrEl)) {
        if (opts.targetGroupId) {
          alreadyInTarget = headerGroupId === opts.targetGroupId;
        } else if (opts.targetPartnerEmail) {
          alreadyInTarget = headerPartnerEmail === opts.targetPartnerEmail.trim().toLowerCase();
        } else if (targetTitle && /^(?:bạn\s*(?:bè)?\s*(?:gần\s*nhất|đầu\s*tiên|mới\s*nhất)|người\s*(?:nhắn\s*)?gần\s*nhất|nearest(?:\s*friend)?)$/i.test(targetTitle)) {
          alreadyInTarget = Boolean(headerPartnerEmail);
        } else if (targetTitle && headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)) {
          alreadyInTarget = QuantaDOMOperator.matchTokenSet(targetTitle, headerTitleEl.innerText || '').matched;
        } else if (!targetTitle && headerTitleEl && QuantaDOMOperator.isVisible(headerTitleEl)) {
          alreadyInTarget = true;
        }
      }

      if (!alreadyInTarget) {
        const mobileBack = document.querySelector<HTMLElement>('[data-testid="qgroup-header-mobile-back-btn"]');
        const sidebarEl = document.querySelector<HTMLElement>('[data-testid="qgroup-sidebar"]');
        if ((!sidebarEl || !QuantaDOMOperator.isVisible(sidebarEl)) && mobileBack && QuantaDOMOperator.isVisible(mobileBack)) {
          await QuantaDOMOperator.click(mobileBack, { highlightFirst: false });
          await new Promise((r) => setTimeout(r, 120));
        }
        const filterAllBtn = document.querySelector<HTMLElement>('[data-testid="qgroup-filter-all-btn"]');
        if (filterAllBtn && QuantaDOMOperator.isVisible(filterAllBtn)) {
          await QuantaDOMOperator.click(filterAllBtn, { highlightFirst: false });
        }
        const qSearchInput = document.querySelector<HTMLInputElement>('[data-testid="qgroup-search-input"]');
        if (qSearchInput && qSearchInput.value.trim()) {
          await QuantaDOMOperator.humanType(qSearchInput, '', { mode: 'replace', delayPerCharMs: 0 });
        }

        const immediateMatch = deps.findQGroupConversationItem(opts);
        if (!immediateMatch) {
          for (const toggleId of ['qgroup-sidebar-toggle-channels-btn', 'qgroup-sidebar-toggle-dms-btn']) {
            const toggleBtn = document.querySelector<HTMLElement>(`[data-testid="${toggleId}"]`);
            if (toggleBtn && QuantaDOMOperator.isVisible(toggleBtn) && toggleBtn.getAttribute('aria-expanded') === 'false') {
              await QuantaDOMOperator.click(toggleBtn, { highlightFirst: false });
            }
          }
        }

        const { element: rowEl, reason } = await QuantaNetworkMonitor.waitForCondition(
          () => immediateMatch || deps.findQGroupConversationItem(opts),
          { timeoutMs: 8000, label: targetTitle || opts.targetPartnerEmail || 'hội thoại Q-Group', onStatus: opts.onStatus }
        );
        if (!rowEl) {
          return {
            ok: false,
            error: reason || `Không tìm thấy hội thoại "${targetTitle || opts.targetPartnerEmail || opts.targetGroupId}" trong Q-Group.`,
          };
        }
        const clickedGroupId = (rowEl.getAttribute('data-group-id') || opts.targetGroupId || '').trim();
        const clickedEmail = (rowEl.getAttribute('data-partner-email') || opts.targetPartnerEmail || '').trim().toLowerCase();
        const clickedIsStudy =
          rowEl.getAttribute('data-testid') === 'qgroup-sidebar-study-item-btn' ||
          rowEl.getAttribute('data-study-channel') === 'true';
        await QuantaDOMOperator.click(rowEl, { label: targetTitle || clickedEmail || 'Mở hội thoại' });

        const studyPanelReady = () => {
          const studySels = [
            '[data-testid="lecturer-sg-tab-assignments-btn"]',
            '[data-testid="lecturer-sg-tab-chat-btn"]',
            '[data-testid="lecturer-sg-create-submit-btn"]',
            '[data-testid="student-sg-tab-assignments-btn"]',
          ];
          for (const s of studySels) {
            const el = document.querySelector<HTMLElement>(s);
            if (el && QuantaDOMOperator.isVisible(el)) return el;
          }
          return null;
        };

        const { element: hdr, reason: hdrReason } = await QuantaNetworkMonitor.waitForCondition(
          () => {
            const hdrBox = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
            const menuEl = document.querySelector<HTMLElement>('[data-testid="chat-header-menu"]');
            if (hdrBox && QuantaDOMOperator.isVisible(hdrBox) && menuEl && QuantaDOMOperator.isVisible(menuEl)) {
              const curId = (hdrBox.getAttribute('data-group-id') || '').trim();
              const curEmail = (hdrBox.getAttribute('data-partner-email') || '').trim().toLowerCase();
              if (clickedGroupId && curId && curId !== clickedGroupId) return null;
              if (clickedEmail && curEmail && curEmail !== clickedEmail) return null;
              return menuEl;
            }
            const studyEl = studyPanelReady();
            if (studyEl) return studyEl;
            return null;
          },
          {
            timeoutMs: clickedIsStudy ? 2500 : 5000,
            label: clickedIsStudy ? 'không gian Kênh học tập Q-Group' : 'thanh tiêu đề chat đúng người nhận',
            onStatus: opts.onStatus,
          }
        );
        if (!hdr) {
          return { ok: false, error: hdrReason || 'Chưa tải được thanh tiêu đề hội thoại Q-Group mục tiêu.' };
        }
      }
      continue;
    }

    const isModalStep = isOverlayZoneId(step.id);
    if (step.def.openTriggerId) {
      const checkRoot: ParentNode = isModalStep ? document : (currentScope || document);
      const queryCheckEl = (): HTMLElement | null =>
        findVisibleSelector(checkRoot, step.def.openCheckSelector) ||
        findVisibleSelector(document, step.def.openCheckSelector);
      const alreadyOpenEl = queryCheckEl();
      if (!alreadyOpenEl) {
        const triggerDef = elements[step.def.openTriggerId];
        if (triggerDef) {
          const triggerRoot: ParentNode = currentScope || document;
          const { element: triggerEl, reason } = await QuantaNetworkMonitor.waitForCondition(
            () => {
              const candidate =
                triggerRoot.querySelector<HTMLElement>(triggerDef.selector) ||
                document.querySelector<HTMLElement>(triggerDef.selector);
              return candidate && QuantaDOMOperator.isVisible(candidate) ? candidate : null;
            },
            { timeoutMs: 4500, label: triggerDef.label, onStatus: opts.onStatus }
          );
          if (!triggerEl) {
            return { ok: false, error: reason || `Không tìm thấy nút mở "${step.def.label}".` };
          }
          await QuantaDOMOperator.click(triggerEl);
          const { element: openedEl, reason: openReason } = await QuantaNetworkMonitor.waitForCondition(
            queryCheckEl,
            { timeoutMs: 4000, label: step.def.label, onStatus: opts.onStatus }
          );
          if (!openedEl) {
            return { ok: false, error: openReason || `Đã bấm nhưng "${step.def.label}" không mở ra.` };
          }
        }
      }
    }

    if (step.def.containerSelector && (!currentScope || isModalStep)) {
      const container = document.querySelector<HTMLElement>(step.def.containerSelector);
      if (container && QuantaDOMOperator.isVisible(container)) {
        const resolvedScope = ['BUTTON', 'INPUT', 'TEXTAREA', 'SELECT'].includes(container.tagName)
          ? (isModalStep
              ? container.closest<HTMLElement>('[role="dialog"], [aria-modal="true"], .fixed.inset-0')
              : null)
          : container;
        if (resolvedScope && QuantaDOMOperator.isVisible(resolvedScope)) {
          currentScope = resolvedScope;
        }
      }
    }
  }

  return { ok: true, scopeRoot: currentScope };
}
