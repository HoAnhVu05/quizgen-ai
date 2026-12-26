import React from 'react';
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

  it('2. BookLineageModal: hiển thị tiến trình riêng cho bản extracting & công tắc chia sẻ từng đời', async () => {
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
                status: 'extracting',
                progress: 55,
                stage: 'Đang nhận dạng OCR trang 16/29',
                lineageId: 'lin-hh2',
                versionNumber: 2,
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
          onUploadNewVersion: vi.fn(),
          onRefreshDocuments: vi.fn(),
          onRequestDeleteVersion: vi.fn(),
          onShowToast: vi.fn(),
        })
      );
    });
    await flushPromises();

    expect(container.textContent).toContain('Đang nhận dạng OCR trang 16/29');
    expect(container.textContent).toContain('55%');
    expect(getByTestId('textbook-lineage-more-btn-doc-v1')).toBeTruthy();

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
});
