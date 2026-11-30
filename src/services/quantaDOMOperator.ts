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

export class QuantaDOMOperator {
  private static _isTurboMode = typeof window !== 'undefined' && localStorage.getItem('quanta_turbo_mode') === 'true';

  public static isTurboMode(): boolean {
    return this._isTurboMode;
  }

  public static setTurboMode(enabled: boolean): void {
    this._isTurboMode = enabled;
    if (typeof window !== 'undefined') {
      localStorage.setItem('quanta_turbo_mode', enabled ? 'true' : 'false');
      window.dispatchEvent(new CustomEvent('quanta:turbo-mode-changed', { detail: { turboMode: enabled } }));
    }
  }

  /**
   * Tìm phần tử tương tác (button, link, input) theo nhãn văn bản hoặc thuộc tính
   */
  public static findInteractiveElement(label: string): HTMLElement | null {
    if (!label) return null;
    const cleanTarget = normalizeStr(label);
    const candidates = Array.from(
      document.querySelectorAll<HTMLElement>(
        'button, [role="button"], a, input[type="button"], input[type="submit"], [data-action], label'
      )
    );

    // 1. So khớp chính xác tuyệt đối
    for (const el of candidates) {
      if (el.offsetParent === null) continue; // Bỏ qua phần tử ẩn
      const text = normalizeStr(el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '');
      if (text === cleanTarget) return el;
    }

    // 2. So khớp chứa từ khóa (substring)
    for (const el of candidates) {
      if (el.offsetParent === null) continue;
      const text = normalizeStr(el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '');
      if (text.includes(cleanTarget) || cleanTarget.includes(text)) {
        if (text.length > 0 && text.length < 50) return el;
      }
    }

    return null;
  }

  /**
   * Tìm ô nhập liệu (input, textarea) theo nhãn, placeholder hoặc name
   */
  public static findInputElement(label: string): HTMLInputElement | HTMLTextAreaElement | null {
    if (!label) return null;
    const cleanTarget = normalizeStr(label);
    const inputs = Array.from(
      document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
        'input:not([type="hidden"]):not([type="button"]):not([type="submit"]), textarea'
      )
    );

    for (const el of inputs) {
      if (el.offsetParent === null) continue;
      const p = normalizeStr(el.placeholder || el.name || el.id || el.getAttribute('aria-label') || '');
      if (p.includes(cleanTarget) || cleanTarget.includes(p)) return el;

      // Kiểm tra label liên kết
      if (el.id) {
        const lbl = document.querySelector(`label[for="${el.id}"]`);
        if (lbl && normalizeStr((lbl as HTMLElement).innerText).includes(cleanTarget)) return el;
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
    const timeout = options.timeoutMs ?? 3000;
    const startTime = Date.now();

    while (Date.now() - startTime < timeout) {
      // 1. Thử tìm theo Selector nếu có dấu hiệu CSS selector
      if (/^[.#\[]/.test(labelOrSelector)) {
        const el = document.querySelector<HTMLElement>(labelOrSelector);
        if (el && el.offsetParent !== null) return el;
      }

      // 2. Thử tìm theo Modal nổi trước (nếu preferModal !== false)
      if (options.preferModal !== false) {
        const activeModal = document.querySelector<HTMLElement>('.fixed.inset-0, [role="dialog"], .modal-dialog');
        if (activeModal && activeModal.offsetParent !== null) {
          const cleanTarget = normalizeStr(labelOrSelector);
          const modalBtns = Array.from(activeModal.querySelectorAll<HTMLElement>('button, a, [role="button"]'));
          const foundInModal = modalBtns.find((b) => {
            if (b.offsetParent === null) return false;
            const t = normalizeStr(b.innerText || b.getAttribute('aria-label') || b.getAttribute('title') || '');
            return t.includes(cleanTarget) || cleanTarget.includes(t);
          });
          if (foundInModal) return foundInModal;
        }
      }

      // 3. Tìm phần tử tương tác thông thường
      const el = this.findInteractiveElement(labelOrSelector);
      if (el && el.offsetParent !== null) return el;

      await new Promise((r) => setTimeout(r, 60));
    }

    return null;
  }

  /**
   * Hiển thị hiệu ứng viền sáng (Spotlight Ring) để người dùng thấy con trỏ Quanta
   */
  public static async highlight(el: HTMLElement, durationMs = 280): Promise<void> {
    if (this._isTurboMode) return;
    const originalTransition = el.style.transition;
    const originalBoxShadow = el.style.boxShadow;
    const originalOutline = el.style.outline;

    el.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
    el.style.transition = 'all 0.2s cubic-bezier(0.4, 0, 0.2, 1)';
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
      if (!this._isTurboMode) {
        await this.highlight(el, 150);
      }
      el.focus();

      const delay = options.delayPerCharMs ?? (this._isTurboMode ? 1 : 18);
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
