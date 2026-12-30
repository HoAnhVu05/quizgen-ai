import apiClient from '../../services/apiClient';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export type DocxPreviewBlock =
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'table'; rows: string[][] };

function isPrivateOrLocalHostname(hostname: string): boolean {
  const h = hostname.toLowerCase();
  if (h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0' || h === '::1' || h === '[::1]') {
    return true;
  }
  if (/^10\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(h)) return true;
  if (/^192\.168\.\d{1,3}\.\d{1,3}$/.test(h)) return true;
  const m172 = h.match(/^172\.(\d{1,3})\.\d{1,3}\.\d{1,3}$/);
  if (m172) {
    const second = Number(m172[1]);
    if (second >= 16 && second <= 31) return true;
  }
  return false;
}

export function isProtectedOrLocalUrl(url: string): boolean {
  const raw = (url || '').trim();
  if (!raw) return false;
  if (raw.startsWith('/')) return true;
  if (raw.includes('/api/v1/') || raw.includes('/api/documents')) return true;
  try {
    const parsed = new URL(raw);
    return isPrivateOrLocalHostname(parsed.hostname);
  } catch {
    return false;
  }
}

export function buildInlineStreamUrl(resolvedUrl: string): string {
  const trimmed = (resolvedUrl || '').trim();
  if (!trimmed || trimmed.startsWith('blob:') || trimmed.startsWith('data:')) {
    return trimmed;
  }
  const isAbs = /^https?:\/\//i.test(trimmed);
  const fallbackOrigin =
    typeof window !== 'undefined' && window.location?.origin && window.location.origin !== 'null'
      ? window.location.origin
      : 'http://localhost';
  try {
    const parsed = new URL(trimmed, fallbackOrigin);
    parsed.searchParams.delete('download');
    if (!parsed.searchParams.has('inline')) {
      parsed.searchParams.set('inline', 'true');
    }
    return isAbs ? parsed.toString() : `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    const sep = trimmed.includes('?') ? '&' : '?';
    return trimmed.includes('inline=') ? trimmed : `${trimmed}${sep}inline=true`;
  }
}

export async function openAuthenticatedBlobInNewTab(
  resolvedUrl: string,
  mimeFallback?: string
): Promise<boolean> {
  const trimmed = (resolvedUrl || '').trim();
  if (!trimmed) return false;
  if (trimmed.startsWith('blob:') || trimmed.startsWith('data:')) {
    const win = window.open(trimmed, '_blank', 'noopener,noreferrer');
    return Boolean(win);
  }
  const previewWin = window.open('about:blank', '_blank');
  if (!previewWin) return false;
  try {
    const res = await apiClient.fetch(buildInlineStreamUrl(trimmed));
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const ct = res.headers?.get?.('content-type') || mimeFallback || 'application/octet-stream';
    const rawBlob = await res.blob();
    const typedBlob = rawBlob.type ? rawBlob : new Blob([rawBlob], { type: ct });
    const blobUrl = URL.createObjectURL(typedBlob);
    if (!previewWin.closed) {
      previewWin.location.href = blobUrl;
    }
    setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    return true;
  } catch {
    if (!previewWin.closed) previewWin.close();
    return false;
  }
}

async function inflateDeflateRaw(data: Uint8Array): Promise<Uint8Array> {
  if (typeof DecompressionStream === 'undefined') {
    throw new Error('Trình duyệt hiện tại chưa hỗ trợ giải nén trực tiếp tệp .docx — vui lòng tải về máy.');
  }
  const stream = new DecompressionStream('deflate-raw');
  const writer = stream.writable.getWriter();
  const copy = new Uint8Array(data.byteLength);
  copy.set(data);
  void writer.write(copy).then(() => writer.close());
  const ab = await new Response(stream.readable).arrayBuffer();
  return new Uint8Array(ab);
}

export async function tryExtractZipEntry(arrayBuffer: ArrayBuffer, targetEntryName: string): Promise<Uint8Array | null> {
  const bytes = new Uint8Array(arrayBuffer);
  const view = new DataView(arrayBuffer);
  const minEocd = Math.max(0, bytes.length - 65557);
  let eocdOffset = -1;
  for (let i = bytes.length - 22; i >= minEocd; i--) {
    if (view.getUint32(i, true) === 0x06054b50) {
      eocdOffset = i;
      break;
    }
  }
  if (eocdOffset < 0) {
    throw new Error('Tệp .docx không đúng cấu trúc ZIP hoặc đã bị hỏng.');
  }
  const totalEntries = view.getUint16(eocdOffset + 10, true);
  let cdOffset = view.getUint32(eocdOffset + 16, true);
  const decoder = new TextDecoder('utf-8');
  const wantedLower = targetEntryName.replace(/\\/g, '/').toLowerCase();

  for (let i = 0; i < totalEntries; i++) {
    if (cdOffset + 46 > bytes.length || view.getUint32(cdOffset, true) !== 0x02014b50) {
      break;
    }
    const method = view.getUint16(cdOffset + 10, true);
    const compressedSize = view.getUint32(cdOffset + 20, true);
    const nameLen = view.getUint16(cdOffset + 28, true);
    const extraLen = view.getUint16(cdOffset + 30, true);
    const commentLen = view.getUint16(cdOffset + 32, true);
    const localHeaderOffset = view.getUint32(cdOffset + 42, true);
    const name = decoder.decode(bytes.subarray(cdOffset + 46, cdOffset + 46 + nameLen)).replace(/\\/g, '/');

    if (name === targetEntryName || name.toLowerCase() === wantedLower) {
      if (localHeaderOffset + 30 > bytes.length || view.getUint32(localHeaderOffset, true) !== 0x04034b50) {
        throw new Error('Không đọc được header dữ liệu bên trong tệp .docx.');
      }
      const localNameLen = view.getUint16(localHeaderOffset + 26, true);
      const localExtraLen = view.getUint16(localHeaderOffset + 28, true);
      const dataStart = localHeaderOffset + 30 + localNameLen + localExtraLen;
      const payload = bytes.subarray(dataStart, dataStart + compressedSize);
      if (method === 0) return payload;
      if (method === 8) return await inflateDeflateRaw(payload);
      throw new Error(`Phương thức nén ZIP (${method}) trong tệp .docx chưa được hỗ trợ xem trực tiếp.`);
    }
    cdOffset += 46 + nameLen + extraLen + commentLen;
  }
  return null;
}

export async function extractZipEntry(arrayBuffer: ArrayBuffer, targetEntryName: string): Promise<Uint8Array> {
  const res = await tryExtractZipEntry(arrayBuffer, targetEntryName);
  if (!res) {
    throw new Error(`Không tìm thấy nội dung ${targetEntryName} trong tệp .docx.`);
  }
  return res;
}

export function readParagraphText(pNode: Element): string {
  const parts: string[] = [];
  const walk = (node: Node) => {
    if (node.nodeType !== 1) return;
    const el = node as Element;
    const name = el.localName || el.nodeName;
    if (name === 't') {
      parts.push(el.textContent || '');
      return;
    }
    if (name === 'tab') {
      parts.push('    ');
      return;
    }
    if (name === 'br' || name === 'cr') {
      parts.push('\n');
      return;
    }
    for (let i = 0; i < el.childNodes.length; i++) {
      walk(el.childNodes[i]);
    }
  };
  walk(pNode);
  return normalizeVietnameseLegacyFont(parts.join('')).trim();
}

export function readHeadingLevel(pNode: Element): number {
  const nodes = pNode.getElementsByTagName('*');
  for (let i = 0; i < nodes.length; i++) {
    const el = nodes[i];
    if ((el.localName || el.nodeName) === 'pStyle') {
      const val = el.getAttribute('w:val') || el.getAttribute('val') || '';
      if (/^Title$/i.test(val)) return 1;
      const m = val.match(/^Heading([1-6])$/i);
      if (m) return Number(m[1]);
    }
  }
  return 0;
}

export async function extractDocxBlocks(arrayBuffer: ArrayBuffer): Promise<DocxPreviewBlock[]> {
  const xmlBytes = await extractZipEntry(arrayBuffer, 'word/document.xml');
  const xmlText = new TextDecoder('utf-8').decode(xmlBytes);
  const xmlDoc = new DOMParser().parseFromString(xmlText, 'application/xml');
  if (xmlDoc.getElementsByTagName('parsererror').length > 0) {
    throw new Error('Cấu trúc XML của tệp .docx không hợp lệ.');
  }
  const allNodes = xmlDoc.getElementsByTagName('*');
  let bodyNode: Element | null = null;
  for (let i = 0; i < allNodes.length; i++) {
    if ((allNodes[i].localName || allNodes[i].nodeName) === 'body') {
      bodyNode = allNodes[i];
      break;
    }
  }
  if (!bodyNode) return [];

  const blocks: DocxPreviewBlock[] = [];
  for (let i = 0; i < bodyNode.childNodes.length; i++) {
    const child = bodyNode.childNodes[i];
    if (child.nodeType !== 1) continue;
    const el = child as Element;
    const tag = el.localName || el.nodeName;
    if (tag === 'p') {
      const text = readParagraphText(el);
      if (!text) continue;
      const level = readHeadingLevel(el);
      blocks.push(level > 0 ? { kind: 'heading', level, text } : { kind: 'paragraph', text });
    } else if (tag === 'tbl') {
      const rows: string[][] = [];
      for (let r = 0; r < el.childNodes.length; r++) {
        const rNode = el.childNodes[r];
        if (rNode.nodeType !== 1) continue;
        const rEl = rNode as Element;
        if ((rEl.localName || rEl.nodeName) !== 'tr') continue;
        const cells: string[] = [];
        for (let c = 0; c < rEl.childNodes.length; c++) {
          const cNode = rEl.childNodes[c];
          if (cNode.nodeType !== 1) continue;
          const cEl = cNode as Element;
          if ((cEl.localName || cEl.nodeName) !== 'tc') continue;
          const cellParas: string[] = [];
          for (let k = 0; k < cEl.childNodes.length; k++) {
            const pNode = cEl.childNodes[k];
            if (pNode.nodeType === 1 && ((pNode as Element).localName || pNode.nodeName) === 'p') {
              const pTxt = readParagraphText(pNode as Element);
              if (pTxt) cellParas.push(pTxt);
            }
          }
          cells.push(cellParas.join('\n'));
        }
        if (cells.length > 0) rows.push(cells);
      }
      if (rows.length > 0) blocks.push({ kind: 'table', rows });
    }
  }
  return blocks;
}
