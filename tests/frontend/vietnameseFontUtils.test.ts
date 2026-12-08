import { describe, expect, it } from 'vitest';
import {
  cleanMathForPlainText,
  normalizeVietnameseLegacyFont,
  repairLatexControlChars,
} from '../../src/utils/vietnameseFontUtils';

describe('vietnameseFontUtils', () => {
  it('repairs swallowed LaTeX control sequences without breaking normal prose', () => {
    expect(repairLatexControlChars('\tan\\phi + \x0crac{1}{2} + \x08eta')).toBe(
      '\\tan\\phi + \\frac{1}{2} + \\beta'
    );
    expect(repairLatexControlChars('Hello\tWorld')).toBe('Hello World');
  });

  it('converts legacy VNI-Windows and TCVN3 text to clean UTF-8 NFC Vietnamese', () => {
    expect(normalizeVietnameseLegacyFont('CHUYEÅN ÑOÄNG')).toContain('CHUYỂN ĐỘNG');
    expect(normalizeVietnameseLegacyFont('®¹i häc')).toContain('đại học');
    expect(
      normalizeVietnameseLegacyFont('2 H×nh 2.1: Hµm biÕn phøc lµ ¸nh x¹ tõ mÆt ph¼ng')
    ).toBe('2 Hình 2.1: Hàm biến phức là ánh xạ từ mặt phẳng');
    expect(
      normalizeVietnameseLegacyFont('2.37a sĩ cã s¬ ®å tÝn hiÖu t\xad¬ng ®\xad¬ng cho trong h×nh 2.37.')
    ).toBe('2.37a sĩ có sơ đồ tín hiệu tương đương cho trong hình 2.37.');
    expect(normalizeVietnameseLegacyFont('Bước sóng 5 μm và 2 × 3 = 6')).toBe(
      'Bước sóng 5 μm và 2 × 3 = 6'
    );
  });

  it('converts LaTeX formulas into readable Unicode plain text', () => {
    const out = cleanMathForPlainText('$\\frac{a}{b} \\leq \\sqrt{c}$');
    expect(out).toBe('(a)/(b) ≤ √(c)');
  });
});
