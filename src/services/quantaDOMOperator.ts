/**
 * Quanta Universal DOM Operator - Bàn tay ảo tương tác trực tiếp với DOM
 * 
 * Nguyên lý: Synthetic Interaction & Semantic DOM Query
 * - Cho phép Quanta tìm kiếm và bấm BẤT KỲ nút nào đang hiển thị trên web
 * - Điền dữ liệu vào form (input, textarea) và kích hoạt React state
 * - Tạo hiệu ứng viền sáng (Spotlight) để người dùng thấy con trỏ ảo trước khi click
 */

import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import { isHydratingPreferences, pushUserPreferencesToServer } from '../utils/userPreferencesSync';

// Hàm chuẩn hóa chuỗi tiếng Việt loại bỏ dấu để so khớp linh hoạt
function normalizeStr(s: string): string {
  return (s || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, 'd')
    .replace(/\s+/g, ' ')
    .trim();
}

// Trích xuất các token từ chuỗi đã chuẩn hóa (loại bỏ dấu tiếng Việt, ký tự đặc biệt, chuyển chữ thường)
function getTokens(s: string): string[] {
  return normalizeStr(s)
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .split(/\s+/)
    .filter((t) => t.length > 0);
}

// So khớp tập token (Token-Set Fuzzy Matching)
// Kiểm tra tất cả token trong query có nằm trong token của candidate hay không
// Ví dụ: query "HIệu Hiệu" -> tokens ['hieu'] khớp với candidate "Hiệu Huỳnh Hồ Hiệu" -> tokens ['hieu', 'huynh', 'ho']
function matchTokenSet(query: string, candidate: string): { matched: boolean; score: number } {
  const qTokens = Array.from(new Set(getTokens(query)));
  if (qTokens.length === 0) return { matched: false, score: 0 };
  const cTokens = new Set(getTokens(candidate));
  const allContained = qTokens.every((qt) => cTokens.has(qt));
  if (!allContained) return { matched: false, score: 0 };
  const score = qTokens.length / Math.max(cTokens.size, 1);
  return { matched: true, score };
}

export class QuantaDOMOperator {
  public static normalizeStr(s: string): string {
    return normalizeStr(s);
  }

  public static getTokens(s: string): string[] {
    return getTokens(s);
  }

  public static matchTokenSet(query: string, candidate: string): { matched: boolean; score: number } {
    return matchTokenSet(query, candidate);
  }

  // Mặc định true: Chế độ Quan sát Bàn tay ảo (Visual mode) bật sẵn để hiển thị Spotlight rõ ràng (trừ khi user chủ động tắt).
  private static _isVisualMode =
    typeof window !== 'undefined' ? localStorage.getItem('quanta_visual_mode') !== 'false' : true;

  public static isVisualMode(): boolean {
    return this._isVisualMode;
  }

  public static setVisualMode(enabled: boolean, options?: { fromHydration?: boolean }): void {
    const changed = this._isVisualMode !== enabled;
    this._isVisualMode = enabled;
    if (typeof window !== 'undefined') {
      localStorage.setItem('quanta_visual_mode', enabled ? 'true' : 'false');
      window.dispatchEvent(new CustomEvent('quanta:visual-mode-changed', { detail: { visualMode: enabled } }));
      window.dispatchEvent(new CustomEvent('quanta:turbo-mode-changed', { detail: { turboMode: !enabled } }));
    }
    if (changed && !options?.fromHydration && !isHydratingPreferences()) {
      pushUserPreferencesToServer({ visualMode: enabled });
    }
  }

  // Tương thích ngược với các module gọi isTurboMode / setTurboMode
  public static isTurboMode(): boolean {
    return !this._isVisualMode;
  }

  public static setTurboMode(enabled: boolean): void {
    this.setVisualMode(!enabled);
  }

  /**
   * Kiểm tra phần tử có nằm trong khung chat/HUD của chính Quanta hay không
   */
  public static isInsideCopilotUI(el: HTMLElement | null): boolean {
    if (!el) return false;
    return Boolean(el.closest('[data-quanta-copilot-panel="true"], .quanta-hud-banner, [data-quanta-spotlight-pill="true"]'));
  }

  /**
   * Kiểm tra phần tử có đang bị khóa tương tác (disabled / aria-disabled) hay không
   */
  public static isElementDisabled(el: HTMLElement | null): boolean {
    if (!el) return true;
    if ((el as HTMLButtonElement | HTMLInputElement).disabled) return true;
    const ariaDisabled = el.getAttribute('aria-disabled');
    return ariaDisabled === 'true';
  }

  /**
   * Kiểm tra phần tử có hiển thị và tương tác được hay không (Hỗ trợ cả position: fixed & Modals)
   */
  public static isVisible(el: HTMLElement | null): boolean {
    if (!el || !el.isConnected) return false;
    if (typeof window !== 'undefined' && window.getComputedStyle) {
      const style = window.getComputedStyle(el);
      const isRangeOverlay = el.tagName === 'INPUT' && (el as HTMLInputElement).type === 'range';
      if (style.display === 'none' || style.visibility === 'hidden' || (style.opacity === '0' && !isRangeOverlay)) {
        return false;
      }
    }
    const rect = el.getBoundingClientRect();
    if (rect.width > 0 || rect.height > 0 || el.getClientRects().length > 0) {
      return true;
    }
    return el.offsetParent !== null;
  }

  /**
   * Tính điểm ưu tiên theo vùng giao diện (Modal > Main Workspace > Aside > Header)
   * Đảm bảo các nút chức năng trong Main/Modal thắng tuyệt đối nút trang trí trên TopHeader (như "Hiệu ứng: Bật")
   */
  private static getSpatialZoneScore(el: HTMLElement): number {
    if (el.closest('.fixed.inset-0, [role="dialog"], .modal-dialog, [data-testid="forum-edit-modal"], [data-testid="forum-share-modal"], [data-testid="profile-modal"]')) {
      return 100;
    }
    if (el.closest('[data-testid="qgroup-sidebar"], [data-testid="forum-main-feed"], main')) {
      return 60;
    }
    if (el.closest('aside')) {
      return 25;
    }
    if (el.closest('header')) {
      return 5;
    }
    return 30;
  }

  /**
   * Tìm phần tử tương tác (button, link, input, conversation row) theo CSS selector hoặc xếp hạng ngữ nghĩa có Scope
   */
  public static findInteractiveElement(
    label: string,
    options: { scopeRoot?: ParentNode | null; preferModal?: boolean; allowInsideCopilot?: boolean } = {}
  ): HTMLElement | null {
    if (!label) return null;
    const rawTerms = label.split(',').map((s) => s.trim()).filter(Boolean);
    if (rawTerms.length === 0) return null;

    const searchRoot: ParentNode = options.scopeRoot || document;
    const isCopilotAllowed = Boolean(
      options.allowInsideCopilot ||
        (options.scopeRoot instanceof HTMLElement && this.isInsideCopilotUI(options.scopeRoot)) ||
        /quanta-copilot|copilot-|markdown-/i.test(label)
    );

    // 0. Thử CSS selector trực tiếp theo đúng thứ tự ưu tiên của rawTerms
    for (const term of rawTerms) {
      if (/^[.#\[]/.test(term) || term.includes('[') || term.startsWith('button[') || term.startsWith('div[')) {
        try {
          const allMatches = Array.from(searchRoot.querySelectorAll<HTMLElement>(term)).filter(
            (el) => this.isVisible(el) && (isCopilotAllowed || !this.isInsideCopilotUI(el))
          );
          if (allMatches.length > 0) {
            if (allMatches.length === 1) return allMatches[0];
            // Nếu có nhiều phần tử khớp cùng selector, ưu tiên theo điểm vùng không gian
            allMatches.sort((a, b) => this.getSpatialZoneScore(b) - this.getSpatialZoneScore(a));
            return allMatches[0];
          }
        } catch {}
      }
    }

    const searchTerms = rawTerms
      .filter((t) => !(/^[.#\[]/.test(t) || t.includes('[')))
      .map((s) => normalizeStr(s))
      .filter(Boolean);
    if (searchTerms.length === 0) return null;

    const candidates = Array.from(
      searchRoot.querySelectorAll<HTMLElement>(
        'button, [role="button"], a, input[type="button"], input[type="submit"], [data-action], [data-conversation-item], [data-share-recipient], [data-channel-item], [data-testid], .conversation-item, label'
      )
    );

    let bestEl: HTMLElement | null = null;
    let bestTotalScore = -1;

    for (const el of candidates) {
      if (!this.isVisible(el)) continue;
      // Tuyệt đối không thò tay vào hộp chat Quanta Copilot khi tìm kiếm phần tử trên trang web chính
      if (!isCopilotAllowed && this.isInsideCopilotUI(el)) continue;

      const rawLabel =
        el.innerText ||
        el.getAttribute('aria-label') ||
        el.getAttribute('title') ||
        '';
      const text = normalizeStr(rawLabel);
      const testId = normalizeStr(el.getAttribute('data-testid') || el.getAttribute('data-action') || '');
      if ((!text && !testId) || rawLabel.length > 150) continue;

      let matchScore = 0;
      for (const term of searchTerms) {
        if (text === term || testId === term) {
          matchScore = Math.max(matchScore, 120);
        } else if (term.length >= 2 && testId && testId.includes(term)) {
          matchScore = Math.max(matchScore, 90);
        } else {
          const { matched, score } = matchTokenSet(term, text);
          if (matched) {
            matchScore = Math.max(matchScore, 50 + Math.round(score * 40));
          } else if (term.length >= 2 && text.includes(term)) {
            matchScore = Math.max(matchScore, 15);
          }
        }
      }

      if (matchScore > 0) {
        const zoneScore = options.scopeRoot ? 50 : this.getSpatialZoneScore(el);
        const total = matchScore + zoneScore;
        if (total > bestTotalScore) {
          bestTotalScore = total;
          bestEl = el;
        }
      }
    }

    return bestEl;
  }

  /**
   * Tìm ô nhập liệu (input, textarea) theo nhãn, placeholder, name hoặc id
   */
  public static findInputElement(label: string): HTMLInputElement | HTMLTextAreaElement | null {
    if (!label) return null;
    const searchTerms = label.split(',').map((s) => normalizeStr(s.trim())).filter(Boolean);
    if (searchTerms.length === 0) return null;

    // Check direct ID match first
    for (const term of searchTerms) {
      const cleanId = term.replace(/^[#]/, '');
      const byId = document.getElementById(cleanId);
      if (byId && (byId instanceof HTMLInputElement || byId instanceof HTMLTextAreaElement)) {
        if (this.isVisible(byId) && !this.isInsideCopilotUI(byId)) return byId;
      }
    }

    const inputs = Array.from(
      document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
        'input:not([type="hidden"]):not([type="button"]):not([type="submit"]), textarea'
      )
    );

    for (const el of inputs) {
      if (!this.isVisible(el) || this.isInsideCopilotUI(el)) continue;
      const p = normalizeStr(el.placeholder || el.name || el.id || el.getAttribute('aria-label') || '');
      if (p) {
        for (const term of searchTerms) {
          if (p.includes(term) || term.includes(p)) return el;
        }
      }

      // Kiểm tra label liên kết
      if (el.id) {
        const lbl = document.querySelector(`label[for="${el.id}"]`);
        if (lbl) {
          const lblText = normalizeStr((lbl as HTMLElement).innerText || '');
          for (const term of searchTerms) {
            if (lblText.includes(term)) return el;
          }
        }
      }
    }

    return null;
  }

  /**
   * Chờ phần tử xuất hiện trong DOM (MutationObserver + Network Monitor chống Race Condition & báo lag)
   */
  public static async waitForElement(
    labelOrSelector: string,
    options: {
      timeoutMs?: number;
      preferModal?: boolean;
      scopeRoot?: ParentNode | null;
      onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
    } = {}
  ): Promise<HTMLElement | null> {
    if (!labelOrSelector) return null;
    const timeout = options.timeoutMs ?? 4500;
    const rawTerms = labelOrSelector.split(',').map((s) => s.trim()).filter(Boolean);
    if (rawTerms.length === 0) return null;

    const searchRoot: ParentNode = options.scopeRoot || document;

    const isCopilotAllowed = Boolean(
      (options.scopeRoot instanceof HTMLElement && this.isInsideCopilotUI(options.scopeRoot)) ||
        /quanta-copilot|copilot-|markdown-/i.test(labelOrSelector)
    );

    const resolveOnce = (): HTMLElement | null => {
      for (const term of rawTerms) {
        if (/^[.#\[]/.test(term) || term.includes('[') || term.startsWith('button[') || term.startsWith('div[')) {
          try {
            const matches = Array.from(searchRoot.querySelectorAll<HTMLElement>(term)).filter(
              (el) => this.isVisible(el) && (isCopilotAllowed || !this.isInsideCopilotUI(el))
            );
            if (matches.length > 0) return matches[0];
          } catch {}
        }
      }

      if (options.preferModal !== false && !options.scopeRoot) {
        const modals = Array.from(document.querySelectorAll<HTMLElement>('.fixed.inset-0, [role="dialog"], .modal-dialog'));
        for (const activeModal of modals) {
          if (this.isInsideCopilotUI(activeModal)) continue;
          if (this.isVisible(activeModal)) {
            const modalBtns = Array.from(activeModal.querySelectorAll<HTMLElement>('button, a, [role="button"], input[type="submit"], [data-testid]'));
            const normalizedTerms = rawTerms.map((s) => normalizeStr(s));
            const foundInModal = modalBtns.find((b) => {
              if (!this.isVisible(b) || this.isInsideCopilotUI(b)) return false;
              const t = normalizeStr(b.innerText || b.getAttribute('aria-label') || b.getAttribute('title') || b.getAttribute('data-testid') || '');
              return (
                normalizedTerms.some((term) => t === term || (term.length >= 2 && t.includes(term))) ||
                rawTerms
                  .filter((term) => !/^[.#\[]/.test(term) && !term.includes('['))
                  .some((term) => matchTokenSet(term, t).matched)
              );
            });
            if (foundInModal) return foundInModal;
          }
        }
      }

      const el = this.findInteractiveElement(labelOrSelector, {
        scopeRoot: options.scopeRoot,
        preferModal: options.preferModal,
        allowInsideCopilot: isCopilotAllowed,
      });
      if (el && this.isVisible(el)) return el;
      return null;
    };

    const { element } = await QuantaNetworkMonitor.waitForCondition(resolveOnce, {
      timeoutMs: timeout,
      slowThresholdMs: 2000,
      label: rawTerms[0],
      onStatus: options.onStatus,
    });
    return element;
  }

  private static ensureSpotlightStyles(): void {
    if (typeof document === 'undefined' || document.getElementById('quanta-spotlight-styles')) return;
    const style = document.createElement('style');
    style.id = 'quanta-spotlight-styles';
    style.textContent = `
      @keyframes quantaSpotlightPulse {
        0%, 100% {
          box-shadow: 0 0 0 4px rgba(20, 184, 166, 0.36), 0 0 24px rgba(13, 148, 136, 0.55);
          transform: scale(1);
        }
        50% {
          box-shadow: 0 0 0 9px rgba(20, 184, 166, 0.16), 0 0 36px rgba(45, 212, 191, 0.72);
          transform: scale(1.015);
        }
      }
      @keyframes quantaDotPing {
        0%, 100% { transform: scale(1); opacity: 1; }
        50% { transform: scale(1.45); opacity: 0.7; }
      }
    `;
    document.head.appendChild(style);
  }

  private static async waitForStableRect(el: HTMLElement, maxWaitMs = 360): Promise<DOMRect> {
    let prev = el.getBoundingClientRect();
    const start = Date.now();
    let stableCount = 0;
    while (Date.now() - start < maxWaitMs) {
      await new Promise((r) => setTimeout(r, 60));
      const cur = el.getBoundingClientRect();
      const moved =
        Math.abs(cur.top - prev.top) +
        Math.abs(cur.left - prev.left) +
        Math.abs(cur.width - prev.width) +
        Math.abs(cur.height - prev.height);
      prev = cur;
      if (moved < 1.5) {
        stableCount++;
        if (stableCount >= 2) break;
      } else {
        stableCount = 0;
      }
    }
    return prev;
  }

  /**
   * Hiển thị hiệu ứng Spotlight kính lỏng nổi bật (Ring hào quang cố định + Pill tương phản cao) để người dùng thấy rõ Quanta đang thao tác ở đâu
   */
  public static async highlight(el: HTMLElement, durationMs = 900, spotlightLabel?: string): Promise<void> {
    if (!this._isVisualMode) {
      // Chế độ chạy ngầm tốc hành: không chiếm màn hình hoặc delay
      return;
    }

    this.ensureSpotlightStyles();

    const originalTransition = el.style.transition;
    const originalBoxShadow = el.style.boxShadow;
    const originalOutline = el.style.outline;
    const originalBorderRadius = el.style.borderRadius;

    el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
    let rect = await this.waitForStableRect(el, 360);

    try {
      const panelEl = document.querySelector<HTMLElement>('[data-quanta-copilot-panel="true"]');
      if (panelEl) {
        const pr = panelEl.getBoundingClientRect();
        const overlaps =
          rect.right > pr.left - 8 &&
          rect.left < pr.right + 8 &&
          rect.bottom > pr.top - 8 &&
          rect.top < pr.bottom + 8;
        if (overlaps) {
          window.dispatchEvent(new CustomEvent('quanta:dodge-panel', { detail: { targetRect: rect } }));
          await new Promise((r) => setTimeout(r, 120));
          rect = el.getBoundingClientRect();
        }
      }
    } catch {}

    el.style.transition = 'all 0.22s cubic-bezier(0.22, 1, 0.36, 1)';
    el.style.outline = '3px solid #0d9488';
    el.style.boxShadow =
      '0 0 0 6px rgba(20, 184, 166, 0.32), 0 14px 34px rgba(13, 148, 136, 0.42)';

    let ring: HTMLDivElement | null = null;
    let pill: HTMLDivElement | null = null;
    try {
      // Xóa spotlight cũ nếu còn sót
      document.querySelectorAll('[data-quanta-spotlight-pill="true"], [data-quanta-spotlight-ring="true"]').forEach((n) => n.remove());

      const computedRadius = window.getComputedStyle(el).borderRadius || '12px';
      const pad = 6;
      ring = document.createElement('div');
      ring.setAttribute('data-quanta-spotlight-ring', 'true');
      ring.style.cssText = [
        'position:fixed',
        `top:${Math.max(4, rect.top - pad)}px`,
        `left:${Math.max(4, rect.left - pad)}px`,
        `width:${Math.max(24, rect.width + pad * 2)}px`,
        `height:${Math.max(24, rect.height + pad * 2)}px`,
        `border-radius:${computedRadius === '0px' ? '12px' : computedRadius}`,
        'border:3px solid #14b8a6',
        'background:rgba(20, 184, 166, 0.10)',
        'z-index:99997',
        'pointer-events:none',
        'animation:quantaSpotlightPulse 0.85s ease-in-out infinite',
      ].join(';');
      document.body.appendChild(ring);

      const rawText = (
        spotlightLabel ||
        el.getAttribute('aria-label') ||
        el.getAttribute('title') ||
        el.innerText ||
        (el as HTMLInputElement).placeholder ||
        ''
      )
        .replace(/\s+/g, ' ')
        .trim();
      const shortLabel = rawText ? (rawText.length > 38 ? `${rawText.slice(0, 36)}…` : rawText) : 'Đang thao tác';

      pill = document.createElement('div');
      pill.setAttribute('data-quanta-spotlight-pill', 'true');
      const topPos = rect.top > 56 ? rect.top - 44 : Math.min(window.innerHeight - 48, rect.bottom + 12);
      const leftPos = Math.min(Math.max(12, rect.left), Math.max(12, window.innerWidth - 290));
      pill.style.cssText = [
        'position:fixed',
        `top:${topPos}px`,
        `left:${leftPos}px`,
        'z-index:99998',
        'pointer-events:none',
        'display:inline-flex',
        'align-items:center',
        'gap:8px',
        'padding:7px 14px',
        'border-radius:9999px',
        'font-size:12px',
        'font-weight:700',
        'letter-spacing:0.01em',
        'color:#ffffff',
        'background:linear-gradient(135deg, rgba(15,23,42,0.92) 0%, rgba(17,94,89,0.94) 100%)',
        'backdrop-filter:blur(16px) saturate(180%)',
        '-webkit-backdrop-filter:blur(16px) saturate(180%)',
        'border:1.5px solid rgba(45,212,191,0.85)',
        'box-shadow:0 14px 34px rgba(15,23,42,0.28), 0 0 18px rgba(20,184,166,0.45)',
        'transition:opacity 0.18s ease, transform 0.18s ease',
      ].join(';');
      const dotEl = document.createElement('span');
      dotEl.style.cssText = 'display:inline-flex;width:9px;height:9px;border-radius:9999px;background:#2dd4bf;box-shadow:0 0 10px #2dd4bf;animation:quantaDotPing 0.9s ease-in-out infinite;';
      const txtEl = document.createElement('span');
      txtEl.textContent = `Quanta · ${shortLabel}`;
      pill.appendChild(dotEl);
      pill.appendChild(txtEl);
      document.body.appendChild(pill);
    } catch {}

    await new Promise((resolve) => setTimeout(resolve, durationMs));

    if (ring && ring.parentNode) {
      ring.remove();
    }
    if (pill && pill.parentNode) {
      pill.remove();
    }
    el.style.outline = originalOutline;
    el.style.boxShadow = originalBoxShadow;
    el.style.transition = originalTransition;
    el.style.borderRadius = originalBorderRadius;
  }

  /**
   * Bấm vào phần tử (Synthetic Click) y như người dùng cầm chuột bấm
   */
  public static async click(el: HTMLElement, options: { highlightFirst?: boolean; label?: string } = {}): Promise<boolean> {
    try {
      if (this.isElementDisabled(el)) {
        return false;
      }
      if (options.highlightFirst !== false) {
        if (this._isVisualMode) {
          await this.highlight(el, 950, options.label);
        } else {
          el.scrollIntoView({ behavior: 'auto', block: 'center', inline: 'nearest' });
        }
      }

      el.focus();
      const rect = el.getBoundingClientRect();
      const clientX = rect.left + rect.width / 2;
      const clientY = rect.top + rect.height / 2;
      const eventInit: PointerEventInit = {
        bubbles: true,
        cancelable: true,
        composed: true,
        view: window,
        button: 0,
        detail: 1,
        clientX,
        clientY,
      };

      const dispatchSafe = (ctor: typeof MouseEvent | typeof PointerEvent | undefined, type: string) => {
        if (typeof ctor !== 'function') return;
        try {
          el.dispatchEvent(new ctor(type, eventInit));
        } catch {
          const { view: _ignored, ...safeInit } = eventInit;
          try {
            el.dispatchEvent(new ctor(type, safeInit));
          } catch {}
        }
      };

      dispatchSafe(typeof PointerEvent !== 'undefined' ? PointerEvent : undefined, 'pointerdown');
      dispatchSafe(typeof MouseEvent !== 'undefined' ? MouseEvent : undefined, 'mousedown');
      dispatchSafe(typeof PointerEvent !== 'undefined' ? PointerEvent : undefined, 'pointerup');
      dispatchSafe(typeof MouseEvent !== 'undefined' ? MouseEvent : undefined, 'mouseup');

      if (el instanceof HTMLButtonElement && el.type === 'submit' && el.form && typeof el.form.requestSubmit === 'function') {
        try {
          el.form.requestSubmit(el);
        } catch {
          el.click();
        }
      } else if (typeof el.click === 'function') {
        el.click();
      } else {
        el.dispatchEvent(new MouseEvent('click', eventInit));
      }

      return true;
    } catch (err) {
      console.warn('[QuantaDOMOperator] Lỗi click phần tử:', err);
      return false;
    }
  }

  /**
   * Mô phỏng gõ phím con người (Human Keystroke Simulator - hỗ trợ cả 'replace' và 'append')
   */
  public static async humanType(
    el: HTMLInputElement | HTMLTextAreaElement,
    text: string,
    options: { delayPerCharMs?: number; mode?: 'replace' | 'append' } = {}
  ): Promise<boolean> {
    try {
      if (this.isElementDisabled(el) || el.readOnly) {
        return false;
      }
      if (this._isVisualMode) {
        await this.highlight(el, 500, 'Đang nhập liệu');
      }
      el.focus();

      const delay = this._isVisualMode ? (options.delayPerCharMs ?? 22) : 0;
      const isTextArea = el.tagName.toLowerCase() === 'textarea';
      const prototype = isTextArea ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;

      const existingVal = options.mode === 'append' ? (el.value || '') : '';
      const separator =
        options.mode === 'append' && existingVal.trim().length > 0
          ? existingVal.endsWith('\n')
            ? '\n'
            : '\n\n'
          : '';
      const prefix = existingVal + separator;
      const toType = String(text || '');

      const setElValue = (val: string) => {
        if (valueSetter) {
          valueSetter.call(el, val);
        } else {
          el.value = val;
        }
        el.dispatchEvent(new Event('input', { bubbles: true }));
      };

      if (delay <= 0) {
        setElValue(prefix + toType);
      } else {
        const stepSize = toType.length > 160 ? 10 : 1;
        let typed = '';
        for (let i = 0; i < toType.length; i += stepSize) {
          typed += toType.slice(i, i + stepSize);
          setElValue(prefix + typed);
          await new Promise((r) => setTimeout(r, delay));
        }
      }
      if (toType.length === 0 && (prefix || options.mode !== 'append')) {
        setElValue(prefix);
      }
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    } catch (err) {
      console.warn('[QuantaDOMOperator] Lỗi gõ văn bản từng chữ:', err);
      return false;
    }
  }

  /**
   * Điền nội dung vào ô input/textarea nhanh (Fallback)
   */
  public static async type(el: HTMLInputElement | HTMLTextAreaElement, text: string): Promise<boolean> {
    try {
      await this.highlight(el, 480, 'Đang nhập liệu');
      el.focus();

      // Sử dụng native prototype setter để React nhận diện sự thay đổi giá trị
      const isTextArea = el.tagName.toLowerCase() === 'textarea';
      const prototype = isTextArea ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;

      if (valueSetter) {
        valueSetter.call(el, text);
      } else {
        el.value = text;
      }

      // Phát sự kiện input và change với bubbles: true
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));

      return true;
    } catch (err) {
      console.warn('[QuantaDOMOperator] Lỗi gõ văn bản vào ô:', err);
      return false;
    }
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('quanta:hydrate-visual-mode', (e: Event) => {
    const vm = (e as CustomEvent)?.detail?.visualMode;
    if (typeof vm === 'boolean') {
      QuantaDOMOperator.setVisualMode(vm, { fromHydration: true });
    }
  });
}
