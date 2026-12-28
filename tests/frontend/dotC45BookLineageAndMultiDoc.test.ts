import React from 'react';
import { readFileSync, readdirSync } from 'fs';
import { resolve } from 'path';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SmartDeduplicationModal } from '../../src/components/textbook/SmartDeduplicationModal';
import { BookLineageModal } from '../../src/components/textbook/BookLineageModal';
import { ShareEmailModal } from '../../src/components/textbook/ShareEmailModal';
import { MultiDocFocusShowcase } from '../../src/components/aigen/MultiDocFocusShowcase';
import { MessageAttachmentList } from '../../src/components/qgroup/MessageAttachmentList';
import { CopilotFeedbackControls } from '../../src/components/copilot/CopilotFeedbackControls';
import { buildSimilarDuplicateMessage } from '../../src/components/textbook/useTextbookDocuments';
import {
  FOCUSED_BOOK_STORAGE_KEY,
  PRIMARY_BOOK_STORAGE_KEY,
  SELECTED_BOOKS_STORAGE_KEY,
  loadPersistedFocusedBook,
  loadPersistedSelectedBooks,
  persistSelectedBooks,
} from '../../src/components/aigen/selectedBooksStorage';
import type { TextbookFile } from '../../src/types';

const mockFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  default: {
    fetch: (...args: any[]) => mockFetch(...args),
    getAccessToken: () => 'test-token',
  },
  apiClient: {
    fetch: (...args: any[]) => mockFetch(...args),
    getAccessToken: () => 'test-token',
  },
}));

vi.mock('../../src/services/quantaCommandRegistry', () => ({
  runCommand: vi.fn().mockResolvedValue({ ok: true, data: { message: 'ok' } }),
}));

const baseBook: TextbookFile = {
  id: 'doc-v2',
  name: 'HH2-2.pdf',
  size: '3.4 MB',
  totalPages: 29,
  chaptersCount: 6,
  status: 'ready',
  progress: 100,
  uploadedAt: '26/12/2026',
  lineageId: 'lin-hh2',
  versionNumber: 2,
  versionCount: 2,
  isActiveVersion: true,
  isShared: false,
  sharingScope: 'private',
};

let container: HTMLDivElement;
let root: Root;

async function flushPromises() {
  for (let i = 0; i < 6; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

function getByTestId(id: string): HTMLElement {
  const el = container.querySelector(`[data-testid="${id}"]`) as HTMLElement | null;
  if (!el) throw new Error(`Missing element with data-testid="${id}"`);
  return el;
}

describe('Đợt C4.5 — Book Lineage, Multi-Doc UX & Copilot Feedback', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.useRealTimers();
  });

  it('1. SmartDeduplicationModal: hiển thị nhất quán cho 100% containment / 69% jaccard (25 -> 29 trang)', async () => {
    await act(async () => {
      root.render(
        React.createElement(SmartDeduplicationModal, {
          isOpen: true,
          duplicateInfo: {
            type: 'similar_content',
            message: 'Phát hiện phiên bản mới.',
            existingDocument: baseBook,
            newFileName: 'HH2-v2.pdf',
            pendingDocumentId: 'doc-pending-2',
            similarMeta: {
              matchedDocId: 'doc-v1',
              matchedDocName: 'HH2-1.pdf',
              matchedLineageId: 'lin-hh2',
              matchedVersionNumber: 1,
              nextVersionNumber: 2,
              similarityPct: 100,
              containmentPct: 100,
              jaccardPct: 69,
              simhashPct: 80,
              matchedPageCount: 25,
              newPageCount: 29,
              isSameOwner: true,
            },
          },
          onClose: vi.fn(),
          onSelectExisting: vi.fn(),
          onResolveSimilar: vi.fn(),
        })
      );
    });

    const txt = container.textContent || '';
    expect(txt).toContain('Phát hiện phiên bản mới của giáo trình đã có');
    expect(txt).not.toContain('trùng lặp ~100.0%');
    expect(txt).not.toContain('Containment / Jaccard');
    expect(txt).toContain('+4 trang');
    expect(txt).toContain('Chứa 100% bản cũ · Tổng thể 69%');
  });

  it('2. BookLineageModal: nhánh node dọc gọn, đủ nút ngang (không menu •••), chia sẻ riêng từng đời, TextbookStatusCell & chống giật khi parent re-render', async () => {
    const onInspectChunks = vi.fn();
    mockFetch.mockImplementation(async (url: string, init?: any) => {
      if (url.endsWith('/versions')) {
        return {
          ok: true,
          json: async () => ({
            canSetDefault: true,
            versions: [
              {
                id: 'doc-v1',
                name: 'HH2-1.pdf',
                size: '3.0 MB',
                totalPages: 25,
                chaptersCount: 5,
                status: 'ready',
                progress: 100,
                lineageId: 'lin-hh2',
                versionNumber: 1,
                isActiveVersion: true,
                isShared: false,
                sharingScope: 'private',
                uploadedAt: '25/12/2026',
              },
              {
                id: 'doc-v2',
                name: 'HH2-2.pdf',
                size: '3.4 MB',
                totalPages: 29,
                chaptersCount: 6,
                status: 'ready',
                progress: 100,
                lineageId: 'lin-hh2',
                versionNumber: 2,
                isActiveVersion: false,
                isShared: true,
                sharingScope: 'department',
                uploadedAt: '26/12/2026',
              },
              {
                id: 'doc-v3',
                name: 'HH2-3.pdf',
                size: '3.8 MB',
                totalPages: 32,
                chaptersCount: 7,
                status: 'extracting',
                progress: 55,
                stage: 'Đang nhận dạng OCR trang 16/29',
                lineageId: 'lin-hh2',
                versionNumber: 3,
                isActiveVersion: false,
                isShared: false,
                sharingScope: 'private',
                uploadedAt: '26/12/2026',
              },
            ],
          }),
        };
      }
      if (url.includes('/share') && init?.method === 'POST') {
        return { ok: true, json: async () => ({ message: 'Đã chia sẻ riêng phiên bản v1' }) };
      }
      return { ok: true, json: async () => ({}) };
    });

    await act(async () => {
      root.render(
        React.createElement(BookLineageModal, {
          book: baseBook,
          onClose: vi.fn(),
          onUseBook: vi.fn(),
          onViewOriginalDocument: vi.fn(),
          onInspectChunks,
          onShareVersion: vi.fn(),
          onUploadNewVersion: vi.fn(),
          onRefreshDocuments: () => Promise.resolve(),
          onRequestDeleteVersion: vi.fn(),
          onShowToast: vi.fn(),
        })
      );
    });
    await flushPromises();

    // Branch timeline container & circular node dots restored
    const nodeV1 = getByTestId('textbook-lineage-node-doc-v1');
    const nodeV2 = getByTestId('textbook-lineage-node-doc-v2');
    const nodeV3 = getByTestId('textbook-lineage-node-doc-v3');
    expect(nodeV1.parentElement?.className).toContain('before:w-0.5');
    expect(nodeV1.querySelector('span.rounded-full.border-white')).toBeTruthy();
    expect(nodeV2.querySelector('span.rounded-full.border-white')).toBeTruthy();
    expect(nodeV3.querySelector('span.rounded-full.border-white')).toBeTruthy();

    // TextbookStatusCell live progress for extracting version
    expect(container.textContent).toContain('Đang nhận dạng OCR trang 16/29');
    expect(container.textContent).toContain('55%');

    // Per-version privacy labels (v1 private, v2 shared)
    expect(getByTestId('textbook-lineage-share-toggle-doc-v1').textContent).toContain('Riêng tư');
    expect(getByTestId('textbook-lineage-share-toggle-doc-v2').textContent).toContain('Đã chia sẻ Thư viện');

    // No hidden ••• menu button; direct horizontal action buttons visible
    expect(container.querySelector('[data-testid^="textbook-lineage-more-btn-"]')).toBeNull();
    expect(getByTestId('textbook-lineage-share-modal-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-inspect-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-preview-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-download-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-use-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-delete-btn-doc-v1')).toBeTruthy();
    expect(getByTestId('textbook-lineage-set-default-btn-doc-v2')).toBeTruthy();
    expect(container.querySelector('[data-testid="textbook-lineage-set-default-btn-doc-v1"]')).toBeNull();

    // Anti-flicker: re-render with fresh inline callbacks -> MUST NOT re-fetch /versions or flash spinner
    const versionsCallsBefore = mockFetch.mock.calls.filter((c) => String(c[0]).includes('/versions')).length;
    await act(async () => {
      root.render(
        React.createElement(BookLineageModal, {
          book: baseBook,
          onClose: vi.fn(),
          onUseBook: vi.fn(),
          onViewOriginalDocument: vi.fn(),
          onInspectChunks,
          onShareVersion: vi.fn(),
          onUploadNewVersion: vi.fn(),
          onRefreshDocuments: () => Promise.resolve(),
          onRequestDeleteVersion: vi.fn(),
          onShowToast: vi.fn(),
        })
      );
    });
    await flushPromises();
    const versionsCallsAfter = mockFetch.mock.calls.filter((c) => String(c[0]).includes('/versions')).length;
    expect(versionsCallsAfter).toBe(versionsCallsBefore);
    expect(container.textContent).not.toContain('Đang tải danh sách các phiên bản');

    await act(async () => {
      getByTestId('textbook-lineage-inspect-btn-doc-v2').click();
    });
    expect(onInspectChunks).toHaveBeenCalledWith(expect.objectContaining({ id: 'doc-v2', versionNumber: 2 }));

    await act(async () => {
      getByTestId('textbook-lineage-share-toggle-doc-v1').click();
    });
    await flushPromises();

    const versionsCall = mockFetch.mock.calls.find((c) => String(c[0]).includes('/versions'));
    expect(String(versionsCall?.[0] || '')).toContain('/documents/documents/doc-v2/versions');
    const shareCall = mockFetch.mock.calls.find((c) => String(c[0]).includes('/doc-v1/share'));
    expect(shareCall).toBeTruthy();
    expect(String(shareCall[0])).toContain('/documents/documents/doc-v1/share');
    const body = JSON.parse(shareCall[1].body);
    expect(body.apply_scope).toBe('version');
    expect(body.is_shared).toBe(true);
  });

  it('3. ShareEmailModal: cho chọn phiên bản v1/v2 & cảnh báo bản riêng tư trên tab Q-Group', async () => {
    mockFetch.mockImplementation(async (url: string) => {
      if (url.endsWith('/versions')) {
        return {
          ok: true,
          json: async () => ({
            versions: [
              { id: 'doc-v1', name: 'HH2-1.pdf', size: '3.0 MB', totalPages: 25, chaptersCount: 5, status: 'ready', versionNumber: 1, isShared: false, sharingScope: 'private' },
              { id: 'doc-v2', name: 'HH2-2.pdf', size: '3.4 MB', totalPages: 29, chaptersCount: 6, status: 'ready', versionNumber: 2, isShared: true, sharingScope: 'department' },
            ],
          }),
        };
      }
      return { ok: true, json: async () => [] };
    });

    await act(async () => {
      root.render(
        React.createElement(ShareEmailModal, {
          isOpen: true,
          selectedBook: { ...baseBook, isShared: true, sharingScope: 'department' },
          onClose: vi.fn(),
          targetColleagueEmail: '',
          setTargetColleagueEmail: vi.fn(),
          shareEmailMessage: '',
          setShareEmailMessage: vi.fn(),
          onSubmit: vi.fn(),
          onShowToast: vi.fn(),
        })
      );
    });
    await flushPromises();

    const select = getByTestId('share-email-version-select') as HTMLSelectElement;
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set;
      setter?.call(select, 'doc-v1');
      select.dispatchEvent(new Event('change', { bubbles: true }));
    });
    await act(async () => {
      getByTestId('textbook-share-tab-qgroup-btn').click();
    });
    await flushPromises();

    const shareVersionsCall = mockFetch.mock.calls.find((c) => String(c[0]).includes('/versions'));
    expect(String(shareVersionsCall?.[0] || '')).toContain('/documents/documents/doc-v2/versions');
    expect(getByTestId('share-email-auto-share-checkbox')).toBeTruthy();
    expect(container.textContent).toContain('Riêng tư');
  });

  it('4. MultiDocFocusShowcase: bấm chip sách 2 chuyển lên Showcase Card, mở đúng tập gốc & đổi v2 -> v1', async () => {
    const onFocusBook = vi.fn();
    const onViewOriginalDocument = vi.fn();
    const onSwitchBookVersion = vi.fn();
    const doc1 = { id: 'doc-a', name: 'SachA.pdf', status: 'ready' as const, totalPages: 100, chaptersCount: 5, versionNumber: 1, versionCount: 1, isShared: false };
    const doc2 = { id: 'doc-b-v2', name: 'HH2-1.pdf', status: 'ready' as const, totalPages: 29, chaptersCount: 6, versionNumber: 2, versionCount: 2, lineageId: 'lin-b', isShared: true };

    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        versions: [
          { id: 'doc-b-v1', name: 'HH2-1.pdf', versionNumber: 1, totalPages: 25, chaptersCount: 5, isActiveVersion: false, status: 'ready', lineageId: 'lin-b' },
          { id: 'doc-b-v2', name: 'HH2-1.pdf', versionNumber: 2, totalPages: 29, chaptersCount: 6, isActiveVersion: true, status: 'ready', lineageId: 'lin-b' },
        ],
      }),
    });

    await act(async () => {
      root.render(
        React.createElement(MultiDocFocusShowcase, {
          focusedBookId: 'doc-a',
          focusedDocument: doc1,
          selectedBooks: ['doc-a', 'doc-b-v2'],
          allDocuments: [doc1, doc2],
          myDocuments: [doc1],
          sharedDocuments: [doc2],
          focusedChaptersCount: 5,
          totalChaptersCount: 11,
          totalSelectedChaptersCount: 6,
          onFocusBook,
          onSwitchBookVersion,
          onOpenLibraryModal: vi.fn(),
          onViewOriginalDocument,
        })
      );
    });

    await act(async () => {
      getByTestId('aigen-config-focus-book-doc-b-v2-btn').click();
    });
    expect(onFocusBook).toHaveBeenCalledWith('doc-b-v2');

    await act(async () => {
      root.render(
        React.createElement(MultiDocFocusShowcase, {
          focusedBookId: 'doc-b-v2',
          focusedDocument: doc2,
          selectedBooks: ['doc-a', 'doc-b-v2'],
          allDocuments: [doc1, doc2],
          myDocuments: [doc1],
          sharedDocuments: [doc2],
          focusedChaptersCount: 6,
          totalChaptersCount: 11,
          totalSelectedChaptersCount: 6,
          onFocusBook,
          onSwitchBookVersion,
          onOpenLibraryModal: vi.fn(),
          onViewOriginalDocument,
        })
      );
    });

    await act(async () => {
      getByTestId('aigen-config-view-original-btn').click();
    });
    expect(onViewOriginalDocument).toHaveBeenCalledWith('doc-b-v2');

    await act(async () => {
      getByTestId('aigen-config-version-dropdown-btn').click();
    });
    await flushPromises();
    const multiDocVersionsCall = mockFetch.mock.calls.find((c) => String(c[0]).includes('/versions'));
    expect(String(multiDocVersionsCall?.[0] || '')).toContain('/documents/documents/doc-b-v2/versions');
    await act(async () => {
      getByTestId('aigen-config-version-option-doc-b-v1').click();
    });
    expect(onSwitchBookVersion).toHaveBeenCalledWith('doc-b-v2', expect.objectContaining({ id: 'doc-b-v1', versionNumber: 1 }));
  });

  it('5. MessageAttachmentList: bấm Dùng Sinh Đề Ngay ghi quizgen_selected_book_id vào localStorage', async () => {
    const onNavigate = vi.fn();
    await act(async () => {
      root.render(
        React.createElement(MessageAttachmentList, {
          msg: {
            id: 'm-1',
            attachments: [
              {
                id: 'att-0',
                type: 'textbook',
                documentId: 'doc-qgroup-99',
                name: 'GiaoTrinhMang.pdf',
                size: '4.1 MB',
                totalPages: 180,
                versionNumber: 3,
                fileUrl: '/api/v1/documents/documents/doc-qgroup-99/download?inline=true',
              },
            ],
          } as any,
          setPreviewMediaUrl: vi.fn(),
          setPreviewFile: vi.fn(),
          onNavigate,
          onShowToast: vi.fn(),
        })
      );
    });

    expect(container.textContent).toContain('v3');
    await act(async () => {
      getByTestId('qgroup-att-use-textbook-btn-att-0').click();
    });
    expect(localStorage.getItem('quizgen_selected_book_id')).toBe('doc-qgroup-99');
    expect(localStorage.getItem('quizgen_selected_book_name')).toBe('GiaoTrinhMang.pdf');
    expect(onNavigate).toHaveBeenCalledWith('generate');
  });

  it('6. CopilotFeedbackControls (Hạng mục 8): màu xám đơn sắc text-slate-700, thu hồi vote=none & tự ẩn lời cảm ơn', async () => {
    vi.useFakeTimers();
    const onVote = vi.fn();
    await act(async () => {
      root.render(
        React.createElement(CopilotFeedbackControls, {
          messageId: 'bot-1',
          activeVote: undefined,
          onVote,
        })
      );
    });

    await act(async () => {
      getByTestId('copilot-msg-thumbs-up-btn-bot-1').click();
    });
    expect(onVote).toHaveBeenCalledWith('up');
    expect(getByTestId('copilot-feedback-notice-bot-1').textContent).toContain('Cảm ơn góp ý');

    await act(async () => {
      root.render(
        React.createElement(CopilotFeedbackControls, {
          messageId: 'bot-1',
          activeVote: 'up',
          onVote,
        })
      );
    });
    const upBtn = getByTestId('copilot-msg-thumbs-up-btn-bot-1');
    expect(upBtn.className).toContain('text-slate-500');
    expect(upBtn.innerHTML).toContain('fill-slate-300/70');
    expect(upBtn.className).not.toContain('emerald');
    expect(upBtn.className).not.toContain('rose');

    await act(async () => {
      vi.advanceTimersByTime(2500);
    });
    expect(container.querySelector('[data-testid="copilot-feedback-notice-bot-1"]')).toBeNull();

    await act(async () => {
      upBtn.click();
    });
    expect(onVote).toHaveBeenCalledWith('none');
  });

  it('7. buildSimilarDuplicateMessage (C5): không còn câu mâu thuẫn "100.0%" khi containment=100, jaccard=69', () => {
    const newEditionMsg = buildSimilarDuplicateMessage({
      matchedDocId: 'doc-v1',
      matchedDocName: 'HH2-1.pdf',
      matchedLineageId: 'lin-hh2',
      matchedVersionNumber: 1,
      nextVersionNumber: 2,
      similarityPct: 100,
      containmentPct: 100,
      jaccardPct: 69,
      simhashPct: 80,
      matchedPageCount: 25,
      newPageCount: 29,
      isSameOwner: true,
    });
    expect(newEditionMsg).toContain('100%');
    expect(newEditionMsg).toContain('69%');
    expect(newEditionMsg).toContain('kèm phần bổ sung/chỉnh sửa');
    expect(newEditionMsg).not.toContain('100.0%');

    const identicalMsg = buildSimilarDuplicateMessage({
      matchedDocId: 'doc-v1',
      matchedDocName: 'HH2-1.pdf',
      matchedLineageId: 'lin-hh2',
      matchedVersionNumber: 1,
      nextVersionNumber: 2,
      similarityPct: 100,
      containmentPct: 100,
      jaccardPct: 98,
      simhashPct: 99,
      matchedPageCount: 25,
      newPageCount: 25,
      isSameOwner: true,
    });
    expect(identicalMsg).toContain('~98%');
    expect(identicalMsg).not.toContain('100.0%');
  });

  it('8. Modal z-index hierarchy (C5b): toàn bộ modal con mở từ Đời sách nổi trên BookLineageModal (z-[65] > z-50)', () => {
    const read = (p: string) => readFileSync(resolve(process.cwd(), p), 'utf8');
    const uploadScreen = read('src/components/TextbookUploadScreen.tsx');
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeGreaterThan(-1);
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<ShareEmailModal'));
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<InspectChunksModal'));
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<DocumentPreviewModal'));
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<SmartDeduplicationModal'));
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<DeleteTextbookModal'));
    expect(uploadScreen.indexOf('<BookLineageModal')).toBeLessThan(uploadScreen.indexOf('<TextbookOcrConfirmModal'));

    expect(read('src/components/textbook/BookLineageModal.tsx')).toContain('fixed inset-0 z-50');
    expect(read('src/components/textbook/ShareEmailModal.tsx')).toContain('fixed inset-0 z-[65]');
    expect(read('src/components/textbook/InspectChunksModal.tsx')).toContain('fixed inset-0 z-[65]');
    expect(read('src/components/textbook/InspectChunksModal.tsx')).toContain('fixed inset-0 z-[75]');
    expect(read('src/components/textbook/SmartDeduplicationModal.tsx')).toContain('fixed inset-0 z-[65]');
    expect(read('src/components/textbook/TextbookOcrConfirmModal.tsx')).toContain('fixed inset-0 z-[65]');
    expect(read('src/components/textbook/DeleteTextbookModal.tsx')).toContain('fixed inset-0 z-[70]');

    const previewFiles = readdirSync(resolve(process.cwd(), 'src/components/docpreview'))
      .filter((f) => f.endsWith('.tsx'))
      .map((f) => read(`src/components/docpreview/${f}`));
    const previewSrc = [read('src/components/DocumentPreviewModal.tsx'), ...previewFiles].join('\n');
    expect(previewSrc).not.toContain('fixed inset-0 z-50');
    expect(previewSrc).toContain('fixed inset-0 z-[65]');
    expect(previewSrc).toContain('z-[66]');
  });

  it('9. selectedBooksStorage: giữ nguyên 2-3 giáo trình đã chọn ở Bước 2 khi chuyển trang rồi quay lại', () => {
    persistSelectedBooks(['doc-a', 'doc-b', 'doc-c'], 'doc-b');
    expect(localStorage.getItem(PRIMARY_BOOK_STORAGE_KEY)).toBe('doc-a');
    expect(localStorage.getItem(FOCUSED_BOOK_STORAGE_KEY)).toBe('doc-b');
    expect(JSON.parse(localStorage.getItem(SELECTED_BOOKS_STORAGE_KEY) || '[]')).toEqual(['doc-a', 'doc-b', 'doc-c']);

    const restored = loadPersistedSelectedBooks();
    expect(restored).toEqual(['doc-a', 'doc-b', 'doc-c']);
    expect(loadPersistedFocusedBook(restored)).toBe('doc-b');

    // Khi người dùng bấm "Sinh Đề" từ Bước 1 / Q-Group sang 1 sách khác -> ưu tiên sách mới đó
    localStorage.setItem(PRIMARY_BOOK_STORAGE_KEY, 'doc-other');
    expect(loadPersistedSelectedBooks()).toEqual(['doc-other']);

    // Khi xóa bớt 1 sách còn 2 sách -> vẫn giữ đủ 2 sách
    persistSelectedBooks(['doc-a', 'doc-c'], 'doc-a');
    expect(loadPersistedSelectedBooks()).toEqual(['doc-a', 'doc-c']);

    // Khi xóa hết -> dọn sạch các khóa localStorage
    persistSelectedBooks([]);
    expect(loadPersistedSelectedBooks()).toEqual([]);
    expect(localStorage.getItem(SELECTED_BOOKS_STORAGE_KEY)).toBeNull();
    expect(localStorage.getItem(PRIMARY_BOOK_STORAGE_KEY)).toBeNull();
    expect(localStorage.getItem(FOCUSED_BOOK_STORAGE_KEY)).toBeNull();

    const aiGenSrc = readFileSync(resolve(process.cwd(), 'src/components/aigen/useDocumentChaptersLoader.ts'), 'utf8');
    expect(aiGenSrc).toContain('const candidateIds = loadPersistedSelectedBooks();');
    expect(aiGenSrc).toContain('persistSelectedBooks(validIds, nextFocused);');
  });
});
