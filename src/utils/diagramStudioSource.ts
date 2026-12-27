export interface DiagramStudioSource {
  tab: 'drawio' | 'molview';
  xml?: string;
  jme?: string;
  updatedAt: number;
}

const STORAGE_KEY = 'quizgen_diagram_sources_v1';
const MAX_ENTRIES = 30;
const memoryCache = new Map<string, DiagramStudioSource>();

function normalizeDiagramKey(imageUrl: string): string {
  const raw = String(imageUrl || '').trim();
  if (!raw) return '';
  if (raw.startsWith('data:')) {
    return `${raw.slice(0, 64)}:${raw.length}:${raw.slice(-32)}`;
  }
  return raw.split('?')[0].split('#')[0];
}

function readStore(): Record<string, DiagramStudioSource> {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return {};
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function writeStore(store: Record<string, DiagramStudioSource>): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    const entries = Object.entries(store)
      .sort((a, b) => (b[1]?.updatedAt || 0) - (a[1]?.updatedAt || 0))
      .slice(0, MAX_ENTRIES);
    const trimmed: Record<string, DiagramStudioSource> = {};
    for (const [k, v] of entries) {
      trimmed[k] = v;
    }
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
  } catch {
    // Storage full or unavailable; in-memory cache still holds current session.
  }
}

export function saveDiagramSource(
  imageUrl: string,
  source: Omit<DiagramStudioSource, 'updatedAt'> | DiagramStudioSource | null | undefined
): void {
  const key = normalizeDiagramKey(imageUrl);
  if (!key || !source) return;
  if (!source.xml && !source.jme) return;
  const entry: DiagramStudioSource = {
    tab: source.tab,
    ...(source.xml ? { xml: source.xml } : {}),
    ...(source.jme ? { jme: source.jme } : {}),
    updatedAt: Date.now(),
  };
  memoryCache.set(key, entry);
  const store = readStore();
  store[key] = entry;
  writeStore(store);
}

export function loadDiagramSource(imageUrl: string): DiagramStudioSource | null {
  const key = normalizeDiagramKey(imageUrl);
  if (!key) return null;
  const mem = memoryCache.get(key);
  if (mem) return mem;
  const store = readStore();
  const hit = store[key];
  if (hit && (hit.xml || hit.jme)) {
    memoryCache.set(key, hit);
    return hit;
  }
  return null;
}

function escapeXmlAttr(value: string): string {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/"/g, '&quot;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

/**
 * Converts a data URI (e.g. `data:image/png;base64,AAA`) into Draw.io's
 * mxGraph-safe image style syntax (`data:image/png,AAA`) because `;` is the
 * style key-value delimiter inside mxCell `style="..."`.
 */
export function normalizeDataUrlForDrawioStyle(imageUrl: string): string {
  const raw = String(imageUrl || '').trim();
  if (!raw) return '';
  if (raw.startsWith('data:')) {
    return raw.replace(/;base64,/i, ',');
  }
  return raw;
}

export function buildDrawioImageOverlayXml(
  imageDataUrl: string,
  width = 640,
  height = 420
): string {
  const drawioImg = escapeXmlAttr(normalizeDataUrlForDrawioStyle(imageDataUrl));
  const w = Math.max(120, Math.round(width));
  const h = Math.max(90, Math.round(height));
  return [
    '<mxGraphModel dx="1000" dy="700" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="827" pageHeight="1169">',
    '<root>',
    '<mxCell id="0"/>',
    '<mxCell id="1" parent="0"/>',
    `<mxCell id="existing-img-1" value="" style="shape=image;verticalLabelPosition=bottom;verticalAlign=top;imageAspect=1;aspect=fixed;image=${drawioImg}" vertex="1" parent="1">`,
    `<mxGeometry x="80" y="60" width="${w}" height="${h}" as="geometry"/>`,
    '</mxCell>',
    '</root>',
    '</mxGraphModel>',
  ].join('');
}

export function clearDiagramSourceCacheForTests(): void {
  memoryCache.clear();
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(STORAGE_KEY);
    }
  } catch {
    // ignore
  }
}
