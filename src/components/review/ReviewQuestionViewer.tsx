import React from 'react';
import {
  AlertTriangle, ArrowRight, Check, Edit3, Layers, PenTool, Save, Sparkles, Trash2, Upload, X,
} from 'lucide-react';
import { BloomLevel, Question, QuestionStatus } from '../../types';
import { AnswerMode, QuestionType } from '../../types/examBlueprint';
import {
  formatTrueFalseOptionForLang, getAnswerModeMeta, getQuestionTypeDisplayLabel,
  isQuestionVietnamese, resolveEssayLineConfig, resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import {
  getAnswerModeShortLabel, getAvailableAnswerModesForType, QUESTION_TYPE_OPTIONS,
} from '../../utils/questionConversionUtils';
import { resolveImageUrl } from '../../services/apiClient';
import { EssayLinesControl } from '../common/EssayLinesControl';
import { InteractiveExamImage } from '../common/InteractiveExamImage';
import { LatexFormulaToolbar } from '../LatexFormulaToolbar';
import MathRenderer from '../MathRenderer';
import { MultiTypeReviewEditor, PassageReviewBanner } from './MultiTypeReviewEditor';
import { BLOOM_ORDER, BLOOM_STYLE, getReviewStatusBadgeMeta } from './reviewConstants';
import { ReviewMediaAttachmentControls } from './ReviewMediaAttachmentControls';

interface ReviewQuestionViewerProps {
  activeQuestion: Question;
  filteredQuestions: Question[];
  isDocSplitExpanded: boolean;
  isFullscreenSplit: boolean;
  isLastPendingQuestion: boolean;
  isEditing: boolean;
  setIsEditing: (v: boolean) => void;
  editStem: string;
  setEditStem: (v: string) => void;
  editOptions: Question['options'];
  setEditOptions: React.Dispatch<React.SetStateAction<Question['options']>>;
  editCorrectId: string;
  setEditCorrectId: (id: string) => void;
  editExplanation: string;
  setEditExplanation: (v: string) => void;
  editBloom: BloomLevel;
  setEditBloom: (b: BloomLevel) => void;
  editHasImage: boolean;
  setEditHasImage: (v: boolean) => void;
  editImageUrl: string;
  setEditImageUrl: (url: string) => void;
  editImageCaption: string;
  setEditImageCaption: (cap: string) => void;
  editStatements: NonNullable<Question['statements']>;
  setEditStatements: React.Dispatch<React.SetStateAction<NonNullable<Question['statements']>>>;
  editShortAnswer: string;
  setEditShortAnswer: (v: string) => void;
  editCorrectIds: string[];
  setEditCorrectIds: React.Dispatch<React.SetStateAction<string[]>>;
  editPassageTitle: string;
  setEditPassageTitle: (v: string) => void;
  editPassageContent: string;
  setEditPassageContent: (v: string) => void;
  editMatchingPairs: NonNullable<Question['matchingPairs']>;
  setEditMatchingPairs: React.Dispatch<React.SetStateAction<NonNullable<Question['matchingPairs']>>>;
  editSampleAnswer: string;
  setEditSampleAnswer: (v: string) => void;
  editEssayRubric: NonNullable<Question['essayRubric']>;
  setEditEssayRubric: React.Dispatch<React.SetStateAction<NonNullable<Question['essayRubric']>>>;
  editQuestionType: QuestionType;
  editAnswerMode: AnswerMode;
  editSectionTitle: string;
  setEditSectionTitle: (v: string) => void;
  editPoints: string;
  setEditPoints: (v: string) => void;
  activeFocusedField: string;
  setActiveFocusedField: (f: string) => void;
  imgErrorMap: Record<string, boolean>;
  setImgErrorMap: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  onSelectQuestionId: (id: string) => void;
  onInsertFormula: (snippet: string) => void;
  onSwitchTypeOrMode: (nextType: QuestionType, nextMode?: AnswerMode) => void;
  onSaveEdit: () => void;
  onQuickBloomCycle: () => void;
  onStatusChange: (status: QuestionStatus) => void;
  onUpdateQuestion: (updated: Question) => void;
  onOpenDiagramStudio: () => void;
  onOpenSnipper: () => void;
  onZoomImage: (url: string, caption?: string) => void;
}

export const ReviewQuestionViewer: React.FC<ReviewQuestionViewerProps> = (p) => {
  const { activeQuestion, isEditing } = p;
  const badge = getReviewStatusBadgeMeta(activeQuestion.status);
  const curIdx = Math.max(0, p.filteredQuestions.findIndex((q) => q.id === activeQuestion.id));

  const effectiveQ = isEditing
    ? { ...activeQuestion, questionType: p.editQuestionType, answerMode: p.editAnswerMode, statements: p.editStatements, options: p.editOptions }
    : activeQuestion;
  const activeMode = resolveQuestionAnswerMode(effectiveQ);
  const qType = effectiveQ.questionType || 'SINGLE_CHOICE';
  const showMultiTypeBody =
    (qType === 'TRUE_FALSE_GROUP' && activeMode !== 'MCQ_OMR') ||
    qType === 'MULTIPLE_RESPONSE' ||
    (qType === 'MATCHING' && activeMode !== 'MCQ_OMR') ||
    qType === 'ESSAY' ||
    (qType === 'SHORT_ANSWER' && activeMode !== 'MCQ_OMR') ||
    (qType === 'GROUP_PASSAGE' && activeMode === 'WRITTEN');
  const showAbcdOptionsBody = qType === 'SINGLE_CHOICE' || (activeMode === 'MCQ_OMR' && qType !== 'MULTIPLE_RESPONSE');
  const showWrittenLines =
    qType === 'ESSAY' ||
    (qType === 'MULTIPLE_RESPONSE' && activeMode === 'WRITTEN') ||
    ((qType === 'SHORT_ANSWER' || qType === 'GROUP_PASSAGE') && activeMode === 'WRITTEN');
  const lineCfg = resolveEssayLineConfig({
    ...activeQuestion,
    answerLines: activeQuestion.answerLines !== undefined ? activeQuestion.answerLines : qType === 'ESSAY' ? 3 : 1,
  });

  return (
    <div
      className={`${
        p.isFullscreenSplit
          ? 'lg:col-span-6 h-full max-h-full overflow-y-auto'
          : p.isDocSplitExpanded
          ? 'lg:col-span-5 lg:sticky lg:top-4 lg:max-h-[calc(100vh-115px)] lg:overflow-y-auto'
          : 'lg:col-span-5'
      } bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5`}
    >
      {(p.isDocSplitExpanded || p.isFullscreenSplit) && p.filteredQuestions.length > 0 && (
        <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-teal-50/70 border border-teal-200 text-xs">
          <button
            data-testid="review-split-prev-q-btn"
            type="button"
            disabled={curIdx <= 0}
            onClick={() => p.onSelectQuestionId(p.filteredQuestions[Math.max(0, curIdx - 1)].id)}
            className="h-8 px-2.5 rounded-lg bg-white border border-slate-200 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer shrink-0"
          >
            ← Trước
          </button>
          <select
            data-testid="review-split-jump-q-select"
            value={activeQuestion.id}
            onChange={(e) => p.onSelectQuestionId(e.target.value)}
            className="h-8 px-2.5 rounded-lg bg-white border border-teal-200 font-semibold text-[#006d70] text-xs focus:outline-none focus:border-[#008689] cursor-pointer max-w-[210px] truncate"
          >
            {p.filteredQuestions.map((fq, fIdx) => (
              <option key={fq.id} value={fq.id}>Câu {fIdx + 1} / {p.filteredQuestions.length} ({fq.bloomLevel})</option>
            ))}
          </select>
          <button
            data-testid="review-split-next-q-btn"
            type="button"
            disabled={curIdx >= p.filteredQuestions.length - 1}
            onClick={() => p.onSelectQuestionId(p.filteredQuestions[Math.min(p.filteredQuestions.length - 1, curIdx + 1)].id)}
            className="h-8 px-2.5 rounded-lg bg-white border border-slate-200 font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40 cursor-pointer shrink-0"
          >
            Sau →
          </button>
        </div>
      )}

      {/* Header Badges & Edit Action */}
      <div className="flex items-center justify-between border-b border-slate-100 pb-3.5 gap-2 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap">
          <span className={`text-xs font-semibold px-2.5 py-0.5 rounded border ${BLOOM_STYLE[activeQuestion.bloomLevel].bg} ${BLOOM_STYLE[activeQuestion.bloomLevel].color} ${BLOOM_STYLE[activeQuestion.bloomLevel].border}`}>
            {BLOOM_STYLE[activeQuestion.bloomLevel].label} ({BLOOM_STYLE[activeQuestion.bloomLevel].en})
          </span>
          <span className={`text-xs font-semibold px-2.5 py-0.5 rounded border ${badge.className}`}>{badge.label}</span>
          {(activeQuestion.hasFormula || activeQuestion.question.includes('$')) && (
            <span className="text-[11px] font-semibold px-2 py-0.5 rounded border bg-indigo-50 text-indigo-700 border-indigo-200">Toán - Lý (LaTeX)</span>
          )}
          {activeQuestion.hasImage && (
            <span className="text-[11px] font-semibold px-2 py-0.5 rounded border bg-teal-50 text-[#006d70] border-teal-200">Sơ đồ minh họa</span>
          )}
          <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium shadow-sm">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            <span>Tự động lưu</span>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {!isEditing ? (
            <>
              <button
                data-testid="review-editor-edit-btn"
                type="button"
                onClick={() => p.setIsEditing(true)}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-semibold text-slate-700 bg-white hover:bg-slate-50 border border-slate-300 shadow-sm cursor-pointer"
              >
                <Edit3 className="w-3.5 h-3.5 text-slate-600" /> Chỉnh sửa câu hỏi (E)
              </button>
              <button
                data-testid="review-editor-cycle-bloom-btn"
                type="button"
                onClick={p.onQuickBloomCycle}
                className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold text-[#006d70] bg-teal-50 hover:bg-teal-100 border border-teal-200 cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5" /> Đổi Bloom
              </button>
            </>
          ) : (
            <button
              data-testid="review-editor-save-btn"
              type="button"
              onClick={p.onSaveEdit}
              className="flex items-center gap-1.5 px-3 py-1 rounded-lg text-[11px] font-semibold bg-[#008689] text-white hover:bg-[#006d70] cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" /> Lưu thay đổi
            </button>
          )}
        </div>
      </div>

      {(activeQuestion.isFallback || activeQuestion.needsReview || activeQuestion.criticNote) && (
        <div className={`rounded-xl px-3.5 py-2.5 border text-xs flex items-start gap-2.5 ${activeQuestion.isFallback || activeQuestion.criticStatus === 'fallback_warning' ? 'bg-rose-50 border-rose-300 text-rose-900' : 'bg-amber-50 border-amber-300 text-amber-900'}`}>
          <AlertTriangle className={`w-4 h-4 shrink-0 mt-0.5 ${activeQuestion.isFallback ? 'text-rose-600' : 'text-amber-600'}`} />
          <div className="space-y-0.5 flex-1">
            <div className="font-bold">{activeQuestion.isFallback ? 'Cảnh báo: Câu hỏi dùng mẫu dự phòng' : 'Cần rà soát lại'}</div>
            <p className="text-xs leading-relaxed">{activeQuestion.criticNote || 'Vui lòng kiểm tra lại đáp án, công thức và nội dung câu hỏi trước khi đưa vào đề thi.'}</p>
          </div>
        </div>
      )}

      {/* Stem & Type */}
      <div>
        <div className="mb-2 flex items-center gap-2 flex-wrap">
          {activeQuestion.sectionTitle && (
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg bg-purple-50 border border-purple-200 text-[11px] font-semibold text-purple-800">
              <Layers className="w-3.5 h-3.5 text-purple-600" />
              <span>{activeQuestion.sectionTitle}</span>
            </div>
          )}
          <span className={`inline-flex items-center px-2 py-0.5 rounded-lg border text-[11px] font-semibold ${getAnswerModeMeta(resolveQuestionAnswerMode(activeQuestion)).badgeClass}`}>
            {getQuestionTypeDisplayLabel(activeQuestion)}
          </span>
        </div>

        <PassageReviewBanner
          question={activeQuestion} isEditing={isEditing}
          editPassageTitle={p.editPassageTitle} editPassageContent={p.editPassageContent}
          onChangePassageTitle={p.setEditPassageTitle} onChangePassageContent={p.setEditPassageContent}
        />

        <div className="flex items-center justify-between mb-1.5">
          <label className="block text-[11px] font-bold text-slate-500 uppercase">Nội dung câu hỏi — {activeQuestion.chapter}</label>
          {isEditing && (
            <span className="text-[11px] text-indigo-600 font-medium">
              Đang chọn ô: <strong>{p.activeFocusedField === 'stem' ? 'Câu hỏi' : p.activeFocusedField === 'explanation' ? 'Giải thích' : 'Đáp án'}</strong>
            </span>
          )}
        </div>

        {isEditing && <div className="mb-2"><LatexFormulaToolbar onInsert={p.onInsertFormula} /></div>}

        {isEditing ? (
          <div className="space-y-2.5">
            <textarea
              data-testid="review-editor-stem-textarea" rows={3} value={p.editStem}
              onFocus={() => p.setActiveFocusedField('stem')} onChange={(e) => p.setEditStem(e.target.value)}
              className="w-full p-3 rounded-lg border border-slate-300 text-sm text-slate-800 focus:outline-none focus:border-[#008689]"
              placeholder="Nhập nội dung câu hỏi (sử dụng $...$ cho công thức toán)..."
            />
            {(p.editStem.includes('$') || p.editStem.includes('\\')) && (
              <div className="px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-800 flex items-start gap-2">
                <span className="text-xs font-mono uppercase text-slate-500 font-semibold shrink-0">KaTeX:</span>
                <div className="flex-1 overflow-x-auto"><MathRenderer content={p.editStem} inline /></div>
              </div>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold text-slate-600">Loại câu / Bloom / Điểm:</span>
                <select data-testid="review-editor-qtype-select" value={p.editQuestionType} onChange={(e) => p.onSwitchTypeOrMode(e.target.value as QuestionType)} className="px-2 py-1 rounded-lg border border-teal-300 bg-white text-[11px] font-semibold text-[#006d70]">
                  {QUESTION_TYPE_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>{opt.shortLabel}</option>)}
                </select>
                <select data-testid="review-editor-amode-select" value={p.editAnswerMode} onChange={(e) => p.onSwitchTypeOrMode(p.editQuestionType, e.target.value as AnswerMode)} className="px-2 py-1 rounded-lg border border-slate-300 bg-white text-[11px] font-semibold text-slate-700">
                  {getAvailableAnswerModesForType(p.editQuestionType).map((m) => <option key={m} value={m}>{getAnswerModeShortLabel(m)}</option>)}
                </select>
                <select data-testid="review-editor-bloom-select" value={p.editBloom} onChange={(e) => p.setEditBloom(e.target.value as BloomLevel)} className="px-2.5 py-1 rounded-lg border border-slate-300 text-[11px] font-semibold text-slate-700">
                  {BLOOM_ORDER.map((lvl) => <option key={lvl} value={lvl}>{BLOOM_STYLE[lvl].label} ({BLOOM_STYLE[lvl].en})</option>)}
                </select>
                <input data-testid="review-editor-points-input" type="number" step="0.25" min={0} placeholder="Điểm" value={p.editPoints} onChange={(e) => p.setEditPoints(e.target.value)} className="w-20 px-2 py-1 rounded-lg border border-slate-300 bg-white text-[11px] font-bold text-slate-700" />
              </div>
              <ReviewMediaAttachmentControls
                editImageUrl={p.editImageUrl} setEditImageUrl={p.setEditImageUrl}
                setEditHasImage={p.setEditHasImage} editImageCaption={p.editImageCaption}
                setEditImageCaption={p.setEditImageCaption} onOpenDiagramStudio={p.onOpenDiagramStudio}
                onOpenSnipper={p.onOpenSnipper} onZoomImage={p.onZoomImage}
              />
            </div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-semibold text-slate-600 shrink-0">Thuộc Phần:</span>
              <input data-testid="review-editor-section-input" type="text" value={p.editSectionTitle} onChange={(e) => p.setEditSectionTitle(e.target.value)} placeholder="Tên Phần chứa câu hỏi này..." className="flex-1 px-2.5 py-1 rounded-lg border border-slate-300 bg-white text-[11px] font-medium text-slate-700 focus:outline-none focus:border-[#008689]" />
            </div>
          </div>
        ) : (
          <div className="text-sm font-semibold text-slate-800 leading-relaxed space-y-3">
            <div><MathRenderer content={activeQuestion.question} /></div>
            {Boolean(activeQuestion.imageUrl || (activeQuestion as any).image_url) && (
              <div className="p-3 bg-slate-50/70 border border-slate-200 rounded-lg shadow-sm">
                {p.imgErrorMap[activeQuestion.id] ? (
                  <div className="py-3 px-4 bg-amber-50 border border-amber-200 rounded-xl text-center space-y-2">
                    <p className="text-xs text-amber-800 font-semibold">Hình ảnh không tồn tại hoặc lỗi liên kết</p>
                    <div className="flex flex-wrap items-center justify-center gap-2">
                      <button data-testid="review-editor-error-upload-btn" type="button" onClick={() => { p.setIsEditing(true); p.setEditHasImage(true); }} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 text-white text-[11px] font-semibold cursor-pointer"><Upload className="w-3.5 h-3.5" /> Tải ảnh</button>
                      <button data-testid="review-editor-error-studio-btn" type="button" onClick={() => { p.setIsEditing(true); p.setEditHasImage(true); p.onOpenDiagramStudio(); }} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#008689] text-white text-[11px] font-semibold cursor-pointer"><PenTool className="w-3.5 h-3.5" /> Vẽ Studio</button>
                      <button data-testid="review-editor-error-remove-btn" type="button" onClick={() => { p.onUpdateQuestion({ ...activeQuestion, hasImage: false, imageUrl: undefined, imageCaption: undefined }); p.setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: false })); }} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-[11px] font-semibold cursor-pointer"><Trash2 className="w-3.5 h-3.5" /> Gỡ ảnh</button>
                    </div>
                  </div>
                ) : (
                  <InteractiveExamImage
                    src={resolveImageUrl(activeQuestion.imageUrl || (activeQuestion as any).image_url) || activeQuestion.imageUrl || (activeQuestion as any).image_url}
                    alt={activeQuestion.imageCaption || 'Sơ đồ câu hỏi'} caption={activeQuestion.imageCaption}
                    widthPct={activeQuestion.imageWidthPct || 60} align={activeQuestion.imageAlign || 'center'}
                    offsetPct={activeQuestion.imageOffsetPct} editable={true} testIdPrefix="review-editor-img" imgTestId="review-editor-image-zoom-img"
                    onChangeLayout={(layout) => p.onUpdateQuestion({ ...activeQuestion, ...layout })}
                    onZoom={() => p.onZoomImage(resolveImageUrl(activeQuestion.imageUrl) || activeQuestion.imageUrl!, activeQuestion.imageCaption)}
                    onImageError={() => p.setImgErrorMap((prev) => ({ ...prev, [activeQuestion.id]: true }))}
                  />
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Options / Multi-type Body */}
      {showMultiTypeBody && (
        <MultiTypeReviewEditor
          question={effectiveQ} isEditing={isEditing}
          editStatements={p.editStatements} onChangeStatements={p.setEditStatements}
          editShortAnswer={p.editShortAnswer} onChangeShortAnswer={p.setEditShortAnswer}
          editCorrectIds={p.editCorrectIds}
          onToggleMultiCorrectId={(optId) => p.setEditCorrectIds((prev) => prev.includes(optId) ? (prev.length > 1 ? prev.filter((id) => id !== optId) : prev) : [...prev, optId])}
          editOptions={p.editOptions} onOptionTextChange={(optId, text) => p.setEditOptions((prev) => prev.map((o) => (o.id === optId ? { ...o, text } : o)))}
          editPassageTitle={p.editPassageTitle} editPassageContent={p.editPassageContent}
          onChangePassageTitle={p.setEditPassageTitle} onChangePassageContent={p.setEditPassageContent}
          editMatchingPairs={p.editMatchingPairs} onChangeMatchingPairs={p.setEditMatchingPairs}
          editSampleAnswer={p.editSampleAnswer} onChangeSampleAnswer={p.setEditSampleAnswer}
          editEssayRubric={p.editEssayRubric} onChangeEssayRubric={p.setEditEssayRubric}
        />
      )}

      {showAbcdOptionsBody && (
        <div className="space-y-2.5">
          <label className="block text-xs font-bold text-slate-500 uppercase">Phương án trả lời {isEditing && '(Bấm A/B/C/D chọn đáp án đúng)'}</label>
          {(isEditing ? p.editOptions : activeQuestion.options).map((opt) => {
            const isCorrect = (isEditing ? p.editCorrectId : activeQuestion.correctAnswerId) === opt.id;
            return (
              <div key={opt.id} className={`p-3 rounded-lg border text-sm flex items-start gap-3 ${isCorrect ? 'bg-emerald-50/70 border-emerald-300 text-emerald-900' : 'bg-slate-50/60 border-slate-200 text-slate-700'}`}>
                <button data-testid={`review-editor-opt-correct-${opt.id}-btn`} type="button" disabled={!isEditing} onClick={() => p.setEditCorrectId(opt.id)} className={`w-6 h-6 rounded-md text-xs font-bold flex items-center justify-center shrink-0 mt-0.5 cursor-pointer ${isCorrect ? 'bg-emerald-600 text-white' : 'bg-white border border-slate-300 text-slate-600'}`}>{opt.label}</button>
                {isEditing ? (
                  <div className="flex-1 min-w-0 space-y-1.5">
                    <input data-testid={`review-editor-opt-text-${opt.id}-input`} type="text" value={opt.text} onFocus={() => p.setActiveFocusedField(opt.id)} onChange={(e) => p.setEditOptions((prev) => prev.map((o) => (o.id === opt.id ? { ...o, text: e.target.value } : o)))} className="w-full bg-white py-1.5 px-2.5 rounded border border-slate-300 text-sm focus:outline-none focus:border-[#008689]" />
                    {(opt.text.includes('$') || opt.text.includes('\\')) && (
                      <div className="px-2.5 py-1 rounded bg-white/80 border border-slate-200 text-xs text-slate-700 flex items-center gap-1.5">
                        <span className="text-[10px] font-mono uppercase text-slate-500 font-semibold shrink-0">KaTeX:</span>
                        <div className="flex-1 overflow-x-auto"><MathRenderer content={opt.text} inline /></div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="flex-1 leading-relaxed"><MathRenderer content={formatTrueFalseOptionForLang(opt.text, isQuestionVietnamese(activeQuestion))} /></div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {showWrittenLines && (
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <EssayLinesControl questionId={activeQuestion.id} label={qType === 'ESSAY' ? 'Khoảng trống trả lời trên giấy' : 'Số dòng điền câu trả lời'} minLines={qType === 'ESSAY' ? 0 : 1} lines={lineCfg.lines} widthPct={lineCfg.widthPct} spacing={lineCfg.spacing} showSpacing={qType === 'ESSAY'} testIdPrefix="review-lines" onChange={(patch) => p.onUpdateQuestion({ ...activeQuestion, ...patch })} />
          {lineCfg.lines > 0 && (
            <div className="pt-1.5 space-y-1.5 bg-white rounded-lg border border-dashed border-slate-200 p-2.5">
              {Array.from({ length: Math.min(lineCfg.lines, 8) }).map((_, lIdx) => (
                <div
                  key={lIdx}
                  style={{ width: `${lineCfg.widthPct}%` }}
                  className={`border-b border-dotted border-slate-400 ${lineCfg.spacing === 'compact' ? 'h-3' : lineCfg.spacing === 'wide' ? 'h-6' : 'h-4'}`}
                />
              ))}
              {lineCfg.lines > 8 && (
                <p className="text-[11px] text-slate-500 font-medium pt-0.5">
                  Đang xem trước 8/{lineCfg.lines} dòng chấm (tự in đủ khi xuất đề)
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* Explanation */}
      <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
        <span className="block text-xs font-bold text-slate-500 uppercase mb-1">Giải thích đáp án &amp; Hướng dẫn chấm</span>
        {isEditing ? (
          <div className="space-y-1.5">
            <textarea data-testid="review-editor-explanation-textarea" rows={2} value={p.editExplanation} onFocus={() => p.setActiveFocusedField('explanation')} onChange={(e) => p.setEditExplanation(e.target.value)} className="w-full p-2 rounded border border-slate-300 text-xs text-slate-700 bg-white focus:outline-none focus:border-[#008689]" />
            {(p.editExplanation.includes('$') || p.editExplanation.includes('\\')) && (
              <div className="px-2.5 py-1.5 rounded bg-white border border-slate-200 text-xs text-slate-700 flex items-start gap-1.5">
                <span className="text-[10px] font-mono uppercase text-slate-500 font-semibold shrink-0">KaTeX:</span>
                <div className="flex-1 overflow-x-auto"><MathRenderer content={p.editExplanation} inline /></div>
              </div>
            )}
          </div>
        ) : (
          <div className="text-xs text-slate-600 leading-relaxed"><MathRenderer content={activeQuestion.explanation} /></div>
        )}
      </div>

      {/* Decision Bar */}
      <div className="pt-3 border-t border-slate-100 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2.5">
        <button data-testid="review-decision-reject-btn" type="button" onClick={() => p.onStatusChange('rejected')} className="w-full sm:flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold cursor-pointer">
          <X className="w-4 h-4" /> Loại câu này (R)
        </button>
        <button
          data-testid="review-decision-approve-btn"
          type="button"
          onClick={() => p.onStatusChange('approved')}
          className={`w-full sm:flex-1 flex items-center justify-center gap-1.5 py-2.5 rounded-lg text-white text-xs font-semibold transition-colors cursor-pointer ${
            p.isLastPendingQuestion
              ? 'bg-purple-600 hover:bg-purple-700 shadow-sm shadow-purple-600/20'
              : 'bg-[#008689] hover:bg-[#006f72]'
          }`}
        >
          {p.isLastPendingQuestion ? (<><span>Chốt và chuyển sang Bước 4 (A)</span><ArrowRight className="w-4 h-4" /></>) : (<><Check className="w-4 h-4" /><span>Chốt câu vào Đề (A)</span></>)}
        </button>
      </div>
    </div>
  );
};
