import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { DeleteTextbookModal } from '../../src/components/textbook/DeleteTextbookModal';
import type { TextbookFile } from '../../src/types';

function makeBook(overrides: Partial<TextbookFile> = {}): TextbookFile {
  return {
    id: 'doc-1',
    name: 'HH2-10 (2).docx',
    size: '1.2 MB',
    type: 'docx',
    status: 'ready',
    progress: 100,
    uploadedAt: '2026-12-30T00:00:00Z',
    versionNumber: 1,
    versionCount: 1,
    ...overrides,
  } as TextbookFile;
}

describe('DeleteTextbookModal version-aware copy', () => {
  it('shows simple delete copy when book has only 1 version (fixedVersionOnly=false)', () => {
    const html = renderToStaticMarkup(
      React.createElement(DeleteTextbookModal, {
        isOpen: true,
        book: makeBook({ versionCount: 1, versionNumber: 1 }),
        fixedVersionOnly: false,
        onClose: vi.fn(),
        onConfirmDelete: vi.fn(),
      })
    );

    expect(html).toContain('Xác nhận xóa giáo trình');
    expect(html).toContain('Xóa giáo trình');
    expect(html).toContain('Giáo trình này sẽ bị xóa vĩnh viễn khỏi kho cá nhân.');
    expect(html).not.toContain('Phiên bản v1');
    expect(html).not.toContain('Chỉ xóa phiên bản');
    expect(html).not.toContain('Xóa toàn bộ');
    expect(html).toContain('bg-rose-600 hover:bg-rose-700');
    expect(html).not.toContain('bg-amber-600');
  });

  it('shows simple delete copy when book has only 1 version (fixedVersionOnly=true)', () => {
    const html = renderToStaticMarkup(
      React.createElement(DeleteTextbookModal, {
        isOpen: true,
        book: makeBook({ versionCount: 1, versionNumber: 1 }),
        fixedVersionOnly: true,
        onClose: vi.fn(),
        onConfirmDelete: vi.fn(),
      })
    );

    expect(html).toContain('Xác nhận xóa giáo trình');
    expect(html).toContain('Xóa giáo trình');
    expect(html).not.toContain('Phiên bản v1');
    expect(html).not.toContain('Chỉ xóa phiên bản');
    expect(html).not.toContain('Xóa toàn bộ');
  });

  it('shows both single-version and lineage options when book has >=2 versions', () => {
    const html = renderToStaticMarkup(
      React.createElement(DeleteTextbookModal, {
        isOpen: true,
        book: makeBook({ versionCount: 2, versionNumber: 1 }),
        fixedVersionOnly: false,
        onClose: vi.fn(),
        onConfirmDelete: vi.fn(),
      })
    );

    expect(html).toContain('Xác nhận xóa giáo trình / Đời sách');
    expect(html).toContain('Chỉ xóa phiên bản v1');
    expect(html).toContain('Xóa toàn bộ (2 bản)');
    expect(html).toContain('Tổng cộng 2 phiên bản trong Đời sách');
    expect(html).toContain('bg-amber-600');
  });

  it('shows specific version copy when deleting one version from lineage modal', () => {
    const html = renderToStaticMarkup(
      React.createElement(DeleteTextbookModal, {
        isOpen: true,
        book: makeBook({ versionCount: 2, versionNumber: 2 }),
        fixedVersionOnly: true,
        onClose: vi.fn(),
        onConfirmDelete: vi.fn(),
      })
    );

    expect(html).toContain('Xác nhận xóa phiên bản v2');
    expect(html).toContain('Chỉ xóa phiên bản v2');
    expect(html).not.toContain('Xóa toàn bộ');
    expect(html).toContain('bg-amber-600');
  });
});
