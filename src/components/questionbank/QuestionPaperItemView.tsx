import React from 'react';
import { BookOpen, Check, Edit3, Image as ImageIcon, Sliders, Trash2 } from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { InteractiveExamImage } from '../common/InteractiveExamImage';
import { EssayLinesControl } from '../common/EssayLinesControl';
import { resolveImageUrl } from '../../services/apiClient';
import { AnswerMode, ExamStandardMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import {
  formatTrueFalseOptionForLang,
  resolveEssayLineConfig,
} from '../../utils/examPartitionUtils';
import { isValidOmr2025NumericAnswer } from '../../utils/questionConversionUtils';
import { ExamVariantQuestion } from './types';
import { PaperA4Header } from './PaperA4Header';

interface QuestionPaperItemViewProps {
  q: ExamVariantQuestion;
  index: number;
  displayNum: number;
  qMode: AnswerMode;
  isWrittenQ: boolean;
  isEn: boolean;
  activeExamCode: string;
  examStandard: ExamStandardMode;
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
  brokenImage: boolean;
  onImageError: () => void;
  onImageClick: (url: string, caption?: string) => void;
  onStartEdit: () => void;
  onQuickEditQuestion?: (questionId: string, updatedData: any) => void;
  onDeleteQuestion?: (questionId: string) => void;
  pendingDeleteQId: string | null;
  setPendingDeleteQId: (id: string | null) => void;
}

export const QuestionPaperItemView: React.FC<QuestionPaperItemViewProps> = (p) => {
  const { q, index, displayNum, qMode, isEn } = p;
  const sectionRawKey = (q.sectionTitle || '').trim() || '__EMPTY_SECTION__';
  const isSectionEditing = p.editingSectionKey === `${sectionRawKey}::${q.id}`;
  const rawImg = q.imageUrl || (q as any).image_url;
  const normalizedSrc = rawImg ? resolveImageUrl(rawImg) || rawImg : '';
  const caption = q.imageCaption || (q as any).image_caption;

  const renderSmartEssayLines = (linesCount: number, spacing: 'compact' | 'normal' | 'wide', widthPct: number, isShortType = false) => {
    const rowH = spacing === 'compact' ? 'h-3.5' : spacing === 'wide' ? 'h-7' : 'h-5';
    if (linesCount <= 0) return null;
    if (isShortType && linesCount <= 1) {
      return (
        <div className="text-xs text-slate-700 flex items-end gap-1.5">
          <span className="shrink-0">{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</span>
          <span style={{ width: `${Math.min(widthPct, 82)}%` }} className="inline-block border-b border-dotted border-slate-500 h-4" />
        </div>
      );
    }
    const screenPreviewLimit = linesCount > 10 ? 8 : linesCount;
    const estPages = Math.max(1, Math.round((linesCount / 30) * 10) / 10);
    return (
      <div className="space-y-1.5 pt-0.5">
        {isShortType && <div className="text-xs text-slate-600 font-medium">{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</div>}
        {Array.from({ length: screenPreviewLimit }).map((_, lIdx) => (
          <div key={lIdx} style={{ width: `${widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH}`} />
        ))}
        {linesCount > 10 && (
          <>
            <div className="no-print inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-teal-50/90 border border-teal-200 text-xs font-semibold text-[#006d70]">
              <span>Đang cấu hình <strong>{linesCount}</strong> dòng chấm (~{estPages} trang A4)</span>
            </div>
            <div className="hidden print:block space-y-1.5">
              {Array.from({ length: linesCount - screenPreviewLimit }).map((_, extraIdx) => (
                <div key={`extra-${extraIdx}`} style={{ width: `${widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH}`} />
              ))}
            </div>
          </>
        )}
      </div>
    );
  };

  return (
    <>
      {p.isPartIStart && (
        <div className="px-3.5 py-2 rounded-lg bg-slate-50 border-2 border-slate-800 text-slate-900 font-extrabold text-xs sm:text-sm uppercase tracking-wide flex items-center justify-between gap-2 group/p1">
          {p.editingPartBanner === 'part1' ? (
            <div className="flex items-center gap-2 flex-1 no-print">
              <input data-testid="qbank-preview-edit-part1-input" type="text" value={p.draftPartBannerText} onChange={(e) => p.setDraftPartBannerText(e.target.value)} className="flex-1 h-8 px-2 rounded border border-[#008689] bg-white text-slate-900 text-xs font-bold" autoFocus />
              <button data-testid="qbank-preview-save-part1-btn" type="button" onClick={() => { p.onQuickPaperConfigChange?.({ part1Title: p.draftPartBannerText.trim() }); p.setEditingPartBanner(null); }} className="h-8 px-3 rounded bg-[#008689] text-white text-xs font-bold cursor-pointer">Lưu</button>
            </div>
          ) : (
            <>
              <span>{p.part1DisplayText}</span>
              {p.onQuickPaperConfigChange && (
                <button data-testid="qbank-preview-edit-part1-btn" type="button" onClick={() => { p.setEditingPartBanner('part1'); p.setDraftPartBannerText(p.part1DisplayText); }} className="opacity-60 group-hover/p1:opacity-100 p-1 rounded hover:bg-slate-200 text-slate-700 no-print cursor-pointer" title="Sửa tiêu đề banner Phần I">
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
              <PaperA4Header universityName={p.universityName} facultyName={p.facultyName} displayPaperTitle={p.displayPaperTitle} subjectName={p.subjectName} examDuration={p.examDuration} examCode={p.activeExamCode} isEn={isEn} customPaperConfig={p.customPaperConfig} />
            </div>
          )}
          <div className="mt-4 px-3.5 py-2 rounded-lg bg-amber-50/90 border-2 border-amber-800 text-amber-950 font-extrabold text-xs sm:text-sm uppercase tracking-wide flex items-center justify-between gap-2 group/p2">
            {p.editingPartBanner === 'part2' ? (
              <div className="flex items-center gap-2 flex-1 no-print">
                <input data-testid="qbank-preview-edit-part2-input" type="text" value={p.draftPartBannerText} onChange={(e) => p.setDraftPartBannerText(e.target.value)} className="flex-1 h-8 px-2 rounded border border-amber-500 bg-white text-slate-900 text-xs font-bold" autoFocus />
                <button data-testid="qbank-preview-save-part2-btn" type="button" onClick={() => { p.onQuickPaperConfigChange?.({ part2Title: p.draftPartBannerText.trim() }); p.setEditingPartBanner(null); }} className="h-8 px-3 rounded bg-amber-700 text-white text-xs font-bold cursor-pointer">Lưu</button>
              </div>
            ) : (
              <>
                <span>{p.part2DisplayText}</span>
                {p.onQuickPaperConfigChange && (
                  <button data-testid="qbank-preview-edit-part2-btn" type="button" onClick={() => { p.setEditingPartBanner('part2'); p.setDraftPartBannerText(p.part2DisplayText); }} className="opacity-60 group-hover/p2:opacity-100 p-1 rounded hover:bg-amber-100 text-amber-800 no-print cursor-pointer" title="Sửa tiêu đề banner Phần II">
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
                data-testid="qbank-preview-edit-section-title-input" type="text" value={p.draftSectionTitle}
                onChange={(e) => p.setDraftSectionTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && p.draftSectionTitle.trim()) { p.onRenameSectionTitle?.(sectionRawKey, p.draftSectionTitle.trim()); p.setEditingSectionKey(null); }
                  else if (e.key === 'Escape') p.setEditingSectionKey(null);
                }}
                className="flex-1 h-8 px-2.5 text-xs sm:text-sm font-bold border border-teal-400 rounded-lg bg-white" autoFocus
              />
              <button data-testid="qbank-preview-save-section-title-btn" type="button" onClick={() => { if (p.draftSectionTitle.trim()) p.onRenameSectionTitle?.(sectionRawKey, p.draftSectionTitle.trim()); p.setEditingSectionKey(null); }} className="h-8 px-2.5 rounded-lg bg-[#008689] text-white text-xs font-bold flex items-center gap-1 cursor-pointer"><Check className="w-3.5 h-3.5" /> Lưu</button>
              <button data-testid="qbank-preview-cancel-section-title-btn" type="button" onClick={() => p.setEditingSectionKey(null)} className="h-8 px-2 rounded-lg bg-slate-100 text-slate-600 text-xs font-semibold cursor-pointer">Hủy</button>
            </div>
          ) : (
            <>
              <h4 className="text-xs sm:text-sm font-extrabold text-slate-900 uppercase tracking-wide">{p.normalizedSecTitle}</h4>
              <div className="flex items-center gap-1 no-print shrink-0">
                {p.onRenameSectionTitle && (
                  <button data-testid={`qbank-preview-edit-section-${q.id}-btn`} type="button" onClick={() => { p.setEditingSectionKey(`${sectionRawKey}::${q.id}`); p.setDraftSectionTitle(q.sectionTitle?.trim() || p.normalizedSecTitle); }} className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-slate-600 hover:text-[#006d70] text-xs font-medium cursor-pointer">
                    <Edit3 className="w-3 h-3" /><span className="hidden sm:inline">Đổi tên</span>
                  </button>
                )}
                {p.onOpenStructureModal && (
                  <button data-testid={`qbank-preview-edit-section-batch-${q.id}-btn`} type="button" onClick={() => p.onOpenStructureModal?.(sectionRawKey)} className="opacity-65 group-hover/sec:opacity-100 inline-flex items-center gap-1 px-2 py-0.5 rounded hover:bg-teal-50 text-[#008689] text-xs font-semibold cursor-pointer">
                    <Sliders className="w-3 h-3" /><span className="hidden sm:inline">Chỉnh Phần</span>
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {p.isFirstOfPassage && q.passageData && (
        <div className="my-3 p-3.5 rounded-xl bg-slate-50 border border-slate-300 text-xs text-slate-800 space-y-2 print:bg-white">
          <div className="flex items-center gap-2 font-bold text-slate-900 uppercase tracking-wide">
            <BookOpen className="w-4 h-4 text-[#008689] shrink-0" />
            <span>{q.passageData.title || (isEn ? 'Shared Reading Passage' : 'Bài đọc / Tình huống dùng chung')}</span>
          </div>
          <div className="leading-relaxed whitespace-pre-wrap"><MathRenderer content={q.passageData.content} /></div>
          {q.passageData.imageUrl && (
            <div className="text-center pt-1">
              <img src={resolveImageUrl(q.passageData.imageUrl)} alt={q.passageData.imageCaption || 'Sơ đồ bài đọc'} className="max-h-48 mx-auto rounded object-contain border border-slate-200" />
            </div>
          )}
        </div>
      )}

      <div data-question-id={q.id} className={`space-y-2 text-sm text-slate-900 exam-question-item group relative ${p.isWrittenQ && resolveEssayLineConfig(q).lines > 4 ? 'exam-question-flow' : ''}`}>
        <div className="flex items-start justify-between gap-2">
          <div className="font-semibold leading-relaxed flex-1 exam-q-stem">
            <span className="font-extrabold mr-1">{isEn ? `Question ${displayNum}:` : `Câu ${displayNum}:`}</span>
            {p.customPaperConfig?.showPoints && q.points !== undefined && Number(q.points) > 0 && (
              <span className="mr-1.5 text-xs font-bold text-[#006d70]">({q.points} {isEn ? 'pts' : 'điểm'})</span>
            )}
            <MathRenderer content={q.question} inline />
          </div>
          <div className="flex items-center gap-1 no-print shrink-0">
            {p.onQuickEditQuestion && (
              <button data-testid={`qbank-preview-edit-start-${q.id}-btn`} type="button" onClick={p.onStartEdit} className="opacity-65 group-hover:opacity-100 inline-flex items-center gap-1 px-2 py-1 rounded hover:bg-teal-50 text-slate-600 hover:text-[#006d70] text-xs font-medium cursor-pointer">
                <Edit3 className="w-3.5 h-3.5" /><span className="hidden sm:inline">Sửa</span>
              </button>
            )}
            {p.onDeleteQuestion && (
              p.pendingDeleteQId === q.id ? (
                <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-1.5 py-0.5 text-xs">
                  <button data-testid={`qbank-preview-delete-confirm-${q.id}-btn`} type="button" onClick={() => { p.setPendingDeleteQId(null); p.onDeleteQuestion?.(q.id); }} className="px-2 py-0.5 rounded bg-rose-600 text-white font-bold cursor-pointer">Xóa</button>
                  <button data-testid={`qbank-preview-delete-cancel-${q.id}-btn`} type="button" onClick={() => p.setPendingDeleteQId(null)} className="px-1.5 py-0.5 text-slate-600 font-semibold cursor-pointer">Hủy</button>
                </div>
              ) : (
                <button data-testid={`qbank-preview-delete-${q.id}-btn`} type="button" onClick={() => p.setPendingDeleteQId(q.id)} className="opacity-45 group-hover:opacity-100 p-1 rounded hover:bg-rose-50 text-slate-500 hover:text-rose-600 cursor-pointer" title="Xóa câu hỏi này">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )
            )}
          </div>
        </div>

        {rawImg && (
          <div className="my-2.5 print:break-inside-avoid print:my-2">
            {!p.brokenImage ? (
              <InteractiveExamImage
                src={normalizedSrc} fallbackSrc={rawImg} alt={caption || `Sơ đồ câu ${index + 1}`} caption={caption}
                widthPct={q.imageWidthPct || 60} align={q.imageAlign || 'center'} offsetPct={q.imageOffsetPct}
                editable={Boolean(p.onQuickEditQuestion)} testIdPrefix={`qbank-preview-img-${q.id}`} imgTestId={`qbank-preview-image-zoom-${q.id}-img`}
                onChangeLayout={p.onQuickEditQuestion ? (layout) => p.onQuickEditQuestion?.(q.id, layout) : undefined}
                onZoom={() => p.onImageClick(normalizedSrc, caption)} onImageError={p.onImageError}
              />
            ) : (
              <div data-testid={`qbank-preview-image-fallback-zoom-${q.id}-btn`} className="w-full max-w-md mx-auto p-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 text-center cursor-pointer" onClick={() => p.onImageClick(normalizedSrc, caption)}>
                <div className="flex items-center justify-center gap-1.5 text-xs font-semibold text-slate-700"><ImageIcon className="w-4 h-4 text-slate-500" /><span>{caption || `Sơ đồ câu ${index + 1}`}</span></div>
              </div>
            )}
          </div>
        )}

        {(!q.questionType || q.questionType === 'TRUE_FALSE_GROUP') && q.statements && q.statements.length > 0 && (
          <div className="space-y-1.5 pl-2 pt-1">
            {q.statements.map((stmt, sIdx) => (
              <div key={stmt.id || sIdx} className="text-xs sm:text-sm text-slate-800 flex items-start justify-between gap-2 border-b border-slate-100 pb-1">
                <div><span className="font-bold">{stmt.label || String.fromCharCode(97 + sIdx)})</span> <MathRenderer content={stmt.text} inline /></div>
                <span className="text-xs font-semibold shrink-0 no-print text-slate-700">[{stmt.isCorrect ? (isEn ? 'T' : 'Đ') : (isEn ? 'F' : 'S')}]</span>
              </div>
            ))}
          </div>
        )}

        {q.questionType === 'MATCHING' && q.matchingPairs && q.matchingPairs.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-12 print:grid-cols-12 gap-3 pl-2 pt-2 text-xs">
            <div className="md:col-span-5 print:col-span-5 space-y-1.5">
              <div className="font-bold text-slate-700 uppercase">{isEn ? 'Column A' : 'Cột A'}</div>
              {q.matchingPairs.map((pair, pIdx) => <div key={pair.id || pIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200"><strong>{pIdx + 1}.</strong> <MathRenderer content={pair.leftText} inline /></div>)}
            </div>
            <div className="hidden md:block print:block md:col-span-2 print:col-span-2" />
            <div className="md:col-span-5 print:col-span-5 space-y-1.5">
              <div className="font-bold text-slate-700 uppercase">{isEn ? 'Column B' : 'Cột B'}</div>
              {(q.shuffledMatchingRight || q.matchingPairs.map((mp, i) => ({ label: String.fromCharCode(65 + i), text: mp.rightText }))).map((item, rIdx) => <div key={rIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200"><strong>{item.label}.</strong> <MathRenderer content={item.text} inline /></div>)}
            </div>
          </div>
        )}

        {(q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) ? (() => {
          const { lines, spacing, widthPct } = resolveEssayLineConfig(q);
          return (
            <div className="pl-2 pt-1.5 space-y-2">
              {p.onQuickEditQuestion && (
                <div className="no-print md:opacity-0 md:max-h-0 md:overflow-hidden md:group-hover:opacity-100 md:group-hover:max-h-20 md:group-focus-within:opacity-100 md:group-focus-within:max-h-20 transition-all">
                  <EssayLinesControl questionId={q.id} label="Khoảng trống trả lời" minLines={0} lines={lines} widthPct={widthPct} spacing={spacing} showSpacing={true} onChange={(patch) => p.onQuickEditQuestion?.(q.id, patch)} />
                </div>
              )}
              {renderSmartEssayLines(lines, spacing, widthPct, false)}
              {(q.sampleAnswer || (q.essayRubric && q.essayRubric.length > 0)) && (
                <div className="text-xs bg-slate-50 border border-slate-200 rounded-lg p-2.5 space-y-1 no-print">
                  <div className="font-bold text-slate-800">Hướng dẫn chấm Tự luận:</div>
                  {q.sampleAnswer && <div className="text-slate-700 whitespace-pre-wrap"><MathRenderer content={q.sampleAnswer} /></div>}
                  {q.essayRubric && q.essayRubric.length > 0 && (
                    <div className="pt-1 flex flex-wrap gap-1.5">{q.essayRubric.map((rb, rIdx) => <span key={rIdx} className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold"><MathRenderer content={rb.step} inline /> ({rb.score}đ)</span>)}</div>
                  )}
                </div>
              )}
            </div>
          );
        })() : ((q.questionType === 'SHORT_ANSWER' || q.questionType === 'GROUP_PASSAGE') && qMode !== 'MCQ_OMR') ? (() => {
          const { lines, spacing, widthPct } = resolveEssayLineConfig({ ...q, answerLines: q.answerLines !== undefined ? q.answerLines : 1 });
          const isNumeric2025 = isValidOmr2025NumericAnswer(q.shortAnswer ?? q.sampleAnswer);
          return (
            <div className="pl-2 pt-1 space-y-1.5">
              {qMode === 'OMR_2025' ? (
                <div className="space-y-1.5">
                  <div className="text-xs text-slate-700">{isEn ? 'Numeric answer (max 4 chars): [___][___][___][___]' : 'Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]'}</div>
                  {!isNumeric2025 && p.onQuickEditQuestion && (
                    <button data-testid={`qbank-preview-fix-short-written-${q.id}-btn`} type="button" onClick={() => p.onQuickEditQuestion?.(q.id, { answerMode: 'WRITTEN', answerLines: q.answerLines && q.answerLines > 0 ? q.answerLines : 2 })} className="no-print h-8 px-2.5 rounded bg-amber-600 text-white text-xs font-bold cursor-pointer">
                      Chuyển sang Kẻ dòng giấy
                    </button>
                  )}
                </div>
              ) : renderSmartEssayLines(lines, spacing, widthPct, true)}
              <div className="text-xs text-slate-700 bg-amber-50/70 border border-amber-200 rounded-lg px-2.5 py-1.5 flex items-center gap-2 no-print">
                <span className="font-bold text-amber-900">Đáp án chuẩn:</span>
                <span className="font-mono bg-white px-2 py-0.5 rounded border border-amber-300 font-bold">{q.shortAnswer ?? q.sampleAnswer ?? 'Xem giải thích'}</span>
              </div>
            </div>
          );
        })() : qMode === 'MCQ_OMR' ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-2 pl-2 pt-1">
            {(q.options || []).map((opt, oIdx) => (
              <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1">
                <span className="font-bold shrink-0">{opt.label || ['A', 'B', 'C', 'D', 'E', 'F'][oIdx]}.</span>
                <span className="flex-1"><MathRenderer content={formatTrueFalseOptionForLang(opt.text, !isEn)} inline /></span>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </>
  );
};
