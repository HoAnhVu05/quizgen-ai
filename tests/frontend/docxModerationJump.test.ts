import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { ModerationEvidenceList } from '../../src/components/common/ModerationEvidenceList';
import { ModerationInlineDocxViewer } from '../../src/components/common/ModerationInlineDocxViewer';
import { extractDocxBlocksWithMedia } from '../../src/components/docpreview/docxRichMediaParser';

/** Build an uncompressed (STORE method=0) ZIP ArrayBuffer in pure JS for deterministic Node/jsdom tests. */
function buildStoredZip(entries: Array<{ name: string; data: Uint8Array }>): ArrayBuffer {
  const enc = new TextEncoder();
  const localParts: Uint8Array[] = [];
  const cdParts: Uint8Array[] = [];
  let offset = 0;

  for (const entry of entries) {
    const nameBytes = enc.encode(entry.name);
    const data = entry.data;
    const lh = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(lh.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(8, 0, true); // STORE
    lv.setUint32(18, data.length, true);
    lv.setUint32(22, data.length, true);
    lv.setUint16(26, nameBytes.length, true);
    lh.set(nameBytes, 30);
    localParts.push(lh, data);

    const cd = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(cd.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(10, 0, true);
    cv.setUint32(20, data.length, true);
    cv.setUint32(24, data.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint32(42, offset, true);
    cd.set(nameBytes, 46);
    cdParts.push(cd);

    offset += lh.length + data.length;
  }

  const cdStart = offset;
  const cdSize = cdParts.reduce((s, b) => s + b.length, 0);
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(8, entries.length, true);
  ev.setUint16(10, entries.length, true);
  ev.setUint32(12, cdSize, true);
  ev.setUint32(16, cdStart, true);

  const total = cdStart + cdSize + eocd.length;
  const out = new Uint8Array(total);
  let pos = 0;
  for (const p of [...localParts, ...cdParts, eocd]) {
    out.set(p, pos);
    pos += p.length;
  }
  return out.buffer;
}

describe('DOCX moderation locator & inline jump viewer', () => {
  it('extractDocxBlocksWithMedia parses pages and embedded images with mediaPath', async () => {
    const enc = new TextEncoder();
    const rels =
      '<?xml version="1.0" encoding="UTF-8"?>' +
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      '<Relationship Id="rId7" Target="media/image1.png"/>' +
      '</Relationships>';
    const docXml =
      '<?xml version="1.0" encoding="UTF-8"?>' +
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" ' +
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' +
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">' +
      '<w:body>' +
      '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chương 1</w:t></w:r></w:p>' +
      '<w:p><w:r><w:br w:type="page"/></w:r></w:p>' +
      '<w:p><w:r><w:t>Nội dung trang 2</w:t></w:r><w:r><w:drawing><a:blip r:embed="rId7"/></w:drawing></w:r></w:p>' +
      '</w:body></w:document>';
    const tinyPng = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]);
    const zipBuf = buildStoredZip([
      { name: 'word/_rels/document.xml.rels', data: enc.encode(rels) },
      { name: 'word/document.xml', data: enc.encode(docXml) },
      { name: 'word/media/image1.png', data: tinyPng },
    ]);

    const blocks = await extractDocxBlocksWithMedia(zipBuf);
    expect(blocks.some((b) => b.kind === 'heading' && b.page === 1 && b.text === 'Chương 1')).toBe(true);
    const imgBlock = blocks.find((b) => b.kind === 'image');
    expect(imgBlock).toBeDefined();
    expect(imgBlock?.page).toBe(2);
    if (imgBlock?.kind === 'image') {
      expect(imgBlock.mediaPath).toBe('word/media/image1.png');
      expect(imgBlock.dataUrl.startsWith('data:image/png;base64,')).toBe(true);
    }
  });

  it('ModerationEvidenceList shows DOCX jump button even before page backfill and with page number', () => {
    const htmlWithPage = renderToStaticMarkup(
      React.createElement(ModerationEvidenceList, {
        evidenceItems: [
          {
            type: 'visual_image',
            page: 2,
            tileIndex: 1,
            mediaPath: 'word/media/image1.png',
            score: 73,
            note: 'Trang 2 · Ô #1 — phát hiện hình ảnh vi phạm',
          },
        ],
        inlinePages: [],
        summaryText: '',
        targetPdfPage: 2,
        hasPhysicalFile: true,
        isPdf: false,
        isDocx: true,
        isSensitive: true,
        revealSensitive: false,
        blurCls: 'blur-sm',
        onRevealSensitive: vi.fn(),
        onJumpToPage: vi.fn(),
      })
    );
    expect(htmlWithPage).toContain('Mở Trang 2 (DOCX)');
    expect(htmlWithPage).toContain('moderation-violation-jump-page-btn-0');

    const htmlNoPage = renderToStaticMarkup(
      React.createElement(ModerationEvidenceList, {
        evidenceItems: [{ type: 'visual_image', page: null, tileIndex: 1, score: 73 }],
        inlinePages: [],
        summaryText: '',
        targetPdfPage: null,
        hasPhysicalFile: true,
        isPdf: false,
        isDocx: true,
        isSensitive: true,
        revealSensitive: false,
        blurCls: 'blur-sm',
        onRevealSensitive: vi.fn(),
        onJumpToPage: vi.fn(),
      })
    );
    expect(htmlNoPage).toContain('Mở vị trí trong DOCX');
  });

  it('ModerationInlineDocxViewer highlights target mediaPath and blurs sensitive image until revealed', () => {
    const html = renderToStaticMarkup(
      React.createElement(ModerationInlineDocxViewer, {
        blocks: [
          { kind: 'paragraph', text: 'Đoạn mở đầu', page: 1 },
          { kind: 'image', mediaPath: 'word/media/image1.png', dataUrl: 'data:image/png;base64,AA==', alt: 'image1.png', page: 2 },
        ],
        fileName: 'HH2-10 (2).docx',
        focusPage: 2,
        focusMediaPath: 'word/media/image1.png',
        isSensitive: true,
        revealSensitive: false,
        onRevealSensitive: vi.fn(),
        onClose: vi.fn(),
      })
    );
    expect(html).toContain('Vị trí ảnh vi phạm (Trang 2)');
    expect(html).toContain('data-docx-media-path="word/media/image1.png"');
    expect(html).toContain('blur-md');
    expect(html).toContain('moderation-violation-inline-docx-close-btn');
  });
});
