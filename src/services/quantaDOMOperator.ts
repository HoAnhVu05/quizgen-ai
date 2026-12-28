/**
 * Quanta Universal DOM Operator - Bàn tay ảo tương tác trực tiếp với DOM
 */

import { isHydratingPreferences, pushUserPreferencesToServer } from '../utils/userPreferencesSync';
import {
  getTokens,
  matchTokenSet,
  normalizeStr,
  performSyntheticClickEvents,
  renderSpotlightOverlay,
} from './quantaDOMOperatorHelpers';
import {
  findInputElementImpl,
  findInteractiveElementImpl,
  waitForElementImpl,
} from './quantaDOMQuery';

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

  public static isTurboMode(): boolean {
    return !this._isVisualMode;
  }

  public static setTurboMode(enabled: boolean): void {
    this.setVisualMode(!enabled);
  }

  public static isInsideCopilotUI(el: HTMLElement | null): boolean {
    if (!el) return false;
    return Boolean(el.closest('[data-quanta-copilot-panel="true"], .quanta-hud-banner, [data-quanta-spotlight-pill="true"]'));
  }

  public static isElementDisabled(el: HTMLElement | null): boolean {
    if (!el) return true;
    if ((el as HTMLButtonElement | HTMLInputElement).disabled) return true;
    return el.getAttribute('aria-disabled') === 'true';
  }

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

  private static getQueryDeps() {
    return {
      isVisible: (el: HTMLElement | null) => this.isVisible(el),
      isInsideCopilotUI: (el: HTMLElement | null) => this.isInsideCopilotUI(el),
    };
  }

  public static findInteractiveElement(
    label: string,
    options: { scopeRoot?: ParentNode | null; preferModal?: boolean; allowInsideCopilot?: boolean } = {}
  ): HTMLElement | null {
    return findInteractiveElementImpl(this.getQueryDeps(), label, options);
  }

  public static findInputElement(label: string): HTMLInputElement | HTMLTextAreaElement | null {
    return findInputElementImpl(this.getQueryDeps(), label);
  }

  public static async waitForElement(
    labelOrSelector: string,
    options: {
      timeoutMs?: number;
      preferModal?: boolean;
      scopeRoot?: ParentNode | null;
      onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
    } = {}
  ): Promise<HTMLElement | null> {
    return waitForElementImpl(this.getQueryDeps(), labelOrSelector, options);
  }

  public static async highlight(el: HTMLElement, durationMs = 900, spotlightLabel?: string): Promise<void> {
    if (!this._isVisualMode) return;
    return renderSpotlightOverlay(el, durationMs, spotlightLabel);
  }

  public static async click(el: HTMLElement, options: { highlightFirst?: boolean; label?: string } = {}): Promise<boolean> {
    try {
      if (this.isElementDisabled(el)) return false;
      if (options.highlightFirst !== false) {
        if (this._isVisualMode) {
          await this.highlight(el, 950, options.label);
        } else {
          el.scrollIntoView({ behavior: 'auto', block: 'center', inline: 'nearest' });
        }
      }
      performSyntheticClickEvents(el);
      return true;
    } catch (err) {
      console.warn('[QuantaDOMOperator] Lỗi click phần tử:', err);
      return false;
    }
  }

  public static async humanType(
    el: HTMLInputElement | HTMLTextAreaElement,
    text: string,
    options: { delayPerCharMs?: number; mode?: 'replace' | 'append' } = {}
  ): Promise<boolean> {
    try {
      if (this.isElementDisabled(el) || el.readOnly) return false;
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
        if (valueSetter) valueSetter.call(el, val);
        else el.value = val;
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

  public static async type(el: HTMLInputElement | HTMLTextAreaElement, text: string): Promise<boolean> {
    try {
      await this.highlight(el, 480, 'Đang nhập liệu');
      el.focus();

      const isTextArea = el.tagName.toLowerCase() === 'textarea';
      const prototype = isTextArea ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;

      if (valueSetter) valueSetter.call(el, text);
      else el.value = text;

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
