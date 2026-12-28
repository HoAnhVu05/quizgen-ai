import { QuantaDOMOperator } from './quantaDOMOperator';

export interface ZoneDef {
  screen: string;
  parentZone: string | null;
  label: string;
  containerSelector: string;
  openTriggerId: string | null;
  openCheckSelector: string;
}

export interface ElementDef {
  zone: string;
  label: string;
  type: string;
  selector: string;
  file: string;
  inputMode?: 'replace' | 'append';
}

export interface TreeExecOptions {
  targetPostId?: string;
  targetPostTitle?: string;
  targetGroupId?: string;
  targetPartnerEmail?: string;
  targetGroupName?: string;
  currentScreen?: string;
  onStatus?: (message: string, kind: 'waiting' | 'slow' | 'offline') => void;
}

let ZONES: Record<string, ZoneDef> = {};
let ELEMENTS: Record<string, ElementDef> = {};
let mapLoaded = false;
let mapLoadPromise: Promise<void> | null = null;

export function getZonesRef(): Record<string, ZoneDef> {
  return ZONES;
}

export function getElementsRef(): Record<string, ElementDef> {
  return ELEMENTS;
}

export function isTreeMapLoaded(): boolean {
  return mapLoaded;
}

export async function ensureTreeMapLoaded(): Promise<void> {
  if (mapLoaded) return;
  if (!mapLoadPromise) {
    mapLoadPromise = import('../config/quantaUIAddressMap.json')
      .then((mod) => {
        const raw = ((mod as any)?.default ?? mod ?? {}) as {
          zones?: Record<string, ZoneDef>;
          elements?: Record<string, ElementDef>;
        };
        ZONES = raw.zones || {};
        ELEMENTS = raw.elements || {};
        mapLoaded = true;
      })
      .catch((err) => {
        mapLoadPromise = null;
        throw err;
      });
  }
  return mapLoadPromise;
}

export function getElementDefImpl(id: string): ElementDef | null {
  if (!id) return null;
  if (ELEMENTS[id]) return ELEMENTS[id];
  const safeId = id.replace(/["\\]/g, '\\$&');
  let bestDef: ElementDef | null = null;
  let bestLen = -1;
  const prefixRe = /data-testid\^="([^"]+)"/g;
  for (const def of Object.values(ELEMENTS)) {
    if (!def?.selector) continue;
    prefixRe.lastIndex = 0;
    let m: RegExpExecArray | null;
    while ((m = prefixRe.exec(def.selector)) !== null) {
      const px = m[1];
      if (px && id.startsWith(px) && px.length > bestLen) {
        bestLen = px.length;
        bestDef = { ...def, selector: `[data-testid="${safeId}"]` };
      }
    }
  }
  return bestDef;
}

export function getZoneDefImpl(zoneId: string): ZoneDef | null {
  return ZONES[zoneId] || null;
}

export function resolveZoneChainImpl(zoneId: string): Array<{ id: string; def: ZoneDef }> {
  const chain: Array<{ id: string; def: ZoneDef }> = [];
  const visited = new Set<string>();
  let cur: string | null = zoneId;

  while (cur && ZONES[cur] && !visited.has(cur)) {
    visited.add(cur);
    chain.unshift({ id: cur, def: ZONES[cur] });
    cur = ZONES[cur].parentZone;
  }
  return chain;
}

export function findForumPostCardImpl(opts: TreeExecOptions): HTMLElement | null {
  if (opts.targetPostId) {
    const byId = document.querySelector<HTMLElement>(`article[data-post-id="${opts.targetPostId}"]`);
    if (byId && QuantaDOMOperator.isVisible(byId)) return byId;
  }
  const cards = Array.from(
    document.querySelectorAll<HTMLElement>('article[data-post-id], [data-testid="forum-post-card"]')
  ).filter((c) => QuantaDOMOperator.isVisible(c));

  if (cards.length === 0) return null;
  if (opts.targetPostTitle) {
    const q = opts.targetPostTitle.trim();
    for (const c of cards) {
      const titleEl = c.querySelector<HTMLElement>('[data-testid="forum-post-title"], h2, h3');
      const txt = (titleEl?.innerText || '').trim();
      if (
        txt.toLowerCase().includes(q.toLowerCase()) ||
        QuantaDOMOperator.matchTokenSet(q, txt).matched
      ) {
        return c;
      }
    }
  }
  return cards[0];
}

export function findQGroupConversationItemImpl(opts: TreeExecOptions): HTMLElement | null {
  const sidebar =
    document.querySelector<HTMLElement>('[data-testid="qgroup-sidebar"]') ||
    document.querySelector<HTMLElement>('main');
  if (!sidebar) return null;

  if (opts.targetGroupId) {
    const exact = sidebar.querySelector<HTMLElement>(
      `[data-conversation-item="true"][data-group-id="${opts.targetGroupId}"]`
    );
    if (exact && QuantaDOMOperator.isVisible(exact)) return exact;
  }

  const items = Array.from(
    sidebar.querySelectorAll<HTMLElement>('[data-conversation-item="true"], [data-testid="qgroup-sidebar-study-item-btn"]')
  ).filter((el) => QuantaDOMOperator.isVisible(el));

  if (opts.targetPartnerEmail) {
    const wantedEmail = opts.targetPartnerEmail.trim().toLowerCase();
    const byEmail = items.find(
      (el) => (el.getAttribute('data-partner-email') || '').trim().toLowerCase() === wantedEmail
    );
    if (byEmail) return byEmail;
  }

  if (!opts.targetGroupName) return null;
  const query = opts.targetGroupName.trim();
  if (/^(?:bạn\s*(?:bè)?\s*(?:gần\s*nhất|đầu\s*tiên|mới\s*nhất)|người\s*(?:nhắn\s*)?gần\s*nhất|nearest(?:\s*friend)?)$/i.test(query)) {
    const firstDm = items.find((el) => Boolean((el.getAttribute('data-partner-email') || '').trim()));
    return firstDm || items[0] || null;
  }

  let best: HTMLElement | null = null;
  let bestScore = -1;
  for (const item of items) {
    const nameText = (item.innerText || '').trim();
    if (!nameText) continue;
    if (QuantaDOMOperator.normalizeStr(nameText) === QuantaDOMOperator.normalizeStr(query)) {
      return item;
    }
    const res = QuantaDOMOperator.matchTokenSet(query, nameText);
    if (res.matched && res.score > bestScore) {
      bestScore = res.score;
      best = item;
    }
  }
  return best;
}

export function collectVisibleContextSummaryImpl(): string {
  if (typeof document === 'undefined') return '';
  try {
    const maint = document.querySelector<HTMLElement>('[data-testid^="maintenance-"]');
    if (maint && QuantaDOMOperator.isVisible(maint)) {
      const maintText = (maint.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 140);
      if (maintText) return `Phát hiện thông báo bảo trì trên màn hình: "${maintText}".`;
    }
    const headings = Array.from(document.querySelectorAll<HTMLElement>('main h1, main h2, [role="dialog"] h2, [role="dialog"] h3'))
      .filter((el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el))
      .map((el) => (el.innerText || '').replace(/\s+/g, ' ').trim())
      .filter(Boolean)
      .slice(0, 4);
    const btns = Array.from(document.querySelectorAll<HTMLElement>('main button, [role="dialog"] button'))
      .filter((el) => QuantaDOMOperator.isVisible(el) && !QuantaDOMOperator.isInsideCopilotUI(el))
      .map((el) => (el.innerText || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim())
      .filter((t) => t.length >= 2 && t.length <= 35)
      .slice(0, 8);
    const parts: string[] = [];
    if (headings.length > 0) parts.push(`Tiêu đề hiển thị: [${headings.join(' | ')}]`);
    if (btns.length > 0) parts.push(`Nút đang thấy: [${btns.join(', ')}]`);
    return parts.join('; ');
  } catch {
    return '';
  }
}

export function extractDomDisabledReasonImpl(element: HTMLElement): string {
  try {
    const ownText = (element.innerText || element.textContent || '').replace(/\s+/g, ' ').trim();
    const candidates: string[] = [];
    const attrReason = element.getAttribute('data-disabled-reason');
    if (attrReason) candidates.push(attrReason);
    const title = element.getAttribute('title');
    if (title) candidates.push(title);
    const ariaLabel = element.getAttribute('aria-label');
    if (ariaLabel) candidates.push(ariaLabel);
    const describedBy = element.getAttribute('aria-describedby');
    if (describedBy) {
      for (const id of describedBy.split(/\s+/).filter(Boolean)) {
        const refEl = document.getElementById(id);
        if (refEl?.textContent) candidates.push(refEl.textContent);
      }
    }
    for (const raw of candidates) {
      const clean = raw.replace(/\s+/g, ' ').trim();
      if (clean && clean !== ownText) return clean;
    }
    return '';
  } catch {
    return '';
  }
}
