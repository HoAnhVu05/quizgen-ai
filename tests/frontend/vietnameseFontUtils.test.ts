import { describe, expect, it } from 'vitest';
import {
  assessVietnameseFontCorruption,
  cleanExtractedChunkPreview,
  cleanMathForPlainText,
  normalizeVietnameseLegacyFont,
  repairLatexControlChars,
} from '../../src/utils/vietnameseFontUtils';
import { renderFormattedBlock } from '../../src/components/textbook/InspectChunksModal';
import { sanitizeLatexForKatex } from '../../src/components/MathRenderer';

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

  it('protects clean uppercase Unicode and avoids false positives on CHÍNH / TÍCH / THÔNG', () => {
    const cleanTitles =
      'BỘ THÔNG TIN VÀ TRUYỀN THÔNG\nHỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG\nHÓA ĐẠI CƯƠNG - TÍCH PHÂN';
    expect(normalizeVietnameseLegacyFont(cleanTitles)).toBe(cleanTitles);

    const cleanReport = assessVietnameseFontCorruption([cleanTitles]);
    expect(cleanReport.isCorrupted).toBe(false);
    expect(cleanReport.brokenCount).toBe(0);

    const puaFixed = normalizeVietnameseLegacyFont('CHƢƠNG 1: TRƢỜNG ĐẠI HỌC ngƣời đƣợc');
    expect(puaFixed).toBe('CHƯƠNG 1: TRƯỜNG ĐẠI HỌC người được');

    const realBroken = assessVietnameseFontCorruption([
      'Mụ lô Lêi ®Çu Sè phø hÊt nhÊt CHƢƠNG ngƣời đƣợc',
    ]);
    expect(realBroken.isCorrupted).toBe(true);
  });

  it('merges split CV+rhyme syllables and detects 14-1 style CMap corruption', () => {
    const fixed = cleanExtractedChunkPreview(
      'Điều khi ển tuy ến tính và Thi ết kế bộ điều khi ển, khi ổn định thi ít câu'
    );
    expect(fixed).toContain('Điều khiển tuyến tính');
    expect(fixed).toContain('Thiết kế bộ điều khiển');
    expect(fixed).toContain('khi ổn định thi ít câu');

    const report14 = assessVietnameseFontCorruption([
      'Nguyễn Do ĩn PhƯớc (In lăn thứ tƯ, có sửa đổi vƯ bổ sung) Điều khi ển Thi ết kế',
    ]);
    expect(report14.isCorrupted).toBe(true);
    expect(report14.brokenCount).toBeGreaterThanOrEqual(3);
  });

  it('does not false-flag valid qu- words (quả, quản, quảng) or math/SI symbols (×, µm) while catching real TCVN3 mojibake', () => {
    const cleanStem = assessVietnameseFontCorruption([
      'Kết quả thí nghiệm chứng minh hiệu quả xúc tác khi hạt có kích thước 5 µm, nồng độ 2 × 10^-3 và 3 × 4 = 12.',
      'Quả thực quá trình quản lý và quảng bá phương trình hóa học cho kết quả chính xác với 10 µmol và 4 × 5.',
    ]);
    expect(cleanStem.isCorrupted).toBe(false);
    expect(cleanStem.brokenCount).toBe(0);
    expect(cleanStem.sampleWords).toEqual([]);

    const realTcvn3 = assessVietnameseFontCorruption([
      'H×nh vÏ minh häa lµ qu¸ tr×nh hµm sè.',
    ]);
    expect(realTcvn3.isCorrupted).toBe(true);
    expect(realTcvn3.brokenCount).toBeGreaterThanOrEqual(2);

    const deltaFormulaClean = assessVietnameseFontCorruption([
      'Điều kiện để pư diễn ra: △P = nRT/V, △H < 0, biến thiên △ và điểm ● hay ○, nghiên cứu thành tựu cũ cựu học sinh, khuỷu tay.',
    ]);
    expect(deltaFormulaClean.isCorrupted).toBe(false);
    expect(deltaFormulaClean.brokenCount).toBe(0);
    expect(deltaFormulaClean.sampleWords).toEqual([]);

    const realTofuBroken = assessVietnameseFontCorruption([
      'Phương trình □t□o và ▭t không đọc được do mất glyph ▭.',
    ]);
    expect(realTofuBroken.isCorrupted).toBe(true);
    expect(realTofuBroken.brokenCount).toBeGreaterThanOrEqual(2);
  });

  it('preserves newlines before Markdown headings, Roman headings, checkmarks, and figure tags', () => {
    const cleaned = cleanExtractedChunkPreview(
      'Chương 7\n## ĐỘNG HÓA HỌC\nĐiều kiện <0\nI. MỘT SỐ KHÁI NIỆM\nNhiệt động hóa học\n✓Khảo sát hệ\n[HÌNH VẼ: Sơ đồ]'
    );
    expect(cleaned).toContain('Chương 7\n## ĐỘNG HÓA HỌC');
    expect(cleaned).toContain('Điều kiện <0\nI. MỘT SỐ KHÁI NIỆM');
    expect(cleaned).toContain('Nhiệt động hóa học\n✓Khảo sát hệ');
    expect(cleaned).toContain('✓Khảo sát hệ\n[HÌNH VẼ: Sơ đồ]');
  });

  it('renders matched images inline at [HÌNH VẼ:] position and sanitizes KaTeX commands', () => {
    const zoomed: Array<{ url: string; caption?: string }> = [];
    const nodes = renderFormattedBlock(
      'Đoạn trước hình\n[HÌNH VẼ: Hình minh họa #5 | Từ khóa trên hình: Ea, NO]\nĐoạn sau hình',
      'inline-test',
      [
        { id: 'img-50', url: '/api/v1/documents/images/fig50.png', caption: 'Hình minh họa #50' },
        { id: 'img-5', url: '/api/v1/documents/images/fig5.png', caption: 'Hình minh họa #5' },
      ],
      (im) => zoomed.push(im),
      0
    ) as any[];
    const flatJson = JSON.stringify(nodes, (_k, v) => (typeof v === 'symbol' ? undefined : v));
    expect(flatJson).toContain('fig5.png');
    expect(flatJson).not.toContain('fig50.png');

    const cleaned = sanitizeLatexForKatex('\\mathrm{V=-\\\\frac{dC_A}{dt}+\\boldmath{x}+\\partialC}');
    expect(cleaned).not.toContain('\\boldmath');
    expect(cleaned).toContain('\\frac');
    expect(cleaned).toContain('\\partial C');
  });

  it('protects clean Unicode Vietnamese containing oà/oá/eà from VNI false-positive corruption ("Toàn bộ" != "Tồn bộ")', () => {
    expect(normalizeVietnameseLegacyFont('Toàn bộ nội dung tài liệu')).toBe('Toàn bộ nội dung tài liệu');
    expect(normalizeVietnameseLegacyFont('Toán cao cấp C1 đại học')).toBe('Toán cao cấp C1 đại học');
    expect(normalizeVietnameseLegacyFont('Hòa tan dung dịch và Khoản mục')).toBe('Hòa tan dung dịch và Khoản mục');
    expect(normalizeVietnameseLegacyFont('TOAØN BOÄ NOÄI DUNG')).toBe('TOÀN BỘ NỘI DUNG');
  });

  it('never hangs renderFormattedBlock on standalone pipe lines or malformed tables', () => {
    const blocks = renderFormattedBlock(
      'Đoạn mở đầu\n|AB| = 5 cm\n|---|---|\nKết thúc phương trình hóa học HH2-10.',
      'hh2-test'
    );
    expect(Array.isArray(blocks)).toBe(true);
    expect((blocks as any[]).length).toBeGreaterThanOrEqual(2);
  });
});
