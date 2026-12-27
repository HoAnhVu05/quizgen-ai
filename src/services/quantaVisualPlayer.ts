/**
 * Quanta v3.1 Dual-Mode Visual Choreography Engine
 * - Huong B (Visual Mode OFF): 0ms skip, invokes onSync() immediately with zero dangling state.
 * - Huong D (Visual Mode ON): Sequential visual choreography (navigate, cursor, open_modal,
 *   typewriter with native setter + replay draft lock, fake_click without real submit,
 *   and sync_spotlight on synced DOM entities).
 */

import { ScreenId } from '../types';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { notifyQuantaReplayReset, setQuantaReplayActive } from '../utils/quantaReplayState';
import {
  QuantaTargetRect,
  findVisibleVisualTarget,
  getVisualElementLabel,
  scrollAndDodgeCopilotPanel,
  startLiveRectTracker,
} from './quantaVisualDomHelpers';

export type { QuantaTargetRect } from './quantaVisualDomHelpers';

export type VisualStep =
  | { kind: 'navigate'; screen: ScreenId; label?: string }
  | { kind: 'cursor'; testId?: string; selector?: string; label?: string; durationMs?: number }
  | { kind: 'open_modal'; triggerTestId?: string; triggerSelector?: string; modalTestId?: string; label?: string }
  | { kind: 'type'; testId?: string; selector?: string; text: string; mode?: 'replace' | 'append'; label?: string }
  | { kind: 'fake_click'; testId?: string; selector?: string; closeTestId?: string; label?: string }
  | { kind: 'sync_spotlight'; itemSelector?: string; testId?: string; label?: string; durationMs?: number };

export interface QuantaGhostOverlayState {
  text: string;
  targetRect: QuantaTargetRect | null;
  fieldLabel?: string;
}

export interface QuantaVisualOverlayState {
  active: boolean;
  cursorX: number;
  cursorY: number;
  cursorVisible: boolean;
  clicking: boolean;
  label: string;
  targetRect: QuantaTargetRect | null;
  ghost: QuantaGhostOverlayState | null;
}

const INITIAL_OVERLAY_STATE: QuantaVisualOverlayState = {
  active: false,
  cursorX: 0,
  cursorY: 0,
  cursorVisible: false,
  clicking: false,
  label: '',
  targetRect: null,
  ghost: null,
};

export interface VisualSequenceOptions {
  mode?: 'ghost' | 'draft' | 'legacy';
}

type OverlayListener = (state: QuantaVisualOverlayState) => void;

function inferReplayResetDomain(testId?: string, selector?: string): 'forum' | 'qgroup' | 'support' | 'profile' | undefined {
  const src = `${testId || ''} ${selector || ''}`.toLowerCase();
  if (src.includes('forum-')) return 'forum';
  if (src.includes('qgroup-')) return 'qgroup';
  if (src.includes('support-')) return 'support';
  if (src.includes('profile-')) return 'profile';
  return undefined;
}

class QuantaVisualPlayerService {
  private listeners = new Set<OverlayListener>();
  private state: QuantaVisualOverlayState = { ...INITIAL_OVERLAY_STATE };
  private activeRunId = 0;
  private aborted = false;
  private pendingSleeps = new Set<{ timer: ReturnType<typeof setTimeout>; resolve: () => void }>();
  private stopRectTracker: (() => void) | null = null;
  private stopUserDismiss: (() => void) | null = null;
  private userDismissedGhost = false;
  private abortListenerBound = false;

  private ensureAbortListener(): void {
    if (this.abortListenerBound || typeof window === 'undefined') return;
    this.abortListenerBound = true;
    window.addEventListener('quanta:abort-workflow', () => this.abort());
  }

  public getState(): QuantaVisualOverlayState {
    return this.state;
  }

  public subscribe(listener: OverlayListener): () => void {
    this.ensureAbortListener();
    this.listeners.add(listener);
    listener(this.state);
    return () => {
      this.listeners.delete(listener);
    };
  }

  private emitState(patch: Partial<QuantaVisualOverlayState>): void {
    this.state = { ...this.state, ...patch };
    for (const listener of this.listeners) {
      try {
        listener(this.state);
      } catch {}
    }
  }

  private stopTracking(): void {
    if (this.stopRectTracker) {
      try {
        this.stopRectTracker();
      } catch {}
      this.stopRectTracker = null;
    }
    if (this.stopUserDismiss) {
      try {
        this.stopUserDismiss();
      } catch {}
      this.stopUserDismiss = null;
    }
  }

  private armGhostDismissListeners(runId: number): () => void {
    this.userDismissedGhost = false;
    if (typeof window === 'undefined' || typeof document === 'undefined') return () => {};
    let armed = false;
    const settleTimer = setTimeout(() => {
      armed = true;
    }, 360);
    const onDismiss = () => {
      if (!armed || this.isCancelled(runId)) return;
      this.userDismissedGhost = true;
      this.emitState({ ghost: null });
    };
    window.addEventListener('pointerdown', onDismiss, true);
    window.addEventListener('wheel', onDismiss, { passive: true, capture: true });
    window.addEventListener('touchmove', onDismiss, { passive: true, capture: true });
    document.addEventListener('scroll', onDismiss, { passive: true, capture: true });
    const cleanup = () => {
      clearTimeout(settleTimer);
      window.removeEventListener('pointerdown', onDismiss, true);
      window.removeEventListener('wheel', onDismiss, true);
      window.removeEventListener('touchmove', onDismiss, true);
      document.removeEventListener('scroll', onDismiss, true);
    };
    this.stopUserDismiss = cleanup;
    return cleanup;
  }

  private resetOverlay(): void {
    this.stopTracking();
    this.userDismissedGhost = false;
    this.state = { ...INITIAL_OVERLAY_STATE };
    for (const listener of this.listeners) {
      try {
        listener(this.state);
      } catch {}
    }
  }

  public abort(): void {
    this.aborted = true;
    this.activeRunId += 1;
    for (const entry of Array.from(this.pendingSleeps)) {
      clearTimeout(entry.timer);
      this.pendingSleeps.delete(entry);
      entry.resolve();
    }
    setQuantaReplayActive(false);
    this.resetOverlay();
  }

  private isCancelled(runId: number): boolean {
    return this.aborted || this.activeRunId !== runId;
  }

  private sleep(ms: number, runId: number): Promise<void> {
    if (ms <= 0 || this.isCancelled(runId)) return Promise.resolve();
    return new Promise<void>((resolve) => {
      const entry = {
        timer: setTimeout(() => {
          this.pendingSleeps.delete(entry);
          resolve();
        }, ms),
        resolve: () => resolve(),
      };
      this.pendingSleeps.add(entry);
    });
  }

  private trackTarget(el: HTMLElement, label: string, runId: number): () => void {
    this.stopTracking();
    const stop = startLiveRectTracker(
      el,
      () => this.isCancelled(runId),
      (rect) => {
        this.emitState({
          active: true,
          cursorVisible: true,
          cursorX: rect.left + rect.width / 2,
          cursorY: rect.top + rect.height / 2,
          label,
          targetRect: rect,
        });
      }
    );
    this.stopRectTracker = stop;
    return stop;
  }

  private async focusTarget(el: HTMLElement, runId: number): Promise<void> {
    await scrollAndDodgeCopilotPanel(
      el,
      (ms) => this.sleep(ms, runId),
      () => this.isCancelled(runId)
    );
  }

  private async runNavigateStep(step: Extract<VisualStep, { kind: 'navigate' }>, runId: number): Promise<void> {
    const currentScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
    if (currentScreen === step.screen) return;

    this.emitState({ active: true, label: step.label || `Chuyển tới ${step.screen}`, targetRect: null });
    const ok = await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: step.screen } });
    const hasAppShell =
      typeof document !== 'undefined' &&
      Boolean(document.querySelector('[data-testid^="sidebar-"], [data-testid="topheader-particle-toggle-btn"], #root > *'));
    if (ok && hasAppShell) {
      const readySelectors: Record<string, string> = {
        support: '[data-testid="support-main-screen"]',
        upload: '[data-testid="textbook-main-screen"]',
        forum: '[data-testid="forum-main-feed"]',
        qgroup: '[data-testid="qgroup-sidebar"]',
        review: '[data-testid="review-main-workspace"]',
        bank: '[data-testid="qbank-studio-header"]',
      };
      const sel = readySelectors[String(step.screen || '').trim().toLowerCase()];
      if (sel) {
        await findVisibleVisualTarget(undefined, sel, 2000);
      }
      await this.sleep(50, runId);
      return;
    }
    await this.sleep(180, runId);
  }

  private async runSpotlightStep(
    opts: { testId?: string; selector?: string; label?: string; durationMs: number; timeoutMs?: number },
    runId: number
  ): Promise<void> {
    let stopTrack: (() => void) | null = null;
    try {
      const el = await findVisibleVisualTarget(opts.testId, opts.selector, opts.timeoutMs ?? 2000);
      if (!el || this.isCancelled(runId)) return;
      await this.focusTarget(el, runId);
      if (this.isCancelled(runId)) return;
      stopTrack = this.trackTarget(el, getVisualElementLabel(el, opts.label), runId);
      await this.sleep(opts.durationMs, runId);
    } finally {
      stopTrack?.();
      if (this.isCancelled(runId)) setQuantaReplayActive(false);
    }
  }

  private async runOpenModalStep(
    step: Extract<VisualStep, { kind: 'open_modal' }>,
    runId: number,
    mode: 'ghost' | 'draft' | 'legacy' = 'legacy'
  ): Promise<void> {
    let stopTrack: (() => void) | null = null;
    try {
      if (step.modalTestId) {
        const existingModal = await findVisibleVisualTarget(step.modalTestId, undefined, 160);
        if (existingModal) {
          stopTrack = this.trackTarget(existingModal, getVisualElementLabel(existingModal, step.label), runId);
          await this.sleep(220, runId);
          return;
        }
      }
      const trigger = await findVisibleVisualTarget(step.triggerTestId, step.triggerSelector);
      if (!trigger || this.isCancelled(runId)) return;
      await this.focusTarget(trigger, runId);
      if (this.isCancelled(runId)) return;
      stopTrack = this.trackTarget(trigger, getVisualElementLabel(trigger, step.label), runId);
      await this.sleep(220, runId);
      if (this.isCancelled(runId)) return;
      this.emitState({ clicking: true });
      await this.sleep(180, runId);
      this.emitState({ clicking: false });
      if (this.isCancelled(runId)) return;
      if (mode === 'ghost') {
        if (step.modalTestId && !QuantaDOMOperator.isElementDisabled(trigger)) {
          trigger.click();
          const modal = await findVisibleVisualTarget(step.modalTestId, undefined, 2200);
          if (modal && !this.isCancelled(runId)) {
            stopTrack = this.trackTarget(modal, step.label || 'Xem khu vực thao tác', runId);
            await this.sleep(180, runId);
          }
        }
        return;
      }
      if (!QuantaDOMOperator.isElementDisabled(trigger)) trigger.click();
      stopTrack?.();
      stopTrack = null;

      if (step.modalTestId) {
        const modal = await findVisibleVisualTarget(step.modalTestId, undefined, 2200);
        if (modal && !this.isCancelled(runId)) {
          stopTrack = this.trackTarget(modal, step.label || 'Đã mở hộp thoại', runId);
          await this.sleep(200, runId);
        }
      } else {
        await this.sleep(180, runId);
      }
    } finally {
      stopTrack?.();
      if (this.isCancelled(runId)) setQuantaReplayActive(false);
    }
  }

  private async runGhostTypeStep(step: Extract<VisualStep, { kind: 'type' }>, runId: number): Promise<void> {
    let stopTrack: (() => void) | null = null;
    let disarmDismiss: (() => void) | null = null;
    try {
      const rawEl = await findVisibleVisualTarget(step.testId, step.selector);
      if (!rawEl || this.isCancelled(runId)) return;
      await this.focusTarget(rawEl, runId);
      if (this.isCancelled(runId)) return;

      const label = step.label || getVisualElementLabel(rawEl, 'Đang minh họa nội dung');
      stopTrack = this.trackTarget(rawEl, label, runId);
      disarmDismiss = this.armGhostDismissListeners(runId);

      const normalized = String(step.text || '').replace(/\s+/g, ' ').trim();
      const chars = Array.from(normalized);
      const preview = chars.length > 72 ? `${chars.slice(0, 72).join('')}...` : normalized;
      const previewChars = Array.from(preview);
      const chunkSize = previewChars.length > 50 ? 4 : 3;
      let typed = '';

      this.emitState({
        ghost: {
          text: '',
          targetRect: this.state.targetRect,
          fieldLabel: label,
        },
      });

      for (let i = 0; i < previewChars.length; i += chunkSize) {
        if (this.isCancelled(runId) || this.userDismissedGhost) break;
        typed += previewChars.slice(i, i + chunkSize).join('');
        this.emitState({
          ghost: {
            text: typed,
            targetRect: this.state.targetRect,
            fieldLabel: label,
          },
        });
        await this.sleep(18, runId);
      }

      if (!this.isCancelled(runId) && !this.userDismissedGhost) {
        await this.sleep(180, runId);
      }
    } finally {
      disarmDismiss?.();
      stopTrack?.();
      this.emitState({ ghost: null });
    }
  }

  private async runTypeStep(
    step: Extract<VisualStep, { kind: 'type' }>,
    runId: number,
    mode: 'ghost' | 'draft' | 'legacy' = 'legacy'
  ): Promise<void> {
    if (mode === 'draft') {
      return;
    }
    if (mode === 'ghost') {
      await this.runGhostTypeStep(step, runId);
      return;
    }
    let stopTrack: (() => void) | null = null;
    try {
      setQuantaReplayActive(true);
      const rawEl = await findVisibleVisualTarget(step.testId, step.selector);
      if (
        !rawEl ||
        this.isCancelled(runId) ||
        !(rawEl instanceof HTMLInputElement || rawEl instanceof HTMLTextAreaElement) ||
        QuantaDOMOperator.isElementDisabled(rawEl) ||
        rawEl.readOnly
      ) {
        setQuantaReplayActive(false);
        return;
      }

      await this.focusTarget(rawEl, runId);
      if (this.isCancelled(runId)) return;
      stopTrack = this.trackTarget(rawEl, step.label || 'Đang nhập nội dung', runId);
      rawEl.focus();

      const prototype =
        rawEl.tagName.toLowerCase() === 'textarea'
          ? window.HTMLTextAreaElement.prototype
          : window.HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(prototype, 'value')?.set;

      const existingVal = step.mode === 'append' ? rawEl.value || '' : '';
      const separator =
        step.mode === 'append' && existingVal.trim().length > 0 ? (existingVal.endsWith('\n') ? '\n' : '\n\n') : '';
      const prefix = existingVal + separator;
      const toType = String(step.text || '');

      const applyNativeValue = (val: string) => {
        if (valueSetter) valueSetter.call(rawEl, val);
        else rawEl.value = val;
        rawEl.dispatchEvent(new Event('input', { bubbles: true }));
      };

      const stepSize = toType.length > 180 ? 8 : toType.length > 80 ? 4 : 2;
      const tickMs = toType.length > 120 ? 14 : 20;
      let typed = '';
      for (let i = 0; i < toType.length; i += stepSize) {
        if (this.isCancelled(runId)) return;
        typed += toType.slice(i, i + stepSize);
        applyNativeValue(prefix + typed);
        await this.sleep(tickMs, runId);
      }
      if (toType.length === 0 && prefix) applyNativeValue(prefix);
      if (!this.isCancelled(runId)) {
        rawEl.dispatchEvent(new Event('change', { bubbles: true }));
        await this.sleep(140, runId);
      }
    } catch {
      setQuantaReplayActive(false);
    } finally {
      stopTrack?.();
      if (this.isCancelled(runId)) {
        setQuantaReplayActive(false);
        const dom = inferReplayResetDomain(step.testId, step.selector);
        if (dom) notifyQuantaReplayReset(dom);
      }
    }
  }

  private async runFakeClickStep(
    step: Extract<VisualStep, { kind: 'fake_click' }>,
    runId: number,
    mode: 'ghost' | 'draft' | 'legacy' = 'legacy'
  ): Promise<void> {
    if (mode === 'draft') {
      return;
    }
    if (mode === 'ghost') {
      if (step.closeTestId && !this.isCancelled(runId)) {
        const closeEl = await findVisibleVisualTarget(step.closeTestId, undefined, 700);
        if (closeEl && !QuantaDOMOperator.isElementDisabled(closeEl) && !this.isCancelled(runId)) {
          closeEl.click();
          await this.sleep(120, runId);
        }
      }
      return;
    }
    let stopTrack: (() => void) | null = null;
    try {
      const el = await findVisibleVisualTarget(step.testId, step.selector);
      if (el && !this.isCancelled(runId)) {
        await this.focusTarget(el, runId);
        if (!this.isCancelled(runId)) {
          stopTrack = this.trackTarget(el, getVisualElementLabel(el, step.label || 'Xác nhận thao tác'), runId);
          await this.sleep(220, runId);
          if (!this.isCancelled(runId)) {
            this.emitState({ clicking: true });
            await this.sleep(260, runId);
            this.emitState({ clicking: false });
          }
        }
      }

      if (!this.isCancelled(runId)) {
        if (step.closeTestId) {
          const closeEl = await findVisibleVisualTarget(step.closeTestId, undefined, 700);
          if (closeEl && !QuantaDOMOperator.isElementDisabled(closeEl) && !this.isCancelled(runId)) {
            closeEl.click();
          }
        } else if (typeof document !== 'undefined') {
          document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
          window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
        }
        await this.sleep(120, runId);
      }
    } finally {
      stopTrack?.();
      const resetDom = inferReplayResetDomain(step.testId, step.selector) || inferReplayResetDomain(step.closeTestId);
      if (resetDom) notifyQuantaReplayReset(resetDom);
      setQuantaReplayActive(false);
    }
  }

  public async playVisualSequence(
    steps: VisualStep[],
    onSync: () => Promise<void> | void,
    opts?: VisualSequenceOptions
  ): Promise<{ aborted: boolean }> {
    this.ensureAbortListener();
    const mode: 'ghost' | 'draft' | 'legacy' = opts?.mode || 'legacy';

    // Huong B (Visual Mode OFF): skip all visual animations in 0ms and invoke onSync immediately
    if (!QuantaDOMOperator.isVisualMode() || typeof document === 'undefined') {
      setQuantaReplayActive(false);
      this.resetOverlay();
      await onSync();
      return { aborted: false };
    }

    if (this.state.active) this.abort();
    this.aborted = false;
    this.userDismissedGhost = false;
    const runId = ++this.activeRunId;
    let syncExecuted = false;

    try {
      for (const step of steps) {
        if (this.isCancelled(runId)) break;
        if (step.kind === 'sync_spotlight' && !syncExecuted) {
          syncExecuted = true;
          await onSync();
          if (this.isCancelled(runId)) break;
        }

        if (step.kind === 'navigate') {
          await this.runNavigateStep(step, runId);
        } else if (step.kind === 'cursor') {
          await this.runSpotlightStep(
            { testId: step.testId, selector: step.selector, label: step.label, durationMs: step.durationMs ?? 520 },
            runId
          );
        } else if (step.kind === 'open_modal') {
          await this.runOpenModalStep(step, runId, mode);
        } else if (step.kind === 'type') {
          await this.runTypeStep(step, runId, mode);
        } else if (step.kind === 'fake_click') {
          await this.runFakeClickStep(step, runId, mode);
        } else if (step.kind === 'sync_spotlight') {
          await this.runSpotlightStep(
            {
              testId: step.testId,
              selector: step.itemSelector,
              label: step.label || 'Đã cập nhật trên giao diện',
              durationMs: step.durationMs ?? 1100,
              timeoutMs: 2600,
            },
            runId
          );
        }
      }

      const wasCancelled = this.isCancelled(runId);
      if (!syncExecuted && !wasCancelled) {
        syncExecuted = true;
        await onSync();
      }
      return { aborted: wasCancelled || this.isCancelled(runId) };
    } finally {
      this.stopTracking();
      setQuantaReplayActive(false);
      if (this.activeRunId === runId) {
        this.resetOverlay();
      }
    }
  }
}

export const QuantaVisualPlayer = new QuantaVisualPlayerService();
