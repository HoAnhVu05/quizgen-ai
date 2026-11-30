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
   * Hiển thị hiệu ứng viền sáng (Spotlight Ring) để người dùng thấy con trỏ Quanta
   */
  public static async highlight(el: HTMLElement, durationMs = 280): Promise<void> {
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
      const pointerDown = new PointerEvent('pointerdown', { bubbles: true, cancelable: true });
      const mouseDown = new MouseEvent('mousedown', { bubbles: true, cancelable: true });
      const pointerUp = new PointerEvent('pointerup', { bubbles: true, cancelable: true });
      const mouseUp = new MouseEvent('mouseup', { bubbles: true, cancelable: true });
      const clickEv = new MouseEvent('click', { bubbles: true, cancelable: true });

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
   * Điền nội dung vào ô input/textarea và kích hoạt hệ thống sự kiện React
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
