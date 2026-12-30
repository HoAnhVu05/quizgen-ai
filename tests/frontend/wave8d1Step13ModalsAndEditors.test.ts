import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ShareEmailModal } from '../../src/components/textbook/ShareEmailModal';
import { InspectChunksModal } from '../../src/components/textbook/InspectChunksModal';
import { MultiTypeReviewEditor, PassageReviewBanner } from '../../src/components/review/MultiTypeReviewEditor';
import {
  ReviewMediaAttachmentControls,
  validateAttachmentImageUrl,
} from '../../src/components/review/ReviewMediaAttachmentControls';
import type { Question, TextbookFile } from '../../src/types';

const mockApiFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  resolveImageUrl: (u: string) => u,
  default: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
  apiClient: {
    fetch: (...args: any[]) => mockApiFetch(...args),
    getAccessToken: () => 'test-token',
  },
}));

vi.mock('../../src/services/quantaCommandRegistry', () => ({
  runCommand: vi.fn().mockResolvedValue({ ok: true, data: {} }),
}));

const sharedBookV2: TextbookFile = {
  id: 'doc-v2',
  name: 'ToanRoiRac.pdf',
  size: '3.2 MB',
  totalPages: 120,
  chaptersCount: 6,
  status: 'ready',
  progress: 100,
  uploadedAt: '30/12/2026',
  lineageId: 'lin-trr',
  versionNumber: 2,
  versionCount: 2,
  isActiveVersion: true,
  isShared: true,
  sharingScope: 'department',
};

const baseQuestion: Question = {
  id: 'q-1',
  textbookName: 'ToanRoiRac.pdf',
  chapter: 'Chương 1',
  bloomLevel: 'Thông hiểu',
  question: 'Nội dung câu hỏi',
  questionType: 'ESSAY',
  answerMode: 'WRITTEN',
  options: [],
  correctAnswerId: '',
  explanation: '',
  confidenceScore: 95,
  status: 'pending',
  essayRubric: [{ id: 'rb-1', step: 'Ý chính', score: 2 }],
};

async function flushPromises(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

describe('Wave 8D-1 — Secondary Step 1 & Step 3 Modals/Editors', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    vi.clearAllMocks();
    mockApiFetch.mockReset();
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
    vi.restoreAllMocks();
  });

  it('1. ShareEmailModal uses effIsPublic for attach checkbox when switching shared v2 -> private v1 and closes on Escape', async () => {
    const onClose = vi.fn();
    mockApiFetch.mockImplementation(async (url: string) => {
      if (url.includes('/versions')) {
        return {
          ok: true,
          json: async () => ({
            versions: [
              { id: 'doc-v1', name: 'ToanRoiRac-v1.pdf', size: '2.5 MB', totalPages: 100, chaptersCount: 5, status: 'ready', versionNumber: 1, isShared: false, sharingScope: 'private' },
              { id: 'doc-v2', name: 'ToanRoiRac-v2.pdf', size: '3.2 MB', totalPages: 120, chaptersCount: 6, status: 'ready', versionNumber: 2, isShared: true, sharingScope: 'department' },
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
          selectedBook: sharedBookV2,
          onClose,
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

    // Shared v2 must NOT show attach-file checkbox
    expect(container.querySelector('[data-testid="textbook-share-attach-checkbox"]')).toBeNull();

    // Switch to private v1 -> MUST show attach-file checkbox!
    const sel = container.querySelector('[data-testid="share-email-version-select"]') as HTMLSelectElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set?.call(sel, 'doc-v1');
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    });
    expect(container.querySelector('[data-testid="textbook-share-attach-checkbox"]')).toBeTruthy();

    // Pressing Escape closes modal when idle
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('2. InspectChunksModal closes lightbox first on Escape, then closes modal on second Escape', async () => {
    const onClose = vi.fn();
    await act(async () => {
      root.render(
        React.createElement(InspectChunksModal, {
          inspectingBook: sharedBookV2,
          onClose,
          isFetchingChunks: false,
          inspectingChunks: [],
          inspectingChunkItems: [
            {
              chunkId: 'c-1',
              pageNumber: 1,
              chapter: 'Chương 1',
              text: 'Nội dung mẫu',
              images: [{ id: 'img-1', url: '/api/v1/media/fig1.png', caption: 'Hình 1' }],
            },
          ],
        })
      );
    });

    const zoomBtn = container.querySelector('[data-testid="textbook-inspect-zoom-img-btn-0-0"]') as HTMLButtonElement;
    await act(async () => { zoomBtn.click(); });
    expect(container.querySelector('[data-testid="textbook-inspect-image-lightbox"]')).toBeTruthy();

    // First Escape closes lightbox only
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(container.querySelector('[data-testid="textbook-inspect-image-lightbox"]')).toBeNull();
    expect(onClose).not.toHaveBeenCalled();

    // Second Escape closes modal
    await act(async () => { window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('3. MultiTypeReviewEditor keeps PassageReviewBanner visible while editing GROUP_PASSAGE and guards NaN rubric scores', async () => {
    const onChangeEssayRubric = vi.fn();
    await act(async () => {
      root.render(
        React.createElement(PassageReviewBanner, {
          question: { ...baseQuestion, questionType: 'GROUP_PASSAGE', passageData: undefined },
          isEditing: true,
          editPassageTitle: '',
          editPassageContent: '',
          onChangePassageTitle: vi.fn(),
          onChangePassageContent: vi.fn(),
        })
      );
    });
    expect(container.querySelector('[data-testid="review-multitype-passage-content-textarea"]')).toBeTruthy();

    await act(async () => {
      root.render(
        React.createElement(MultiTypeReviewEditor, {
          question: baseQuestion,
          isEditing: true,
          editStatements: [],
          onChangeStatements: vi.fn(),
          editShortAnswer: '',
          onChangeShortAnswer: vi.fn(),
          editCorrectIds: [],
          onToggleMultiCorrectId: vi.fn(),
          editOptions: [],
          onOptionTextChange: vi.fn(),
          editPassageTitle: '',
          editPassageContent: '',
          onChangePassageTitle: vi.fn(),
          onChangePassageContent: vi.fn(),
          editMatchingPairs: [],
          onChangeMatchingPairs: vi.fn(),
          editSampleAnswer: '',
          onChangeSampleAnswer: vi.fn(),
          editEssayRubric: [{ id: 'rb-1', step: 'Ý chính', score: 2 }],
          onChangeEssayRubric,
        })
      );
    });

    const scoreInput = container.querySelector('[data-testid="review-multitype-rubric-score-0-input"]') as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(scoreInput, 'abc');
      scoreInput.dispatchEvent(new Event('input', { bubbles: true }));
    });
    // Native number input rejects non-numeric text -> '' -> Number('') = 0, never NaN
    expect(onChangeEssayRubric).toHaveBeenCalled();
    const emitted = onChangeEssayRubric.mock.calls[0][0][0].score;
    expect(Number.isFinite(emitted)).toBe(true);
    expect(emitted).toBe(0);
  });

  it('4. ReviewMediaAttachmentControls validates image URLs strictly and rejects unsafe javascript: schemes', async () => {
    expect(validateAttachmentImageUrl('https://example.com/a.png')).toBe('https://example.com/a.png');
    expect(validateAttachmentImageUrl('/api/v1/media/1.png')).toBe('/api/v1/media/1.png');
    expect(validateAttachmentImageUrl('data:image/png;base64,abc')).toBe('data:image/png;base64,abc');
    expect(validateAttachmentImageUrl('javascript:alert(1)')).toBeNull();
    expect(validateAttachmentImageUrl('//evil.com/x.png')).toBeNull();
    expect(validateAttachmentImageUrl('   ')).toBeNull();

    const setEditImageUrl = vi.fn();
    await act(async () => {
      root.render(
        React.createElement(ReviewMediaAttachmentControls, {
          editImageUrl: '',
          setEditImageUrl,
          setEditHasImage: vi.fn(),
          editImageCaption: '',
          setEditImageCaption: vi.fn(),
          onOpenDiagramStudio: vi.fn(),
          onOpenSnipper: vi.fn(),
          onZoomImage: vi.fn(),
        })
      );
    });

    await act(async () => {
      (container.querySelector('[data-testid="review-editor-attach-toggle-btn"]') as HTMLButtonElement).click();
    });
    await act(async () => {
      (container.querySelector('[data-testid="review-editor-url-btn"]') as HTMLButtonElement).click();
    });

    const urlInput = container.querySelector('[data-testid="review-editor-url-input"]') as HTMLInputElement;
    await act(async () => {
      urlInput.value = 'javascript:alert(1)';
      urlInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    });
    expect(setEditImageUrl).not.toHaveBeenCalled();
    expect(container.textContent).toContain('không hợp lệ');

    await act(async () => {
      urlInput.value = '  https://example.com/diagram.png  ';
      urlInput.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    });
    expect(setEditImageUrl).toHaveBeenCalledWith('https://example.com/diagram.png');
  });
});
