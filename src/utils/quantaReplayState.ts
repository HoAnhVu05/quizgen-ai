/**
 * Quanta Replay Draft Lock
 * Manages whether Quanta visual choreography is actively replaying draft input
 * and notifies screens to reset temporary draft state cleanly.
 */

let replayActive = false;

export function isQuantaReplayActive(): boolean {
  return replayActive;
}

export function setQuantaReplayActive(active: boolean): void {
  const next = Boolean(active);
  if (replayActive === next) return;
  replayActive = next;
  if (typeof window !== 'undefined') {
    window.dispatchEvent(
      new CustomEvent('quanta:replay-changed', {
        detail: { active: next },
      })
    );
  }
}

export function notifyQuantaReplayReset(targetDomain?: string): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent('quanta:replay-reset', {
      detail: { targetDomain: targetDomain || undefined },
    })
  );
}
