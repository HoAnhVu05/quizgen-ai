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
  });

  it('converts LaTeX formulas into readable Unicode plain text', () => {
    const out = cleanMathForPlainText('$\\frac{a}{b} \\leq \\sqrt{c}$');
    expect(out).toBe('(a)/(b) ≤ √(c)');
  });
});
