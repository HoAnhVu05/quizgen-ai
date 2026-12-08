import { describe, expect, it } from 'vitest';
import { resolveEssayLineConfig } from '../../src/utils/examPartitionUtils';
import { paginateExamQuestionsToA4Pages } from '../../src/utils/examPaginationUtils';
import { parseShareEmailInput } from '../../src/components/textbook/ShareEmailModal';
import { assessVietnameseFontCorruption } from '../../src/utils/vietnameseFontUtils';

describe('Unlimited Essay Lines, A4 Pagination, Multi-Email & Font Detection', () => {
  it('supports up to 500 essay answer lines for long literature or essay exams', () => {
    expect(resolveEssayLineConfig({ answerLines: 120 }).lines).toBe(120);
    expect(resolveEssayLineConfig({ answerLines: 500 }).lines).toBe(500);
    expect(resolveEssayLineConfig({ answerLines: 999 }).lines).toBe(500);
    expect(resolveEssayLineConfig({ answerLines: 0 }).lines).toBe(0);
  });

  it('splits large exams into multiple A4 pages cleanly', () => {
    const qs: any[] = Array.from({ length: 24 }).map((_, i) => ({
      id: `q-${i + 1}`,
      question: `Câu hỏi trắc nghiệm thứ ${i + 1} có nội dung dài vừa phải để kiểm tra phân trang A4.`,
      questionType: 'SINGLE_CHOICE',
      answerMode: 'MCQ_OMR',
      sectionTitle: i < 12 ? 'PHẦN A' : 'PHẦN B',
      options: [
        { id: 'a', label: 'A', text: 'Phương án dài hơn 50 ký tự để buộc xếp từng dòng riêng biệt' },
        { id: 'b', label: 'B', text: 'Phương án B cũng đủ dài để chiếm trọn chiều rộng trang' },
        { id: 'c', label: 'C', text: 'Phương án C kiểm tra dung lượng chiều cao trang' },
        { id: 'd', label: 'D', text: 'Phương án D hoàn tất câu hỏi' },
      ],
      correctAnswerId: 'a',
      bloomLevel: 'Thông hiểu',
      explanation: '',
    }));

    const pages = paginateExamQuestionsToA4Pages(qs, {
      examStandard: 'UNIVERSITY_ABCD',
      hasMixedParts: false,
      exportPartScope: 'all',
      preserveOrder: false,
      examLang: 'vi',
    });

    expect(pages.length).toBeGreaterThan(2);
    const totalPagedCount = pages.reduce((sum, p) => sum + p.questions.length, 0);
    expect(totalPagedCount).toBe(24);
    expect(pages[0].startIndex).toBe(0);
  });

  it('parses multiple recipient emails separated by commas, semicolons, and newlines', () => {
    const res = parseShareEmailInput('a@uth.edu.vn; b@gmail.com,\nc@edu.vn invalid@bad a@uth.edu.vn');
    expect(res.valid).toEqual(['a@uth.edu.vn', 'b@gmail.com', 'c@edu.vn']);
    expect(res.invalid).toEqual(['invalid@bad']);
  });

  it('flags HH2-1 corrupted Vietnamese chunks while bypassing English texts', () => {
    const bad = assessVietnameseFontCorruption([
      'Hẹo cợ thểờ tựung taực vụựi bến ngoaúi qua những ranh giụựi cuủa nọư nhieọt vaứ caúng',
    ]);
    expect(bad.isCorrupted).toBe(true);
    expect(bad.brokenCount).toBeGreaterThanOrEqual(4);

    const english = assessVietnameseFontCorruption([
      'Thermodynamics studies heat transfer and entropy across open and closed boundaries.',
    ]);
    expect(english.isCorrupted).toBe(false);
    expect(english.brokenCount).toBe(0);
  });
});
