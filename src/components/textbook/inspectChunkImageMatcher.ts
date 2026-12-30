import { resolveImageUrl } from '../../services/apiClient';

export interface ChunkReaderImageLike {
  id?: string;
  url?: string;
  caption?: string;
  page?: number;
  pageNumber?: number;
}

export interface ChunkReaderItemLike {
  pageNumber: number;
  images?: ChunkReaderImageLike[];
}

export interface InlineChunkImageEntry {
  img: ChunkReaderImageLike;
  origIndex: number;
  chunkIdx: number;
  globalKey: string;
  src: string;
  caption: string;
  pageNumber: number | null;
  figIndex: number | null;
  isWorkerImage: boolean;
  isLegacyFastPassImage: boolean;
}

export interface DocumentImagePool {
  entries: InlineChunkImageEntry[];
  workerPages: Set<number>;
  suppressedKeys: Set<string>;
}

const CAPTION_PAGE_RE = /trang\s+(\d{1,5})/i;
const CAPTION_FIG_IDX_RE = /#\s*(\d{1,4})/;
const WORKER_CAP_RE = /^hình minh họa trang\s+\d+/i;
const LEGACY_FASTPASS_CAP_RE = /^hình sơ đồ\s*\/\s*minh họa trang\s+\d+/i;

export const stripTrailingFigureIndexCollision = (haystack: string, needle: string): boolean => {
  if (!haystack || !needle) return false;
  const h = haystack.toLowerCase().trim();
  const n = needle.toLowerCase().trim();
  if (h === n) return true;
  let pos = 0;
  while ((pos = h.indexOf(n, pos)) !== -1) {
    const afterChar = h[pos + n.length] || '';
    if (!/\d$/.test(n) || !/\d/.test(afterChar)) {
      return true;
    }
    pos += n.length;
  }
  return false;
};

const parsePageFromMeta = (caption: string, fallbackPage?: number | null): number | null => {
  const m = CAPTION_PAGE_RE.exec(caption || '');
  if (m) {
    const p = Number.parseInt(m[1], 10);
    if (Number.isFinite(p) && p > 0) return p;
  }
  if (typeof fallbackPage === 'number' && Number.isFinite(fallbackPage) && fallbackPage > 0) {
    return fallbackPage;
  }
  return null;
};

const parseFigIndex = (caption: string): number | null => {
  const m = CAPTION_FIG_IDX_RE.exec(caption || '');
  if (!m) return null;
  const n = Number.parseInt(m[1], 10);
  return Number.isFinite(n) && n > 0 ? n : null;
};

const toEntry = (
  img: ChunkReaderImageLike,
  chunkIdx: number,
  origIndex: number,
  chunkPage?: number
): InlineChunkImageEntry | null => {
  const src = resolveImageUrl(img.url || '');
  if (!src) return null;
  const caption = (img.caption || '').trim();
  const urlLower = (img.url || '').toLowerCase();
  const isWorkerImage = urlLower.includes('_w_') || WORKER_CAP_RE.test(caption);
  const isLegacyFastPassImage = !urlLower.includes('_w_') && LEGACY_FASTPASS_CAP_RE.test(caption);
  const pageNumber = parsePageFromMeta(caption, img.pageNumber ?? img.page ?? chunkPage);
  return {
    img,
    origIndex,
    chunkIdx,
    globalKey: `${chunkIdx}:${origIndex}`,
    src,
    caption,
    pageNumber,
    figIndex: parseFigIndex(caption),
    isWorkerImage,
    isLegacyFastPassImage,
  };
};

export function buildDocumentImagePool(items: ChunkReaderItemLike[]): DocumentImagePool {
  const entries: InlineChunkImageEntry[] = [];
  const workerPages = new Set<number>();

  items.forEach((item, chunkIdx) => {
    (item.images || []).forEach((img, origIndex) => {
      const entry = toEntry(img, chunkIdx, origIndex, item.pageNumber);
      if (!entry) return;
      entries.push(entry);
      if (entry.isWorkerImage && entry.pageNumber) {
        workerPages.add(entry.pageNumber);
      }
    });
  });

  const suppressedKeys = new Set<string>();
  for (const e of entries) {
    if (e.isLegacyFastPassImage && e.pageNumber && workerPages.has(e.pageNumber)) {
      suppressedKeys.add(e.globalKey);
    }
  }

  return { entries, workerPages, suppressedKeys };
}

function findBestCandidate(
  candidates: InlineChunkImageEntry[],
  captionPart: string,
  tagPage: number | null,
  tagIdx: number | null,
  isAvailable: (e: InlineChunkImageEntry) => boolean,
  allowSingleFallback: boolean
): InlineChunkImageEntry | undefined {
  const capLower = captionPart.trim().toLowerCase();
  const active = candidates.filter(isAvailable);
  if (active.length === 0) return undefined;

  if (capLower) {
    const exact = active.find((e) => e.caption.toLowerCase() === capLower);
    if (exact) return exact;
    const hay = active.find((e) => stripTrailingFigureIndexCollision(captionPart, e.caption));
    if (hay) return hay;
    const rev = active.find((e) => stripTrailingFigureIndexCollision(e.caption, captionPart));
    if (rev) return rev;
  }

  if (tagPage && tagIdx) {
    const byPageAndIdx = active.find((e) => e.pageNumber === tagPage && e.figIndex === tagIdx);
    if (byPageAndIdx) return byPageAndIdx;
  }

  if (tagPage) {
    const byPage = active.filter((e) => e.pageNumber === tagPage);
    if (byPage.length === 1) return byPage[0];
    if (byPage.length > 0 && tagIdx && tagIdx <= byPage.length) {
      return byPage[tagIdx - 1];
    }
  }

  if (allowSingleFallback && active.length >= 1) {
    return active[0];
  }
  return undefined;
}

export function matchInlineFigureImage(
  captionPart: string,
  chunkIdx: number,
  localImages: ChunkReaderImageLike[] | undefined,
  pool: DocumentImagePool,
  usedLocal: Set<number>,
  usedGlobalKeys: Set<string>,
  figTagCount: number
): InlineChunkImageEntry | undefined {
  const tagPage = parsePageFromMeta(captionPart, null);
  const tagIdx = parseFigIndex(captionPart);
  const localEntries = (localImages || [])
    .map((img, origIndex) => toEntry(img, chunkIdx, origIndex))
    .filter((e): e is InlineChunkImageEntry => Boolean(e) && !pool.suppressedKeys.has(e!.globalKey));

  const isLocalAvail = (e: InlineChunkImageEntry) =>
    !usedLocal.has(e.origIndex) && !usedGlobalKeys.has(e.globalKey);

  const localHit = findBestCandidate(localEntries, captionPart, tagPage, tagIdx, isLocalAvail, false);
  if (localHit) {
    usedLocal.add(localHit.origIndex);
    usedGlobalKeys.add(localHit.globalKey);
    return localHit;
  }

  const isGlobalAvail = (e: InlineChunkImageEntry) =>
    !pool.suppressedKeys.has(e.globalKey) && !usedGlobalKeys.has(e.globalKey);

  const globalHit = findBestCandidate(pool.entries, captionPart, tagPage, tagIdx, isGlobalAvail, false);
  if (globalHit) {
    usedGlobalKeys.add(globalHit.globalKey);
    return globalHit;
  }

  if (figTagCount === 1) {
    const fallbackLocal = findBestCandidate(
      localEntries.filter((e) => !tagPage || !e.pageNumber || e.pageNumber === tagPage),
      captionPart,
      tagPage,
      tagIdx,
      isLocalAvail,
      true
    );
    if (fallbackLocal) {
      usedLocal.add(fallbackLocal.origIndex);
      usedGlobalKeys.add(fallbackLocal.globalKey);
      return fallbackLocal;
    }
  }

  return undefined;
}

export function filterRemainingChunkImages(
  chunkIdx: number,
  chunkPage: number,
  images: ChunkReaderImageLike[] | undefined,
  usedLocal: Set<number>,
  usedGlobalKeys: Set<string>,
  pool: DocumentImagePool
): Array<{ im: ChunkReaderImageLike; imIdx: number; src: string }> {
  if (!Array.isArray(images) || images.length === 0) return [];
  const seenSrc = new Set<string>();
  const out: Array<{ im: ChunkReaderImageLike; imIdx: number; src: string }> = [];

  images.forEach((im, imIdx) => {
    const entry = toEntry(im, chunkIdx, imIdx, chunkPage);
    if (!entry) return;
    if (usedLocal.has(imIdx) || usedGlobalKeys.has(entry.globalKey) || pool.suppressedKeys.has(entry.globalKey)) {
      return;
    }
    const dedupKey = entry.src.toLowerCase();
    if (seenSrc.has(dedupKey)) return;
    seenSrc.add(dedupKey);
    out.push({ im, imIdx, src: entry.src });
  });

  return out;
}
