import { describe, it, expect } from 'vitest';
import {
  normalizeSectionHeaderForExam,
  resolveEssayLineConfig,
} from '../../src/utils/examPartitionUtils';
import { cleanExtractedChunkPreview } from '../../src/utils/vietnameseFontUtils';

describe('examPartitionUtils bilingual headers & essay answer lines', () => {
  it('translates English blueprint section headers to Vietnamese when examLang is vi', () => {
    expect(
      normalizeSectionHeaderForExam(
        'PART I: VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT',
        true,
        'vi'
      )
    ).toBe('TỪ VỰNG, NGỮ PHÁP & SẮP XẾP CÂU');

    expect(
      normalizeSectionHeaderForExam('READING COMPREHENSION (MCQs)', false, 'vi')
    ).toBe('ĐỌC HIỂU (TRẮC NGHIỆM)');

    expect(
      normalizeSectionHeaderForExam('OPEN CLOZE TEST', false, 'vi')
    ).toBe('ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)');
  });

  it('translates Vietnamese section headers to English when examLang is en', () => {
    expect(
      normalizeSectionHeaderForExam('PHẦN I: TRẮC NGHIỆM KHÁCH QUAN', true, 'en')
    ).toBe('MULTIPLE CHOICE QUESTIONS');
  });

  it('preserves custom user section names untouched', () => {
    expect(
      normalizeSectionHeaderForExam('CÂU HỎI ĐỊA LÝ KINH TẾ', true, 'vi')
    ).toBe('CÂU HỎI ĐỊA LÝ KINH TẾ');
  });

  it('clamps configurable essay answer lines safely', () => {
    expect(resolveEssayLineConfig({})).toEqual({
      lines: 3,
      spacing: 'normal',
      widthPct: 100,
    });
    expect(
      resolveEssayLineConfig({
        answerLines: 10,
        answerLineSpacing: 'wide',
        answerLineWidthPct: 75,
      })
    ).toEqual({
      lines: 10,
      spacing: 'wide',
      widthPct: 75,
    });
    expect(
      resolveEssayLineConfig({
        answerLines: 99,
        answerLineWidthPct: 10,
      })
    ).toEqual({
      lines: 99,
      spacing: 'normal',
      widthPct: 30,
    });
    expect(
      resolveEssayLineConfig({
        answerLines: 888,
        answerLineWidthPct: 10,
      })
    ).toEqual({
      lines: 500,
      spacing: 'normal',
      widthPct: 30,
    });
  });

  it('normalizes extra spacing around punctuation in extracted PDF chunks', () => {
    const cleaned = cleanExtractedChunkPreview('TƯ ỞNG  H Ồ ( nội dung ) , với  dấu chấm..... ');
    expect(cleaned).not.toContain('  ');
    expect(cleaned).not.toContain('( ');
    expect(cleaned).not.toContain(' )');
    expect(cleaned).not.toContain(' ,');
  });
});
