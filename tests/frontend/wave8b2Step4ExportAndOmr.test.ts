import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Question } from '../../src/types';
import { buildExamVariants } from '../../src/components/questionbank/examShuffleUtils';
import { MultiCodePrintMount } from '../../src/components/questionbank/MultiCodePrintMount';
import { AnswerKeyView } from '../../src/components/questionbank/AnswerKeyView';
import { triggerExamBlobDownload } from '../../src/components/questionbank/useSavedExamsStore';
import { parseContentDispositionFilename } from '../../src/services/quantaCommands/examCommandsExport';
import { exportScoresToPdf, exportScoresToWord } from '../../src/utils/scoreExportUtils';
import { DEFAULT_CUSTOM_PAPER_CONFIG } from '../../src/types/examPaperConfig';

function makeQ(overrides: Partial<Question> = {}): Question {
  return {
    id: 'q-1',
    question: 'Câu hỏi mẫu?',
    options: [
      { id: 'opt-a', label: 'A', text: 'A' },
      { id: 'opt-b', label: 'B', text: 'B' },
      { id: 'opt-c', label: 'C', text: 'C' },
      { id: 'opt-d', label: 'D', text: 'D' },
    ],
    correctAnswerId: 'opt-b',
    explanation: 'Giải thích',
    bloomLevel: 'Thông hiểu',
    confidenceScore: 90,
    textbookName: 'GT.pdf',
    chapter: 'C1',
    sourceChunkId: 'ck-1',
    status: 'approved',
    questionType: 'SINGLE_CHOICE',
    answerMode: 'MCQ_OMR',
    ...overrides,
  };
}

describe('Wave 8B-2 — Step 4 Shuffle, Print Mount, Answer Key, Blob Download, CD Filename & Score Export', () => {
  let container: HTMLDivElement;
  let root: Root;
  const origCreateObjectURL = Object.getOwnPropertyDescriptor(URL, 'createObjectURL');
  const origRevokeObjectURL = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL');

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(() => 'blob:mock-dl'),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      writable: true,
      value: vi.fn(),
    });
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
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('examShuffleUtils avoids SINGLE_CHOICE hijack & preserves numeric 0 in options and SHORT_ANSWER', () => {
    const sc = makeQ({
      questionType: 'SINGLE_CHOICE',
      correctAnswerId: 'opt-b',
      correctAnswerIds: ['opt-a', 'opt-b'], // stale multi IDs
      options: [
        { id: 'opt-a', label: 'A', text: 0 as any },
        { id: 'opt-b', label: 'B', text: 'Đúng' },
      ],
    });
    const saZero = makeQ({
      id: 'q-sa0',
      questionType: 'SHORT_ANSWER',
      answerMode: 'OMR_2025',
      options: [],
      shortAnswer: 0 as any,
    });
    const saEmpty = makeQ({
      id: 'q-sa-empty',
      questionType: 'SHORT_ANSWER',
      answerMode: 'WRITTEN',
      options: [],
      shortAnswer: '',
    });

    const variants = buildExamVariants(['101'], [sc, saZero, saEmpty], 1, 'UNIVERSITY_ABCD');
    const v101 = variants['101'];
    const vSc = v101.find((x) => x.id === 'q-1')!;
    expect(vSc.options.filter((o) => o.isCorrect)).toHaveLength(1);
    expect(vSc.options.find((o) => o.id === 'opt-a')?.text).toBe('0');
    expect(v101.find((x) => x.id === 'q-sa0')?.correctLabel).toBe('0');
    expect(v101.find((x) => x.id === 'q-sa-empty')?.correctLabel).toBe('Điền giấy');
  });

  it('MultiCodePrintMount renders MATCHING pairs and MULTIPLE_RESPONSE WRITTEN options', () => {
    const variants = buildExamVariants(
      ['101'],
      [
        makeQ({
          id: 'q-match',
          questionType: 'MATCHING',
          answerMode: 'WRITTEN',
          options: [],
          matchingPairs: [
            { id: 'p1', leftText: 'HTTP', rightText: 'Web' },
            { id: 'p2', leftText: 'DNS', rightText: 'Tên miền' },
          ],
        }),
        makeQ({
          id: 'q-mrw',
          questionType: 'MULTIPLE_RESPONSE',
          answerMode: 'WRITTEN',
          options: [
            { id: 'opt-a', label: 'A', text: 'Ý alpha' },
            { id: 'opt-b', label: 'B', text: 'Ý beta' },
          ],
          correctAnswerIds: ['opt-a'],
        }),
      ],
      1,
      'UNIVERSITY_ABCD',
      { shuffleMode: 'keep_order' }
    );

    act(() => {
      root.render(
        React.createElement(MultiCodePrintMount, {
          printConfig: { codes: ['101'], includeAnswerKey: true, includeExplanation: false, variants },
          activeVariantQuestions: variants['101'],
          examStandard: 'UNIVERSITY_ABCD',
          preserveOrder: false,
          exportPartScope: 'all',
          effectiveLang: 'vi',
          partNumberingMode: 'restart',
          universityName: 'UTH',
          facultyName: 'CNTT',
          displayPaperTitle: 'Đề thi',
          subjectName: 'Mạng',
          examDuration: 60,
          isEn: false,
          customPaperConfig: DEFAULT_CUSTOM_PAPER_CONFIG,
        })
      );
    });

    expect(container.textContent).toContain('HTTP');
    expect(container.textContent).toContain('Tên miền');
    expect(container.textContent).toContain('[ ]');
    expect(container.textContent).toContain('Ý alpha');
  });

  it('AnswerKeyView shows em-dash instead of fake A when correctLabel is missing and preserves 0', () => {
    const qs = [makeQ({ id: 'q-miss' }), makeQ({ id: 'q-zero' })];
    const variants: any = {
      '101': [
        { id: 'q-miss', correctLabel: '' },
        { id: 'q-zero', correctLabel: '0' },
      ],
    };

    act(() => {
      root.render(
        React.createElement(AnswerKeyView, {
          availableCodes: ['101'],
          targetExamQuestions: qs,
          examVariants: variants,
          onDownloadAnswerKey: () => {},
        })
      );
    });

    const cells = Array.from(container.querySelectorAll('tbody td span')).map((el) => el.textContent);
    expect(cells).toEqual(['—', '0']);
  });

  it('triggerExamBlobDownload defers URL.revokeObjectURL until after timeout', () => {
    vi.useFakeTimers();
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    triggerExamBlobDownload(new Blob(['ok']), 'exam.docx');
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1500);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-dl');
  });

  it('parseContentDispositionFilename prefers RFC 5987 UTF-8 filename and handles malformed % gracefully', () => {
    expect(
      parseContentDispositionFilename(
        `attachment; filename="ascii.docx"; filename*=UTF-8''%C4%90%E1%BB%81_Thi.docx`
      )
    ).toBe('Đề_Thi.docx');
    expect(
      parseContentDispositionFilename(`attachment; filename*=UTF-8''100%_raw.pdf`)
    ).toBe('100%_raw.pdf');
    expect(parseContentDispositionFilename(`attachment; filename="fallback.zip"`)).toBe('fallback.zip');
  });

  it('scoreExportUtils escapes score cell XSS and falls back to hidden iframe when popup blocked', async () => {
    vi.useFakeTimers();
    let capturedBlob: Blob | null = null;
    vi.spyOn(URL, 'createObjectURL').mockImplementation((b: any) => {
      capturedBlob = b;
      return 'blob:score';
    });
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    exportScoresToWord({
      title: 'Kiểm tra 1',
      totalSubmitted: 1,
      avgScore: 9,
      rows: [{ studentName: 'An', score: '<img src=x onerror=1>' as any }],
    });
    expect(capturedBlob).not.toBeNull();
    const html = await capturedBlob!.text();
    expect(html).not.toContain('<img src=x onerror=1>');
    expect(html).toContain('&lt;img src=x onerror=1&gt;');

    // Check hidden iframe fallback when window.open returns null
    vi.spyOn(window, 'open').mockReturnValue(null);
    const ok = exportScoresToPdf({
      title: 'Kiểm tra 1',
      totalSubmitted: 1,
      avgScore: 9,
      rows: [{ studentName: 'An', score: 9 }],
    });
    expect(ok).toBe(true);
    const iframe = document.body.querySelector('iframe[aria-hidden="true"]');
    expect(iframe).not.toBeNull();
    vi.advanceTimersByTime(2000);
    expect(document.body.querySelector('iframe[aria-hidden="true"]')).toBeNull();
  });
});
