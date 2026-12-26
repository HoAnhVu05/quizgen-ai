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

let ZONES: Record<string, ZoneDef> = {};
let ELEMENTS: Record<string, ElementDef> = {};
let mapLoaded = false;
let mapLoadPromise: Promise<void> | null = null;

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
  private static async ensureMapLoaded(): Promise<void> {
    if (mapLoaded) return;
    if (!mapLoadPromise) {
      mapLoadPromise = import('../config/quantaUIAddressMap.json')
        .then((mod) => {
          const raw = ((mod as any)?.default ?? mod ?? {}) as {
            zones?: Record<string, ZoneDef>;
            elements?: Record<string, ElementDef>;
          };
          ZONES = raw.zones || {};
          ELEMENTS = raw.elements || {};
          mapLoaded = true;
        })
        .catch((err) => {
          mapLoadPromise = null;
          throw err;
        });
    }
    return mapLoadPromise;
  }

  public static async preloadMap(): Promise<void> {
    return this.ensureMapLoaded();
  }

  public static isMapLoaded(): boolean {
    return mapLoaded;
  }

  public static async getElementDefAsync(id: string): Promise<ElementDef | null> {
    await this.ensureMapLoaded();
    return this.getElementDef(id);
  }

  public static getElementDef(id: string): ElementDef | null {
    if (!id) return null;
    if (ELEMENTS[id]) return ELEMENTS[id];
    const safeId = id.replace(/["\\]/g, '\\$&');
    let bestDef: ElementDef | null = null;
    let bestLen = -1;
    const prefixRe = /data-testid\^="([^"]+)"/g;
    for (const def of Object.values(ELEMENTS)) {
      if (!def?.selector) continue;
      prefixRe.lastIndex = 0;
      let m: RegExpExecArray | null;
      while ((m = prefixRe.exec(def.selector)) !== null) {
        const px = m[1];
        if (px && id.startsWith(px) && px.length > bestLen) {
          bestLen = px.length;
          bestDef = { ...def, selector: `[data-testid="${safeId}"]` };
        }
      }
    }
    return bestDef;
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
      sidebar.querySelectorAll<HTMLElement>('[data-conversation-item="true"], [data-testid="qgroup-sidebar-study-item-btn"]')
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
    await this.ensureMapLoaded();
    const chain = this.resolveZoneChain(zoneId);
    if (chain.length === 0) return { ok: true, scopeRoot: null };

    // 0. Nếu đích hoặc một Modal/Drawer/Overlay tổ tiên ĐANG MỞ sẵn trên màn hình
    // (và không yêu cầu chuyển sang phòng Q-Group khác với phòng đang mở), bắt đầu từ overlay sâu nhất đang mở
    // để không bấm ngược lại các dropdown cha đã tự đóng (vd `qgroup.header_menu` sau khi mở `study_settings_modal`).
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

    // 1. Chuyển màn hình nếu zone gốc yêu cầu screen cụ thể (chỉ khi chưa đứng trong overlay đang mở)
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

    // 2. Đi xuôi từng cửa trong cây
    for (let i = startIndex; i < chain.length; i += 1) {
      const step = chain[i];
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
        // Modal/Drawer portal luôn kiểm tra ở document level; dropdown/khung con ưu tiên currentScope rồi fallback document
        const checkRoot: ParentNode = isModalStep ? document : (currentScope || document);
        const queryCheckEl = (): HTMLElement | null =>
          findVisibleSelector(checkRoot, step.def.openCheckSelector) ||
          findVisibleSelector(document, step.def.openCheckSelector);
        const alreadyOpenEl = queryCheckEl();
        if (!alreadyOpenEl) {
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
   * Trích xuất lý do thật hiển thị ngay trên phần tử DOM bị khóa (`title`, `aria-label`, `aria-describedby`, `data-disabled-reason`).
   */
  private static extractDomDisabledReason(element: HTMLElement): string {
    try {
      const ownText = (element.innerText || element.textContent || '').replace(/\s+/g, ' ').trim();
      const candidates: string[] = [];
      const attrReason = element.getAttribute('data-disabled-reason');
      if (attrReason) candidates.push(attrReason);
      const title = element.getAttribute('title');
      if (title) candidates.push(title);
      const ariaLabel = element.getAttribute('aria-label');
      if (ariaLabel) candidates.push(ariaLabel);
      const describedBy = element.getAttribute('aria-describedby');
      if (describedBy) {
        for (const id of describedBy.split(/\s+/).filter(Boolean)) {
          const refEl = document.getElementById(id);
          if (refEl?.textContent) candidates.push(refEl.textContent);
        }
      }
      for (const raw of candidates) {
        const clean = raw.replace(/\s+/g, ' ').trim();
        if (clean && clean !== ownText) {
          return clean;
        }
      }
      return '';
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
  ): Promise<{ ok: boolean; error?: string; popupBlocked?: boolean; href?: string }> {
    await this.ensureMapLoaded();
    const def = this.getElementDef(elementId);
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const allowInsideCopilot = Boolean(
      def.zone.startsWith('copilot.') ||
        /^(?:quanta-copilot|copilot-|markdown-|maintenance-copilot-)/i.test(elementId)
    );
    const resolveClickableTarget = (rawEl: HTMLElement | null): HTMLElement | null => {
      if (!rawEl || (!allowInsideCopilot && QuantaDOMOperator.isInsideCopilotUI(rawEl))) return null;
      if (QuantaDOMOperator.isVisible(rawEl)) return rawEl;
      if (rawEl instanceof HTMLInputElement && rawEl.type === 'file') {
        const wrapping = rawEl.closest('label');
        if (wrapping && QuantaDOMOperator.isVisible(wrapping) && (allowInsideCopilot || !QuantaDOMOperator.isInsideCopilotUI(wrapping))) {
          return wrapping;
        }
        if (rawEl.id) {
          const linked = document.querySelector<HTMLElement>(`label[for="${CSS.escape(rawEl.id)}"]`);
          if (linked && QuantaDOMOperator.isVisible(linked) && (allowInsideCopilot || !QuantaDOMOperator.isInsideCopilotUI(linked))) {
            return linked;
          }
        }
      }
      return null;
    };

    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const rawEl =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return resolveClickableTarget(rawEl);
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
        const domReason = this.extractDomDisabledReason(element);
        return {
          ok: false,
          error: `Nút "${def.label}" hiện đang bị khóa (disabled), chưa thể bấm.${domReason ? ` Lý do trên DOM: "${domReason}".` : ''}`,
        };
      }
    }

    // Với link ngoài target="_blank", mở ngay bằng window.open (không chờ highlight 950ms làm lố giới hạn 5s của Chrome)
    if (element instanceof HTMLAnchorElement && element.href && element.target === '_blank') {
      if (QuantaDOMOperator.isVisualMode()) {
        void QuantaDOMOperator.highlight(element, 550, def.label);
      } else {
        element.scrollIntoView({ behavior: 'auto', block: 'center', inline: 'nearest' });
      }
      const opened = typeof window !== 'undefined' ? window.open(element.href, '_blank', 'noopener,noreferrer') : null;
      if (!opened || opened.closed) {
        return {
          ok: false,
          popupBlocked: true,
          href: element.href,
          error: `Trình duyệt đã chặn tự động mở tab ngoài cho "${def.label}".`,
        };
      }
      return { ok: true, href: element.href };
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
    await this.ensureMapLoaded();
    const def = this.getElementDef(elementId);
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const allowInsideCopilot = Boolean(
      def.zone.startsWith('copilot.') ||
        /^(?:quanta-copilot|copilot-|markdown-|maintenance-copilot-)/i.test(elementId)
    );
    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return el && QuantaDOMOperator.isVisible(el) && (allowInsideCopilot || !QuantaDOMOperator.isInsideCopilotUI(el)) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element || !(element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement)) {
      const ctxInfo = this.collectVisibleContextSummary();
      return { ok: false, error: `${reason || `Không tìm thấy ô nhập "${def.label}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
    }

    if (QuantaDOMOperator.isElementDisabled(element) || element.readOnly) {
      const domReason = this.extractDomDisabledReason(element);
      return {
        ok: false,
        error: `Ô nhập "${def.label}" hiện đang bị khóa (disabled/readOnly).${domReason ? ` Lý do trên DOM: "${domReason}".` : ''}`,
      };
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
    await this.ensureMapLoaded();
    const def = this.getElementDef(elementId);
    if (!def) {
      return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
    }

    const zoneRes = await this.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };

    const allowInsideCopilot = Boolean(
      def.zone.startsWith('copilot.') ||
        /^(?:quanta-copilot|copilot-|markdown-|maintenance-copilot-)/i.test(elementId)
    );
    const searchRoot: ParentNode = zoneRes.scopeRoot || document;
    const { element, reason } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        const el =
          searchRoot.querySelector<HTMLElement>(def.selector) ||
          document.querySelector<HTMLElement>(def.selector);
        return el && QuantaDOMOperator.isVisible(el) && (allowInsideCopilot || !QuantaDOMOperator.isInsideCopilotUI(el)) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element) {
      return { ok: false, error: reason || `Không tìm thấy "${def.label}".` };
    }

    if (QuantaDOMOperator.isElementDisabled(element)) {
      const domReason = this.extractDomDisabledReason(element);
      return {
        ok: false,
        error: `Điều khiển "${def.label}" hiện đang bị khóa (disabled).${domReason ? ` Lý do trên DOM: "${domReason}".` : ''}`,
      };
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

      if (inputType === 'range' || inputType === 'number' || inputType === 'date' || inputType === 'time' || inputType === 'datetime-local' || inputType === 'color') {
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
    await this.ensureMapLoaded();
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
    // Chờ danh sách bất đồng bộ hydrate trước khi thử gõ lọc vào ô tìm kiếm (tránh gõ nhầm khi màn vừa chuyển)
    if (!matchedNow) {
      const hydrated = await QuantaNetworkMonitor.waitForCondition(findMatchedItem, {
        timeoutMs: 2500,
        label: def?.label || query || 'Mục dữ liệu',
        onStatus: opts.onStatus,
      });
      matchedNow = hydrated.element || null;
    }

    // Không gõ mã định danh nội bộ (qg-..., dm-..., sgrp-..., tb-..., post-..., exam-...) vào ô tìm kiếm người dùng
    const isRawInternalId = /^(?:qg|dm|sgrp|sg|tb|doc|post|exam|q)-[a-z0-9_-]+$/i.test(query);

    // Nếu chưa thấy ngay (có thể nằm ở trang 2 hoặc bị lọc/cuộn), thử lọc/xóa lọc qua ô tìm kiếm trên màn hình
    if (!matchedNow && query) {
      const searchInput = Array.from(
        document.querySelectorAll<HTMLInputElement>(
          '[data-testid*="search-input"], input[type="search"], input[placeholder*="Tìm kiếm" i], input[placeholder*="Tìm " i]'
        )
      ).find((inp) => QuantaDOMOperator.isVisible(inp) && !QuantaDOMOperator.isInsideCopilotUI(inp) && !inp.disabled);
      if (searchInput) {
        if (isRawInternalId) {
          if (searchInput.value.trim()) {
            await QuantaDOMOperator.humanType(searchInput, '', { mode: 'replace' });
            await new Promise((r) => setTimeout(r, 250));
            matchedNow = findMatchedItem();
          }
        } else {
          await QuantaDOMOperator.humanType(searchInput, query, { mode: 'replace' });
          await new Promise((r) => setTimeout(r, 250));
          matchedNow = findMatchedItem();
        }
      }
    }

    const { element, reason } = matchedNow
      ? { element: matchedNow, reason: undefined }
      : await QuantaNetworkMonitor.waitForCondition(findMatchedItem, {
          timeoutMs: 2000,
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
    await this.ensureMapLoaded();
    const rawTimeout = Number(opts.timeoutMs);
    // 0 = chạy thoải mái chừng nào hệ thống/DOM còn tiến triển; chỉ dừng nếu lỗi hoặc đứng hình thực sự
    const timeoutMs = Number.isFinite(rawTimeout) && rawTimeout > 0 ? Math.max(1000, rawTimeout) : 0;
    const waitLabel = opts.text || opts.selector || opts.waitZone || opts.waitScreen || 'Trạng thái giao diện';
    const initialScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
    const waitStartedAt = Date.now();
    const getStep2State = (): any => {
      const snap = quantaUIDispatcher.getSnapshot();
      return snap?.step2_generate ?? snap?.screens?.step2_generate ?? {};
    };

    const { element, reason, incidentTriggered } = await QuantaNetworkMonitor.waitForCondition(
      () => {
        if (opts.waitScreen === 'review' && Boolean(getStep2State()?.isGenerating)) {
          return null;
        }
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
        maxHardTimeoutMs: opts.waitScreen === 'review' ? 320000 : undefined,
        stallTimeoutMs: opts.stallTimeoutMs ?? 90000,
        abortOnIncident: true,
        isActiveWork: () => opts.waitScreen === 'review' && Boolean(getStep2State()?.isGenerating),
        shouldAbort: () => {
          const snap = quantaUIDispatcher.getSnapshot();
          const curScreen = snap?.global?.currentScreen;
          const step2 = snap?.step2_generate ?? snap?.screens?.step2_generate;
          if (opts.waitScreen === 'review' && initialScreen === 'generate') {
            if (step2?.generationError && !step2?.isGenerating && Date.now() - waitStartedAt > 800) {
              return String(step2.generationError);
            }
            if (curScreen === 'generate' && !step2?.isGenerating && Date.now() - waitStartedAt > 8000) {
              return 'Bước 2 sinh câu hỏi không còn chạy hoặc chưa khởi động được trên giao diện.';
            }
          }
          if (!opts.waitScreen || !initialScreen) return null;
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
