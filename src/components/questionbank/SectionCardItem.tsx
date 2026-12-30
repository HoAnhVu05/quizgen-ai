import React from 'react';
import { ArrowDown, ArrowUp, Check, GripVertical, Plus, Trash2 } from 'lucide-react';
import { QuestionType } from '../../types';
import { AnswerMode, ExamStandardMode } from '../../types/examBlueprint';
import {
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import {
  getAnswerModeShortLabel,
  getAvailableAnswerModesForType,
  isValidOmr2025NumericAnswer,
  QUESTION_TYPE_OPTIONS,
} from '../../utils/questionConversionUtils';
import { computeExamPointsSummary, SectionGroup } from './useSectionStructureDraft';

interface SectionCardItemProps {
  sec: SectionGroup;
  sIdx: number;
  totalSections: number;
  isSingleSectionMode: boolean;
  draftExamStandard: ExamStandardMode;
  editingSecTitleKey: string | null;
  draftSecTitle: string;
  setEditingSecTitleKey: (k: string | null) => void;
  setDraftSecTitle: (t: string) => void;
  commitRenamedSection: (sec: SectionGroup, nextTitle: string) => void;
  batchType: QuestionType | undefined;
  batchMode: AnswerMode | undefined;
  batchPts: string | undefined;
  batchLines: string | undefined;
  onBatchTypeChange: (sec: SectionGroup, nextType: QuestionType, nextMode: AnswerMode) => void;
  onBatchModeChange: (sec: SectionGroup, nextType: QuestionType, nextMode: AnswerMode) => void;
  onBatchPtsChange: (sec: SectionGroup, val: string) => void;
  onBatchLinesChange: (sec: SectionGroup, val: string) => void;
  isExpanded: boolean;
  onToggleExpand: () => void;
  dragSecIdx: number | null;
  dragOverSecIdx: number | null;
  setDragSecIdx: (i: number | null) => void;
  setDragOverSecIdx: (i: number | null) => void;
  reorderSectionTo: (from: number, to: number) => void;
  handleMoveSection: (idx: number, dir: -1 | 1) => void;
  handleAddQuestionToSection: (sec: SectionGroup) => void;
  handleDeleteSection: (sec: SectionGroup) => void;
  dragQuestionId: string | null;
  dragOverQuestionId: string | null;
  setDragQuestionId: (id: string | null) => void;
  setDragOverQuestionId: (id: string | null) => void;
  handleDropQuestion: (fromId: string, toId: string) => void;
  handleMoveQuestionInside: (qId: string, dir: -1 | 1) => void;
}

export const SectionCardItem: React.FC<SectionCardItemProps> = ({
  sec, sIdx, totalSections, isSingleSectionMode, draftExamStandard,
  editingSecTitleKey, draftSecTitle, setEditingSecTitleKey, setDraftSecTitle, commitRenamedSection,
  batchType, batchMode, batchPts, batchLines,
  onBatchTypeChange, onBatchModeChange, onBatchPtsChange, onBatchLinesChange,
  isExpanded, onToggleExpand,
  dragSecIdx, dragOverSecIdx, setDragSecIdx, setDragOverSecIdx, reorderSectionTo,
  handleMoveSection, handleAddQuestionToSection, handleDeleteSection,
  dragQuestionId, dragOverQuestionId, setDragQuestionId, setDragOverQuestionId,
  handleDropQuestion, handleMoveQuestionInside,
}) => {
  const firstQ = sec.questions[0];
  const selectedType = batchType || (firstQ?.questionType as QuestionType) || 'SINGLE_CHOICE';
  const allowedModes = getAvailableAnswerModesForType(selectedType);
  const selectedMode =
    batchMode && allowedModes.includes(batchMode)
      ? batchMode
      : resolveQuestionAnswerMode(firstQ || {}, draftExamStandard);

  const secPtsSummary = computeExamPointsSummary(sec.questions);
  const uniquePts = Array.from(
    new Set(
      sec.questions
        .map((q) => (q.points !== undefined && Number(q.points) > 0 ? Number(q.points) : null))
        .filter((v): v is number => v !== null)
    )
  );
  const uniformPtsStr = uniquePts.length === 1 ? String(uniquePts[0]) : '';
  const hasWrittenInSection =
    selectedMode === 'WRITTEN' ||
    sec.questions.some((q) => resolveQuestionAnswerMode(q, draftExamStandard) === 'WRITTEN');
  const currentLinesVal = firstQ?.answerLines !== undefined ? String(firstQ.answerLines) : '';
  const hasNonNumericOmr2025 =
    selectedType === 'SHORT_ANSWER' &&
    selectedMode === 'OMR_2025' &&
    sec.questions.some((q) => {
      const raw = q.shortAnswer ?? q.sampleAnswer;
      return Boolean(raw) && !isValidOmr2025NumericAnswer(raw);
    });

  return (
    <div
      draggable={!isSingleSectionMode && editingSecTitleKey !== sec.key && !dragQuestionId}
      onDragStart={(e) => {
        if (isSingleSectionMode || dragQuestionId) return;
        setDragSecIdx(sIdx);
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', `sec:${sIdx}`);
      }}
      onDragOver={(e) => {
        if (dragSecIdx === null || dragSecIdx === sIdx) return;
        e.preventDefault();
        setDragOverSecIdx(sIdx);
      }}
      onDragLeave={() => { if (dragOverSecIdx === sIdx) setDragOverSecIdx(null); }}
      onDrop={(e) => {
        if (dragSecIdx === null) return;
        e.preventDefault();
        const from = dragSecIdx;
        setDragSecIdx(null);
        setDragOverSecIdx(null);
        if (from !== sIdx) reorderSectionTo(from, sIdx);
      }}
      onDragEnd={() => { setDragSecIdx(null); setDragOverSecIdx(null); }}
      className={`rounded-xl border p-3.5 space-y-3 transition-all ${
        dragOverSecIdx === sIdx
          ? 'border-[#008689] ring-2 ring-teal-200 bg-teal-50/50'
          : dragSecIdx === sIdx
          ? 'opacity-60 border-teal-400 bg-slate-50/60'
          : 'border-slate-200 bg-slate-50/60'
      }`}
    >
      {/* Section Top Row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-1 min-w-[200px]">
          {!isSingleSectionMode && (
            <span className="p-1 text-slate-500 hover:text-[#008689] cursor-grab active:cursor-grabbing shrink-0" title="Kéo thả để đổi vị trí Phần">
              <GripVertical className="w-4 h-4" />
            </span>
          )}
          <span className="px-2 py-0.5 rounded bg-slate-800 text-white text-xs font-bold shrink-0">
            Phần {sIdx + 1}
          </span>
          {editingSecTitleKey === sec.key ? (
            <div className="flex items-center gap-1.5 flex-1">
              <input
                data-testid={`qbank-struct-sec-title-input-${sIdx}`}
                type="text"
                value={draftSecTitle}
                onChange={(e) => setDraftSecTitle(e.target.value)}
                className="flex-1 h-8 px-2.5 text-xs font-bold border border-[#008689] rounded-lg bg-white"
              />
              <button
                data-testid={`qbank-struct-sec-title-save-${sIdx}-btn`}
                type="button"
                onClick={() => commitRenamedSection(sec, draftSecTitle)}
                className="h-8 px-2.5 rounded-lg bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
              </button>
            </div>
          ) : (
            <button
              data-testid={`qbank-struct-sec-rename-${sIdx}-btn`}
              type="button"
              onClick={() => { setEditingSecTitleKey(sec.key); setDraftSecTitle(sec.title); }}
              className="text-xs sm:text-sm font-extrabold text-slate-900 hover:text-[#008689] text-left cursor-pointer truncate"
              title="Bấm để đổi tên Phần"
            >
              {sec.title} ({sec.questions.length} câu)
            </button>
          )}
        </div>

        <div className="flex items-center gap-1">
          {!isSingleSectionMode && (
            <>
              <button
                data-testid={`qbank-struct-sec-up-${sIdx}-btn`}
                type="button"
                disabled={sIdx === 0}
                onClick={() => handleMoveSection(sIdx, -1)}
                className="p-1.5 inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                title="Di chuyển Phần này lên trên"
                aria-label={`Di chuyển phần ${sIdx + 1} lên trên`}
              >
                <ArrowUp className="w-3.5 h-3.5" />
              </button>
              <button
                data-testid={`qbank-struct-sec-down-${sIdx}-btn`}
                type="button"
                disabled={sIdx === totalSections - 1}
                onClick={() => handleMoveSection(sIdx, 1)}
                className="p-1.5 inline-flex items-center justify-center rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                title="Di chuyển Phần này xuống dưới"
                aria-label={`Di chuyển phần ${sIdx + 1} xuống dưới`}
              >
                <ArrowDown className="w-3.5 h-3.5" />
              </button>
            </>
          )}
          <button
            data-testid={`qbank-struct-sec-addq-${sIdx}-btn`}
            type="button"
            onClick={() => handleAddQuestionToSection(sec)}
            className="px-2.5 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-700 text-[11px] font-bold flex items-center gap-1 hover:bg-emerald-100 cursor-pointer"
            title="Thêm 1 câu hỏi mới vào Phần này"
          >
            <Plus className="w-3 h-3" /> Câu
          </button>
          {!isSingleSectionMode && totalSections > 1 && (
            <button
              data-testid={`qbank-struct-sec-del-${sIdx}-btn`}
              type="button"
              onClick={() => handleDeleteSection(sec)}
              className="p-1.5 inline-flex items-center justify-center rounded-lg border border-rose-200 bg-rose-50 text-rose-600 hover:bg-rose-100 cursor-pointer"
              title="Xóa toàn bộ Phần này"
              aria-label={`Xóa phần ${sIdx + 1}`}
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Batch Controls */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-2 pt-2 border-t border-slate-200/80 items-end text-xs">
        <div className="md:col-span-5 space-y-1">
          <label className="font-semibold text-slate-600 block">Đổi dạng cả Phần ({sec.questions.length} câu):</label>
          <select
            data-testid={`qbank-struct-sec-type-${sIdx}-select`}
            value={selectedType}
            onChange={(e) => {
              const nextType = e.target.value as QuestionType;
              const nextMode = getAvailableAnswerModesForType(nextType)[0];
              onBatchTypeChange(sec, nextType, nextMode);
            }}
            className="w-full h-8 px-2 rounded-lg border border-slate-300 bg-white font-semibold"
          >
            {QUESTION_TYPE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>

        <div className="md:col-span-4 space-y-1">
          <label className="font-semibold text-slate-600 block">Hình thức trả lời:</label>
          <select
            data-testid={`qbank-struct-sec-mode-${sIdx}-select`}
            value={allowedModes.includes(selectedMode) ? selectedMode : allowedModes[0]}
            onChange={(e) => onBatchModeChange(sec, selectedType, e.target.value as AnswerMode)}
            className="w-full h-8 px-2 rounded-lg border border-slate-300 bg-white font-semibold"
          >
            {allowedModes.map((m) => (
              <option key={m} value={m}>{getAnswerModeShortLabel(m, selectedType)}</option>
            ))}
          </select>
        </div>

        <div className="md:col-span-3 space-y-1">
          <label className="font-semibold text-slate-600 flex items-center justify-between gap-1">
            <span>Điểm/câu:</span>
            <span className="text-[10px] font-bold text-emerald-700">
              {secPtsSummary.hasExplicitPoints ? `Tổng ${secPtsSummary.totalPoints}đ` : 'Chưa gán'}
            </span>
          </label>
          <input
            data-testid={`qbank-struct-sec-pts-${sIdx}-input`}
            type="number"
            step="0.25"
            min={0}
            placeholder={uniformPtsStr || '0.5'}
            value={batchPts ?? uniformPtsStr}
            onChange={(e) => onBatchPtsChange(sec, e.target.value)}
            className="w-full h-8 px-2 rounded-lg border border-slate-300 bg-white font-bold text-slate-800"
          />
        </div>
      </div>

      {hasNonNumericOmr2025 && (
        <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <strong>Lưu ý Ô OMR Bộ GD 2025:</strong> Chế độ này chỉ tô <strong>kết quả số tối đa 4–6 ký tự</strong> (VD: <code>2025</code>, <code>-1.5</code>). Hãy chọn <strong>&quot;Làm trên giấy / Kẻ dòng chấm&quot;</strong> nếu đáp án là chữ dài.
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        {hasWrittenInSection ? (
          <div className="flex items-center gap-1.5">
            <span className="text-slate-600 font-semibold">Số dòng chấm mỗi câu:</span>
            <input
              data-testid={`qbank-struct-sec-lines-${sIdx}-input`}
              type="number"
              min={0}
              max={500}
              placeholder={currentLinesVal || '3'}
              value={batchLines ?? currentLinesVal}
              onChange={(e) => onBatchLinesChange(sec, e.target.value)}
              className="w-16 h-8 px-2 rounded-lg border border-slate-300 bg-white font-semibold text-center"
            />
          </div>
        ) : (
          <span className="text-xs text-slate-500 italic">Phần thi tô phiếu OMR (không dùng dòng chấm)</span>
        )}

        {!isSingleSectionMode && (
          <button
            data-testid={`qbank-struct-sec-expand-${sIdx}-btn`}
            type="button"
            onClick={onToggleExpand}
            className="text-[#008689] font-bold hover:underline cursor-pointer"
          >
            {isExpanded ? 'Thu gọn danh sách câu' : `Sắp xếp ${sec.questions.length} câu trong phần →`}
          </button>
        )}
      </div>

      {isExpanded && (
        <div className={`space-y-1.5 pt-2 border-t border-slate-200 overflow-y-auto ${isSingleSectionMode ? 'max-h-72' : 'max-h-56'}`}>
          {sec.questions.map((q, qIdx) => (
            <div
              key={q.id}
              draggable
              onDragStart={(e) => {
                e.stopPropagation();
                setDragQuestionId(q.id);
                e.dataTransfer.effectAllowed = 'move';
                e.dataTransfer.setData('text/plain', `q:${q.id}`);
              }}
              onDragOver={(e) => {
                if (!dragQuestionId || dragQuestionId === q.id) return;
                e.preventDefault();
                e.stopPropagation();
                setDragOverQuestionId(q.id);
              }}
              onDragLeave={() => { if (dragOverQuestionId === q.id) setDragOverQuestionId(null); }}
              onDrop={(e) => {
                if (!dragQuestionId) return;
                e.preventDefault();
                e.stopPropagation();
                const fromQ = dragQuestionId;
                setDragQuestionId(null);
                setDragOverQuestionId(null);
                if (fromQ !== q.id) handleDropQuestion(fromQ, q.id);
              }}
              onDragEnd={() => { setDragQuestionId(null); setDragOverQuestionId(null); }}
              className={`flex items-center justify-between gap-2 bg-white px-2.5 py-1.5 rounded-lg border text-xs transition-all cursor-grab active:cursor-grabbing ${
                dragOverQuestionId === q.id
                  ? 'border-[#008689] ring-1 ring-teal-300 bg-teal-50/40'
                  : dragQuestionId === q.id
                  ? 'opacity-50 border-teal-400'
                  : 'border-slate-200'
              }`}
            >
              <GripVertical className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <span className="truncate flex-1 font-medium text-slate-800">
                <strong className="text-slate-500 mr-1">#{qIdx + 1}</strong>
                {q.question}
              </span>
              <span className="text-xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold shrink-0 hidden sm:inline">
                {QUESTION_TYPE_OPTIONS.find((o) => o.value === (q.questionType || 'SINGLE_CHOICE'))?.shortLabel}
              </span>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  data-testid={`qbank-struct-q-up-${q.id}-btn`}
                  type="button"
                  disabled={qIdx === 0}
                  onClick={() => handleMoveQuestionInside(q.id, -1)}
                  className="h-7 w-7 inline-flex items-center justify-center rounded hover:bg-slate-100 text-slate-600 cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed"
                  title="Đưa câu này lên trước"
                  aria-label="Đưa câu hỏi lên trước"
                >
                  <ArrowUp className="w-3.5 h-3.5" />
                </button>
                <button
                  data-testid={`qbank-struct-q-down-${q.id}-btn`}
                  type="button"
                  disabled={qIdx === sec.questions.length - 1}
                  onClick={() => handleMoveQuestionInside(q.id, 1)}
                  className="h-7 w-7 inline-flex items-center justify-center rounded hover:bg-slate-100 text-slate-600 cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed"
                  title="Đưa câu này xuống sau"
                  aria-label="Đưa câu hỏi xuống sau"
                >
                  <ArrowDown className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
