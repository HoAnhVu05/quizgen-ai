import { readFileSync } from 'fs';
import { resolve } from 'path';
import { describe, expect, it } from 'vitest';
import { distribute10Points, getSectionGroupKey, computeExamPointsSummary } from '../../src/components/questionbank/useSectionStructureDraft';
import { getReviewStatusBadgeMeta } from '../../src/components/review/reviewConstants';
import { computeExamPointsSummary as canonicalPointsSummary } from '../../src/utils/questionConversionUtils';

const ROOT = resolve(__dirname, '../..');
const readRepo = (rel: string) => readFileSync(resolve(ROOT, rel), 'utf8');

describe('KT-1 — Wave 1 Revert & 22 Regression Fixes', () => {
  it('1. ExamStudioHeader keeps 3-button cluster with A11y dropdown menus & Quanta UI map routes export/assign through them', () => {
    const header = readRepo('src/components/questionbank/ExamStudioHeader.tsx');
    expect(header).toContain('aria-expanded={openMenu === \'save\'}');
    expect(header).toContain('aria-haspopup="menu"');
    expect(header).toContain('data-testid="qbank-save-assign-menu"');
    expect(header).toContain('aria-expanded={openMenu === \'export\'}');
    expect(header).toContain('data-testid="qbank-export-menu"');
    expect(header).toContain('role="menu"');
    expect(header).toContain('role="menuitem"');
    expect(header).toContain('Kho Đề Đã Sinh');
    expect(header).toContain('Lưu / Giao lớp');
    expect(header).toContain('Xuất bản &amp; In đề');

    const uiMap = JSON.parse(readRepo('src/config/quantaUIAddressMap.json'));
    expect(uiMap.zones['qbank.save_assign_menu']?.openTriggerId).toBe('qbank-header-save-assign-menu-btn');
    expect(uiMap.zones['qbank.export_menu']?.openTriggerId).toBe('qbank-header-export-menu-btn');
    expect(uiMap.elements['qbank-header-export-docx-btn']?.zone).toBe('qbank.export_menu');
    expect(uiMap.elements['qbank-header-assign-group-btn']?.zone).toBe('qbank.save_assign_menu');
  });

  it('2. plan_healer._make_wait_bank_step maps print to qbank-preview-print-btn and others to qbank-header-export-menu-btn', () => {
    const healer = readRepo('services/ai-service/src/quanta_v3/plan_healer.py');
    expect(healer).toContain('qbank-preview-print-btn');
    expect(healer).toContain('qbank-header-export-menu-btn');
  });

  it('3. useTextbookDocuments memoizes bridge callbacks to keep polling stable', () => {
    const src = readRepo('src/components/textbook/useTextbookDocuments.ts');
    expect(src).toContain('useCallback');
    expect(src).not.toContain('prevDocumentsRef');
  });

  it('4. useDashboardStats uses per-user quizgen_uploaded_documents_${uid} key', () => {
    const src = readRepo('src/components/dashboard/useDashboardStats.ts');
    expect(src).toContain('quizgen_uploaded_documents_${uid}');
  });

  it('5. useSectionStructureDraft restores __EMPTY_SECTION__, Math.max(0.01, last), and re-exports canonical computeExamPointsSummary', () => {
    expect(getSectionGroupKey({ sectionTitle: '   ' } as any)).toBe('__EMPTY_SECTION__');
    expect(getSectionGroupKey({ sectionTitle: 'PHẦN I' } as any)).toBe('PHẦN I');
    expect(computeExamPointsSummary).toBe(canonicalPointsSummary);

    const pts = distribute10Points(Array.from({ length: 1001 }, () => ({})));
    expect(pts[pts.length - 1].points).toBeGreaterThanOrEqual(0.01);
  });

  it('6. reviewConstants handles locked_for_exam with emerald badge', () => {
    const meta = getReviewStatusBadgeMeta('locked_for_exam' as any);
    expect(meta.label).toBe('Đã chốt vào Đề thi');
    expect(meta.className).toContain('emerald');
    expect(meta.kind).toBe('approved');
  });

  it('7. useReviewWorkspaceState navigates to bank on last pending approval and restores activeQuestion fallback', () => {
    const src = readRepo('src/components/review/useReviewWorkspaceState.ts');
    expect(src).toContain("onNavigate('bank')");
    expect(src).toContain('questions.find((q) => q.id === selectedId) ||');
    expect(src).toContain('questions[0]');
  });

  it('8. PaperPreviewView renders QuestionItemPrefixBanners outside inline edit ternary', () => {
    const src = readRepo('src/components/questionbank/PaperPreviewView.tsx');
    const bannerIdx = src.indexOf('<QuestionItemPrefixBanners');
    const editTernaryIdx = src.indexOf('edit.editingQId === q.id ?');
    expect(bannerIdx).toBeGreaterThan(-1);
    expect(editTernaryIdx).toBeGreaterThan(-1);
    expect(bannerIdx).toBeLessThan(editTernaryIdx);
  });

  it('9. QuestionPaperItemView restores all 4 render branches (TRUE_FALSE_GROUP WRITTEN, MATCHING, SHORT_ANSWER, MCQ_OMR)', () => {
    const src = readRepo('src/components/questionbank/QuestionPaperItemView.tsx');
    expect(src).toContain('[ ] Đúng');
    expect(src).toContain('[ ] Sai');
    expect(src).toContain('Ghi cặp ghép:');
    expect(src).toContain('label="Chỗ điền"');
    expect(src).toContain('Answer key (Lecturer):');
    expect(src).toContain("String(q.shortAnswer).toLowerCase() !== 'null'");
    expect(src).toContain('(opt as any)?.content');
    expect(src).toContain("id: 'opt-d'");
  });
});
