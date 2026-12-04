/**
 * [SCRUM-210] Quanta Admin Visual Cursor Engine
 * Con trỏ SVG bay mượt + Vòng sáng Spotlight + Nhãn thao tác trực quan dành riêng cho Admin Portal.
 * Hoàn toàn tách biệt khỏi DOM Operator phía Giảng viên.
 */

import { QuantaDOMOperator } from './quantaDOMOperator';

const STORAGE_KEY = 'quanta_admin_visual_mode';

let lastPointerPos = {
  x: typeof window !== 'undefined' ? Math.max(40, window.innerWidth - 120) : 600,
  y: typeof window !== 'undefined' ? Math.max(40, window.innerHeight - 120) : 400,
};

let cursorEl: HTMLDivElement | null = null;
let ringEl: HTMLDivElement | null = null;
let badgeEl: HTMLDivElement | null = null;
let hideTimer: ReturnType<typeof setTimeout> | null = null;

export function isAdminVisualMode(): boolean {
  if (typeof window === 'undefined') return true;
  const saved = localStorage.getItem(STORAGE_KEY);
  return saved === null ? true : saved === 'true';
}

export function setAdminVisualMode(enabled: boolean): void {
  if (typeof window === 'undefined') return;
  localStorage.setItem(STORAGE_KEY, enabled ? 'true' : 'false');
  window.dispatchEvent(new CustomEvent('quanta:admin-visual-mode', { detail: { enabled } }));
  if (!enabled) hideAdminCursor();
}

export function hideAdminCursor(): void {
  if (hideTimer) {
    clearTimeout(hideTimer);
    hideTimer = null;
  }
  cursorEl?.remove();
  ringEl?.remove();
  badgeEl?.remove();
  cursorEl = null;
  ringEl = null;
  badgeEl = null;
}

function ensureOverlayNodes(): void {
  if (typeof document === 'undefined') return;
  if (!ringEl) {
    ringEl = document.createElement('div');
    ringEl.style.cssText =
      'position:fixed;z-index:99997;pointer-events:none;border-radius:12px;border:2.5px solid #00c49f;' +
      'box-shadow:0 0 0 5px rgba(0,196,159,0.22),0 0 26px rgba(0,134,137,0.45);' +
      'transition:all 320ms cubic-bezier(0.22,1,0.36,1);';
    document.body.appendChild(ringEl);
  }
  if (!cursorEl) {
    cursorEl = document.createElement('div');
    cursorEl.style.cssText =
      'position:fixed;z-index:99999;pointer-events:none;width:28px;height:28px;' +
      `left:${lastPointerPos.x}px;top:${lastPointerPos.y}px;` +
      'transition:left 420ms cubic-bezier(0.22,1,0.36,1),top 420ms cubic-bezier(0.22,1,0.36,1),transform 140ms ease;' +
      'filter:drop-shadow(0 4px 10px rgba(0,0,0,0.28));';
    cursorEl.innerHTML =
      '<svg viewBox="0 0 28 28" width="28" height="28" fill="none" xmlns="http://www.w3.org/2000/svg">' +
      '<path d="M5 3L22 14.5L13.8 16.5L10.5 24.5L5 3Z" fill="#008689" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/>' +
      '</svg>';
    document.body.appendChild(cursorEl);
  }
  if (!badgeEl) {
    badgeEl = document.createElement('div');
    badgeEl.style.cssText =
      'position:fixed;z-index:99998;pointer-events:none;max-width:290px;' +
      'transition:left 420ms cubic-bezier(0.22,1,0.36,1),top 420ms cubic-bezier(0.22,1,0.36,1);';
    badgeEl.className =
      'px-3 py-1.5 rounded-full bg-slate-900/95 text-white text-xs font-bold shadow-2xl border border-teal-400/80 flex items-center gap-1.5 whitespace-nowrap truncate';
    document.body.appendChild(badgeEl);
  }
}

export function findAdminDomTarget(selectorOrText: string): HTMLElement | null {
  if (!selectorOrText || typeof document === 'undefined') return null;
  const clean = selectorOrText.trim();

  // Direct CSS selector attempt first
  if (/^[.#\[]/.test(clean) || clean.includes('[')) {
    try {
      const direct = document.querySelector<HTMLElement>(clean);
      if (direct && QuantaDOMOperator.isVisible(direct)) return direct;
    } catch {}
  }

  const byOp = QuantaDOMOperator.findInteractiveElement(clean, { preferModal: true });
  if (byOp && QuantaDOMOperator.isVisible(byOp)) return byOp;

  const normTarget = QuantaDOMOperator.normalizeStr(clean);
  const candidates = Array.from(
    document.querySelectorAll<HTMLElement>(
      '[data-testid], [data-user-email], [data-order-code], [data-ticket-code], [data-plan-code], [data-service-port], button, a, input, select, textarea, [role="button"], h2, h3, h4, tr'
    )
  );
  let best: HTMLElement | null = null;
  let bestScore = -1;

  for (const el of candidates) {
    if (!QuantaDOMOperator.isVisible(el)) continue;
    const testId = QuantaDOMOperator.normalizeStr(el.getAttribute('data-testid') || '');
    const txt = QuantaDOMOperator.normalizeStr(el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '');
    let score = 0;
    if (testId === normTarget) score = 125;
    else if (testId && testId.includes(normTarget)) score = 95;
    else if (txt === normTarget) score = 100;
    else if (txt) {
      const m = QuantaDOMOperator.matchTokenSet(clean, txt);
      if (m.matched) score = 50 + m.score * 35;
      else if (txt.includes(normTarget)) score = 25;
    }
    if (score > bestScore) {
      bestScore = score;
      best = el;
    }
  }
  return best;
}

export async function waitAndPointAdminElement(
  selectorOrLabel: string,
  options: {
    label?: string;
    click?: boolean;
    inputValue?: string;
    holdMs?: number;
    forceVisual?: boolean;
  } = {}
): Promise<HTMLElement | null> {
  let targetEl: HTMLElement | null = null;
  for (let i = 0; i < 16; i++) {
    targetEl = findAdminDomTarget(selectorOrLabel);
    if (targetEl) break;
    await new Promise((r) => setTimeout(r, 120));
  }
  if (!targetEl) return null;

  const visual = options.forceVisual || isAdminVisualMode();
  if (visual) {
    targetEl.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
    await new Promise((r) => setTimeout(r, 260));

    if (hideTimer) clearTimeout(hideTimer);
    ensureOverlayNodes();

    const rect = targetEl.getBoundingClientRect();
    const cx = Math.round(rect.left + rect.width * 0.5);
    const cy = Math.round(rect.top + rect.height * 0.5);

    if (ringEl) {
      ringEl.style.left = `${Math.max(2, rect.left - 4)}px`;
      ringEl.style.top = `${Math.max(2, rect.top - 4)}px`;
      ringEl.style.width = `${rect.width + 8}px`;
      ringEl.style.height = `${rect.height + 8}px`;
    }
    if (cursorEl) {
      cursorEl.style.left = `${cx}px`;
      cursorEl.style.top = `${cy}px`;
    }
    if (badgeEl) {
      const labelTxt = (options.label || selectorOrLabel).slice(0, 46);
      badgeEl.innerHTML = `<span style="color:#2dd4bf">✦</span><span>Quanta đang trỏ: ${labelTxt}</span>`;
      badgeEl.style.left = `${Math.min(window.innerWidth - 300, Math.max(12, cx - 20))}px`;
      badgeEl.style.top = `${Math.max(12, rect.top - 36)}px`;
    }
    lastPointerPos = { x: cx, y: cy };
    await new Promise((r) => setTimeout(r, 480));
  }

  if (options.inputValue !== undefined && (targetEl instanceof HTMLInputElement || targetEl instanceof HTMLTextAreaElement)) {
    await QuantaDOMOperator.humanType(targetEl, String(options.inputValue), { mode: 'replace' });
  } else if (options.click) {
    if (visual && cursorEl) {
      cursorEl.style.transform = 'scale(0.84)';
      setTimeout(() => {
        if (cursorEl) cursorEl.style.transform = 'scale(1)';
      }, 150);
    }
    await QuantaDOMOperator.click(targetEl, { highlightFirst: false });
  }

  if (visual) {
    const hold = options.holdMs ?? 1200;
    hideTimer = setTimeout(() => hideAdminCursor(), hold);
  }
  return targetEl;
}
