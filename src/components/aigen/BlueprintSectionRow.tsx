import React, { useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  CheckSquare,
  ChevronDown,
  FileText,
  GitFork,
  Hash,
  Scale,
  Trash2,
} from 'lucide-react';
import {
  AnswerMode,
  BloomRatioPct,
  ExamSection,
  ExamStandardMode,
  QUESTION_TYPES_CATALOG,
  QuestionType,
} from '../../types/examBlueprint';
import {
  getAnswerModeMeta,
  getDefaultSectionTitleAndInstruction,
  getSupportedModesForType,
  resolveSectionAnswerMode,
} from '../../utils/examPartitionUtils';
import { isAutoDefaultSectionTitle, ROMAN_NUMERALS } from './useBlueprintDraft';

function getQuestionTypeIcon(type: QuestionType) {
  switch (type) {
    case 'GROUP_PASSAGE': return <BookOpen className="w-4 h-4 text-[#008689]" />;
    case 'SINGLE_CHOICE': return <CheckCircle2 className="w-4 h-4 text-[#008689]" />;
    case 'TRUE_FALSE_GROUP': return <Scale className="w-4 h-4 text-emerald-600" />;
    case 'MULTIPLE_RESPONSE': return <CheckSquare className="w-4 h-4 text-slate-700" />;
    case 'SHORT_ANSWER': return <Hash className="w-4 h-4 text-amber-700" />;
    case 'MATCHING': return <GitFork className="w-4 h-4 text-cyan-700" />;
    case 'ESSAY': return <FileText className="w-4 h-4 text-rose-600" />;
    default: return <CheckCircle2 className="w-4 h-4 text-slate-600" />;
  }
}

interface BlueprintSectionRowProps {
  sec: ExamSection;
  idx: number;
  totalSections: number;
  examStandard: ExamStandardMode;
  activeDefaultRatio: BloomRatioPct;
  isPinned: boolean;
  onUnpinScore: () => void;
  onPinScore: () => void;
  onMove: (dir: 'up' | 'down') => void;
  onRemove: () => void;
  onUpdate: (updates: Partial<ExamSection>) => void;
  onClearPreset: () => void;
}

export const BlueprintSectionRow: React.FC<BlueprintSectionRowProps> = ({
  sec,
  idx,
  totalSections,
  examStandard,
  activeDefaultRatio,
  isPinned,
  onUnpinScore,
  onPinScore,
  onMove,
  onRemove,
  onUpdate,
  onClearPreset,
}) => {
  const [showAdvanced, setShowAdvanced] = useState(Boolean(sec.bloomDistribution));
  const typeMeta = QUESTION_TYPES_CATALOG.find((c) => c.type === sec.questionType);
  const supportedModes = getSupportedModesForType(sec.questionType);
  const currentMode = resolveSectionAnswerMode(sec, examStandard);
  const modeMeta = getAnswerModeMeta(currentMode);

  return (
    <div className="p-3.5 rounded-xl border border-slate-200 bg-white shadow-sm hover:border-[#008689]/40 transition-colors space-y-3">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
        <div className="flex items-center gap-2 flex-1 min-w-0">
          <span className="w-6 h-6 rounded-full bg-teal-50 border border-teal-200 text-[#008689] font-bold text-xs flex items-center justify-center shrink-0">
            {idx + 1}
          </span>
          <input
            data-testid={`aigen-blueprint-sec-title-${sec.id}-input`}
            type="text"
            value={sec.title}
            onChange={(e) => onUpdate({ title: e.target.value })}
            className="flex-1 min-w-0 h-9 font-bold text-xs text-slate-800 bg-slate-50/70 border border-transparent hover:border-slate-300 focus:bg-white focus:border-[#008689] focus:outline-none px-2.5 rounded-lg"
            placeholder="Tên phần thi"
          />
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            data-testid={`aigen-blueprint-sec-up-${sec.id}-btn`}
            type="button"
            disabled={idx === 0}
            onClick={() => onMove('up')}
            className="h-9 w-9 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-slate-900 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
            title="Chuyển lên"
          >
            <ArrowUp className="w-4 h-4" />
          </button>
          <button
            data-testid={`aigen-blueprint-sec-down-${sec.id}-btn`}
            type="button"
            disabled={idx === totalSections - 1}
            onClick={() => onMove('down')}
            className="h-9 w-9 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-slate-900 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
            title="Chuyển xuống"
          >
            <ArrowDown className="w-4 h-4" />
          </button>
          <button
            data-testid={`aigen-blueprint-sec-remove-${sec.id}-btn`}
            type="button"
            onClick={onRemove}
            className="h-9 w-9 rounded-lg inline-flex items-center justify-center text-rose-500 hover:text-rose-700 hover:bg-rose-50 cursor-pointer"
            title="Xóa phần này"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
        <div className="sm:col-span-2">
          <label className="block text-xs font-medium text-slate-600 mb-1">Dạng câu hỏi:</label>
          <div className="relative">
            <select
              data-testid={`aigen-blueprint-sec-type-${sec.id}-select`}
              value={sec.questionType}
              onChange={(e) => {
                const nextType = e.target.value as QuestionType;
                const roman = ROMAN_NUMERALS[idx] || String(idx + 1);
                const nextCatalog = QUESTION_TYPES_CATALOG.find((c) => c.type === nextType);
                const nextSupported = nextCatalog?.supportedAnswerModes || ['MCQ_OMR'];
                let nextMode: AnswerMode = nextCatalog?.defaultAnswerMode || 'MCQ_OMR';
                if (nextType === 'ESSAY') nextMode = 'WRITTEN';
                else if (nextType === 'SINGLE_CHOICE') nextMode = 'MCQ_OMR';
                else if (examStandard === 'THPT_2025' && (nextType === 'TRUE_FALSE_GROUP' || nextType === 'SHORT_ANSWER')) nextMode = 'OMR_2025';
                else if (examStandard === 'GENERAL_PAPER' && nextSupported.includes('WRITTEN')) nextMode = 'WRITTEN';
                else if (nextSupported.includes(currentMode)) nextMode = currentMode;
                const nextCloze = nextType === 'GROUP_PASSAGE' ? Boolean(sec.clozeMode) : false;
                const autoText = getDefaultSectionTitleAndInstruction(nextType, nextMode, nextCloze);
                const updates: Partial<ExamSection> = { questionType: nextType, answerMode: nextMode, clozeMode: nextCloze };
                if (!sec.title?.trim() || isAutoDefaultSectionTitle(sec.title)) {
                  updates.title = `PHẦN ${roman}: ${autoText.title}`;
                  updates.instruction = autoText.instruction;
                }
                onClearPreset();
                onUpdate(updates);
              }}
              className="w-full h-9 pl-8 pr-2.5 rounded-xl border border-slate-300 bg-white text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#008689] appearance-none"
            >
              {QUESTION_TYPES_CATALOG.map((cat) => (
                <option key={cat.type} value={cat.type}>{cat.label}</option>
              ))}
            </select>
            <div className="absolute left-2.5 top-2.5 pointer-events-none">{getQuestionTypeIcon(sec.questionType)}</div>
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Số câu:</label>
          <input
            data-testid={`aigen-blueprint-sec-count-${sec.id}-input`}
            type="number"
            min={1}
            max={60}
            value={sec.totalQuestions}
            onChange={(e) => onUpdate({ totalQuestions: Math.max(1, Math.min(60, Math.round(Number(e.target.value) || 1))) })}
            className="w-full h-9 px-2.5 rounded-xl border border-slate-300 text-xs font-semibold focus:outline-none focus:border-[#008689]"
          />
        </div>

        <div>
          <div className="flex items-center justify-between gap-1 mb-1">
            <label className="block text-xs font-medium text-slate-600">Điểm/câu:</label>
            {totalSections > 1 && isPinned && (
              <button
                data-testid={`aigen-blueprint-sec-unpin-score-${sec.id}-btn`}
                type="button"
                onClick={onUnpinScore}
                className="px-1.5 py-0.5 rounded text-xs font-bold bg-teal-50 text-[#008689] border border-teal-200 cursor-pointer"
                title="Đang giữ điểm cố định. Bấm để bỏ."
              >
                Giữ ×
              </button>
            )}
          </div>
          <input
            data-testid={`aigen-blueprint-sec-score-${sec.id}-input`}
            type="number"
            step={0.05}
            min={0.01}
            max={10}
            value={sec.scorePerQuestion}
            onChange={(e) => {
              const rawVal = Number(e.target.value);
              onUpdate({ scorePerQuestion: Number.isFinite(rawVal) ? Math.max(0.01, Math.min(10, rawVal)) : 0.25 });
              onPinScore();
            }}
            className="w-full h-9 px-2.5 rounded-xl border border-slate-300 text-xs font-semibold focus:outline-none focus:border-[#008689]"
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="font-semibold text-slate-600">Hình thức:</span>
          {supportedModes.map((mOpt) => {
            const isM = currentMode === mOpt;
            const modeKey = mOpt === 'MCQ_OMR' ? 'mcq' : mOpt === 'OMR_2025' ? 'omr2025' : 'written';
            return (
              <button
                key={mOpt}
                data-testid={`aigen-blueprint-sec-mode-${modeKey}-${sec.id}-btn`}
                type="button"
                disabled={supportedModes.length === 1}
                onClick={() => {
                  const roman = ROMAN_NUMERALS[idx] || String(idx + 1);
                  const autoText = getDefaultSectionTitleAndInstruction(sec.questionType, mOpt, sec.clozeMode);
                  onClearPreset();
                  onUpdate({
                    answerMode: mOpt,
                    ...(isAutoDefaultSectionTitle(sec.title) ? { title: `PHẦN ${roman}: ${autoText.title}`, instruction: autoText.instruction } : {}),
                  });
                }}
                className={`h-9 px-2.5 rounded-lg border font-semibold transition-colors ${supportedModes.length === 1 ? 'cursor-default' : 'cursor-pointer'} ${
                  isM ? 'bg-teal-50 text-[#006d70] border-[#008689]' : 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'
                }`}
              >
                {mOpt === 'MCQ_OMR' ? 'OMR (A–D)' : mOpt === 'OMR_2025' ? 'OMR 2025' : 'Tự luận / Giấy'}
              </button>
            );
          })}
        </div>
        <span className={`px-2 py-0.5 rounded-full border text-xs font-bold ${modeMeta.badgeClass}`}>{modeMeta.shortLabel}</span>
      </div>

      {/* Accordion for advanced options (instruction, cloze, per-section Bloom) */}
      <div className="border-t border-slate-100 pt-2">
        <button
          type="button"
          data-testid={`aigen-blueprint-sec-advanced-toggle-${sec.id}-btn`}
          aria-expanded={showAdvanced}
          onClick={() => setShowAdvanced((p) => !p)}
          className="h-9 px-2 rounded-lg text-xs font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 inline-flex items-center gap-1.5 cursor-pointer"
        >
          <span>Tùy chọn nâng cao (Lời dặn &amp; Bloom riêng)</span>
          <ChevronDown className={`w-3.5 h-3.5 transition-transform ${showAdvanced ? 'rotate-180' : ''}`} />
        </button>

        {showAdvanced && (
          <div className="mt-2 space-y-2.5 pl-1">
            {typeMeta && <p className="text-xs text-slate-600"><strong>Gợi ý:</strong> {typeMeta.shortDesc}</p>}
            {sec.questionType === 'GROUP_PASSAGE' && (
              <button
                data-testid={`aigen-blueprint-cloze-toggle-${sec.id}-btn`}
                type="button"
                onClick={() => onUpdate({ clozeMode: !sec.clozeMode })}
                className={`h-9 px-3 rounded-xl border text-xs font-semibold cursor-pointer ${
                  sec.clozeMode ? 'bg-teal-50 text-[#006d70] border-[#008689]' : 'bg-slate-50 text-slate-700 border-slate-200'
                }`}
              >
                {sec.clozeMode ? '✓ Chế độ Đục lỗ Cloze (1)..(N)' : 'Chế độ: Đọc hiểu (Bấm đổi Cloze)'}
              </button>
            )}
            <input
              data-testid={`aigen-blueprint-sec-instruction-${sec.id}-input`}
              type="text"
              value={sec.instruction}
              onChange={(e) => onUpdate({ instruction: e.target.value })}
              className="w-full h-9 px-3 rounded-xl border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-[#008689] bg-slate-50/50"
              placeholder="Lời dặn thí sinh..."
            />
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-xs font-semibold text-slate-600">Độ khó Bloom phần này:</span>
              <button
                data-testid={`aigen-blueprint-sec-bloom-toggle-${sec.id}-btn`}
                type="button"
                onClick={() => onUpdate({ bloomDistribution: sec.bloomDistribution ? undefined : { ...activeDefaultRatio } })}
                className={`h-9 px-3 rounded-xl border text-xs font-semibold cursor-pointer ${
                  sec.bloomDistribution ? 'bg-teal-50 text-[#008689] border-[#008689]' : 'bg-slate-50 text-slate-700 border-slate-200'
                }`}
              >
                {sec.bloomDistribution ? 'Đang dùng Bloom riêng (Về mặc định)' : `Kế thừa mặc định (${activeDefaultRatio.nhanBiet}/${activeDefaultRatio.thongHieu}/${activeDefaultRatio.vanDung}/${activeDefaultRatio.phanTich}%)`}
              </button>
            </div>
            {sec.bloomDistribution && (() => {
              const sb = sec.bloomDistribution as BloomRatioPct;
              const sum = (Number(sb.nhanBiet) || 0) + (Number(sb.thongHieu) || 0) + (Number(sb.vanDung) || 0) + (Number(sb.phanTich) || 0);
              return (
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 items-end bg-teal-50/40 border border-teal-100 rounded-xl p-2.5 text-xs">
                  {([
                    { k: 'nhanBiet' as const, label: 'Nhận biết %' },
                    { k: 'thongHieu' as const, label: 'Thông hiểu %' },
                    { k: 'vanDung' as const, label: 'Vận dụng %' },
                    { k: 'phanTich' as const, label: 'Phân tích %' },
                  ]).map(({ k, label }) => (
                    <div key={k}>
                      <label className="block text-xs font-semibold text-slate-600 mb-1">{label}</label>
                      <input
                        data-testid={`aigen-blueprint-sec-bloom-${sec.id}-${k.toLowerCase()}-input`}
                        type="number"
                        min={0}
                        max={100}
                        step={5}
                        value={Number(sb[k] ?? 0)}
                        onChange={(e) => onUpdate({ bloomDistribution: { ...sb, [k]: Math.max(0, Math.min(100, Number(e.target.value) || 0)) } })}
                        className="w-full h-9 px-2 rounded-lg border border-slate-300 bg-white text-xs font-mono font-bold text-slate-800 focus:outline-none focus:border-[#008689]"
                      />
                    </div>
                  ))}
                  <span className={`font-mono font-bold text-right ${sum === 100 ? 'text-emerald-700' : 'text-amber-700'}`}>Tổng: {sum}%</span>
                </div>
              );
            })()}
          </div>
        )}
      </div>
    </div>
  );
};
