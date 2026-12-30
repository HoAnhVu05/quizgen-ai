import {
  extractZipEntry,
  readHeadingLevel,
  readParagraphText,
  tryExtractZipEntry,
} from './docxBrowserParser';

export type DocxRichBlock =
  | { kind: 'heading'; level: number; text: string; page: number }
  | { kind: 'paragraph'; text: string; page: number }
  | { kind: 'table'; rows: string[][]; page: number }
  | { kind: 'image'; mediaPath: string; dataUrl: string; alt: string; page: number };

const DOCX_IMAGE_MIME: Record<string, string> = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  gif: 'image/gif',
  bmp: 'image/bmp',
};

function bytesToBase64(bytes: Uint8Array): string {
  const chunk = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, Math.min(bytes.length, i + chunk)));
  }
  return btoa(binary);
}

function normalizeDocxMediaTarget(target: string): string {
  const clean = (target || '').trim().replace(/\\/g, '/');
  if (!clean) return '';
  const prefixed = clean.startsWith('/')
    ? clean.replace(/^\/+/, '')
    : clean.startsWith('word/')
      ? clean
      : `word/${clean.replace(/^\.\//, '')}`;
  const parts: string[] = [];
  for (const seg of prefixed.split('/')) {
    if (!seg || seg === '.') continue;
    if (seg === '..') { parts.pop(); continue; }
    parts.push(seg);
  }
  return parts.join('/');
}

function extractNodeImageRelIds(el: Element): string[] {
  const rids: string[] = [];
  const all = el.getElementsByTagName('*');
  for (let i = 0; i < all.length; i++) {
    const node = all[i];
    const lname = node.localName || node.nodeName;
    if (lname !== 'blip' && lname !== 'imagedata') continue;
    const rid =
      node.getAttribute('r:embed') ||
      node.getAttribute('embed') ||
      node.getAttribute('r:link') ||
      node.getAttribute('link') ||
      node.getAttribute('r:id') ||
      node.getAttribute('id') ||
      '';
    if (rid.trim()) rids.push(rid.trim());
  }
  return rids;
}

function countExplicitBreaks(el: Element): number {
  let breaks = 0;
  const all = el.getElementsByTagName('*');
  for (let i = 0; i < all.length; i++) {
    const node = all[i];
    const lname = node.localName || node.nodeName;
    if (lname === 'lastRenderedPageBreak') {
      breaks += 1;
    } else if (lname === 'br') {
      const bType = (node.getAttribute('w:type') || node.getAttribute('type') || '').toLowerCase();
      if (bType === 'page') breaks += 1;
    }
  }
  return breaks;
}

export async function extractDocxBlocksWithMedia(arrayBuffer: ArrayBuffer): Promise<DocxRichBlock[]> {
  const xmlBytes = await extractZipEntry(arrayBuffer, 'word/document.xml');
  const xmlText = new TextDecoder('utf-8').decode(xmlBytes);
  const xmlDoc = new DOMParser().parseFromString(xmlText, 'application/xml');
  if (xmlDoc.getElementsByTagName('parsererror').length > 0) {
    throw new Error('Cấu trúc XML của tệp .docx không hợp lệ.');
  }

  const relMap = new Map<string, string>();
  const relsBytes = await tryExtractZipEntry(arrayBuffer, 'word/_rels/document.xml.rels');
  if (relsBytes) {
    const relsDoc = new DOMParser().parseFromString(new TextDecoder('utf-8').decode(relsBytes), 'application/xml');
    const relNodes = relsDoc.getElementsByTagName('*');
    for (let i = 0; i < relNodes.length; i++) {
      const n = relNodes[i];
      if ((n.localName || n.nodeName) !== 'Relationship') continue;
      const id = (n.getAttribute('Id') || '').trim();
      const target = normalizeDocxMediaTarget(n.getAttribute('Target') || '');
      if (id && target.toLowerCase().startsWith('word/media/')) {
        relMap.set(id, target);
      }
    }
  }

  let bodyNode: Element | null = null;
  const allNodes = xmlDoc.getElementsByTagName('*');
  let hasExplicitBreaks = false;
  for (let i = 0; i < allNodes.length; i++) {
    const lname = allNodes[i].localName || allNodes[i].nodeName;
    if (!bodyNode && lname === 'body') bodyNode = allNodes[i];
    if (lname === 'lastRenderedPageBreak') hasExplicitBreaks = true;
    else if (
      lname === 'br' &&
      (allNodes[i].getAttribute('w:type') || allNodes[i].getAttribute('type') || '').toLowerCase() === 'page'
    ) {
      hasExplicitBreaks = true;
    }
  }
  if (!bodyNode) return [];

  const mediaUrlCache = new Map<string, string | null>();
  const resolveMediaDataUrl = async (mediaPath: string): Promise<string | null> => {
    const key = mediaPath.toLowerCase();
    if (mediaUrlCache.has(key)) return mediaUrlCache.get(key) || null;
    const ext = key.split('.').pop() || '';
    const mime = DOCX_IMAGE_MIME[ext];
    if (!mime) { mediaUrlCache.set(key, null); return null; }
    const raw = await tryExtractZipEntry(arrayBuffer, mediaPath);
    if (!raw || raw.byteLength === 0 || raw.byteLength > 6 * 1024 * 1024) {
      mediaUrlCache.set(key, null);
      return null;
    }
    const url = `data:${mime};base64,${bytesToBase64(raw)}`;
    mediaUrlCache.set(key, url);
    return url;
  };

  const blocks: DocxRichBlock[] = [];
  let explicitPage = 1;
  let charCount = 0;
  const currentPage = () => (hasExplicitBreaks ? explicitPage : 1 + Math.floor(charCount / 1500));

  for (let i = 0; i < bodyNode.childNodes.length; i++) {
    const child = bodyNode.childNodes[i];
    if (child.nodeType !== 1) continue;
    const el = child as Element;
    const tag = el.localName || el.nodeName;
    if (tag === 'p') {
      const breaksInPara = countExplicitBreaks(el);
      const text = readParagraphText(el);
      const rids = extractNodeImageRelIds(el);
      if (breaksInPara > 0 && !text && rids.length === 0) {
        explicitPage += breaksInPara;
        continue;
      }
      const pageBefore = currentPage();
      if (text) {
        const level = readHeadingLevel(el);
        blocks.push(
          level > 0
            ? { kind: 'heading', level, text, page: pageBefore }
            : { kind: 'paragraph', text, page: pageBefore }
        );
        charCount += text.length;
      }
      for (const rid of rids) {
        const mediaPath = relMap.get(rid);
        if (!mediaPath) continue;
        const dataUrl = await resolveMediaDataUrl(mediaPath);
        if (dataUrl) {
          blocks.push({
            kind: 'image',
            mediaPath,
            dataUrl,
            alt: mediaPath.split('/').pop() || 'Ảnh trong tài liệu',
            page: pageBefore,
          });
        }
      }
      if (breaksInPara > 0) explicitPage += breaksInPara;
    } else if (tag === 'tbl') {
      const pageBefore = currentPage();
      const rows: string[][] = [];
      for (let r = 0; r < el.childNodes.length; r++) {
        const rNode = el.childNodes[r];
        if (rNode.nodeType !== 1 || ((rNode as Element).localName || rNode.nodeName) !== 'tr') continue;
        const cells: string[] = [];
        for (let c = 0; c < rNode.childNodes.length; c++) {
          const cNode = rNode.childNodes[c];
          if (cNode.nodeType !== 1 || ((cNode as Element).localName || cNode.nodeName) !== 'tc') continue;
          const cellParas: string[] = [];
          for (let k = 0; k < cNode.childNodes.length; k++) {
            const pNode = cNode.childNodes[k];
            if (pNode.nodeType === 1 && ((pNode as Element).localName || pNode.nodeName) === 'p') {
              const pTxt = readParagraphText(pNode as Element);
              if (pTxt) cellParas.push(pTxt);
            }
          }
          const cellStr = cellParas.join('\n');
          cells.push(cellStr);
          charCount += cellStr.length;
        }
        if (cells.length > 0) rows.push(cells);
      }
      if (rows.length > 0) blocks.push({ kind: 'table', rows, page: pageBefore });
      for (const rid of extractNodeImageRelIds(el)) {
        const mediaPath = relMap.get(rid);
        if (!mediaPath) continue;
        const dataUrl = await resolveMediaDataUrl(mediaPath);
        if (dataUrl) {
          blocks.push({
            kind: 'image',
            mediaPath,
            dataUrl,
            alt: mediaPath.split('/').pop() || 'Ảnh trong bảng',
            page: pageBefore,
          });
        }
      }
      explicitPage += countExplicitBreaks(el);
    }
  }
  return blocks;
}
