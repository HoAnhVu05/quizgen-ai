import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient from '../../src/services/apiClient';
import {
  buildInlineStreamUrl,
  extractDocxBlocks,
  isProtectedOrLocalUrl,
} from '../../src/components/docpreview/docxBrowserParser';
import { DocumentPreviewModal } from '../../src/components/DocumentPreviewModal';
import { InlineSourceDocReader } from '../../src/components/review/InlineSourceDocReader';
import { ModerationViolationModal } from '../../src/components/common/ModerationViolationModal';
import { TextbookStatusCell } from '../../src/components/textbook/TextbookStatusCell';

vi.mock('../../src/services/apiClient', () => {
  const mockFetch = vi.fn();
  const mockGet = vi.fn();
  const mockClient = {
    fetch: mockFetch,
    get: mockGet,
    getAccessToken: () => 'test-token',
  };
  return {
    API_BASE: '/api/v1',
    resolveApiUrl: (u: string) => u,
    apiClient: mockClient,
    default: mockClient,
  };
});

/** Build a valid minimal stored ZIP (method 0) containing one entry. */
function buildStoredZip(entryName: string, content: string): ArrayBuffer {
  const encoder = new TextEncoder();
  const nameBytes = encoder.encode(entryName);
  const dataBytes = encoder.encode(content);
  const localSize = 30 + nameBytes.length + dataBytes.length;
  const cdSize = 46 + nameBytes.length;
  const totalSize = localSize + cdSize + 22;
  const buf = new ArrayBuffer(totalSize);
  const bytes = new Uint8Array(buf);
  const view = new DataView(buf);

  // Local file header
  view.setUint32(0, 0x04034b50, true);
  view.setUint16(4, 20, true);
  view.setUint16(8, 0, true); // stored
  view.setUint32(18, dataBytes.length, true);
  view.setUint32(22, dataBytes.length, true);
  view.setUint16(26, nameBytes.length, true);
  bytes.set(nameBytes, 30);
  bytes.set(dataBytes, 30 + nameBytes.length);

  // Central directory header
  const cdStart = localSize;
  view.setUint32(cdStart, 0x02014b50, true);
  view.setUint16(cdStart + 4, 20, true);
  view.setUint16(cdStart + 6, 20, true);
  view.setUint16(cdStart + 10, 0, true);
  view.setUint32(cdStart + 20, dataBytes.length, true);
  view.setUint32(cdStart + 24, dataBytes.length, true);
  view.setUint16(cdStart + 28, nameBytes.length, true);
  view.setUint32(cdStart + 42, 0, true);
  bytes.set(nameBytes, cdStart + 46);

  // End of central directory
  const eocdStart = cdStart + cdSize;
  view.setUint32(eocdStart, 0x06054b50, true);
  view.setUint16(eocdStart + 8, 1, true);
  view.setUint16(eocdStart + 10, 1, true);
  view.setUint32(eocdStart + 12, cdSize, true);
  view.setUint32(eocdStart + 16, cdStart, true);

  return buf;
}

async function flushPromises(ticks = 6): Promise<void> {
  for (let i = 0; i < ticks; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe('Wave 8A — DocumentPreviewModal, InlineSourceDocReader & ModerationViolationModal', () => {
  let container: HTMLDivElement;
  let root: Root;
  const origCreateObjectURL = Object.getOwnPropertyDescriptor(URL, 'createObjectURL');
  const origRevokeObjectURL = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL');
  let blobSeq = 0;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    blobSeq = 0;
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(() => `blob:mock-${++blobSeq}`),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(),
    });
    vi.mocked(apiClient.fetch).mockReset();
    vi.mocked(apiClient.get).mockReset();
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    if (origCreateObjectURL) Object.defineProperty(URL, 'createObjectURL', origCreateObjectURL);
    else delete (URL as any).createObjectURL;
    if (origRevokeObjectURL) Object.defineProperty(URL, 'revokeObjectURL', origRevokeObjectURL);
    else delete (URL as any).revokeObjectURL;
    vi.restoreAllMocks();
  });

  it('docxBrowserParser classifies URLs, builds inline stream URLs & parses stored DOCX XML', async () => {
    expect(isProtectedOrLocalUrl('/api/v1/documents/d1/stream')).toBe(true);
    expect(isProtectedOrLocalUrl('http://localhost:8000/file.docx')).toBe(true);
    expect(isProtectedOrLocalUrl('https://quizgen.example.com/api/v1/documents/1/stream')).toBe(true);
    expect(isProtectedOrLocalUrl('https://192.168.1.5/doc.docx')).toBe(true);
    expect(isProtectedOrLocalUrl('https://cdn.public.org/sample.pdf')).toBe(false);

    expect(buildInlineStreamUrl('/api/v1/documents/1/download?download=true')).toBe(
      '/api/v1/documents/1/download?inline=true'
    );
    expect(buildInlineStreamUrl('blob:https://example.com/abc')).toBe('blob:https://example.com/abc');

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
      <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
        <w:body>
          <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chương 1: Giới thiệu</w:t></w:r></w:p>
          <w:p><w:r><w:t>Đoạn văn bản mẫu.</w:t></w:r></w:p>
          <w:tbl>
            <w:tr><w:tc><w:p><w:r><w:t>Cột A</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Cột B</w:t></w:r></w:p></w:tc></w:tr>
            <w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>2</w:t></w:r></w:p></w:tc></w:tr>
          </w:tbl>
        </w:body>
      </w:document>`;
    const blocks = await extractDocxBlocks(buildStoredZip('word/document.xml', xml));
    expect(blocks).toEqual([
      { kind: 'heading', level: 1, text: 'Chương 1: Giới thiệu' },
      { kind: 'paragraph', text: 'Đoạn văn bản mẫu.' },
      { kind: 'table', rows: [['Cột A', 'Cột B'], ['1', '2']] },
    ]);
  });

  it('OfficeLiveViewer renders protected .docx, .txt, and .doc fallback natively without Google Docs Viewer', async () => {
    const docxXml = `<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body><w:p><w:r><w:t>Nội dung giáo trình Word nội bộ</w:t></w:r></w:p></w:body></w:document>`;
    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }),
      arrayBuffer: async () => buildStoredZip('word/document.xml', docxXml),
    } as any);

    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-w/stream',
          fileName: 'BaiGiang.docx',
          initialOpenLive: true,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });
    await flushPromises();
    expect(container.textContent).toContain('Nội dung giáo trình Word nội bộ');
    expect(container.querySelector('iframe[src*="docs.google.com"]')).toBeNull();

    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'text/plain; charset=utf-8' }),
      arrayBuffer: async () => new TextEncoder().encode('Dòng văn bản thuần').buffer,
    } as any);

    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-t/stream',
          fileName: 'GhiChu.txt',
          initialOpenLive: true,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });
    await flushPromises();
    expect(container.textContent).toContain('Dòng văn bản thuần');
    expect(container.querySelector('iframe[src*="docs.google.com"]')).toBeNull();

    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-ppt/stream',
          fileName: 'Slide.pptx',
          initialOpenLive: true,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });
    await flushPromises();
    expect(container.textContent).toContain('Chưa hỗ trợ xem trực tiếp');
    expect(container.querySelector('iframe[src*="docs.google.com"]')).toBeNull();
  });

  it('PdfPreviewView avoids raw unauthenticated open-newtab href and revokes blob URL on unmount', async () => {
    let resolveFetch!: (val: any) => void;
    vi.mocked(apiClient.fetch).mockImplementationOnce(
      () => new Promise((r) => { resolveFetch = r; })
    );

    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-pdf/stream',
          fileName: 'GiaoTrinh.pdf',
          allowDownload: true,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });

    const linkBefore = container.querySelector('[data-testid="docpreview-pdf-open-newtab-link"]') as HTMLAnchorElement;
    expect(linkBefore.getAttribute('href')).toBe('#');

    resolveFetch({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/pdf' }),
      blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
    });
    await flushPromises();

    const linkAfter = container.querySelector('[data-testid="docpreview-pdf-open-newtab-link"]') as HTMLAnchorElement;
    expect(linkAfter.getAttribute('href')).toContain('blob:mock-1');

    act(() => {
      root.unmount();
    });
    root = createRoot(container);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-1');
  });

  it('ImageLightboxView fetches protected API images through apiClient and revokes blob URL', async () => {
    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      blob: async () => new Blob(['img'], { type: 'image/png' }),
    } as any);

    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/img-1/stream',
          fileName: 'SoDo.png',
          fileType: 'image/png',
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });
    await flushPromises();

    expect(apiClient.fetch).toHaveBeenCalledWith('/api/v1/documents/documents/img-1/stream');
    const img = container.querySelector('img');
    expect(img?.getAttribute('src')).toBe('blob:mock-1');

    act(() => {
      root.unmount();
    });
    root = createRoot(container);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-1');
  });

  it('InlineSourceDocReader handles extensionless PDF, falls back cleanly on non-PDF stream & shows chunk retry on error', async () => {
    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/pdf' }),
      blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
    } as any);

    act(() => {
      root.render(
        React.createElement(InlineSourceDocReader, {
          docId: 'doc-noext-pdf',
          docName: 'Giáo trình Toán C1',
          initialPage: 5,
          apiBase: '/api/v1',
          onOpenFullModal: () => {},
        })
      );
    });
    await flushPromises();
    const iframe = container.querySelector('iframe');
    expect(iframe?.getAttribute('src')).toContain('#page=5');

    // Non-PDF stream triggers switch to text tab + primary chunks endpoint error + retry button
    vi.mocked(apiClient.fetch)
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        headers: new Headers({
          'content-type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        }),
        blob: async () => new Blob(['pk'], { type: 'application/octet-stream' }),
      } as any)
      .mockResolvedValueOnce({ ok: false, status: 500 } as any)
      .mockResolvedValueOnce({ ok: false, status: 404 } as any);

    act(() => {
      root.render(
        React.createElement(InlineSourceDocReader, {
          docId: 'doc-noext-docx',
          docName: 'Giáo trình không đuôi',
          apiBase: '/api/v1',
          onOpenFullModal: () => {},
        })
      );
    });
    await flushPromises(10);

    expect(apiClient.fetch).toHaveBeenCalledWith('/api/v1/documents/documents/doc-noext-docx/chunks?limit=500');
    expect(container.querySelector('[data-testid="review-reader-retry-chunks-btn"]')).not.toBeNull();
  });

  it('ModerationViolationModal merges pages, renders jump button, falls back to inline PDF when popup blocked & handles missing physical file', async () => {
    vi.spyOn(window, 'open').mockReturnValue(null);
    vi.mocked(apiClient.get).mockResolvedValueOnce({
      documentId: 'mod-1',
      name: 'Tailieu.pdf',
      ext: 'pdf',
      status: 'quarantined',
      totalPages: 20,
      moderationCategory: 'manga_comic',
      moderationReason: 'Phát hiện truyện tranh',
      hasPhysicalFile: true,
      evidence: {
        summary: 'Phát hiện truyện tranh',
        category: 'manga_comic',
        totalPages: 20,
        items: [{ type: 'keyword', page: 3, snippet: 'Chap 1' }],
      },
      inlinePreviewPages: [{ page: 7, text: 'Nội dung trang 7' }],
    });
    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: true,
      status: 200,
      blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
    } as any);

    act(() => {
      root.render(
        React.createElement(ModerationViolationModal, {
          documentId: 'mod-1',
          onClose: () => {},
        })
      );
    });
    await flushPromises();

    expect(document.body.querySelector('[data-testid="moderation-violation-page-chip-3"]')).not.toBeNull();
    expect(document.body.querySelector('[data-testid="moderation-violation-page-chip-7"]')).not.toBeNull();
    expect(document.body.querySelector('[data-testid="moderation-violation-jump-page-btn-0"]')).not.toBeNull();

    const openBtn = document.body.querySelector('[data-testid="moderation-violation-open-pdf-btn"]') as HTMLButtonElement;
    act(() => { openBtn.click(); });
    await flushPromises();

    expect(document.body.querySelector('iframe[src*="blob:mock-1#page=3"]')).not.toBeNull();
    expect(document.body.querySelector('[data-testid="moderation-violation-inline-pdf-close-btn"]')).not.toBeNull();

    // Missing physical file case
    vi.mocked(apiClient.get).mockResolvedValueOnce({
      documentId: 'mod-2',
      name: 'DaXoa.docx',
      ext: 'docx',
      status: 'rejected_final',
      totalPages: 10,
      moderationCategory: 'unrelated_junk',
      moderationReason: 'Tệp rác',
      hasPhysicalFile: false,
      evidence: { summary: 'Tệp rác', category: 'unrelated_junk', totalPages: 10, items: [] },
      inlinePreviewPages: [],
    });

    act(() => {
      root.render(
        React.createElement(ModerationViolationModal, {
          documentId: 'mod-2',
          onClose: () => {},
        })
      );
    });
    await flushPromises();

    expect(document.body.textContent).toContain('Tệp gốc đã được dọn khỏi máy chủ');
    expect(document.body.textContent).not.toContain('bấm Tải tệp gốc');
  });

  it('TextbookStatusCell shows inspect violation button for legacy moderation-rejected error status', () => {
    act(() => {
      root.render(
        React.createElement(TextbookStatusCell, {
          item: {
            id: 'legacy-err-1',
            name: 'ViPham.pdf',
            status: 'error',
            errorMessage: 'Tài liệu vi phạm quy chuẩn học liệu',
          },
          onInspectViolation: () => {},
        })
      );
    });

    expect(container.querySelector('[data-testid="textbook-status-inspect-violation-btn-legacy-err-1"]')).not.toBeNull();
  });
});
