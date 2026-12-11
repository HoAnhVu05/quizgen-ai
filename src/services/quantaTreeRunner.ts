/**
 * Quanta Tree Runner - Bộ giải mã & thực thi theo File Địa Chỉ (`quantaUIAddressMap.json`)
 *
 * Nguyên lý:
 * 1. Tra cứu phần tử theo ID cố định trong File Địa Chỉ (0 tìm mò chữ tiếng Việt bừa bãi).
 * 2. Tự lần ngược cây cha-con (zones) để biết những "Cửa" nào cần mở trước khi chạm tới đích.
 * 3. Kiểm tra `openCheckSelector` trước khi bấm mở cửa -> tuyệt đối không toggle đóng ngược menu đã mở!
 * 4. Khoanh vùng tìm kiếm theo `containerSelector` / `data-post-id` / `data-group-id` -> không bao giờ chạm nhầm TopHeader.
 * 5. Tích hợp `QuantaNetworkMonitor` để theo dõi mạng lag và báo trạng thái trực tiếp lên Live Card.
 */

import uiAddressMap from '../config/quantaUIAddressMap.json';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';

export interface ZoneDef {
  screen: string;
  parentZone: string | null;
  label: string;
  containerSelector: string;
  openTriggerId: string | null;
  openCheckSelector: string;
}

export interface ElementDef {
  zone: string;
  label: string;
  type: string;
  selector: string;
  file: string;
  inputMode?: 'replace' | 'append';
}

const ZONES: Record<string, ZoneDef> = (uiAddressMap as any).zones || {};
const ELEMENTS: Record<string, ElementDef> = (uiAddressMap as any).elements || {};

export interface TreeExecOptions {
  targetPostId?: string;
  targetPostTitle?: string;
  targetGroupId?: string;
  targetPartnerEmail?: string;
  targetGroupName?: string;
  currentScreen?: string;
  onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
}

export class QuantaTreeRunner {
  public static getElementDef(id: string): ElementDef | null {
    return ELEMENTS[id] || null;
  }

  public static getZoneDef(zoneId: string): ZoneDef | null {
    return ZONES[zoneId] || null;
  }

  /**
   * Lần ngược cây Cửa từ gốc tới zone đích
   */
  public static resolveZoneChain(zoneId: string): Array<{ id: string; def: ZoneDef }> {
    const chain: Array<{ id: string; def: ZoneDef }> = [];
    const visited = new Set<string>();
    let cur: string | null = zoneId;

    while (cur && ZONES[cur] && !visited.has(cur)) {
      visited.add(cur);
      chain.unshift({ id: cur, def: ZONES[cur] });
      cur = ZONES[cur].parentZone;
    }
    return chain;
  }

  /**
   * Xác định thẻ bài viết Diễn đàn mục tiêu (theo postId hoặc postTitle hoặc bài đầu tiên)
   */
  public static findForumPostCard(opts: TreeExecOptions): HTMLElement | null {
    if (opts.targetPostId) {
      const byId = document.querySelector<HTMLElement>(`article[data-post-id="${opts.targetPostId}"]`);
      if (byId && QuantaDOMOperator.isVisible(byId)) return byId;
    }
    const cards = Array.from(
      document.querySelectorAll<HTMLElement>('article[data-post-id], [data-testid="forum-post-card"]')
    ).filter((c) => QuantaDOMOperator.isVisible(c));

    if (cards.length === 0) return null;
    if (opts.targetPostTitle) {
      const q = opts.targetPostTitle.trim();
      for (const c of cards) {
        const titleEl = c.querySelector<HTMLElement>('[data-testid="forum-post-title"], h2, h3');
        const txt = (titleEl?.innerText || '').trim();
        if (
          txt.toLowerCase().includes(q.toLowerCase()) ||
          QuantaDOMOperator.matchTokenSet(q, txt).matched
        ) {
          return c;
        }
      }
    }
    return cards[0];
  }

  /**
   * Xác định dòng bạn bè/nhóm trong Sidebar Q-Group (KHÔNG BAO GIỜ chạm TopHeader)
   */
  public static findQGroupConversationItem(opts: TreeExecOptions): HTMLElement | null {
    const sidebar =
      document.querySelector<HTMLElement>('[data-testid="qgroup-sidebar"]') ||
      document.querySelector<HTMLElement>('main');
    if (!sidebar) return null;

    if (opts.targetGroupId) {
      const exact = sidebar.querySelector<HTMLElement>(
        `[data-conversation-item="true"][data-group-id="${opts.targetGroupId}"]`
      );
      if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
    }

    const items = Array.from(
      sidebar.querySelectorAll<HTMLElement>('[data-conversation-item="true"]')
    ).filter((el) => QuantaDOMOperator.isVisible(el));

    if (opts.targetPartnerEmail) {
      const wantedEmail = opts.targetPartnerEmail.trim().toLowerCase();
      const byEmail = items.find(
        (el) => (el.getAttribute('data-partner-email') || '').trim().toLowerCase() === wantedEmail
      );
      if (byEmail) return byEmail;
    }

    if (!opts.targetGroupName) return null;
    const query = opts.targetGroupName.trim();
    if (/^(?:bạn\s*(?:bè)?\s*(?:gần\s*nhất|đầu\s*tiên|mới\s*nhất)|người\s*(?:nhắn\s*)?gần\s*nhất|nearest(?:\s*friend)?)$/i.test(query)) {
      const firstDm = items.find((el) => Boolean((el.getAttribute('data-partner-email') || '').trim()));
      return firstDm || items[0] || null;
    }

    let best: HTMLElement | null = null;
    let bestScore = -1;
    for (const item of items) {
      const nameText = (item.innerText || '').trim();
      if (!nameText) continue;
      if (QuantaDOMOperator.normalizeStr(nameText) === QuantaDOMOperator.normalizeStr(query)) {
        return item;
      }
      const res = QuantaDOMOperator.matchTokenSet(query, nameText);
      if (res.matched && res.score > bestScore) {
        bestScore = res.score;
        best = item;
      }
    }
    return best;
  }

  /**
   * Đảm bảo các Cửa cha của phần tử đích đã được mở sẵn theo đúng Cây Địa Chỉ
   */
  public static async ensureZoneOpen(
    zoneId: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; scopeRoot?: HTMLElement | null; error?: string }> {
    const chain = this.resolveZoneChain(zoneId);
    if (chain.length === 0) return { ok: true, scopeRoot: null };

    // 0. Nếu đích là một Modal (overlay toàn trang) và nó ĐANG MỞ sẵn trên màn hình,
    // trả về ngay container của Modal (không tự động bấm mở lại các dropdown cha đã tự đóng khi mở Modal).
    const leafStep = chain[chain.length - 1];
    const isLeafModal = leafStep.id.endsWith('_modal') || leafStep.id.endsWith('.modal');
    if (isLeafModal && leafStep.def.openCheckSelector) {
      const { element: openModalCheck } = await QuantaNetworkMonitor.waitForCondition(
        () => {
          const el = document.querySelector<HTMLElement>(leafStep.def.openCheckSelector);
          return el && QuantaDOMOperator.isVisible(el) ? el : null;
        },
        { timeoutMs: 250, label: leafStep.def.label }
      );
      if (openModalCheck) {
        const modalContainer = leafStep.def.containerSelector
          ? document.querySelector<HTMLElement>(leafStep.def.containerSelector)
          : openModalCheck;
        return {
          ok: true,
          scopeRoot: modalContainer && QuantaDOMOperator.isVisible(modalContainer) ? modalContainer : openModalCheck,
        };
      }
    }

    // 1. Chuyển màn hình nếu zone gốc yêu cầu screen cụ thể
    const targetScreen = leafStep.def.screen;
    if (targetScreen && targetScreen !== '*') {
      const rootDef = chain[0].def;
      const alreadyOnScreen = !!document.querySelector(rootDef.openCheckSelector);
      if (!alreadyOnScreen) {
        await quantaUIDispatcher.dispatch({
          type: 'NAVIGATE_SCREEN',
          payload: { screen: targetScreen },
        });
        const { element: mounted, reason } = await QuantaNetworkMonitor.waitForCondition(
          () => {
            const el = document.querySelector<HTMLElement>(rootDef.openCheckSelector);
            return el && QuantaDOMOperator.isVisible(el) ? el : null;
          },
          { timeoutMs: 8000, label: rootDef.label, onStatus: opts.onStatus }
        );
        if (!mounted) {
          return { ok: false, error: reason || `Không thể mở màn hình ${targetScreen}.` };
        }
      }
    }

    let currentScope: HTMLElement | null = null;

    // 2. Đi xuôi từng cửa trong cây
    for (const step of chain) {
      if (step.id === 'forum.post_card') {
        const { element: card, reason } = await QuantaNetworkMonitor.waitForCondition(
          () => this.findForumPostCard(opts),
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
          // Chuẩn bị sidebar Q-Group (mở lại sidebar trên mobile, về tab Tất cả, xóa tìm kiếm cũ, mở danh sách thu gọn nếu cần)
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

          let immediateMatch = this.findQGroupConversationItem(opts);
          if (!immediateMatch) {
            for (const toggleId of ['qgroup-sidebar-toggle-channels-btn', 'qgroup-sidebar-toggle-dms-btn']) {
              const toggleBtn = document.querySelector<HTMLElement>(`[data-testid="${toggleId}"]`);
              const countAttr = toggleBtn?.getAttribute('aria-expanded');
              if (toggleBtn && QuantaDOMOperator.isVisible(toggleBtn) && countAttr === 'false') {
                await QuantaDOMOperator.click(toggleBtn, { highlightFirst: false });
              }
            }
          }

          const { element: rowEl, reason } = await QuantaNetworkMonitor.waitForCondition(
            () => immediateMatch || this.findQGroupConversationItem(opts),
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
          await QuantaDOMOperator.click(rowEl, { label: targetTitle || clickedEmail || 'Mở hội thoại' });

          const { element: hdr, reason: hdrReason } = await QuantaNetworkMonitor.waitForCondition(
            () => {
              const hdrBox = document.querySelector<HTMLElement>('[data-testid="qgroup-chat-header"]');
              const menuEl = document.querySelector<HTMLElement>('[data-testid="chat-header-menu"]');
              if (!hdrBox || !QuantaDOMOperator.isVisible(hdrBox) || !menuEl || !QuantaDOMOperator.isVisible(menuEl)) {
                return null;
              }
              const curId = (hdrBox.getAttribute('data-group-id') || '').trim();
              const curEmail = (hdrBox.getAttribute('data-partner-email') || '').trim().toLowerCase();
              if (clickedGroupId && curId && curId !== clickedGroupId) return null;
              if (clickedEmail && curEmail && curEmail !== clickedEmail) return null;
              return menuEl;
            },
            { timeoutMs: 5000, label: 'thanh tiêu đề chat đúng người nhận', onStatus: opts.onStatus }
          );
          if (!hdr) {
            return { ok: false, error: hdrReason || 'Chưa tải được thanh tiêu đề hội thoại Q-Group mục tiêu.' };
          }
        }
        continue;
      }

      const isModalStep = step.id.endsWith('_modal') || step.id.endsWith('.modal');
      if (step.def.openTriggerId) {
        // Modal portal luôn kiểm tra ở document level; dropdown/khung con kiểm tra trong currentScope
        const checkRoot: ParentNode = isModalStep ? document : (currentScope || document);
        const alreadyOpenEl = checkRoot.querySelector<HTMLElement>(step.def.openCheckSelector);
        if (!alreadyOpenEl || !QuantaDOMOperator.isVisible(alreadyOpenEl)) {
          const triggerDef = ELEMENTS[step.def.openTriggerId];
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
              () => {
                const el = checkRoot.querySelector<HTMLElement>(step.def.openCheckSelector);
                return el && QuantaDOMOperator.isVisible(el) ? el : null;
              },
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
          currentScope = container;
        }
      }
    }

    return { ok: true, scopeRoot: currentScope };
  }

  /**
   * Phương án nhẹ (0 token ảnh): Gom tóm tắt ngắn gọn tình trạng hiện trường trên giao diện khi không tìm thấy phần tử
   */
  public static collectVisibleContextSummary(): string {
    if (typeof document === 'undefined') return '';
    try {
      const maint = document.querySelector<HTMLElement>('[data-testid^="maintenance-"]');
      if (maint && QuantaDOMOperator.isVisible(maint)) {
        const maintText = (maint.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 140);
        if (maintText) return `Phát hiện thông báo bảo trì trên màn hình: "${maintText}".`;
      }
      const headings = Array.from(document.querySelectorAll<HTMLElement>('main h1, main h2, [role="dialog"] h2, [role="dialog"] h3'))
        .filter((el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el))
        .map((el) => (el.innerText || '').replace(/\s+/g, ' ').trim())
        .filter(Boolean)
        .slice(0, 4);
      const btns = Array.from(document.querySelectorAll<HTMLElement>('main button, [role="dialog"] button'))
        .filter((el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el))
        .map((el) => (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim())
        .filter((t) => t.length >= 2 && t.length <= 35)
        .slice(0, 8);
      const parts: string[] = [];
      if (headings.length > 0) parts.push(`Tiêu đề hiển thị: [${headings.join(' | ')}]`);
      if (btns.length > 0) parts.push(`Nút đang thấy: [${btns.join(', ')}]`);
      return parts.join('; ');
    } catch {
      return '';
    }
  }

  /**
   * Tìm và bấm trực tiếp 1 phần tử đã đăng ký trong File Địa Chỉ
   */
  public static async clickAddress(
    elementId: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; error?: string }> {
    const def = ELEMENTS[elementId];
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return el && QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element) {
      const ctxInfo = this.collectVisibleContextSummary();
      return { ok: false, error: `${reason || `Không tìm thấy "${def.label}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
    }

    if (QuantaDOMOperator.isElementDisabled(element)) {
      await QuantaNetworkMonitor.waitForCondition(
        () => (!QuantaDOMOperator.isElementDisabled(element) ? element : null),
        { timeoutMs: 900, label: `${def.label} (mở khóa)` }
      );
      if (QuantaDOMOperator.isElementDisabled(element)) {
        return { ok: false, error: `Nút "${def.label}" hiện đang bị khóa (disabled), chưa thể bấm.` };
      }
    }

    const clicked = await QuantaDOMOperator.click(element, { label: def.label });
    return clicked ? { ok: true } : { ok: false, error: `Không thể bấm "${def.label}".` };
  }

  /**
   * Tìm và nhập chữ vào ô input/textarea đã đăng ký trong File Địa Chỉ (hỗ trợ replace hoặc append)
   */
  public static async typeAddress(
    elementId: string,
    text: string,
    opts: TreeExecOptions & { mode?: 'replace' | 'append' } = {}
  ): Promise<{ ok: boolean; error?: string }> {
    const def = ELEMENTS[elementId];
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return el && QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element || !(element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement)) {
      const ctxInfo = this.collectVisibleContextSummary();
      return { ok: false, error: `${reason || `Không tìm thấy ô nhập "${def.label}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
    }

    if (QuantaDOMOperator.isElementDisabled(element) || element.readOnly) {
      return { ok: false, error: `Ô nhập "${def.label}" hiện đang bị khóa (disabled/readOnly).` };
    }

    const mode = opts.mode || def.inputMode || 'replace';
    await QuantaDOMOperator.humanType(element, text, { mode });
    return { ok: true };
  }

  /**
   * Đặt giá trị cho các điều khiển không thuần gõ chữ: <select>, <input type="range">, <input type="number">, <input type="checkbox">.
   */
  public static async setAddressValue(
    elementId: string,
    value: string | number | boolean,
    opts: TreeExecOptions & { checked?: boolean } = {}
  ): Promise<{ ok: boolean; error?: string }> {
    const def = ELEMENTS[elementId];
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return el && QuantaDOMOperator.isVisible(el) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element) {
      return { ok: false, error: reason || `Không tìm thấy "${def.label}".` };
    }

    element.scrollIntoView({ behavior: 'smooth', block: 'center' });

    if (element.tagName === 'SELECT') {
      const selectEl = element as HTMLSelectElement;
      const rawVal = String(value ?? '').trim();
      const options = Array.from(selectEl.options);
      let matched = options.find((o) => o.value === rawVal || o.text.trim() === rawVal);
      if (!matched && rawVal) {
        let bestScore = -1;
        for (const opt of options) {
          const res = QuantaDOMOperator.matchTokenSet(rawVal, opt.text || opt.value);
          if (res.matched && res.score > bestScore) {
            bestScore = res.score;
            matched = opt;
          }
        }
        if (!matched) {
          const normRaw = QuantaDOMOperator.normalizeStr(rawVal);
          matched = options.find((o) => QuantaDOMOperator.normalizeStr(o.text).includes(normRaw));
        }
      }
      if (!matched) {
        return { ok: false, error: `Không tìm thấy tùy chọn "${rawVal}" trong "${def.label}".` };
      }
      const nativeSelectSetter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set;
      if (nativeSelectSetter) {
        nativeSelectSetter.call(selectEl, matched.value);
      } else {
        selectEl.value = matched.value;
      }
      selectEl.dispatchEvent(new Event('input', { bubbles: true }));
      selectEl.dispatchEvent(new Event('change', { bubbles: true }));
      return { ok: true };
    }

    if (element.tagName === 'INPUT') {
      const inputEl = element as HTMLInputElement;
      const inputType = (inputEl.type || '').toLowerCase();
      if (inputType === 'checkbox' || inputType === 'radio') {
        const desired =
          typeof opts.checked === 'boolean'
            ? opts.checked
            : typeof value === 'boolean'
              ? value
              : !/^(false|0|no|off|tat)$/i.test(String(value ?? '').trim());
        if (inputEl.checked !== desired) {
          await QuantaDOMOperator.click(inputEl);
          if (inputEl.checked !== desired) {
            const nativeCheckedSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'checked')?.set;
            if (nativeCheckedSetter) {
              nativeCheckedSetter.call(inputEl, desired);
            } else {
              inputEl.checked = desired;
            }
            inputEl.dispatchEvent(new Event('change', { bubbles: true }));
          }
        }
        return { ok: true };
      }

      if (inputType === 'range' || inputType === 'number') {
        const nativeInputSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
        if (nativeInputSetter) {
          nativeInputSetter.call(inputEl, String(value ?? ''));
        } else {
          inputEl.value = String(value ?? '');
        }
        inputEl.dispatchEvent(new Event('input', { bubbles: true }));
        inputEl.dispatchEvent(new Event('change', { bubbles: true }));
        return { ok: true };
      }
    }

    if (element.tagName === 'INPUT' || element.tagName === 'TEXTAREA') {
      await QuantaDOMOperator.humanType(
        element as HTMLInputElement | HTMLTextAreaElement,
        String(value ?? ''),
        { mode: 'replace' }
      );
      return { ok: true };
    }
    return { ok: false, error: `Phần tử "${def.label}" không hỗ trợ nhập giá trị.` };
  }

  /**
   * Chọn 1 thực thể động theo ID (`data-doc-id`, `data-exam-id`, `data-group-id`, `data-post-id`, `data-question-id`)
   * hoặc khớp mờ theo văn bản hiển thị.
   */
  public static async selectDynamicItem(
    targetOrId: string,
    matchQuery: string,
    opts: TreeExecOptions = {}
  ): Promise<{ ok: boolean; error?: string }> {
    const def = targetOrId ? ELEMENTS[targetOrId] : undefined;
    let searchRoot: ParentNode = document;
    if (def) {
      const zoneRes = await this.ensureZoneOpen(def.zone, opts);
      if (!zoneRes.ok) return { ok: false, error: zoneRes.error };
      if (zoneRes.scopeRoot) searchRoot = zoneRes.scopeRoot;
    }

    const kindMap: Record<string, string> = {
      doc: '[data-doc-id]',
      document: '[data-doc-id]',
      textbook: '[data-doc-id]',
      exam: '[data-exam-id]',
      bank: '[data-exam-id]',
      group: '[data-group-id]',
      qgroup: '[data-group-id]',
      post: '[data-post-id]',
      forum: '[data-post-id]',
      question: '[data-question-id]',
    };
    const key = (targetOrId || '').trim().toLowerCase();
    const selector =
      def?.selector ||
      kindMap[key] ||
      (/^[.#[]/.test(targetOrId.trim()) ? targetOrId.trim() : '[data-doc-id], [data-exam-id], [data-group-id], [data-post-id], [data-question-id]');

    const query = (matchQuery || '').trim();
    const findMatchedItem = (): HTMLElement | null => {
      const candidates = Array.from(searchRoot.querySelectorAll<HTMLElement>(selector));
      const fallbackCandidates =
        candidates.length > 0 ? candidates : Array.from(document.querySelectorAll<HTMLElement>(selector));
      const visible = fallbackCandidates.filter(
        (el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el)
      );
      if (visible.length === 0) return null;
      if (!query) return visible[0];

      const exactIdMatch = visible.find((el) =>
        ['data-doc-id', 'data-exam-id', 'data-group-id', 'data-post-id', 'data-question-id', 'data-partner-email', 'data-testid'].some(
          (attr) => el.getAttribute(attr) === query
        )
      );
      if (exactIdMatch) return exactIdMatch;

      let bestEl: HTMLElement | null = null;
      let bestScore = -1;
      for (const el of visible) {
        const text = el.innerText || el.textContent || el.getAttribute('aria-label') || '';
        const res = QuantaDOMOperator.matchTokenSet(query, text);
        if (res.matched && res.score > bestScore) {
          bestScore = res.score;
          bestEl = el;
        }
      }
      if (bestEl) return bestEl;

      const normQuery = QuantaDOMOperator.normalizeStr(query);
      return visible.find((el) => QuantaDOMOperator.normalizeStr(el.innerText || el.textContent || '').includes(normQuery)) || null;
    };

    let matchedNow = findMatchedItem();
    // Nếu chưa thấy ngay (có thể nằm ở trang 2 hoặc bị lọc/cuộn), thử lọc qua ô tìm kiếm trên màn hình
    if (!matchedNow && query) {
      const searchInput = Array.from(
        document.querySelectorAll<HTMLInputElement>(
          '[data-testid*="search-input"], input[type="search"], input[placeholder*="Tìm kiếm" i], input[placeholder*="Tìm " i]'
        )
      ).find((inp) => QuantaDOMOperator.isVisible(inp) && !QuantaDOMOperator.isInsideCopilotUI(inp) && !inp.disabled);
      if (searchInput) {
        await QuantaDOMOperator.humanType(searchInput, query, { mode: 'replace' });
        await new Promise((r) => setTimeout(r, 250));
        matchedNow = findMatchedItem();
      }
    }

    const { element, reason } = matchedNow
      ? { element: matchedNow, reason: undefined }
      : await QuantaNetworkMonitor.waitForCondition(findMatchedItem, {
          timeoutMs: 4500,
          label: def?.label || query || 'Mục dữ liệu',
          onStatus: opts.onStatus,
        });

    if (!element) {
      const ctxInfo = this.collectVisibleContextSummary();
      return {
        ok: false,
        error: `${reason || `Không tìm thấy mục "${query || targetOrId}".`}${ctxInfo ? ` (${ctxInfo})` : ''}`,
      };
    }

    element.scrollIntoView({ behavior: 'smooth', block: 'center' });
    await QuantaDOMOperator.click(element, { label: query || def?.label || 'Chọn mục' });
    return { ok: true };
  }

  /**
   * Chờ màn hình, zone, selector hoặc văn bản xuất hiện (hỗ trợ chuỗi hành động bất đồng bộ như AI sinh đề).
   */
  public static async waitForTarget(opts: {
    waitScreen?: string;
    waitZone?: string;
    selector?: string;
    text?: string;
    timeoutMs?: number;
    stallTimeoutMs?: number;
    onStatus?: TreeExecOptions['onStatus'];
  }): Promise<{ ok: boolean; error?: string; incidentTriggered?: boolean }> {
    const rawTimeout = Number(opts.timeoutMs);
    // 0 = chạy thoải mái chừng nào hệ thống/DOM còn tiến triển; chỉ dừng nếu lỗi hoặc đứng hình thực sự
    const timeoutMs = Number.isFinite(rawTimeout) && rawTimeout > 0 ? Math.max(1000, rawTimeout) : 0;
    const waitLabel = opts.text || opts.selector || opts.waitZone || opts.waitScreen || 'Trạng thái giao diện';
    const initialScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
    const { element, reason, incidentTriggered } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        if (opts.waitScreen) {
          const snapScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
          const domScreen = document.querySelector(`[data-screen="${opts.waitScreen}"]`);
          if (snapScreen !== opts.waitScreen && !domScreen) return null;
        }
        if (opts.waitZone) {
          const z = ZONES[opts.waitZone];
          const zSelector = z?.openCheckSelector || z?.containerSelector;
          if (!zSelector) return null;
          const zEl = document.querySelector<HTMLElement>(zSelector);
          if (!zEl || !QuantaDOMOperator.isVisible(zEl)) return null;
        }
        if (opts.selector) {
          const resolvedSel = ELEMENTS[opts.selector]?.selector || opts.selector;
          const selEl = document.querySelector<HTMLElement>(resolvedSel);
          if (!selEl || !QuantaDOMOperator.isVisible(selEl)) return null;
        }
        if (opts.text) {
          const bodyText = QuantaDOMOperator.normalizeStr(document.body?.innerText || document.body?.textContent || '');
          if (!bodyText.includes(QuantaDOMOperator.normalizeStr(opts.text))) return null;
        }
        return document.body || document.documentElement;
      },
      {
        timeoutMs,
        stallTimeoutMs: opts.stallTimeoutMs ?? 90000,
        abortOnIncident: true,
        shouldAbort: () => {
          if (!opts.waitScreen || !initialScreen) return null;
          const curScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
          if (curScreen && curScreen !== initialScreen && curScreen !== opts.waitScreen) {
            return `__USER_LEFT_SCREEN__:Đã dừng chờ "${waitLabel}" vì màn hình đã chuyển sang "${curScreen}".`;
          }
          return null;
        },
        label: waitLabel,
        onStatus: opts.onStatus,
      }
    );

    if (!element) {
      return {
        ok: false,
        error: reason || `Hết thời gian chờ "${waitLabel}".`,
        incidentTriggered,
      };
    }
    return { ok: true };
  }
}
