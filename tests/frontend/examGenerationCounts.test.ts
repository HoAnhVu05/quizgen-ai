import { describe, expect, it } from 'vitest';
import {
  normalizeExamGenerateConfig,
  evaluateGenerationCountOutcome,
} from '../../src/utils/examGenerationCounts';

describe('Đợt 2 Lỗi 1 — Chuẩn hóa số câu hỏi & hậu kiểm sinh đề', () => {
  it('questionCount=12 không kèm mcqCount => map mcqCount=12 và không rơi về mặc định 20/40', () => {
    const out = normalizeExamGenerateConfig({
      questionCount: 12,
      staleCustomBlueprintTotal: 20,
    });
    expect(out.questionCount).toBe(12);
    expect(out.mcqCount).toBe(12);
    expect(out.hasExplicitTypedCounts).toBe(false);
    expect(out.shouldOverrideStaleBlueprint).toBe(true);
    expect(
      out.bloomDistribution.nhanBiet +
        out.bloomDistribution.thongHieu +
        out.bloomDistribution.vanDung +
        out.bloomDistribution.phanTich
    ).toBe(12);
  });

  it('mcqCount=4 và essayCount=6 (không truyền questionCount) => tổng 10 đúng loại', () => {
    const out = normalizeExamGenerateConfig({
      mcqCount: 4,
      essayCount: 6,
    });
    expect(out.questionCount).toBe(10);
    expect(out.mcqCount).toBe(4);
    expect(out.essayCount).toBe(6);
    expect(out.hasExplicitTypedCounts).toBe(true);
  });

  it('không nêu số câu => giữ mặc định hợp lệ (20 câu, mcqCount=20)', () => {
    const out = normalizeExamGenerateConfig({});
    expect(out.questionCount).toBe(20);
    expect(out.mcqCount).toBe(20);
  });

  it('hậu kiểm phát hiện lệch số câu (yêu cầu 12 nhưng nhận 20 hoặc 8) và xác nhận khớp khi đủ 12', () => {
    const tooMany = evaluateGenerationCountOutcome(12, 20);
    expect(tooMany.matched).toBe(false);
    expect(tooMany.warningMessage).toContain('12');
    expect(tooMany.warningMessage).toContain('20');

    const tooFew = evaluateGenerationCountOutcome(12, 8);
    expect(tooFew.matched).toBe(false);
    expect(tooFew.warningMessage).toContain('12');
    expect(tooFew.warningMessage).toContain('8');

    const exact = evaluateGenerationCountOutcome(12, 12);
    expect(exact.matched).toBe(true);
    expect(exact.warningMessage).toBe('');
  });
});
