import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import {
  cleanExtractedChunkPreview,
  normalizeVietnameseLegacyFont,
  sanitizeDisplayText,
} from '../../src/utils/vietnameseFontUtils';
import {
  buildDocumentImagePool,
  filterRemainingChunkImages,
  matchInlineFigureImage,
} from '../../src/components/textbook/inspectChunkImageMatcher';
import { InspectChunksModal } from '../../src/components/textbook/InspectChunksModal';
import type { TextbookFile } from '../../src/types';

describe('InspectChunks inline figure matching & math minus preservation', () => {
  it('preserves Unicode minus (−) and multiplication (×) while still decoding real TCVN3', () => {
    const mathSample = 'A. v = \u2212RT ln K\nB. \u0394G0 = K \u00b7 e\u2212RT\nC. A\u00d7B';
    const normalized = normalizeVietnameseLegacyFont(mathSample);
    expect(normalized).toContain('\u2212RT');
    expect(normalized).toContain('e\u2212RT');
    expect(normalized).toContain('A\u00d7B');
    expect(normalized).not.toContain('ưRT');

    const tcvn3Sample = 's¬ ®å tÝn hiÖu';
    expect(normalizeVietnameseLegacyFont(tcvn3Sample)).toBe('sơ đồ tín hiệu');
  });

  it('keeps line breaks before exam question stems and A/B/C/D options', () => {
    const raw =
      'Câu 1: Công thức vận tốc là gì?\nA. v = \u2212RT ln K\nB. v = dC/dt\nC. v = \u0394C/\u0394t\nD. v = \u0394H \u2212 T\u0394S';
    const cleaned = cleanExtractedChunkPreview(raw);
    expect(cleaned).toContain('\nA. v = \u2212RT ln K');
    expect(cleaned).toContain('\nB. v = dC/dt');
    expect(cleaned).toContain('\nC. v = \u0394C/\u0394t');
    expect(cleaned).toContain('\nD. v = \u0394H \u2212 T\u0394S');
  });

  it('suppresses legacy fast-pass duplicate figures on Worker-upgraded pages and matches cross-chunk inline', () => {
    const items = [
      {
        chunkId: 'c-1',
        pageNumber: 16,
        chapter: 'Chương 3',
        text: 'Giải thích\n[HÌNH VẼ: Hình minh họa trang 17 (#1) | Từ khóa trên hình: Br]',
        images: [
          {
            id: 'fast-16',
            url: '/api/v1/documents/images/doc_p16_1.png',
            page: 16,
            caption: 'Hình sơ đồ / minh họa trang 16 (#2)',
          },
          {
            id: 'worker-16',
            url: '/api/v1/documents/images/doc_w_pdf_p_0016_fig1.png',
            page: 16,
            caption: 'Hình minh họa trang 16 (#1)',
          },
        ],
      },
      {
        chunkId: 'c-2',
        pageNumber: 17,
        chapter: 'Chương 3',
        text: 'Nội dung tiếp theo',
        images: [
          {
            id: 'worker-17',
            url: '/api/v1/documents/images/doc_w_pdf_p_0017_fig1.png',
            page: 17,
            caption: 'Hình minh họa trang 17 (#1)',
          },
        ],
      },
    ];

    const pool = buildDocumentImagePool(items);
    expect(pool.suppressedKeys.has('0:0')).toBe(true); // fast-pass dup on page 16 suppressed

    const usedGlobal = new Set<string>();
    const usedLocal0 = new Set<number>();
    const hit = matchInlineFigureImage(
      'Hình minh họa trang 17 (#1)',
      0,
      items[0].images,
      pool,
      usedLocal0,
      usedGlobal,
      1
    );
    expect(hit?.img.id).toBe('worker-17');

    // Chunk 1 should NOT repeat worker-17 in its bottom gallery
    const rem1 = filterRemainingChunkImages(1, 17, items[1].images, new Set<number>(), usedGlobal, pool);
    expect(rem1).toHaveLength(0);

    // Chunk 0 should only keep worker-16 (not suppressed fast-16)
    const rem0 = filterRemainingChunkImages(0, 16, items[0].images, usedLocal0, usedGlobal, pool);
    expect(rem0).toHaveLength(1);
    expect(rem0[0].im.id).toBe('worker-16');

    // Full modal render check: green tag replaced inline by real <img> for worker-17
    const html = renderToStaticMarkup(
      React.createElement(InspectChunksModal, {
        inspectingBook: {
          id: 'doc-1',
          name: 'HH2-10.pdf',
          totalPages: 52,
          chaptersCount: 15,
          status: 'ready',
          workerStatus: 'completed',
        } as TextbookFile,
        onClose: () => {},
        isFetchingChunks: false,
        inspectingChunks: [],
        inspectingChunkItems: items,
      })
    );
    expect(html).toContain('doc_w_pdf_p_0017_fig1.png');
    expect(html).toContain('doc_w_pdf_p_0016_fig1.png');
    expect(html).not.toContain('doc_p16_1.png');
    expect(html).not.toContain('[HÌNH VẼ:');
  });

  it('sanitizeDisplayText is zero-heuristic and normalizeVietnameseLegacyFont protects European names & LaTeX spans', () => {
    const sci =
      'Phương trình Schrödinger, Brønsted, Ångström, Möbius, Büchner, Toàn bộ dung dịch hòa tan và $v = −RT \\ln K$.';
    expect(sanitizeDisplayText(sci)).toBe(sci);
    expect(sanitizeDisplayText('\tan\\phi + \x0crac{1}{2} \uf0ae x')).toBe('\\tan\\phi + \\frac{1}{2} → x');
    // Even raw TCVN3-looking text passed directly to sanitizeDisplayText must NOT be guessed at render time
    expect(sanitizeDisplayText('TOAØN BOÄ')).toBe('TOAØN BOÄ');

    const legacyOut = normalizeVietnameseLegacyFont(sci);
    for (const token of ['Schrödinger', 'Brønsted', 'Ångström', 'Möbius', 'Büchner', 'Toàn bộ', 'hòa tan', '$v = −RT \\ln K$']) {
      expect(legacyOut).toContain(token);
    }
    expect(normalizeVietnameseLegacyFont('TOAØN BOÄ NOÄI DUNG')).toBe('TOÀN BỘ NỘI DUNG');
    expect(normalizeVietnameseLegacyFont('CHUYEÅN ÑOÄNG')).toBe('CHUYỂN ĐỘNG');
    expect(normalizeVietnameseLegacyFont('s¬ ®å tÝn hiÖu')).toBe('sơ đồ tín hiệu');
  });
});
