// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mockFetch = vi.fn();

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: 'http://localhost:8000',
  apiClient: {
    fetch: (...args: any[]) => mockFetch(...args),
  },
}));

import { StudyHistoryQuickAssignPanel } from '../../src/components/qgroup/StudyHistoryQuickAssignPanel';
import { ToastContainer } from '../../src/components/ToastContainer';
import { SebExamRunnerModal } from '../../src/components/student/SebExamRunnerModal';

function makeJsonResponse(data: any, ok = true, status = 200) {
  return Promise.resolve({
    ok,
    status,
    json: () => Promise.resolve(data),
  });
}

function setNativeValue(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string) {
  const proto =
    el instanceof HTMLTextAreaElement
      ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement
      ? HTMLSelectElement.prototype
      : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
  setter?.call(el, value);
  el.dispatchEvent(new Event(el instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}

describe('[SCRUM-277] StudyExamUploadParserPanel & Mobile UI', () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    (globalThis as any).IS_REACT_ACT_ENVIRONMENT = true;
    mockFetch.mockReset();
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
    document.body.innerHTML = '';
  });

  it('exercises all 10 study-history upload testIds and submits draft_id', async () => {
    const submittedBodies: any[] = [];
    const onSuccess = vi.fn();
    const onShowToast = vi.fn();

    mockFetch.mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes('/documents?')) return makeJsonResponse({ documents: [] });
      if (url.includes('/exams?')) return makeJsonResponse({ exams: [] });
      if (url.includes('/student/assignments/parse-uploaded-exam')) {
        return makeJsonResponse({
          success: true,
          draftId: 'udraft-test-277',
          fileName: 'de_ktpm.docx',
          detectedTitle: 'Đề KTPM đã quét',
          questionCount: 3,
          typeSummary: { SINGLE_CHOICE: 1, FILL_BLANK: 1, ESSAY: 1 },
          questions: [
            {
              id: 'upq-1',
              questionType: 'SINGLE_CHOICE',
              question: 'Câu trắc nghiệm gốc',
              options: [
                { id: 'opt-a', label: 'A', text: 'Đáp án A' },
                { id: 'opt-b', label: 'B', text: 'Đáp án B' },
              ],
              correctAnswerId: 'opt-a',
              correctAnswerIds: ['opt-a'],
            },
            {
              id: 'upq-2',
              questionType: 'FILL_BLANK',
              question: 'Điền khuyết ___',
              correctAnswers: ['unit'],
            },
            {
              id: 'upq-3',
              questionType: 'ESSAY',
              question: 'Trình bày kiểm thử',
              sampleAnswer: 'Ý chính ban đầu',
            },
          ],
        });
      }
      if (url.endsWith('/student/assignments') && init?.method === 'POST') {
        submittedBodies.push(JSON.parse(String(init.body || '{}')));
        return makeJsonResponse({ success: true });
      }
      return makeJsonResponse({});
    });

    await act(async () => {
      root.render(
        React.createElement(StudyHistoryQuickAssignPanel, {
          groupId: 'grp-277',
          groupName: 'KTPM 01',
          currentUser: { id: 'u1', email: 'gv@test.vn', name: 'GV', role: 'lecturer' } as any,
          onSuccess,
          onCancel: vi.fn(),
          onShowToast,
        })
      );
    });

    // 1. study-history-quick-tab-upload-btn
    const uploadTabBtn = container.querySelector('[data-testid="study-history-quick-tab-upload-btn"]') as HTMLButtonElement;
    expect(uploadTabBtn).toBeTruthy();
    await act(async () => uploadTabBtn.click());

    // 2. study-history-upload-file-input
    const fileInput = container.querySelector('[data-testid="study-history-upload-file-input"]') as HTMLInputElement;
    expect(fileInput).toBeTruthy();
    const fakeFile = new File(['Cau 1?'], 'de_ktpm.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
    await act(async () => {
      Object.defineProperty(fileInput, 'files', { value: [fakeFile], configurable: true });
      fileInput.dispatchEvent(new Event('change', { bubbles: true }));
    });

    // 3. study-history-upload-scan-btn
    const scanBtn = container.querySelector('[data-testid="study-history-upload-scan-btn"]') as HTMLButtonElement;
    expect(scanBtn.disabled).toBe(false);
    await act(async () => scanBtn.click());

    // 4. study-history-upload-qtext-textarea
    const qText = container.querySelector('[data-testid="study-history-upload-qtext-textarea"]') as HTMLTextAreaElement;
    expect(qText.value).toBe('Câu trắc nghiệm gốc');
    await act(async () => setNativeValue(qText, 'Câu trắc nghiệm đã sửa'));
    expect(qText.value).toBe('Câu trắc nghiệm đã sửa');

    // 5. study-history-upload-toggle-correct-btn (chọn B)
    const toggleBtns = container.querySelectorAll('[data-testid="study-history-upload-toggle-correct-btn"]');
    expect(toggleBtns.length).toBe(2);
    await act(async () => (toggleBtns[1] as HTMLButtonElement).click());

    // 6. study-history-upload-option-input
    const optInput = container.querySelector('[data-testid="study-history-upload-option-input"]') as HTMLInputElement;
    await act(async () => setNativeValue(optInput, 'Đáp án A sửa'));
    expect(optInput.value).toBe('Đáp án A sửa');

    // 7. study-history-upload-fillblank-input
    const fillInput = container.querySelector('[data-testid="study-history-upload-fillblank-input"]') as HTMLInputElement;
    await act(async () => setNativeValue(fillInput, 'unit; integration'));
    expect(fillInput.value).toBe('unit; integration');

    // 8. study-history-upload-sample-textarea
    const sampleArea = container.querySelector('[data-testid="study-history-upload-sample-textarea"]') as HTMLTextAreaElement;
    await act(async () => setNativeValue(sampleArea, 'Ý chính đã cập nhật'));
    expect(sampleArea.value).toBe('Ý chính đã cập nhật');

    // 9. study-history-upload-qtype-select
    const qTypeSelect = container.querySelector('[data-testid="study-history-upload-qtype-select"]') as HTMLSelectElement;
    await act(async () => setNativeValue(qTypeSelect, 'TRUE_FALSE'));
    expect(qTypeSelect.value).toBe('TRUE_FALSE');

    // 10. study-history-upload-remove-q-btn (xóa câu cuối)
    const removeBtns = container.querySelectorAll('[data-testid="study-history-upload-remove-q-btn"]');
    expect(removeBtns.length).toBe(3);
    await act(async () => (removeBtns[2] as HTMLButtonElement).click());
    expect(container.querySelectorAll('[data-testid="study-history-upload-qtext-textarea"]').length).toBe(2);

    // Submit form -> phải gửi kèm draft_id
    const form = container.querySelector('form') as HTMLFormElement;
    await act(async () => {
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    expect(submittedBodies.length).toBe(1);
    expect(submittedBodies[0].draft_id).toBe('udraft-test-277');
    expect(submittedBodies[0].questions.length).toBe(2);
    expect(submittedBodies[0].questions[0].questionType).toBe('TRUE_FALSE');
    expect(submittedBodies[0].questions[0].correctAnswerId).toBe('opt-b');
    expect(submittedBodies[0].questions[1].correctAnswers).toEqual(['unit', 'integration']);
    expect(onSuccess).toHaveBeenCalledTimes(1);
  });

  it('ToastContainer caps visible toasts to last 3 items at bottom-right z-[9998]', async () => {
    const toasts = [1, 2, 3, 4, 5].map((i) => ({
      id: `t-${i}`,
      type: 'info' as const,
      title: `Thông báo ${i}`,
      message: `Nội dung ${i}`,
    }));
    await act(async () => {
      root.render(React.createElement(ToastContainer, { toasts, onDismiss: vi.fn() }));
    });
    expect(container.textContent).not.toContain('Thông báo 1');
    expect(container.textContent).not.toContain('Thông báo 2');
    expect(container.textContent).toContain('Thông báo 3');
    expect(container.textContent).toContain('Thông báo 5');
    expect(container.firstElementChild?.className).toContain('top-[68px] right-3 sm:top-[76px] sm:right-4');
    expect(container.firstElementChild?.className).toContain('z-[9998]');
  });

  it('SebExamRunnerModal renders overlay via createPortal directly into document.body', async () => {
    await act(async () => {
      root.render(
        React.createElement(SebExamRunnerModal, {
          attempt: {
            id: 'att-1',
            assignmentId: 'asg-1',
            title: 'Đề thi thử Mobile',
            mode: 'practice',
            durationMinutes: 15,
            questions: [
              {
                id: 'q1',
                questionType: 'SINGLE_CHOICE',
                content: '1 + 1 = ?',
                options: [
                  { id: 'a', label: 'A', text: '2' },
                  { id: 'b', label: 'B', text: '3' },
                ],
              },
            ],
          },
          onSubmitted: vi.fn(),
        })
      );
    });
    const overlay = document.body.querySelector('[data-testid="seb-exam-runner-overlay"]');
    expect(overlay).toBeTruthy();
    expect(container.contains(overlay)).toBe(false);
    expect(overlay?.parentElement).toBe(document.body);
    expect(overlay?.className).toContain('z-[9990]');
  });
});
