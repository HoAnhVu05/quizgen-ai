import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DocumentPreviewModal } from '../../src/components/DocumentPreviewModal';
import { BookLineageVersionCard, BookVersionNode } from '../../src/components/textbook/BookLineageVersionCard';
import { canDownloadTextbookDoc } from '../../src/utils/docDownloadPolicy';

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  default: {
    fetch: vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
      arrayBuffer: async () => new ArrayBuffer(0),
      text: async () => '',
    })),
    getAccessToken: () => 'test-token',
  },
}));

const makeVersion = (overrides: Partial<BookVersionNode> = {}): BookVersionNode => ({
  id: 'doc-v1',
  userId: 'lec-owner',
  name: 'GiaoTrinh.pdf',
  size: '1.2 MB',
  totalPages: 40,
  chaptersCount: 5,
  status: 'ready',
  progress: 100,
  lineageId: 'lin-1',
  versionNumber: 1,
  isActiveVersion: true,
  isShared: true,
  sharingScope: 'public',
  isOwner: false,
  uploadedAt: '27/12/2026',
  ...overrides,
});

describe('KT-3C [SCRUM-297] Shared document download policy', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:mock-url'),
      revokeObjectURL: vi.fn(),
    });
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    vi.unstubAllGlobals();
  });

  it('canDownloadTextbookDoc matches owner and staff roles accurately', () => {
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'lecturer' })).toBe(false);
    expect(canDownloadTextbookDoc({ isOwner: true }, { id: 'u2', role: 'lecturer' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'admin' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'super_admin' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'head_of_department' })).toBe(true);
    expect(canDownloadTextbookDoc({ userId: 'u1__staff' }, { id: 'u1', role: 'lecturer' })).toBe(true);
    expect(canDownloadTextbookDoc({ userId: 'u1' }, { id: 'u2', role: 'lecturer' })).toBe(false);
  });

  it('DocumentPreviewModal quicklook .docx hides download & open-newtab when allowDownload={false} and keeps preview btn', () => {
    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-1/download?inline=true',
          fileName: 'BaiGiang.docx',
          fileType: 'docx',
          allowDownload: false,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });

    expect(container.querySelector('[data-testid="docpreview-quicklook-preview-btn"]')).not.toBeNull();
    expect(container.querySelector('[data-testid="docpreview-quicklook-download-btn"]')).toBeNull();
    expect(container.querySelector('[data-testid="docpreview-quicklook-open-newtab-link"]')).toBeNull();
    expect(container.textContent).toContain('Tệp được chia sẻ ở chế độ chỉ xem trực tuyến.');
  });

  it('DocumentPreviewModal office live, pdf, excel, and image hide download/open-newtab when allowDownload={false}', () => {
    const cases: Array<{ name: string; type: string; live?: boolean; forbidden: string[] }> = [
      {
        name: 'BaiGiang.docx',
        type: 'docx',
        live: true,
        forbidden: ['docpreview-office-download-btn', 'docpreview-office-open-newtab-link'],
      },
      {
        name: 'GiaoTrinh.pdf',
        type: 'pdf',
        live: true,
        forbidden: [
          'docpreview-pdf-download-btn',
          'docpreview-pdf-error-download-btn',
          'docpreview-pdf-open-newtab-link',
        ],
      },
      {
        name: 'BangDiem.xlsx',
        type: 'xlsx',
        forbidden: ['docpreview-excel-download-btn', 'docpreview-excel-error-download-btn'],
      },
      {
        name: 'SoDo.png',
        type: 'image',
        forbidden: ['docpreview-image-download-btn'],
      },
    ];

    for (const c of cases) {
      act(() => {
        root.render(
          React.createElement(DocumentPreviewModal, {
            isOpen: true,
            fileUrl: '/api/v1/documents/documents/doc-x/download?inline=true',
            fileName: c.name,
            fileType: c.type,
            initialOpenLive: Boolean(c.live),
            allowDownload: false,
            onClose: () => {},
            onDownload: () => {},
          })
        );
      });
      for (const tid of c.forbidden) {
        expect(container.querySelector(`[data-testid="${tid}"]`), `${c.name} should hide ${tid}`).toBeNull();
      }
    }
  });

  it('BookLineageVersionCard hides download button for non-owner non-staff and shows it for owner or staff', () => {
    const noop = () => {};
    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: false }),
          canSetDefault: false,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).toBeNull();

    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: true }),
          canSetDefault: false,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).not.toBeNull();

    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: false }),
          canSetDefault: true,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).not.toBeNull();
  });
});
