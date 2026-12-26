import React from 'react';
import { BookOpen, Check, Edit3, X } from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { LatexFormulaToolbar } from '../LatexFormulaToolbar';
import { QuestionMediaEditor } from '../common/QuestionMediaEditor';
import { BloomLevel } from '../../types';
import { AnswerMode, QuestionType } from '../../types/examBlueprint';
import { getAnswerModeShortLabel, getAvailableAnswerModesForType, QUESTION_TYPE_OPTIONS } from '../../utils/questionConversionUtils';
import { ExamVariantQuestion } from './types';
import { InlineQuestionTypeEditors } from './InlineQuestionTypeEditors';

const BLOOM_LEVEL_OPTIONS: BloomLevel[] = ['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Phân tích'];

interface InlineQuestionEditorCardProps {
  q: ExamVariantQuestion;
  displayIndex: number;
  subjectName: string;
  edit: ReturnType<typeof import('./useInlineQuestionEdit').useInlineQuestionEdit>;
  onImageClick: (url: string, caption?: string) => void;
}

export const InlineQuestionEditorCard: React.FC<InlineQuestionEditorCardProps> = ({
  q, displayIndex, subjectName, edit, onImageClick,
}) => (
  <div className="p-4 rounded-xl border-2 border-[#008689] bg-teal-50/20 space-y-3.5 no-print shadow-sm">
    <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-teal-200">
      <span className="text-xs font-bold text-[#006d70] uppercase flex items-center gap-1.5">
        <Edit3 className="w-3.5 h-3.5 text-[#008689]" />
        Chỉnh sửa câu {displayIndex + 1}
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <select data-testid={`qbank-preview-edit-qtype-${q.id}-select`} value={edit.editQuestionType} onChange={(e) => edit.handleSwitchInlineTypeOrMode(q, e.target.value as QuestionType)} className="h-8 px-2 rounded border border-teal-300 bg-white text-xs font-semibold text-[#006d70]">
          {QUESTION_TYPE_OPTIONS.map((opt) => <option key={opt.value} value={opt.value}>{opt.shortLabel}</option>)}
        </select>
        <select data-testid={`qbank-preview-edit-amode-${q.id}-select`} value={edit.editAnswerMode} onChange={(e) => edit.handleSwitchInlineTypeOrMode(q, edit.editQuestionType, e.target.value as AnswerMode)} className="h-8 px-2 rounded border border-teal-300 bg-white text-xs font-semibold text-slate-700">
          {getAvailableAnswerModesForType(edit.editQuestionType).map((m) => <option key={m} value={m}>{getAnswerModeShortLabel(m, edit.editQuestionType)}</option>)}
        </select>
        <input data-testid={`qbank-preview-edit-points-${q.id}-input`} type="number" step="0.25" min={0} placeholder="Điểm" value={edit.editPoints} onChange={(e) => edit.setEditPoints(e.target.value)} className="w-16 h-8 px-2 rounded border border-teal-300 bg-white text-xs font-bold text-slate-700" />
        <select data-testid={`qbank-preview-edit-bloom-${q.id}-select`} value={edit.editBloom} onChange={(e) => edit.setEditBloom(e.target.value as BloomLevel)} className="h-8 px-2 rounded border border-teal-300 bg-white text-xs font-semibold text-slate-700">
          {BLOOM_LEVEL_OPTIONS.map((lvl) => <option key={lvl} value={lvl}>{lvl}</option>)}
        </select>
      </div>
    </div>

    <div className="flex items-center gap-2">
      <span className="text-xs font-semibold text-slate-600 shrink-0">Thuộc Phần:</span>
      <input data-testid={`qbank-preview-edit-section-${q.id}-input`} type="text" value={edit.editSectionTitle} onChange={(e) => edit.setEditSectionTitle(e.target.value)} placeholder="Tên phần chứa câu hỏi..." className="flex-1 h-8 px-2.5 text-xs border border-slate-200 rounded bg-white" />
    </div>

    {q.passageData && (
      <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2">
        <label className="text-xs font-bold text-slate-800 flex items-center gap-1"><BookOpen className="w-3.5 h-3.5 text-[#008689]" /> Bài đọc chung:</label>
        <input data-testid={`qbank-preview-edit-passage-title-${q.id}-input`} type="text" value={edit.editPassageTitle} onChange={(e) => edit.setEditPassageTitle(e.target.value)} className="w-full h-8 px-2 text-xs border border-slate-200 rounded bg-white font-semibold" />
        <textarea data-testid={`qbank-preview-edit-passage-content-${q.id}-textarea`} value={edit.editPassageContent} onChange={(e) => edit.setEditPassageContent(e.target.value)} rows={3} className="w-full p-2 text-xs border border-slate-200 rounded bg-white leading-relaxed" />
      </div>
    )}

    <LatexFormulaToolbar onInsert={edit.handleInsertFormula} />

    <div className="space-y-1">
      <label className="text-xs font-bold text-slate-700">Nội dung câu hỏi (Hỗ trợ LaTeX):</label>
      <textarea data-testid={`qbank-preview-edit-stem-${q.id}-textarea`} value={edit.editText} onFocus={() => edit.setActiveFocusField('stem')} onChange={(e) => edit.setEditText(e.target.value)} rows={2} className="w-full p-2 text-xs border border-slate-300 rounded bg-white font-medium" />
      {(edit.editText.includes('$') || edit.editText.includes('\\')) && (
        <div className="px-2 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-700 overflow-x-auto"><MathRenderer content={edit.editText} inline /></div>
      )}
    </div>

    <QuestionMediaEditor
      questionId={q.id} textbookName={q.textbookName || subjectName}
      imageUrl={edit.editHasImage ? edit.editImageUrl : ''} imageCaption={edit.editImageCaption}
      onImageChange={(url, hasImg, cap) => { edit.setEditImageUrl(url); edit.setEditHasImage(hasImg); if (cap !== undefined) edit.setEditImageCaption(cap); }}
      onCaptionChange={edit.setEditImageCaption} onOpenZoom={onImageClick}
    />

    <InlineQuestionTypeEditors
      q={q} editQuestionType={edit.editQuestionType} editAnswerMode={edit.editAnswerMode}
      editStatements={edit.editStatements} setEditStatements={edit.setEditStatements}
      editShortAnswer={edit.editShortAnswer} setEditShortAnswer={edit.setEditShortAnswer}
      editMatchingPairs={edit.editMatchingPairs} setEditMatchingPairs={edit.setEditMatchingPairs}
      editSampleAnswer={edit.editSampleAnswer} setEditSampleAnswer={edit.setEditSampleAnswer}
      editEssayRubric={edit.editEssayRubric} setEditEssayRubric={edit.setEditEssayRubric}
      editOptions={edit.editOptions} setEditOptions={edit.setEditOptions}
      editCorrectId={edit.editCorrectId} setEditCorrectId={edit.setEditCorrectId}
      editCorrectIds={edit.editCorrectIds} setEditCorrectIds={edit.setEditCorrectIds}
      editAnswerLines={edit.editAnswerLines} setEditAnswerLines={edit.setEditAnswerLines}
      editAnswerLineSpacing={edit.editAnswerLineSpacing} setEditAnswerLineSpacing={edit.setEditAnswerLineSpacing}
      editAnswerLineWidthPct={edit.editAnswerLineWidthPct} setEditAnswerLineWidthPct={edit.setEditAnswerLineWidthPct}
      setActiveFocusField={edit.setActiveFocusField}
    />

    <div className="space-y-1 pt-1">
      <label className="text-xs font-bold text-slate-700">Lời giải thích chi tiết:</label>
      <textarea data-testid={`qbank-preview-edit-explanation-${q.id}-textarea`} value={edit.editExplanation} onFocus={() => edit.setActiveFocusField('explanation')} onChange={(e) => edit.setEditExplanation(e.target.value)} rows={2} className="w-full p-2 text-xs border border-slate-300 rounded bg-white" />
      {(edit.editExplanation.includes('$') || edit.editExplanation.includes('\\')) && (
        <div className="px-2 py-1 rounded bg-slate-100 border border-slate-200 text-xs text-slate-700 overflow-x-auto"><MathRenderer content={edit.editExplanation} inline /></div>
      )}
    </div>

    <div className="flex items-center justify-end gap-2 pt-2 border-t border-teal-200">
      <button
        type="button"
        data-testid={`qbank-preview-edit-cancel-${q.id}-btn`}
        onClick={() => edit.setEditingQId(null)}
        className="px-3 py-1.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
      >
        <X className="w-3.5 h-3.5" />
        <span>Hủy</span>
      </button>
      <button
        type="button"
        data-testid={`qbank-preview-edit-save-${q.id}-btn`}
        onClick={() => edit.handleSaveEdit(q)}
        className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold shadow-sm inline-flex items-center gap-1 cursor-pointer"
      >
        <Check className="w-3.5 h-3.5" />
        <span>Lưu thay đổi</span>
      </button>
    </div>
  </div>
);
