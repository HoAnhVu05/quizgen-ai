/**
 * Quanta Universal DOM Operator - Bàn tay ảo tương tác trực tiếp với DOM
 * 
 * Nguyên lý: Synthetic Interaction & Semantic DOM Query
 * - Cho phép Quanta tìm kiếm và bấm BẤT KỲ nút nào đang hiển thị trên web
 * - Điền dữ liệu vào form (input, textarea) và kích hoạt React state
 * - Tạo hiệu ứng viền sáng (Spotlight) để người dùng thấy con trỏ ảo trước khi click
 */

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

  // Mặc định false: Chế độ Chạy ngầm Tốc hành (Headless/Fast mode). Khi true: Chế độ Quan sát Bàn tay ảo (Visual mode).
  private static _isVisualMode = typeof window !== 'undefined' && localStorage.getItem('quanta_visual_mode') === 'true';

  public static isVisualMode(): boolean {
    return this._isVisualMode;
  }

  public static setVisualMode(enabled: boolean): void {
    this._isVisualMode = enabled;
    if (typeof window !== 'undefined') {
      localStorage.setItem('quanta_visual_mode', enabled ? 'true' : 'false');
      window.dispatchEvent(new CustomEvent('quanta:visual-mode-changed', { detail: { visualMode: enabled } }));
      window.dispatchEvent(new CustomEvent('quanta:turbo-mode-changed', { detail: { turboMode: !enabled } }));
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
   * Kiểm tra phần tử có hiển thị và tương tác được hay không (Hỗ trợ cả position: fixed & Modals)
   */
  public static isVisible(el: HTMLElement | null): boolean {
    if (!el || !el.isConnected) return false;
    if (typeof window !== 'undefined' && window.getComputedStyle) {
      const style = window.getComputedStyle(el);
      if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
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
   * Tìm phần tử tương tác (button, link, input, conversation row) theo nhãn văn bản hoặc thuộc tính
   */
  public static findInteractiveElement(label: string): HTMLElement | null {
    if (!label) return null;
    const rawTerms = label.split(',').map((s) => s.trim()).filter(Boolean);
    if (rawTerms.length === 0) return null;

    // 0. Thử selector trực tiếp nếu có dấu hiệu CSS selector
    for (const term of rawTerms) {
      if (/^[.#\[]/.test(term) || term.startsWith('button[') || term.startsWith('div[')) {
        try {
          const el = document.querySelector<HTMLElement>(term);
          if (el && this.isVisible(el)) return el;
        } catch {}
      }
    }

    const searchTerms = rawTerms.map((s) => normalizeStr(s)).filter(Boolean);
    const candidates = Array.from(
      document.querySelectorAll<HTMLElement>(
        'button, [role="button"], a, input[type="button"], input[type="submit"], [data-action], [data-conversation-item], [data-channel-item], [data-testid], .conversation-item, label'
      )
    );

    // 1. So khớp chính xác tuyệt đối (hoặc data-testid / data-action)
    for (const el of candidates) {
      if (!this.isVisible(el)) continue;
      const text = normalizeStr(el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '');
      const testId = normalizeStr(el.getAttribute('data-testid') || el.getAttribute('data-action') || '');
      for (const term of searchTerms) {
        if (text === term || testId === term || (term.length >= 2 && testId.includes(term))) return el;
      }
    }

    // 2. So khớp chứa từ khóa (substring có độ dài hợp lý >= 2 ký tự)
    for (const el of candidates) {
      if (!this.isVisible(el)) continue;
      const text = normalizeStr(el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '');
      for (const term of searchTerms) {
        if (term.length >= 2 && text.includes(term)) {
          if (text.length > 0 && text.length < 120) return el;
        }
      }
    }

    // 3. So khớp Token-Set Fuzzy Matching (ví dụ: query "HIệu Hiệu" -> ['hieu'] khớp với candidate "Hiệu Huỳnh Hồ Hiệu")
    let bestEl: HTMLElement | null = null;
    let bestScore = -1;
    for (const el of candidates) {
      if (!this.isVisible(el)) continue;
      const rawText = el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('data-testid') || '';
      if (!rawText || rawText.length > 150) continue;
      for (const term of rawTerms) {
        if (/^[.#\[]/.test(term) || term.includes('[')) continue;
        const { matched, score } = matchTokenSet(term, rawText);
        if (matched && score > bestScore) {
          bestScore = score;
          bestEl = el;
        }
      }
    }
    if (bestEl) return bestEl;

    return null;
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
        if (this.isVisible(byId)) return byId;
      }
    }

    const inputs = Array.from(
      document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
        'input:not([type="hidden"]):not([type="button"]):not([type="submit"]), textarea'
      )
    );

    for (const el of inputs) {
      if (!this.isVisible(el)) continue;
      const p = normalizeStr(el.placeholder || el.name || el.id || el.getAttribute('aria-label') || '');
      for (const term of searchTerms) {
        if (p.includes(term) || term.includes(p)) return el;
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
   * Chờ phần tử xuất hiện trong DOM (Polling chống Race Condition)
   */
  public static async waitForElement(
    labelOrSelector: string,
    options: { timeoutMs?: number; preferModal?: boolean } = {}
  ): Promise<HTMLElement | null> {
    if (!labelOrSelector) return null;
    const timeout = options.timeoutMs ?? 4000;
    const startTime = Date.now();
    const rawTerms = labelOrSelector.split(',').map((s) => s.trim()).filter(Boolean);
    if (rawTerms.length === 0) return null;

    while (Date.now() - startTime < timeout) {
      // 1. Thử tìm theo CSS Selectors hợp lệ trước (từng term một để tránh DOMException)
      for (const term of rawTerms) {
        if (/^[.#\[]/.test(term) || term.includes('[') || term.startsWith('button[') || term.startsWith('div[')) {
          try {
            const el = document.querySelector<HTMLElement>(term);
            if (el && this.isVisible(el)) return el;
          } catch {
            // ignore selector syntax errors
          }
        }
      }

      // 2. Thử tìm theo Modal nổi trước (nếu preferModal !== false)
      if (options.preferModal !== false) {
        const modals = Array.from(document.querySelectorAll<HTMLElement>('.fixed.inset-0, [role="dialog"], .modal-dialog'));
        for (const activeModal of modals) {
          if (this.isVisible(activeModal)) {
            const modalBtns = Array.from(activeModal.querySelectorAll<HTMLElement>('button, a, [role="button"], input[type="submit"]'));
            const normalizedTerms = rawTerms.map((s) => normalizeStr(s));
            const foundInModal = modalBtns.find((b) => {
              if (!this.isVisible(b)) return false;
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

      // 3. Tìm phần tử tương tác thông thường
      const el = this.findInteractiveElement(labelOrSelector);
      if (el && this.isVisible(el)) return el;

      await new Promise((r) => setTimeout(r, 60));
    }

    return null;
  }

  /**
   * Hiển thị hiệu ứng viền sáng (Spotlight Ring) để người dùng thấy con trỏ Quanta
   */
  public static async highlight(el: HTMLElement, durationMs = 240): Promise<void> {
    if (!this._isVisualMode) {
      // Chế độ chạy ngầm tốc hành: không chiếm màn hình hoặc delay
      return;
    }

    const originalTransition = el.style.transition;
    const originalBoxShadow = el.style.boxShadow;
    const originalOutline = el.style.outline;

    el.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
    el.style.transition = 'all 0.15s cubic-bezier(0.4, 0, 0.2, 1)';
    el.style.outline = '2px solid #00c49f';
    el.style.boxShadow = '0 0 15px rgba(0, 196, 159, 0.6), 0 0 30px rgba(0, 134, 137, 0.4)';

    await new Promise((resolve) => setTimeout(resolve, durationMs));

    el.style.outline = originalOutline;
    el.style.boxShadow = originalBoxShadow;
    el.style.transition = originalTransition;
  }

  /**
   * Bấm vào phần tử (Synthetic Click) y như người dùng cầm chuột bấm
   */
  public static async click(el: HTMLElement, options: { highlightFirst?: boolean } = {}): Promise<boolean> {
    try {
      if (options.highlightFirst !== false) {
        await this.highlight(el);
      }

      el.focus();
      const rect = el.getBoundingClientRect();
      const clientX = rect.left + rect.width / 2;
      const clientY = rect.top + rect.height / 2;
      const eventInit: PointerEventInit = { bubbles: true, cancelable: true, clientX, clientY };

      const pointerDown = new PointerEvent('pointerdown', eventInit);
      const mouseDown = new MouseEvent('mousedown', eventInit);
      const pointerUp = new PointerEvent('pointerup', eventInit);
      const mouseUp = new MouseEvent('mouseup', eventInit);
      const clickEv = new MouseEvent('click', eventInit);

      el.dispatchEvent(pointerDown);
      el.dispatchEvent(mouseDown);
      el.dispatchEvent(pointerUp);
      el.dispatchEvent(mouseUp);
      el.dispatchEvent(clickEv);

      return true;
    } catch (err) {
      console.warn('[QuantaDOMOperator] Lỗi click phần tử:', err);
      return false;
    }
  }

  /**
   * Mô phỏng gõ phím con người (Human Keystroke Simulator - nhảy từng chữ sống động)
   */
  public static async humanType(
    el: HTMLInputElement | HTMLTextAreaElement,
    text: string,
    options: { delayPerCharMs?: number } = {}
  ): Promise<boolean> {
    try {
      if (this._isVisualMode) {
        await this.highlight(el, 150);
      }
      el.focus();

      const delay = options.delayPerCharMs ?? (this._isVisualMode ? 22 : 0);
      const isTextArea = el.tagName.toLowerCase() === 'textarea';
      const prototype = isTextArea ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;

      let currentVal = '';
      for (let i = 0; i < text.length; i++) {
        currentVal += text[i];
        if (valueSetter) {
          valueSetter.call(el, currentVal);
        } else {
          el.value = currentVal;
        }
        el.dispatchEvent(new Event('input', { bubbles: true }));
        if (delay > 0) {
          await new Promise((r) => setTimeout(r, delay));
        }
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
      await this.highlight(el, 200);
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
