import React from 'react';
import { Plus, Scale, Trash2 } from 'lucide-react';
import MathRenderer from '../MathRenderer';
import { AnswerMode, QuestionType } from '../../types/examBlueprint';
import { ExamVariantQuestion } from './types';

interface InlineQuestionTypeEditorsProps {
  q: ExamVariantQuestion;
  editQuestionType: QuestionType;
  editAnswerMode: AnswerMode;
  editStatements: Array<{ id: string; label: string; text: string; isCorrect: boolean; explanation?: string }>;
  setEditStatements: React.Dispatch<React.SetStateAction<Array<{ id: string; label: string; text: string; isCorrect: boolean; explanation?: string }>>>;
  editShortAnswer: string;
  setEditShortAnswer: (v: string) => void;
  editMatchingPairs: Array<{ id: string; leftText: string; rightText: string }>;
  setEditMatchingPairs: React.Dispatch<React.SetStateAction<Array<{ id: string; leftText: string; rightText: string }>>>;
  editSampleAnswer: string;
  setEditSampleAnswer: (v: string) => void;
  editEssayRubric: Array<{ step: string; score: number }>;
  setEditEssayRubric: React.Dispatch<React.SetStateAction<Array<{ step: string; score: number }>>>;
  editOptions: Array<{ id: string; label: string; text: string; isCorrect: boolean }>;
  setEditOptions: React.Dispatch<React.SetStateAction<Array<{ id: string; label: string; text: string; isCorrect: boolean }>>>;
  editCorrectId: string;
  setEditCorrectId: (v: string) => void;
  editCorrectIds: string[];
  setEditCorrectIds: React.Dispatch<React.SetStateAction<string[]>>;
  editAnswerLines: number;
  setEditAnswerLines: (v: number) => void;
  editAnswerLineSpacing: 'compact' | 'normal' | 'wide';
  setEditAnswerLineSpacing: (v: 'compact' | 'normal' | 'wide') => void;
  editAnswerLineWidthPct: number;
  setEditAnswerLineWidthPct: (v: number) => void;
  setActiveFocusField: (v: string) => void;
}

export const InlineQuestionTypeEditors: React.FC<InlineQuestionTypeEditorsProps> = (p) => {
  const { q, editQuestionType, editAnswerMode } = p;

  const renderLinesConfig = () => (
    <div className="grid grid-cols-3 gap-2 pt-1.5 text-xs">
      <label className="space-y-0.5">
        <span className="font-semibold text-slate-600 block">Số dòng chấm:</span>
        <input data-testid={`qbank-preview-edit-lines-count-${q.id}-input`} type="number" min={0} max={500} value={p.editAnswerLines} onChange={(e) => p.setEditAnswerLines(Math.max(0, Math.min(500, Number(e.target.value) || 0)))} className="w-full h-8 px-2 rounded border border-slate-300 bg-white font-semibold" />
      </label>
      <label className="space-y-0.5">
        <span className="font-semibold text-slate-600 block">Giãn dòng:</span>
        <select data-testid={`qbank-preview-edit-lines-spacing-${q.id}-select`} value={p.editAnswerLineSpacing} onChange={(e) => p.setEditAnswerLineSpacing(e.target.value as any)} className="w-full h-8 px-2 rounded border border-slate-300 bg-white font-semibold">
          <option value="compact">Khít</option>
          <option value="normal">Tiêu chuẩn</option>
          <option value="wide">Rộng</option>
        </select>
      </label>
      <label className="space-y-0.5">
        <span className="font-semibold text-slate-600 block">Độ dài dòng:</span>
        <select data-testid={`qbank-preview-edit-lines-width-${q.id}-select`} value={p.editAnswerLineWidthPct} onChange={(e) => p.setEditAnswerLineWidthPct(Number(e.target.value) || 100)} className="w-full h-8 px-2 rounded border border-slate-300 bg-white font-semibold">
          <option value={50}>50%</option>
          <option value={75}>75%</option>
          <option value={100}>100%</option>
        </select>
      </label>
    </div>
  );

  if (editQuestionType === 'TRUE_FALSE_GROUP' && editAnswerMode !== 'MCQ_OMR') {
    return (
      <div className="space-y-2 pt-1">
        <label className="text-xs font-bold text-slate-700 flex items-center gap-1"><Scale className="w-3.5 h-3.5 text-[#008689]" /> Các nhận định Đúng / Sai:</label>
        {p.editStatements.map((stmt, sIdx) => (
          <div key={stmt.id || sIdx} className="flex items-center gap-2 p-2 rounded-lg bg-white border border-slate-200">
            <span className="w-5 h-5 rounded-full bg-slate-100 text-slate-700 font-bold text-xs flex items-center justify-center shrink-0">{stmt.label || String.fromCharCode(97 + sIdx)})</span>
            <input data-testid={`qbank-preview-edit-stmt-text-${q.id}-${sIdx}-input`} type="text" value={stmt.text} onChange={(e) => { const n = [...p.editStatements]; n[sIdx] = { ...n[sIdx], text: e.target.value }; p.setEditStatements(n); }} className="flex-1 h-8 px-2 text-xs border border-slate-200 rounded bg-white focus:outline-none focus:border-[#008689]" />
            <button data-testid={`qbank-preview-edit-stmt-true-${q.id}-${sIdx}-btn`} type="button" onClick={() => { const n = [...p.editStatements]; n[sIdx] = { ...n[sIdx], isCorrect: true }; p.setEditStatements(n); }} className={`h-8 px-2.5 rounded text-xs font-bold cursor-pointer ${stmt.isCorrect ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-500'}`}>ĐÚNG</button>
            <button data-testid={`qbank-preview-edit-stmt-false-${q.id}-${sIdx}-btn`} type="button" onClick={() => { const n = [...p.editStatements]; n[sIdx] = { ...n[sIdx], isCorrect: false }; p.setEditStatements(n); }} className={`h-8 px-2.5 rounded text-xs font-bold cursor-pointer ${!stmt.isCorrect ? 'bg-rose-600 text-white' : 'bg-slate-100 text-slate-500'}`}>SAI</button>
          </div>
        ))}
      </div>
    );
  }

  if ((editQuestionType === 'SHORT_ANSWER' || (editQuestionType === 'GROUP_PASSAGE' && editAnswerMode === 'WRITTEN')) && editAnswerMode !== 'MCQ_OMR') {
    return (
      <div className="space-y-1.5 pt-1">
        <label className="text-xs font-bold text-slate-700">{editAnswerMode === 'OMR_2025' ? 'Đáp án điền số (Bộ GD 2025):' : 'Đáp án Tự luận ngắn:'}</label>
        <input data-testid={`qbank-preview-edit-short-ans-${q.id}-input`} type="text" value={p.editShortAnswer} onChange={(e) => p.setEditShortAnswer(e.target.value)} className="w-full h-8 px-2.5 text-xs border border-slate-300 rounded bg-white font-mono font-bold" />
        {editAnswerMode !== 'OMR_2025' && renderLinesConfig()}
      </div>
    );
  }

  if (editQuestionType === 'MATCHING' && editAnswerMode !== 'MCQ_OMR') {
    return (
      <div className="space-y-2 pt-1">
        <label className="text-xs font-bold text-slate-700">Các cặp Ghép đôi (Cột A ↔ Cột B):</label>
        {p.editMatchingPairs.map((pair, pIdx) => (
          <div key={pair.id || pIdx} className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <input data-testid={`qbank-preview-edit-match-left-${q.id}-${pIdx}-input`} type="text" value={pair.leftText} onChange={(e) => { const n = [...p.editMatchingPairs]; n[pIdx] = { ...n[pIdx], leftText: e.target.value }; p.setEditMatchingPairs(n); }} className="h-8 px-2 text-xs border border-slate-300 rounded bg-white" placeholder={`Cột A (${pIdx + 1})`} />
            <input data-testid={`qbank-preview-edit-match-right-${q.id}-${pIdx}-input`} type="text" value={pair.rightText} onChange={(e) => { const n = [...p.editMatchingPairs]; n[pIdx] = { ...n[pIdx], rightText: e.target.value }; p.setEditMatchingPairs(n); }} className="h-8 px-2 text-xs border border-slate-300 rounded bg-white" placeholder={`Cột B (${String.fromCharCode(65 + pIdx)})`} />
          </div>
        ))}
      </div>
    );
  }

  if (editQuestionType === 'ESSAY') {
    return (
      <div className="space-y-2.5 pt-1">
        <div className="space-y-1">
          <label className="text-xs font-bold text-slate-700">Bài giải mẫu / Hướng dẫn chấm:</label>
          <textarea data-testid={`qbank-preview-edit-essay-sample-${q.id}-textarea`} rows={3} value={p.editSampleAnswer} onFocus={() => p.setActiveFocusField('sampleAnswer')} onChange={(e) => p.setEditSampleAnswer(e.target.value)} className="w-full p-2 text-xs border border-slate-300 rounded bg-white" />
          {(p.editSampleAnswer.includes('$') || p.editSampleAnswer.includes('\\')) && (
            <div className="px-2.5 py-1.5 rounded bg-slate-50 border border-slate-200 text-xs text-slate-700 flex items-start gap-1.5">
              <span className="text-[10px] font-mono uppercase text-slate-500 font-semibold shrink-0">KaTeX:</span>
              <div className="flex-1 overflow-x-auto"><MathRenderer content={p.editSampleAnswer} inline /></div>
            </div>
          )}
        </div>
        <div className="space-y-1.5 p-2.5 rounded-lg bg-slate-50 border border-slate-200">
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold text-slate-700">Thang điểm chấm ý (Rubric):</label>
            <button data-testid={`qbank-preview-edit-essay-rubric-add-${q.id}-btn`} type="button" onClick={() => p.setEditEssayRubric((prev) => [...prev, { step: '', score: 0.5 }])} className="text-xs font-semibold text-[#008689] hover:underline flex items-center gap-1 cursor-pointer"><Plus className="w-3 h-3" /> Thêm ý</button>
          </div>
          {p.editEssayRubric.map((rb, rIdx) => (
            <div key={rIdx} className="flex items-center gap-2">
              <input data-testid={`qbank-preview-edit-essay-rubric-step-${q.id}-${rIdx}-input`} type="text" value={rb.step} onChange={(e) => { const n = [...p.editEssayRubric]; n[rIdx] = { ...n[rIdx], step: e.target.value }; p.setEditEssayRubric(n); }} className="flex-1 h-8 px-2 text-xs rounded border border-slate-300 bg-white" />
              <input data-testid={`qbank-preview-edit-essay-rubric-score-${q.id}-${rIdx}-input`} type="number" step="0.25" min="0" value={rb.score} onChange={(e) => { const n = [...p.editEssayRubric]; n[rIdx] = { ...n[rIdx], score: Number(e.target.value) || 0 }; p.setEditEssayRubric(n); }} className="w-16 h-8 px-2 text-xs rounded border border-slate-300 bg-white text-center font-semibold" />
              <button data-testid={`qbank-preview-edit-essay-rubric-remove-${q.id}-${rIdx}-btn`} type="button" onClick={() => p.setEditEssayRubric((prev) => prev.filter((_, idx) => idx !== rIdx))} className="p-1 text-slate-500 hover:text-rose-600 cursor-pointer"><Trash2 className="w-3.5 h-3.5" /></button>
            </div>
          ))}
        </div>
        {renderLinesConfig()}
      </div>
    );
  }

  if (editQuestionType === 'MULTIPLE_RESPONSE' && editAnswerMode === 'WRITTEN') {
    return (
      <div className="space-y-1.5 pt-1">
        <label className="text-xs font-bold text-indigo-700">Đáp án mẫu Nhiều ý đúng (Tự luận liệt kê trên giấy):</label>
        <textarea
          data-testid={`qbank-preview-edit-multi-sample-${q.id}-textarea`}
          rows={3}
          value={p.editSampleAnswer}
          onFocus={() => p.setActiveFocusField('sampleAnswer')}
          onChange={(e) => p.setEditSampleAnswer(e.target.value)}
          className="w-full p-2 text-xs border border-indigo-200 rounded bg-white"
          placeholder="Liệt kê các nhận định đúng và hướng dẫn chấm..."
        />
        {renderLinesConfig()}
      </div>
    );
  }

  const isMultiple = editQuestionType === 'MULTIPLE_RESPONSE';
  return (
    <div className="space-y-2 pt-1">
      <div className="flex items-center justify-between">
        <label className="text-xs font-bold text-slate-700">{isMultiple ? 'Chọn các đáp án đúng:' : 'Chọn đáp án đúng:'}</label>
        {p.editOptions.length < 6 && (
          <button data-testid={`qbank-preview-edit-add-opt-${q.id}-btn`} type="button" onClick={() => {
            const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
            const usedIds = new Set(p.editOptions.map((o) => o.id));
            const candidates = ['opt-a', 'opt-b', 'opt-c', 'opt-d', 'opt-e', 'opt-f'];
            const nextId = candidates.find((cid) => !usedIds.has(cid)) || `opt-${Date.now().toString(36)}`;
            const idx = p.editOptions.length;
            p.setEditOptions([...p.editOptions, { id: nextId, label: labels[idx] || String(idx + 1), text: `Phương án ${labels[idx] || idx + 1}`, isCorrect: false }]);
          }} className="text-xs font-semibold text-[#008689] hover:underline flex items-center gap-1 cursor-pointer"><Plus className="w-3 h-3" /> Thêm lựa chọn</button>
        )}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {p.editOptions.map((opt, oIdx) => {
          const isCorr = isMultiple ? p.editCorrectIds.includes(opt.id) : opt.id === p.editCorrectId;
          return (
            <div key={opt.id || oIdx} className={`p-2 rounded-lg border text-xs space-y-1 ${isCorr ? 'bg-teal-50/70 border-[#008689]' : 'bg-white border-slate-200'}`}>
              <div className="flex items-center gap-2">
                <input
                  data-testid={`qbank-preview-edit-opt-correct-${q.id}-${oIdx}-input`}
                  type={isMultiple ? 'checkbox' : 'radio'}
                  name={isMultiple ? undefined : `correct-choice-${q.id}`}
                  checked={isCorr}
                  onChange={() => {
                    if (isMultiple) p.setEditCorrectIds((prev) => prev.includes(opt.id) ? prev.filter((id) => id !== opt.id) : [...prev, opt.id]);
                    else { p.setEditCorrectId(opt.id); p.setEditCorrectIds([opt.id]); }
                  }}
                  className="cursor-pointer accent-[#008689]"
                />
                <span className={`w-5 h-5 rounded-full font-bold text-xs flex items-center justify-center shrink-0 ${isCorr ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'}`}>{['A', 'B', 'C', 'D', 'E', 'F'][oIdx] || opt.label}</span>
                <input data-testid={`qbank-preview-edit-opt-text-${q.id}-${oIdx}-input`} type="text" value={opt.text} onFocus={() => p.setActiveFocusField(`opt:${oIdx}`)} onChange={(e) => { const n = [...p.editOptions]; n[oIdx] = { ...n[oIdx], text: e.target.value }; p.setEditOptions(n); }} className="flex-1 h-8 px-2 text-xs border border-slate-200 rounded bg-white" />
                {p.editOptions.length > 2 && (
                  <button data-testid={`qbank-preview-edit-opt-remove-${q.id}-${oIdx}-btn`} type="button" onClick={() => {
                    const n = p.editOptions.filter((_, idx) => idx !== oIdx);
                    p.setEditOptions(n);
                    if (opt.id === p.editCorrectId && n.length > 0) p.setEditCorrectId(n[0].id);
                    p.setEditCorrectIds((prev) => {
                      const nextIds = prev.filter((id) => id !== opt.id);
                      return nextIds.length === 0 && n.length > 0 ? [n[0].id] : nextIds;
                    });
                  }} className="p-1 text-slate-500 hover:text-rose-600 cursor-pointer"><Trash2 className="w-3.5 h-3.5" /></button>
                )}
              </div>
              {(opt.text.includes('$') || opt.text.includes('\\')) && <div className="pl-7 text-xs text-slate-700 overflow-x-auto"><MathRenderer content={opt.text} inline /></div>}
            </div>
          );
        })}
      </div>
    </div>
  );
};
