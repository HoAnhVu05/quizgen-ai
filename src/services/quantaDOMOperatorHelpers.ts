/**
 * Quanta DOM Operator - Pure string normalization, query/wait, and spotlight rendering helpers.
 */

export function normalizeStr(s: string): string {
  return (s || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, 'd')
    .replace(/\s+/g, ' ')
    .trim();
}

export function getTokens(s: string): string[] {
  return normalizeStr(s)
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .split(/\s+/)
    .filter((t) => t.length > 0);
}

export function matchTokenSet(query: string, candidate: string): { matched: boolean; score: number } {
  const qTokens = Array.from(new Set(getTokens(query)));
  if (qTokens.length === 0) return { matched: false, score: 0 };
  const cTokens = new Set(getTokens(candidate));
  const allContained = qTokens.every((qt) => cTokens.has(qt));
  if (!allContained) return { matched: false, score: 0 };
  const score = qTokens.length / Math.max(cTokens.size, 1);
  return { matched: true, score };
}

export function ensureSpotlightStyles(): void {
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

export async function waitForStableRect(el: HTMLElement, maxWaitMs = 360): Promise<DOMRect> {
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

export async function renderSpotlightOverlay(
  el: HTMLElement,
  durationMs: number,
  spotlightLabel?: string
): Promise<void> {
  ensureSpotlightStyles();

  const originalTransition = el.style.transition;
  const originalBoxShadow = el.style.boxShadow;
  const originalOutline = el.style.outline;
  const originalBorderRadius = el.style.borderRadius;

  el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
  let rect = await waitForStableRect(el, 360);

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

  if (ring && ring.parentNode) ring.remove();
  if (pill && pill.parentNode) pill.remove();
  el.style.outline = originalOutline;
  el.style.boxShadow = originalBoxShadow;
  el.style.transition = originalTransition;
  el.style.borderRadius = originalBorderRadius;
}

export function performSyntheticClickEvents(el: HTMLElement): void {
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
}

export function getSpatialZoneScore(el: HTMLElement): number {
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
