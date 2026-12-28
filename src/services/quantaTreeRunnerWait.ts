import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { QuantaNetworkMonitor } from './quantaNetworkMonitor';
import {
  ensureTreeMapLoaded,
  getElementsRef,
  getZonesRef,
  type TreeExecOptions,
} from './quantaTreeRunnerMap';
import type { TreeActionDeps } from './quantaTreeRunnerActions';

export async function selectDynamicItemImpl(
  deps: TreeActionDeps,
  targetOrId: string,
  matchQuery: string,
  opts: TreeExecOptions = {}
): Promise<{ ok: boolean; error?: string }> {
  await ensureTreeMapLoaded();
  const def = targetOrId ? getElementsRef()[targetOrId] : undefined;
  let searchRoot: ParentNode = document;
  if (def) {
    const zoneRes = await deps.ensureZoneOpen(def.zone, opts);
    if (!zoneRes.ok) return { ok: false, error: zoneRes.error };
    if (zoneRes.scopeRoot) searchRoot = zoneRes.scopeRoot;
  }

  const kindMap: Record<string, string> = {
    doc: '[data-doc-id]', document: '[data-doc-id]', textbook: '[data-doc-id]',
    exam: '[data-exam-id]', bank: '[data-exam-id]',
    group: '[data-group-id]', qgroup: '[data-group-id]',
    post: '[data-post-id]', forum: '[data-post-id]',
    question: '[data-question-id]',
  };
  const key = (targetOrId || '').trim().toLowerCase();
  const selector =
    def?.selector ||
    kindMap[key] ||
    (/^[.#[]/.test(targetOrId.trim()) ? targetOrId.trim() : '[data-doc-id], [data-exam-id], [data-group-id], [data-post-id], [data-question-id]');

  const query = (matchQuery || '').trim();
  const findMatchedItem = (): HTMLElement | null => {
    const candidates = Array.from(searchRoot.querySelectorAll<HTMLElement>(selector));
    const fallbackCandidates = candidates.length > 0 ? candidates : Array.from(document.querySelectorAll<HTMLElement>(selector));
    const visible = fallbackCandidates.filter((el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el));
    if (visible.length === 0) return null;
    if (!query) return visible[0];

    const exactIdMatch = visible.find((el) =>
      ['data-doc-id', 'data-exam-id', 'data-group-id', 'data-post-id', 'data-question-id', 'data-partner-email', 'data-testid'].some(
        (attr) => el.getAttribute(attr) === query
      )
    );
    if (exactIdMatch) return exactIdMatch;

    let bestEl: HTMLElement | null = null;
    let bestScore = -1;
    for (const el of visible) {
      const text = el.innerText || el.textContent || el.getAttribute('aria-label') || '';
      const res = QuantaDOMOperator.matchTokenSet(query, text);
      if (res.matched && res.score > bestScore) {
        bestScore = res.score;
        bestEl = el;
      }
    }
    if (bestEl) return bestEl;

    const normQuery = QuantaDOMOperator.normalizeStr(query);
    return visible.find((el) => QuantaDOMOperator.normalizeStr(el.innerText || el.textContent || '').includes(normQuery)) || null;
  };

  let matchedNow = findMatchedItem();
  if (!matchedNow) {
    const hydrated = await QuantaNetworkMonitor.waitForCondition(findMatchedItem, {
      timeoutMs: 2500, label: def?.label || query || 'Mục dữ liệu', onStatus: opts.onStatus,
    });
    matchedNow = hydrated.element || null;
  }

  const isRawInternalId = /^(?:qg|dm|sgrp|sg|tb|doc|post|exam|q)-[a-z0-9_-]+$/i.test(query);
  if (!matchedNow && query) {
    const searchInput = Array.from(
      document.querySelectorAll<HTMLInputElement>(
        '[data-testid*="search-input"], input[type="search"], input[placeholder*="Tìm kiếm" i], input[placeholder*="Tìm " i]'
      )
    ).find((inp) => QuantaDOMOperator.isVisible(inp) && !QuantaDOMOperator.isInsideCopilotUI(inp) && !inp.disabled);
    if (searchInput) {
      if (isRawInternalId) {
        if (searchInput.value.trim()) {
          await QuantaDOMOperator.humanType(searchInput, '', { mode: 'replace' });
          await new Promise((r) => setTimeout(r, 250));
          matchedNow = findMatchedItem();
        }
      } else {
        await QuantaDOMOperator.humanType(searchInput, query, { mode: 'replace' });
        await new Promise((r) => setTimeout(r, 250));
        matchedNow = findMatchedItem();
      }
    }
  }

  const { element, reason } = matchedNow
    ? { element: matchedNow, reason: undefined }
    : await QuantaNetworkMonitor.waitForCondition(findMatchedItem, {
        timeoutMs: 2000, label: def?.label || query || 'Mục dữ liệu', onStatus: opts.onStatus,
      });

  if (!element) {
    const ctxInfo = deps.collectVisibleContextSummary();
    return { ok: false, error: `${reason || `Không tìm thấy mục "${query || targetOrId}".`}${ctxInfo ? ` (${ctxInfo})` : ''}` };
  }

  element.scrollIntoView({ behavior: 'smooth', block: 'center' });
  await QuantaDOMOperator.click(element, { label: query || def?.label || 'Chọn mục' });
  return { ok: true };
}

export async function waitForTargetImpl(opts: {
  waitScreen?: string;
  waitZone?: string;
  selector?: string;
  text?: string;
  timeoutMs?: number;
  stallTimeoutMs?: number;
  onStatus?: TreeExecOptions['onStatus'];
}): Promise<{ ok: boolean; error?: string; incidentTriggered?: boolean }> {
  await ensureTreeMapLoaded();
  const zones = getZonesRef();
  const elements = getElementsRef();
  const rawTimeout = Number(opts.timeoutMs);
  const timeoutMs = Number.isFinite(rawTimeout) && rawTimeout > 0 ? Math.max(1000, rawTimeout) : 0;
  const waitLabel = opts.text || opts.selector || opts.waitZone || opts.waitScreen || 'Trạng thái giao diện';
  const initialScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
  const waitStartedAt = Date.now();
  const getStep2State = (): any => {
    const snap = quantaUIDispatcher.getSnapshot();
    return snap?.step2_generate ?? snap?.screens?.step2_generate ?? {};
  };

  const { element, reason, incidentTriggered } = await QuantaNetworkMonitor.waitForCondition(
    () => {
      if (opts.waitScreen === 'review' && Boolean(getStep2State()?.isGenerating)) return null;
      if (opts.waitScreen) {
        const snapScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
        const domScreen = document.querySelector(`[data-screen="${opts.waitScreen}"]`);
        if (snapScreen !== opts.waitScreen && !domScreen) return null;
      }
      if (opts.waitZone) {
        const z = zones[opts.waitZone];
        const zSelector = z?.openCheckSelector || z?.containerSelector;
        if (!zSelector) return null;
        const zEl = document.querySelector<HTMLElement>(zSelector);
        if (!zEl || !QuantaDOMOperator.isVisible(zEl)) return null;
      }
      if (opts.selector) {
        const resolvedSel = elements[opts.selector]?.selector || opts.selector;
        const selEl = document.querySelector<HTMLElement>(resolvedSel);
        if (!selEl || !QuantaDOMOperator.isVisible(selEl)) return null;
      }
      if (opts.text) {
        const bodyText = QuantaDOMOperator.normalizeStr(document.body?.innerText || document.body?.textContent || '');
        if (!bodyText.includes(QuantaDOMOperator.normalizeStr(opts.text))) return null;
      }
      return document.body || document.documentElement;
    },
    {
      timeoutMs,
      maxHardTimeoutMs: opts.waitScreen === 'review' ? 320000 : undefined,
      stallTimeoutMs: opts.stallTimeoutMs ?? 90000,
      abortOnIncident: true,
      isActiveWork: () => opts.waitScreen === 'review' && Boolean(getStep2State()?.isGenerating),
      shouldAbort: () => {
        const snap = quantaUIDispatcher.getSnapshot();
        const curScreen = snap?.global?.currentScreen;
        const step2 = snap?.step2_generate ?? snap?.screens?.step2_generate;
        if (opts.waitScreen === 'review' && initialScreen === 'generate') {
          if (step2?.generationError && !step2?.isGenerating && Date.now() - waitStartedAt > 800) {
            return String(step2.generationError);
          }
          if (curScreen === 'generate' && !step2?.isGenerating && Date.now() - waitStartedAt > 8000) {
            return 'Bước 2 sinh câu hỏi không còn chạy hoặc chưa khởi động được trên giao diện.';
          }
        }
        if (!opts.waitScreen || !initialScreen) return null;
        if (curScreen && curScreen !== initialScreen && curScreen !== opts.waitScreen) {
          return `__USER_LEFT_SCREEN__:Đã dừng chờ "${waitLabel}" vì màn hình đã chuyển sang "${curScreen}".`;
        }
        return null;
      },
      label: waitLabel,
      onStatus: opts.onStatus,
    }
  );

  if (!element) {
    return { ok: false, error: reason || `Hết thời gian chờ "${waitLabel}".`, incidentTriggered };
  }
  return { ok: true };
}
