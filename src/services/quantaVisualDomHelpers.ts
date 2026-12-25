/**
 * DOM geometry, live rect tracking, and panel-dodging helpers for QuantaVisualPlayer.
 */

import { QuantaDOMOperator } from './quantaDOMOperator';

export interface QuantaTargetRect {
  top: number;
  left: number;
  width: number;
  height: number;
  borderRadius: string;
}

export function buildVisualSelector(testId?: string, selector?: string): string {
  if (testId) {
    const escaped =
      typeof CSS !== 'undefined' && typeof CSS.escape === 'function'
        ? CSS.escape(testId)
        : testId.replace(/"/g, '\\"');
    return `[data-testid="${escaped}"]`;
  }
  return (selector || '').trim();
}

export function getVisualElementLabel(el: HTMLElement, explicitLabel?: string): string {
  if (explicitLabel && explicitLabel.trim()) return explicitLabel.trim();
  const raw =
    el.getAttribute('aria-label') ||
    el.getAttribute('title') ||
    el.innerText ||
    (el as HTMLInputElement).placeholder ||
    'Đang thao tác';
  const clean = raw.replace(/\s+/g, ' ').trim();
  if (!clean) return 'Đang thao tác';
  return clean.length > 42 ? `${clean.slice(0, 40)}…` : clean;
}

export async function findVisibleVisualTarget(
  testId?: string,
  selector?: string,
  timeoutMs = 2000
): Promise<HTMLElement | null> {
  const sel = buildVisualSelector(testId, selector);
  if (!sel || typeof document === 'undefined') return null;
  return QuantaDOMOperator.waitForElement(sel, { timeoutMs, preferModal: true });
}

export async function scrollAndDodgeCopilotPanel(
  el: HTMLElement,
  sleepFn: (ms: number) => Promise<void>,
  isCancelled: () => boolean
): Promise<void> {
  if (typeof el.scrollIntoView === 'function') {
    el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
  }
  await sleepFn(160);
  if (isCancelled() || typeof document === 'undefined') return;

  try {
    const panelEl = document.querySelector<HTMLElement>('[data-quanta-copilot-panel="true"]');
    if (!panelEl) return;
    const rect = el.getBoundingClientRect();
    const pr = panelEl.getBoundingClientRect();
    const overlaps =
      rect.right > pr.left - 8 &&
      rect.left < pr.right + 8 &&
      rect.bottom > pr.top - 8 &&
      rect.top < pr.bottom + 8;
    if (overlaps) {
      window.dispatchEvent(new CustomEvent('quanta:dodge-panel', { detail: { targetRect: rect } }));
      await sleepFn(140);
    }
  } catch {}
}

export function startLiveRectTracker(
  el: HTMLElement,
  isCancelled: () => boolean,
  onRectChange: (rect: QuantaTargetRect) => void
): () => void {
  let active = true;
  let rafId = 0;
  let lastTop = -1;
  let lastLeft = -1;
  let lastWidth = -1;
  let lastHeight = -1;

  const syncRect = () => {
    if (!active || isCancelled() || !el.isConnected) return;
    const rect = el.getBoundingClientRect();
    const borderRadius =
      (typeof window !== 'undefined' && window.getComputedStyle(el).borderRadius) || '12px';

    if (
      Math.abs(rect.top - lastTop) > 0.5 ||
      Math.abs(rect.left - lastLeft) > 0.5 ||
      Math.abs(rect.width - lastWidth) > 0.5 ||
      Math.abs(rect.height - lastHeight) > 0.5
    ) {
      lastTop = rect.top;
      lastLeft = rect.left;
      lastWidth = rect.width;
      lastHeight = rect.height;
      onRectChange({
        top: rect.top,
        left: rect.left,
        width: rect.width,
        height: rect.height,
        borderRadius,
      });
    }
  };

  const tick = () => {
    if (!active || isCancelled()) return;
    syncRect();
    rafId = requestAnimationFrame(tick);
  };

  syncRect();
  if (typeof requestAnimationFrame === 'function') {
    rafId = requestAnimationFrame(tick);
  }

  let ro: ResizeObserver | null = null;
  if (typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(() => syncRect());
    ro.observe(el);
  }

  return () => {
    if (!active) return;
    active = false;
    if (rafId && typeof cancelAnimationFrame === 'function') {
      cancelAnimationFrame(rafId);
    }
    if (ro) {
      ro.disconnect();
      ro = null;
    }
  };
}
