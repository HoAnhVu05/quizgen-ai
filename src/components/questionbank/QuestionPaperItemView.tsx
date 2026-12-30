import React from 'react';
import { AlertTriangle, Edit3, Image as ImageIcon, Trash2 } from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { InteractiveExamImage } from '../common/InteractiveExamImage';
import { EssayLinesControl } from '../common/EssayLinesControl';
import { resolveImageUrl } from '../../services/apiClient';
import { AnswerMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import {
  formatTrueFalseOptionForLang,
  resolveEssayLineConfig,
} from '../../utils/examPartitionUtils';
import { isValidOmr2025NumericAnswer } from '../../utils/questionConversionUtils';
import { ExamVariantQuestion } from './types';

interface QuestionPaperItemViewProps {
  q: ExamVariantQuestion;
  index: number;
  displayNum: number;
  qMode: AnswerMode;
  isWrittenQ: boolean;
  isEn: boolean;
  customPaperConfig?: CustomExamPaperConfig;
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
              src={normalizedSrc} fallbackSrc={rawImg} alt={caption || `Sơ đồ câu ${displayNum}`} caption={caption}
              widthPct={q.imageWidthPct || 60} align={q.imageAlign || 'center'} offsetPct={q.imageOffsetPct}
              editable={Boolean(p.onQuickEditQuestion)} testIdPrefix={`qbank-preview-img-${q.id}`} imgTestId={`qbank-preview-image-zoom-${q.id}-img`}
              onChangeLayout={p.onQuickEditQuestion ? (layout) => p.onQuickEditQuestion?.(q.id, layout) : undefined}
              onZoom={() => p.onImageClick(normalizedSrc, caption)} onImageError={p.onImageError}
            />
          ) : (
            <div data-testid={`qbank-preview-image-fallback-zoom-${q.id}-btn`} className="w-full max-w-md mx-auto p-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 text-center cursor-pointer" onClick={() => p.onImageClick(normalizedSrc, caption)}>
              <div className="flex items-center justify-center gap-1.5 text-xs font-semibold text-slate-700"><ImageIcon className="w-4 h-4 text-slate-500" /><span>{caption || `Sơ đồ câu ${displayNum}`}</span></div>
            </div>
          )}
        </div>
      )}

      {/* TRUE_FALSE_GROUP — restored WRITTEN [ ] Đúng [ ] Sai branch (KT-1 #21) */}
      {(!q.questionType || q.questionType === 'TRUE_FALSE_GROUP') && q.statements && q.statements.length > 0 && (
        <div className="space-y-1.5 pl-2 pt-1">
          {q.statements.map((stmt, sIdx) => (
            <div key={stmt.id || sIdx} className="text-xs sm:text-sm text-slate-800 flex items-start justify-between gap-2 border-b border-slate-100 pb-1">
              <div><span className="font-bold">{stmt.label || String.fromCharCode(97 + sIdx)})</span> <MathRenderer content={stmt.text} inline /></div>
              {qMode === 'WRITTEN' ? (
                <div className="flex items-center gap-2 shrink-0 text-[11px] font-semibold text-slate-700">
                  <span>{isEn ? '[ ] True' : '[ ] Đúng'}</span>
                  <span>{isEn ? '[ ] False' : '[ ] Sai'}</span>
                  <span className="text-[10px] font-bold px-1 py-0.5 rounded bg-emerald-50 text-emerald-700 no-print">
                    ({stmt.isCorrect ? (isEn ? 'T' : 'Đ') : (isEn ? 'F' : 'S')})
                  </span>
                </div>
              ) : (
                <span className="text-[11px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 shrink-0 no-print">
                  [ {stmt.isCorrect ? (isEn ? 'T' : 'Đ') : (isEn ? 'F' : 'S')} ]
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      {/* MATCHING — restored written pair line + dashed divider (KT-1 #21) */}
      {q.questionType === 'MATCHING' && q.matchingPairs && q.matchingPairs.length > 0 && (
        <div className="pl-2 pt-2 space-y-2">
          <div className="grid grid-cols-1 md:grid-cols-12 print:grid-cols-12 gap-4 md:gap-2 print:gap-2 items-stretch text-xs">
            <div className="md:col-span-5 print:col-span-5 space-y-2">
              <div className="font-bold text-slate-700 uppercase text-[10px] tracking-wide">{isEn ? 'Column A' : 'Cột A'}</div>
              {q.matchingPairs.map((pair, pIdx) => <div key={pair.id || pIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200"><strong>{pIdx + 1}.</strong> <MathRenderer content={pair.leftText} inline /></div>)}
            </div>
            <div className="hidden md:flex print:flex md:col-span-2 print:col-span-2 items-center justify-center">
              <div className="h-full border-l border-dashed border-slate-300" />
            </div>
            <div className="md:col-span-5 print:col-span-5 space-y-2">
              <div className="font-bold text-slate-700 uppercase text-[10px] tracking-wide">{isEn ? 'Column B' : 'Cột B'}</div>
              {(q.shuffledMatchingRight || q.matchingPairs.map((mp, i) => ({ label: String.fromCharCode(65 + i), text: mp.rightText }))).map((item, rIdx) => <div key={rIdx} className="p-2 rounded-lg bg-slate-50 border border-slate-200"><strong>{item.label}.</strong> <MathRenderer content={item.text} inline /></div>)}
            </div>
          </div>
          {qMode === 'WRITTEN' && (
            <div className="text-xs font-semibold text-slate-700 pt-1 border-t border-dashed border-slate-300">
              {isEn ? 'Pairs:' : 'Ghi cặp ghép:'} {q.matchingPairs.map((_, pIdx) => `${pIdx + 1} - ____`).join('  ;  ')}
            </div>
          )}
        </div>
      )}

      {/* ESSAY / WRITTEN MULTIPLE_RESPONSE — restored rose rubric box */}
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
              <div className="text-xs bg-rose-50/70 border border-rose-200 rounded-lg p-2.5 space-y-1 no-print">
                <div className="font-bold text-rose-900">Hướng dẫn chấm Tự luận:</div>
                {q.sampleAnswer && <div className="text-slate-700 whitespace-pre-wrap"><MathRenderer content={q.sampleAnswer} /></div>}
                {q.essayRubric && q.essayRubric.length > 0 && (
                  <div className="pt-1 flex flex-wrap gap-1.5">{q.essayRubric.map((rb, rIdx) => <span key={rIdx} className="px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-900 font-semibold"><MathRenderer content={rb.step} inline /> ({rb.score}đ)</span>)}</div>
                )}
              </div>
            )}
          </div>
        );
      })() : ((q.questionType === 'SHORT_ANSWER' || q.questionType === 'GROUP_PASSAGE') && qMode !== 'MCQ_OMR') ? (() => {
        /* SHORT_ANSWER / GROUP_PASSAGE — restored hover EssayLinesControl, OMR 2025 amber warning, null guard, EN label (KT-1 #21) */
        const { lines, spacing, widthPct } = resolveEssayLineConfig({ ...q, answerLines: q.answerLines !== undefined ? q.answerLines : 1 });
        const isNumeric2025 = isValidOmr2025NumericAnswer(q.shortAnswer ?? q.sampleAnswer);
        return (
          <div className="pl-2 pt-1 space-y-1.5">
            {qMode === 'OMR_2025' ? (
              <div className="space-y-1.5">
                <div className="text-xs text-slate-700">{isEn ? 'Numeric answer (max 4 chars): [___][___][___][___]' : 'Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]'}</div>
                {!isNumeric2025 && (
                  <div className="no-print flex flex-wrap items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-amber-50 border border-amber-300 text-[11px] text-amber-900">
                    <span className="inline-flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                      <span>Đáp án không phải số ≤4 ký tự nên không tô được phiếu OMR 2025.</span>
                    </span>
                    {p.onQuickEditQuestion && (
                      <button
                        data-testid={`qbank-preview-fix-short-written-${q.id}-btn`}
                        type="button"
                        onClick={() => p.onQuickEditQuestion?.(q.id, { answerMode: 'WRITTEN', answerLines: q.answerLines && q.answerLines > 0 ? q.answerLines : 2 })}
                        className="px-2 py-0.5 rounded bg-amber-600 hover:bg-amber-700 text-white font-bold cursor-pointer shrink-0"
                      >
                        Chuyển sang Kẻ dòng giấy
                      </button>
                    )}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-1.5 pt-1">
                {p.onQuickEditQuestion && (
                  <div className="no-print md:opacity-0 md:max-h-0 md:overflow-hidden md:group-hover:opacity-100 md:group-hover:max-h-20 md:group-focus-within:opacity-100 md:group-focus-within:max-h-20 transition-all duration-150">
                    <EssayLinesControl
                      questionId={q.id}
                      label="Chỗ điền"
                      minLines={1}
                      lines={lines}
                      widthPct={widthPct}
                      spacing={spacing}
                      showSpacing={false}
                      onChange={(patch) => p.onQuickEditQuestion?.(q.id, patch)}
                    />
                  </div>
                )}
                {renderSmartEssayLines(lines, spacing, widthPct, true)}
              </div>
            )}
            <div className="text-[11px] text-slate-700 bg-amber-50/70 border border-amber-200 rounded-lg px-2.5 py-1.5 flex items-center gap-2 no-print">
              <span className="font-bold text-amber-800">{isEn ? 'Answer key (Lecturer):' : 'Đáp án chuẩn (GV):'}</span>
              <span className="font-mono bg-white px-2 py-0.5 rounded border border-amber-300 font-bold text-slate-900">
                {(() => {
                  const hasValidShort = q.shortAnswer !== null && q.shortAnswer !== undefined && String(q.shortAnswer).toLowerCase() !== 'null' && String(q.shortAnswer).trim() !== '';
                  const shortKeyText = hasValidShort ? String(q.shortAnswer).trim() : String(q.sampleAnswer || '').trim();
                  return shortKeyText ? <MathRenderer content={shortKeyText} inline /> : (isEn ? 'See explanation' : 'Xem giải thích');
                })()}
              </span>
            </div>
          </div>
        );
      })() : qMode === 'MCQ_OMR' ? (
        /* MCQ_OMR — restored 4-option padding & string | { content } support (KT-1 #21) */
        <div className="grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-2 pl-2 pt-1">
          {(() => {
            const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
            const opts = Array.isArray(q.options) && q.options.length > 0
              ? q.options.map((opt, oIdx) => ({
                  id: (opt as any)?.id || `opt-${oIdx}`,
                  label: (opt as any)?.label || labels[oIdx] || String(oIdx + 1),
                  text: formatTrueFalseOptionForLang(
                    typeof opt === 'string'
                      ? opt
                      : opt?.text || (opt as any)?.content || `${isEn ? 'Option' : 'Phương án'} ${labels[oIdx] || oIdx + 1}`,
                    !isEn
                  ),
                }))
              : [
                  { id: 'opt-a', label: 'A', text: isEn ? 'Option A' : 'Phương án A' },
                  { id: 'opt-b', label: 'B', text: isEn ? 'Option B' : 'Phương án B' },
                  { id: 'opt-c', label: 'C', text: isEn ? 'Option C' : 'Phương án C' },
                  { id: 'opt-d', label: 'D', text: isEn ? 'Option D' : 'Phương án D' },
                ];
            return opts.map((opt, oIdx) => (
              <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1">
                <span className="font-bold shrink-0">{opt.label}.</span>
                <span className="flex-1"><MathRenderer content={opt.text} inline /></span>
              </div>
            ));
          })()}
        </div>
      ) : null}
    </div>
  );
};
