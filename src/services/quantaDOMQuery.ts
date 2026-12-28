import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import { getSpatialZoneScore, matchTokenSet, normalizeStr } from './quantaDOMOperatorHelpers';

export interface DomQueryDeps {
  isVisible: (el: HTMLElement | null) => boolean;
  isInsideCopilotUI: (el: HTMLElement | null) => boolean;
}

export function findInteractiveElementImpl(
  deps: DomQueryDeps,
  label: string,
  options: { scopeRoot?: ParentNode | null; preferModal?: boolean; allowInsideCopilot?: boolean } = {}
): HTMLElement | null {
  if (!label) return null;
  const rawTerms = label.split(',').map((s) => s.trim()).filter(Boolean);
  if (rawTerms.length === 0) return null;

  const searchRoot: ParentNode = options.scopeRoot || document;
  const isCopilotAllowed = Boolean(
    options.allowInsideCopilot ||
      (options.scopeRoot instanceof HTMLElement && deps.isInsideCopilotUI(options.scopeRoot)) ||
      /quanta-copilot|copilot-|markdown-/i.test(label)
  );

  for (const term of rawTerms) {
    if (/^[.#\[]/.test(term) || term.includes('[') || term.startsWith('button[') || term.startsWith('div[')) {
      try {
        const allMatches = Array.from(searchRoot.querySelectorAll<HTMLElement>(term)).filter(
          (el) => deps.isVisible(el) && (isCopilotAllowed || !deps.isInsideCopilotUI(el))
        );
        if (allMatches.length > 0) {
          if (allMatches.length === 1) return allMatches[0];
          allMatches.sort((a, b) => getSpatialZoneScore(b) - getSpatialZoneScore(a));
          return allMatches[0];
        }
      } catch {}
    }
  }

  const searchTerms = rawTerms
    .filter((t) => !(/^[.#\[]/.test(t) || t.includes('[')))
    .map((s) => normalizeStr(s))
    .filter(Boolean);
  if (searchTerms.length === 0) return null;

  const candidates = Array.from(
    searchRoot.querySelectorAll<HTMLElement>(
      'button, [role="button"], a, input[type="button"], input[type="submit"], [data-action], [data-conversation-item], [data-share-recipient], [data-channel-item], [data-testid], .conversation-item, label'
    )
  );

  let bestEl: HTMLElement | null = null;
  let bestTotalScore = -1;

  for (const el of candidates) {
    if (!deps.isVisible(el)) continue;
    if (!isCopilotAllowed && deps.isInsideCopilotUI(el)) continue;

    const rawLabel =
      el.innerText ||
      el.getAttribute('aria-label') ||
      el.getAttribute('title') ||
      '';
    const text = normalizeStr(rawLabel);
    const testId = normalizeStr(el.getAttribute('data-testid') || el.getAttribute('data-action') || '');
    if ((!text && !testId) || rawLabel.length > 150) continue;

    let matchScore = 0;
    for (const term of searchTerms) {
      if (text === term || testId === term) {
        matchScore = Math.max(matchScore, 120);
      } else if (term.length >= 2 && testId && testId.includes(term)) {
        matchScore = Math.max(matchScore, 90);
      } else {
        const { matched, score } = matchTokenSet(term, text);
        if (matched) {
          matchScore = Math.max(matchScore, 50 + Math.round(score * 40));
        } else if (term.length >= 2 && text.includes(term)) {
          matchScore = Math.max(matchScore, 15);
        }
      }
    }

    if (matchScore > 0) {
      const zoneScore = options.scopeRoot ? 50 : getSpatialZoneScore(el);
      const total = matchScore + zoneScore;
      if (total > bestTotalScore) {
        bestTotalScore = total;
        bestEl = el;
      }
    }
  }

  return bestEl;
}

export function findInputElementImpl(
  deps: DomQueryDeps,
  label: string
): HTMLInputElement | HTMLTextAreaElement | null {
  if (!label) return null;
  const searchTerms = label.split(',').map((s) => normalizeStr(s.trim())).filter(Boolean);
  if (searchTerms.length === 0) return null;

  for (const term of searchTerms) {
    const cleanId = term.replace(/^[#]/, '');
    const byId = document.getElementById(cleanId);
    if (byId && (byId instanceof HTMLInputElement || byId instanceof HTMLTextAreaElement)) {
      if (deps.isVisible(byId) && !deps.isInsideCopilotUI(byId)) return byId;
    }
  }

  const inputs = Array.from(
    document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
      'input:not([type="hidden"]):not([type="button"]):not([type="submit"]), textarea'
    )
  );

  for (const el of inputs) {
    if (!deps.isVisible(el) || deps.isInsideCopilotUI(el)) continue;
    const p = normalizeStr(el.placeholder || el.name || el.id || el.getAttribute('aria-label') || '');
    if (p) {
      for (const term of searchTerms) {
        if (p.includes(term) || term.includes(p)) return el;
      }
    }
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

export async function waitForElementImpl(
  deps: DomQueryDeps,
  labelOrSelector: string,
  options: {
    timeoutMs?: number;
    preferModal?: boolean;
    scopeRoot?: ParentNode | null;
    onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
  } = {}
): Promise<HTMLElement | null> {
  if (!labelOrSelector) return null;
  const timeout = options.timeoutMs ?? 4500;
  const rawTerms = labelOrSelector.split(',').map((s) => s.trim()).filter(Boolean);
  if (rawTerms.length === 0) return null;

  const searchRoot: ParentNode = options.scopeRoot || document;
  const isCopilotAllowed = Boolean(
    (options.scopeRoot instanceof HTMLElement && deps.isInsideCopilotUI(options.scopeRoot)) ||
      /quanta-copilot|copilot-|markdown-/i.test(labelOrSelector)
  );

  const resolveOnce = (): HTMLElement | null => {
    for (const term of rawTerms) {
      if (/^[.#\[]/.test(term) || term.includes('[') || term.startsWith('button[') || term.startsWith('div[')) {
        try {
          const matches = Array.from(searchRoot.querySelectorAll<HTMLElement>(term)).filter(
            (el) => deps.isVisible(el) && (isCopilotAllowed || !deps.isInsideCopilotUI(el))
          );
          if (matches.length > 0) return matches[0];
        } catch {}
      }
    }

    if (options.preferModal !== false && !options.scopeRoot) {
      const modals = Array.from(document.querySelectorAll<HTMLElement>('.fixed.inset-0, [role="dialog"], .modal-dialog'));
      for (const activeModal of modals) {
        if (deps.isInsideCopilotUI(activeModal)) continue;
        if (deps.isVisible(activeModal)) {
          const modalBtns = Array.from(activeModal.querySelectorAll<HTMLElement>('button, a, [role="button"], input[type="submit"], [data-testid]'));
          const normalizedTerms = rawTerms.map((s) => normalizeStr(s));
          const foundInModal = modalBtns.find((b) => {
            if (!deps.isVisible(b) || deps.isInsideCopilotUI(b)) return false;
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

    const el = findInteractiveElementImpl(deps, labelOrSelector, {
      scopeRoot: options.scopeRoot,
      preferModal: options.preferModal,
      allowInsideCopilot: isCopilotAllowed,
    });
    if (el && deps.isVisible(el)) return el;
    return null;
  };

  const { element } = await QuantaNetworkMonitor.waitForCondition(resolveOnce, {
    timeoutMs: timeout,
    slowThresholdMs: 2000,
    label: rawTerms[0],
    onStatus: options.onStatus,
  });
  return element;
}
