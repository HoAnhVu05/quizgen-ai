import React from 'react';
import { BookOpen, Check, Edit3, Sliders } from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { resolveImageUrl } from '../../services/apiClient';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import { ExamVariantQuestion } from './types';
import { PaperA4Header } from './PaperA4Header';

interface QuestionItemPrefixBannersProps {
  q: ExamVariantQuestion;
  index: number;
  isEn: boolean;
  activeExamCode: string;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  universityName: string;
  facultyName: string;
  displayPaperTitle: string;
  subjectName: string;
  examDuration: number;
  customPaperConfig?: CustomExamPaperConfig;
  isPartIStart: boolean;
  isPartIIStart: boolean;
  part1DisplayText: string;
  part2DisplayText: string;
  editingPartBanner: 'part1' | 'part2' | null;
  draftPartBannerText: string;
  setEditingPartBanner: (v: 'part1' | 'part2' | null) => void;
  setDraftPartBannerText: (v: string) => void;
  onQuickPaperConfigChange?: (patch: Partial<CustomExamPaperConfig>) => void;
  isFirstOfSection: boolean;
  normalizedSecTitle: string;
  editingSectionKey: string | null;
  draftSectionTitle: string;
  setEditingSectionKey: (v: string | null) => void;
  setDraftSectionTitle: (v: string) => void;
  onRenameSectionTitle?: (oldTitle: string, newTitle: string) => void;
  onOpenStructureModal?: (sectionKey?: string | null) => void;
  isFirstOfPassage: boolean;
}

export const QuestionItemPrefixBanners: React.FC<QuestionItemPrefixBannersProps> = (p) => {
  const { q, index, isEn } = p;
  const sectionRawKey = (q.sectionTitle || '').trim() || '__EMPTY_SECTION__';
  const isSectionEditing = p.editingSectionKey === `${sectionRawKey}::${q.id}`;

  return (
    <>
      {p.isPartIStart && (
        <div className="px-3.5 py-2 rounded-lg bg-blue-50/80 border-2 border-blue-800 text-blue-950 font-extrabold text-xs sm:text-sm uppercase tracking-wide flex items-center justify-between gap-2 group/p1">
          {p.editingPartBanner === 'part1' ? (
            <div className="flex items-center gap-2 flex-1 no-print">
              <input
                data-testid="qbank-preview-edit-part1-input"
                type="text"
                value={p.draftPartBannerText}
                onChange={(e) => p.setDraftPartBannerText(e.target.value)}
                className="flex-1 h-8 px-2 rounded border border-blue-400 bg-white text-slate-900 text-xs font-bold"
                autoFocus
              />
              <button
                data-testid="qbank-preview-save-part1-btn"
                type="button"
                onClick={() => {
                  p.onQuickPaperConfigChange?.({ part1Title: p.draftPartBannerText.trim() });
                  p.setEditingPartBanner(null);
                }}
                className="h-8 px-3 rounded bg-blue-700 text-white text-xs font-bold cursor-pointer"
              >
                Lưu
              </button>
            </div>
          ) : (
            <>
              <span>{p.part1DisplayText}</span>
              {p.onQuickPaperConfigChange && (
                <button
                  data-testid="qbank-preview-edit-part1-btn"
                  type="button"
                  onClick={() => {
                    p.setEditingPartBanner('part1');
                    p.setDraftPartBannerText(p.part1DisplayText);
                  }}
                  className="opacity-60 group-hover/p1:opacity-100 p-1 rounded hover:bg-blue-100 text-blue-800 no-print cursor-pointer"
                  title="Sửa tiêu đề banner Phần I"
                >
                  <Edit3 className="w-3.5 h-3.5" />
                </button>
              )}
            </>
          )}
        </div>
      )}

      {p.isPartIIStart && (
        <>
          {p.exportPartScope === 'separate_sheets' && index > 0 && (
            <div className="my-5 space-y-4">
              <div className="text-center text-xs font-bold uppercase text-slate-500 border-t border-slate-300 pt-2">
                {isEn ? '— END OF PART I —' : '— HẾT PHẦN I (NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —'}
              </div>
              <div className="flex items-center gap-2 text-xs font-bold text-[#006d70] bg-teal-50 border border-dashed border-[#008689]/50 rounded-lg px-3 py-1.5 no-print">
                <span className="flex-1 border-t border-dashed border-[#008689]/40" />
                <span>TỜ 2 RIÊNG BIỆT (SANG TRANG KHI IN / XUẤT FILE)</span>
                <span className="flex-1 border-t border-dashed border-[#008689]/40" />
              </div>
              <PaperA4Header
                universityName={p.universityName}
                facultyName={p.facultyName}
                displayPaperTitle={p.displayPaperTitle}
                subjectName={p.subjectName}
                examDuration={p.examDuration}
                examCode={p.activeExamCode}
                isEn={isEn}
                customPaperConfig={p.customPaperConfig}
              />
            </div>
          )}
          <div className="mt-4 px-3.5 py-2 rounded-lg bg-amber-50/90 border-2 border-amber-800 text-amber-950 font-extrabold text-xs sm:text-sm uppercase tracking-wide flex items-center justify-between gap-2 group/p2">
            {p.editingPartBanner === 'part2' ? (
              <div className="flex items-center gap-2 flex-1 no-print">
                <input
                  data-testid="qbank-preview-edit-part2-input"
                  type="text"
                  value={p.draftPartBannerText}
                  onChange={(e) => p.setDraftPartBannerText(e.target.value)}
                  className="flex-1 h-8 px-2 rounded border border-amber-500 bg-white text-slate-900 text-xs font-bold"
                  autoFocus
                />
                <button
                  data-testid="qbank-preview-save-part2-btn"
                  type="button"
                  onClick={() => {
                    p.onQuickPaperConfigChange?.({ part2Title: p.draftPartBannerText.trim() });
                    p.setEditingPartBanner(null);
                  }}
                  className="h-8 px-3 rounded bg-amber-700 text-white text-xs font-bold cursor-pointer"
                >
                  Lưu
                </button>
              </div>
            ) : (
              <>
                <span>{p.part2DisplayText}</span>
                {p.onQuickPaperConfigChange && (
                  <button
                    data-testid="qbank-preview-edit-part2-btn"
                    type="button"
                    onClick={() => {
                      p.setEditingPartBanner('part2');
                      p.setDraftPartBannerText(p.part2DisplayText);
                    }}
                    className="opacity-60 group-hover/p2:opacity-100 p-1 rounded hover:bg-amber-100 text-amber-800 no-print cursor-pointer"
                    title="Sửa tiêu đề banner Phần II"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                )}
              </>
            )}
          </div>
        </>
      )}

      {p.isFirstOfSection && p.normalizedSecTitle && (
        <div className="pt-3 pb-1.5 border-b-2 border-slate-800 flex items-center justify-between gap-2 group/sec">
          {isSectionEditing ? (
            <div className="flex items-center gap-2 flex-1 no-print">
              <input
                data-testid="qbank-preview-edit-section-title-input"
                type="text"
                value={p.draftSectionTitle}
                onChange={(e) => p.setDraftSectionTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && p.draftSectionTitle.trim()) {
                    p.onRenameSectionTitle?.(sectionRawKey, p.draftSectionTitle.trim());
                    p.setEditingSectionKey(null);
                  } else if (e.key === 'Escape') p.setEditingSectionKey(null);
                }}
                className="flex-1 h-8 px-2.5 text-xs sm:text-sm font-bold border border-teal-400 rounded-lg bg-white"
                autoFocus
              />
              <button
                data-testid="qbank-preview-save-section-title-btn"
                type="button"
                onClick={() => {
                  if (p.draftSectionTitle.trim()) p.onRenameSectionTitle?.(sectionRawKey, p.draftSectionTitle.trim());
                  p.setEditingSectionKey(null);
                }}
                className="h-8 px-2.5 rounded-lg bg-[#008689] text-white text-xs font-bold flex items-center gap-1 cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" /> Lưu
              </button>
              <button
                data-testid="qbank-preview-cancel-section-title-btn"
                type="button"
                onClick={() => p.setEditingSectionKey(null)}
                className="h-8 px-2 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold cursor-pointer"
              >
                Hủy
              </button>
            </div>
          ) : (
            <>
              <h4 className="text-xs sm:text-sm font-extrabold text-slate-900 uppercase tracking-wide">{p.normalizedSecTitle}</h4>
              <div className="flex items-center gap-1 no-print shrink-0">
                {p.onRenameSectionTitle && (
                  <button
                    data-testid={`qbank-preview-edit-section-${q.id}-btn`}
                    type="button"
                    onClick={() => {
                      p.setEditingSectionKey(`${sectionRawKey}::${q.id}`);
                      p.setDraftSectionTitle(q.sectionTitle?.trim() || p.normalizedSecTitle);
                    }}
                    className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-slate-600 hover:text-[#006d70] text-xs font-medium cursor-pointer"
                  >
                    <Edit3 className="w-3 h-3" /><span className="hidden sm:inline">Đổi tên</span>
                  </button>
                )}
                {p.onOpenStructureModal && (
                  <button
                    data-testid={`qbank-preview-edit-section-batch-${q.id}-btn`}
                    type="button"
                    onClick={() => p.onOpenStructureModal?.(sectionRawKey)}
                    className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-[#008689] text-xs font-semibold cursor-pointer"
                  >
                    <Sliders className="w-3 h-3" /><span className="hidden sm:inline">Chỉnh Phần</span>
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {p.isFirstOfPassage && q.passageData && (
        <div className="my-3 p-3.5 rounded-xl bg-purple-50/70 border border-purple-200 text-xs text-slate-800 space-y-2 print:bg-white print:border-slate-400">
          <div className="flex items-center gap-2 font-bold text-purple-900 uppercase tracking-wide">
            <BookOpen className="w-4 h-4 text-purple-600 shrink-0" />
            <span>{q.passageData.title || (isEn ? 'Shared Reading Passage' : 'Bài đọc / Tình huống dùng chung')}</span>
          </div>
          <div className="leading-relaxed whitespace-pre-wrap"><MathRenderer content={q.passageData.content} /></div>
          {q.passageData.imageUrl && (
            <div className="text-center pt-1">
              <img src={resolveImageUrl(q.passageData.imageUrl)} alt={q.passageData.imageCaption || 'Sơ đồ bài đọc'} className="max-h-48 mx-auto rounded object-contain border border-purple-200" />
            </div>
          )}
        </div>
      )}
    </>
  );
};
