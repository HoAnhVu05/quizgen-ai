import { describe, expect, it } from 'vitest';
import {
  LEGAL_DOCUMENTS,
  LEGAL_SUPPORT_EMAIL,
  LEGAL_TAB_ORDER,
} from '../../src/components/legal/legalContent';
import { resolveLegalPageFromPath } from '../../src/components/legal/legalRoute';

describe('KT-6B public legal routes and content', () => {
  it('resolves /terms, /privacy, /refund (case-insensitive & trailing slash) and returns null otherwise', () => {
    expect(resolveLegalPageFromPath('/terms')).toBe('terms');
    expect(resolveLegalPageFromPath('/privacy')).toBe('privacy');
    expect(resolveLegalPageFromPath('/privacy/')).toBe('privacy');
    expect(resolveLegalPageFromPath('/refund')).toBe('refund');
    expect(resolveLegalPageFromPath('/TERMS/')).toBe('terms');
    expect(resolveLegalPageFromPath('/')).toBeNull();
    expect(resolveLegalPageFromPath('/login')).toBeNull();
    expect(resolveLegalPageFromPath('/api/v1/auth/me')).toBeNull();
    expect(resolveLegalPageFromPath('/terms/extra')).toBeNull();
  });

  it('includes complete Vietnamese content, support email, Decree 13/2023, and real processors', () => {
    expect(LEGAL_TAB_ORDER).toEqual(['terms', 'privacy', 'refund']);
    expect(LEGAL_SUPPORT_EMAIL).toBe('quizgen.ai.team@gmail.com');

    for (const key of LEGAL_TAB_ORDER) {
      const doc = LEGAL_DOCUMENTS[key];
      expect(doc.title.length).toBeGreaterThan(10);
      expect(doc.sections.length).toBeGreaterThanOrEqual(4);
      expect(doc.effectiveDate).toBe('29/12/2026');
    }

    const privacyText = JSON.stringify(LEGAL_DOCUMENTS.privacy);
    expect(privacyText).toContain('13/2023/NĐ-CP');
    expect(privacyText).toContain('Microsoft Azure');
    expect(privacyText).toContain('Cloudflare');
    expect(privacyText).toContain('Google Gemini AI');
    expect(privacyText).toContain('Google OAuth 2.0');
    expect(privacyText).toContain('PayOS VietQR');
    expect(privacyText).toContain('DELETE /api/v1/auth/me');
    expect(privacyText).toContain('quizgen.ai.team@gmail.com');

    const termsText = JSON.stringify(LEGAL_DOCUMENTS.terms);
    expect(termsText).toContain('rà soát');
    expect(termsText).toContain('thi chính thức');

    const refundText = JSON.stringify(LEGAL_DOCUMENTS.refund);
    expect(refundText).toContain('7 ngày');
    expect(refundText).toContain('3–7 ngày làm việc');
    expect(refundText).toContain('quizgen.ai.team@gmail.com');
  });
});
