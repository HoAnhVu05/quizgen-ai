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

    if (!opts.targetGroupName) return null;
    const query = opts.targetGroupName.trim();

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
      const openModalCheck = document.querySelector<HTMLElement>(leafStep.def.openCheckSelector);
      if (openModalCheck && QuantaDOMOperator.isVisible(openModalCheck)) {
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
        const headerTitleEl = document.querySelector<HTMLElement>('[data-testid="chat-header-title"], h3.text-sm');
        const alreadyInTarget = Boolean(
          headerTitleEl &&
            QuantaDOMOperator.isVisible(headerTitleEl) &&
            (!targetTitle ||
              QuantaDOMOperator.matchTokenSet(targetTitle, headerTitleEl.innerText || '').matched)
        );
        if (!alreadyInTarget) {
          const { element: rowEl, reason } = await QuantaNetworkMonitor.waitForCondition(
            () => this.findQGroupConversationItem(opts),
            { timeoutMs: 8000, label: targetTitle || 'hội thoại Q-Group', onStatus: opts.onStatus }
          );
          if (!rowEl) {
            return { ok: false, error: reason || `Không tìm thấy hội thoại "${targetTitle}" trong Q-Group.` };
          }
          await QuantaDOMOperator.click(rowEl);
          const { element: hdr, reason: hdrReason } = await QuantaNetworkMonitor.waitForCondition(
            () => {
              const el = document.querySelector<HTMLElement>('[data-testid="chat-header-menu"]');
              return el && QuantaDOMOperator.isVisible(el) ? el : null;
            },
            { timeoutMs: 5000, label: 'thanh tiêu đề chat', onStatus: opts.onStatus }
          );
          if (!hdr) {
            return { ok: false, error: hdrReason || 'Chưa tải được thanh tiêu đề hội thoại Q-Group.' };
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
        return el && QuantaDOMOperator.isVisible(el) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element) {
      return { ok: false, error: reason || `Không tìm thấy "${def.label}".` };
    }

    await QuantaDOMOperator.click(element);
    return { ok: true };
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
        return el && QuantaDOMOperator.isVisible(el) ? el : null;
      },
      { timeoutMs: 5000, label: def.label, onStatus: opts.onStatus }
    );

    if (!element || !(element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement)) {
      return { ok: false, error: reason || `Không tìm thấy ô nhập "${def.label}".` };
    }

    const mode = opts.mode || def.inputMode || 'replace';
    await QuantaDOMOperator.humanType(element, text, { mode });
    return { ok: true };
  }
}
