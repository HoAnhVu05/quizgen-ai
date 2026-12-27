import { QuantaDOMOperator } from './quantaDOMOperator';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import {
  type ElementDef,
  ensureTreeMapLoaded,
  type TreeExecOptions,
} from './quantaTreeRunnerMap';

export interface TreeActionDeps {
  getElementDef: (id: string) => ElementDef | null;
  ensureZoneOpen: (zoneId: string, opts?: TreeExecOptions) => Promise<{ ok: boolean; scopeRoot?: HTMLElement | null; error?: string }>;
  collectVisibleContextSummary: () => string;
  extractDomDisabledReason: (element: HTMLElement) => string;
}

export async function clickAddressImpl(
  deps: TreeActionDeps,
  elementId: string,
  opts: TreeExecOptions = {}
): Promise<{ ok: boolean; error?: string; popupBlocked?: boolean; href?: string }> {
  await ensureTreeMapLoaded();
  const def = deps.getElementDef(elementId);
  if (!def) {
    return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
  }

  const zoneRes = await deps.ensureZoneOpen(def.zone, opts);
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
    const ctxInfo = deps.collectVisibleContextSummary();
    return { ok: false, error: `${reason || `Không tìm thấy "${def.label}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
  }

  if (QuantaDOMOperator.isElementDisabled(element)) {
    await QuantaNetworkMonitor.waitForCondition(
      () => (!QuantaDOMOperator.isElementDisabled(element) ? element : null),
      { timeoutMs: 900, label: `${def.label} (mở khóa)` }
    );
    if (QuantaDOMOperator.isElementDisabled(element)) {
      const domReason = deps.extractDomDisabledReason(element);
      return {
        ok: false,
        error: `Nút "${def.label}" hiện đang bị khóa (disabled), chưa thể bấm.${domReason ? ` Lý do trên DOM: "${domReason}".` : ''}`,
      };
    }
  }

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

export async function typeAddressImpl(
  deps: TreeActionDeps,
  elementId: string,
  text: string,
  opts: TreeExecOptions & { mode?: 'replace' | 'append' } = {}
): Promise<{ ok: boolean; error?: string }> {
  await ensureTreeMapLoaded();
  const def = deps.getElementDef(elementId);
  if (!def) {
    return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
  }

  const zoneRes = await deps.ensureZoneOpen(def.zone, opts);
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
    const ctxInfo = deps.collectVisibleContextSummary();
    return { ok: false, error: `${reason || `Không tìm thấy ô nhập "${def.label}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
  }

  if (QuantaDOMOperator.isElementDisabled(element) || element.readOnly) {
    const domReason = deps.extractDomDisabledReason(element);
    return {
      ok: false,
      error: `Ô nhập "${def.label}" hiện đang bị khóa (disabled/readOnly).${domReason ? ` Lý do trên DOM: "${domReason}".` : ''}`,
    };
  }

  const mode = opts.mode || def.inputMode || 'replace';
  await QuantaDOMOperator.humanType(element, text, { mode });
  return { ok: true };
}

export async function setAddressValueImpl(
  deps: TreeActionDeps,
  elementId: string,
  value: string | number | boolean,
  opts: TreeExecOptions & { checked?: boolean } = {}
): Promise<{ ok: boolean; error?: string }> {
  await ensureTreeMapLoaded();
  const def = deps.getElementDef(elementId);
  if (!def) {
    return { ok: false, error: `ID "${elementId}" chưa có trong File Địa Chỉ.` };
  }

  const zoneRes = await deps.ensureZoneOpen(def.zone, opts);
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
    const domReason = deps.extractDomDisabledReason(element);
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
    if (nativeSelectSetter) nativeSelectSetter.call(selectEl, matched.value);
    else selectEl.value = matched.value;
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
          if (nativeCheckedSetter) nativeCheckedSetter.call(inputEl, desired);
          else inputEl.checked = desired;
          inputEl.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
      return { ok: true };
    }
    if (['range', 'number', 'date', 'time', 'datetime-local', 'color'].includes(inputType)) {
      const nativeInputSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set;
      if (nativeInputSetter) nativeInputSetter.call(inputEl, String(value ?? ''));
      else inputEl.value = String(value ?? '');
      inputEl.dispatchEvent(new Event('input', { bubbles: true }));
      inputEl.dispatchEvent(new Event('change', { bubbles: true }));
      return { ok: true };
    }
  }

  if (element.tagName === 'INPUT' || element.tagName === 'TEXTAREA') {
    await QuantaDOMOperator.humanType(element as HTMLInputElement | HTMLTextAreaElement, String(value ?? ''), { mode: 'replace' });
    return { ok: true };
  }
  return { ok: false, error: `Phần tử "${def.label}" không hỗ trợ nhập giá trị.` };
}
