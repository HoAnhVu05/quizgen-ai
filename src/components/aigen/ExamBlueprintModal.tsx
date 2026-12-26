import React, { useState, useEffect } from 'react';
import {
  X,
  Plus,
  Trash2,
  Layers,
  BookOpen,
  CheckCircle2,
  Scale,
  CheckSquare,
  Hash,
  GitFork,
  FileText,
  Sparkles,
  ArrowUp,
  ArrowDown,
  Check,
  RotateCcw,
  AlertCircle,
} from 'lucide-react';
import {
  AnswerMode,
  ExamBlueprint,
  ExamSection,
  ExamStandardMode,
  PartNumberingMode,
  QuestionType,
  BloomRatioPct,
  DEFAULT_BLOOM_RATIO_PCT,
  computeAggregateBlueprintBloom,
  QUESTION_TYPES_CATALOG,
  EXAM_PRESETS,
} from '../../types/examBlueprint';
import {
  getAnswerModeMeta,
  getDefaultSectionTitleAndInstruction,
  getSupportedModesForType,
  resolveSectionAnswerMode,
} from '../../utils/examPartitionUtils';

const ROMAN_NUMERALS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];

const isAutoDefaultSectionTitle = (title: string): boolean =>
  /^(?:PHẦN|PART)\s+[IVX0-9]+\s*:\s*(?:CÂU HỎI MỚI|CÂU TRẮC NGHIỆM|PHẦN |TRẮC NGHIỆM|CÂU HỎI ĐÚNG|ĐÁNH GIÁ ĐÚNG|ĐÚNG \/ SAI|CÂU HỎI TỔ HỢP|PHÂN TÍCH NHIỀU|CÂU HỎI GHÉP ĐÔI|GHÉP ĐÔI|CÂU HỎI ĐỌC HIỂU|BÀI ĐỌC|ĐỌC ĐIỀN|ĐỌC HIỂU|ĐỤC LỖ|CÂU HỎI TỰ LUẬN|TỰ LUẬN|ĐIỀN KHUYẾT)/i.test(
    (title || '').trim()
  ) ||
  /^(?:PHẦN\s+(?:TRẮC NGHIỆM|ĐÁNH GIÁ|ĐÚNG|PHÂN TÍCH|GHÉP ĐÔI|ĐỌC|ĐỤC LỖ|BÀI ĐỌC|TỰ LUẬN|CÂU TRẮC NGHIỆM))/i.test(
    (title || '').trim()
  );

interface ExamBlueprintModalProps {
  isOpen: boolean;
  onClose: () => void;
  blueprint: ExamBlueprint;
  defaultBloomRatio?: BloomRatioPct;
  onSaveBlueprint: (newBlueprint: ExamBlueprint) => void;
}

export const ExamBlueprintModal: React.FC<ExamBlueprintModalProps> = ({
  isOpen,
  onClose,
  blueprint,
  defaultBloomRatio = DEFAULT_BLOOM_RATIO_PCT,
  onSaveBlueprint,
}) => {
  const [sections, setSections] = useState<ExamSection[]>(blueprint.sections || []);
  const [examTitle, setExamTitle] = useState(blueprint.title || 'Đề thi Đa phần Chuẩn hóa');
  const [duration, setDuration] = useState(blueprint.durationMinutes || 60);
  const [durationInput, setDurationInput] = useState<string>(String(blueprint.durationMinutes || 60));
  const [examStandard, setExamStandard] = useState<ExamStandardMode>(blueprint.examStandard || 'UNIVERSITY_ABCD');
  const [partNumberingMode, setPartNumberingMode] = useState<PartNumberingMode>(blueprint.partNumberingMode || 'restart');
  const [includeOmrDefault, setIncludeOmrDefault] = useState<boolean>(
    blueprint.includeOmrDefault !== undefined ? blueprint.includeOmrDefault : blueprint.examStandard !== 'GENERAL_PAPER'
  );
  const [inlineError, setInlineError] = useState<string | null>(null);
  const [selectedPresetId, setSelectedPresetId] = useState<string | null>(null);
  const [pinnedScoreSecIds, setPinnedScoreSecIds] = useState<string[]>([]);

  const inferMatchingPresetId = (secs: ExamSection[], std?: ExamStandardMode): string | null => {
    const matched = EXAM_PRESETS.find(
      (p) =>
        (!std || p.examStandard === std) &&
        p.sections.length === secs.length &&
        p.sections.every(
          (ps, idx) =>
            ps.questionType === secs[idx]?.questionType &&
            ps.totalQuestions === secs[idx]?.totalQuestions &&
            (!ps.answerMode || !secs[idx]?.answerMode || ps.answerMode === secs[idx]?.answerMode)
        )
    );
    return matched?.id || null;
  };

  useEffect(() => {
    if (isOpen) {
      const initialSecs = blueprint.sections || [];
      const initialStd = blueprint.examStandard || 'UNIVERSITY_ABCD';
      setSections(initialSecs);
      setExamTitle(blueprint.title || 'Đề thi Đa phần Chuẩn hóa');
      const initialDur = blueprint.durationMinutes || 60;
      setDuration(initialDur);
      setDurationInput(String(initialDur));
      setExamStandard(initialStd);
      setPartNumberingMode(blueprint.partNumberingMode || 'restart');
      setIncludeOmrDefault(
        blueprint.includeOmrDefault !== undefined ? blueprint.includeOmrDefault : initialStd !== 'GENERAL_PAPER'
      );
      setInlineError(null);
      setPinnedScoreSecIds([]);
      setSelectedPresetId(inferMatchingPresetId(initialSecs, initialStd));
    }
  }, [isOpen, blueprint]);

  if (!isOpen) return null;

  const totalQuestions = sections.reduce((sum, s) => sum + (s.totalQuestions || 0), 0);
  const totalScore = sections.reduce(
    (sum, s) => sum + (s.totalQuestions || 0) * (s.scorePerQuestion || 0),
    0
  );
  const isScoreBalanced = Math.abs(totalScore - 10) < 0.01;
  const activeDefaultRatio = blueprint.defaultBloomRatio || defaultBloomRatio;
  const aggregateBloom = computeAggregateBlueprintBloom(sections, activeDefaultRatio);

  const omrQuestionCount = sections.reduce((sum, s) => {
    const m = resolveSectionAnswerMode(s, examStandard);
    return m === 'MCQ_OMR' || m === 'OMR_2025' ? sum + (s.totalQuestions || 0) : sum;
  }, 0);
  const writtenQuestionCount = Math.max(0, totalQuestions - omrQuestionCount);
  const omrTotalScore = sections.reduce((sum, s) => {
    const m = resolveSectionAnswerMode(s, examStandard);
    return m === 'MCQ_OMR' || m === 'OMR_2025' ? sum + (s.totalQuestions || 0) * (s.scorePerQuestion || 0) : sum;
  }, 0);
  const writtenTotalScore = Math.max(0, totalScore - omrTotalScore);

  const getQuestionTypeIcon = (type: QuestionType) => {
    switch (type) {
      case 'GROUP_PASSAGE':
        return <BookOpen className="w-4 h-4 text-purple-600" />;
      case 'SINGLE_CHOICE':
        return <CheckCircle2 className="w-4 h-4 text-blue-600" />;
      case 'TRUE_FALSE_GROUP':
        return <Scale className="w-4 h-4 text-emerald-600" />;
      case 'MULTIPLE_RESPONSE':
        return <CheckSquare className="w-4 h-4 text-indigo-600" />;
      case 'SHORT_ANSWER':
        return <Hash className="w-4 h-4 text-amber-600" />;
      case 'MATCHING':
        return <GitFork className="w-4 h-4 text-cyan-600" />;
      case 'ESSAY':
        return <FileText className="w-4 h-4 text-rose-600" />;
      default:
        return <CheckCircle2 className="w-4 h-4 text-slate-600" />;
    }
  };

  const handleApplyPreset = (presetId: string) => {
    const preset = EXAM_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    const newSecs: ExamSection[] = preset.sections.map((s, idx) => ({
      ...s,
      id: `sec-${Date.now()}-${idx + 1}`,
      questions: [],
    }));
    setSections(newSecs);
    setExamStandard(preset.examStandard);
    setIncludeOmrDefault(
      preset.includeOmrDefault !== undefined ? preset.includeOmrDefault : preset.examStandard !== 'GENERAL_PAPER'
    );
    setSelectedPresetId(preset.id);
    setPinnedScoreSecIds([]);
    setInlineError(null);
  };

  const handleChangeExamStandard = (nextStd: ExamStandardMode) => {
    setExamStandard(nextStd);
    setIncludeOmrDefault(nextStd !== 'GENERAL_PAPER');
    setSelectedPresetId(null);
    setSections((prev) =>
      prev.map((sec, idx) => {
        const roman = ROMAN_NUMERALS[idx] || String(idx + 1);
        if (sec.questionType === 'TRUE_FALSE_GROUP' || sec.questionType === 'SHORT_ANSWER') {
          const nextMode: AnswerMode =
            nextStd === 'THPT_2025' ? 'OMR_2025' : nextStd === 'GENERAL_PAPER' ? 'WRITTEN' : sec.answerMode || 'WRITTEN';
          const autoText = getDefaultSectionTitleAndInstruction(sec.questionType, nextMode, sec.clozeMode);
          return {
            ...sec,
            answerMode: nextMode,
            ...(isAutoDefaultSectionTitle(sec.title)
              ? { title: `PHẦN ${roman}: ${autoText.title}`, instruction: autoText.instruction }
              : {}),
          };
        }
        return sec;
      })
    );
  };

  const handleAddSection = () => {
    const nextOrder = sections.length + 1;
    const roman = ROMAN_NUMERALS[nextOrder - 1] || String(nextOrder);
    const defaultMode: AnswerMode = examStandard === 'GENERAL_PAPER' ? 'WRITTEN' : 'MCQ_OMR';
    const defaultType: QuestionType = defaultMode === 'WRITTEN' ? 'SHORT_ANSWER' : 'SINGLE_CHOICE';
    const autoText = getDefaultSectionTitleAndInstruction(defaultType, defaultMode);
    const newSec: ExamSection = {
      id: `sec-${Date.now()}-${nextOrder}`,
      order: nextOrder,
      title: `PHẦN ${roman}: ${autoText.title}`,
      instruction: autoText.instruction,
      questionType: defaultType,
      answerMode: defaultMode,
      scorePerQuestion: 0.25,
      totalQuestions: 10,
      questions: [],
    };
    setSections([...sections, newSec]);
    setSelectedPresetId(null);
    setInlineError(null);
  };

  const handleRemoveSection = (secId: string) => {
    if (sections.length <= 1) {
      setInlineError('Đề thi phải có ít nhất 1 phần thi.');
      return;
    }
    setInlineError(null);
    setSections(sections.filter((s) => s.id !== secId).map((s, idx) => ({ ...s, order: idx + 1 })));
    setPinnedScoreSecIds((prev) => prev.filter((id) => id !== secId));
  };

  const handleMoveSection = (idx: number, dir: 'up' | 'down') => {
    const targetIdx = dir === 'up' ? idx - 1 : idx + 1;
    if (targetIdx < 0 || targetIdx >= sections.length) return;
    const newArr = [...sections];
    const temp = newArr[idx];
    newArr[idx] = newArr[targetIdx];
    newArr[targetIdx] = temp;
    setSections(newArr.map((s, i) => ({ ...s, order: i + 1 })));
  };

  const handleUpdateSection = (secId: string, updates: Partial<ExamSection>) => {
    setSections(sections.map((s) => (s.id === secId ? { ...s, ...updates } : s)));
  };

  const handleBalanceToTen = () => {
    if (totalQuestions <= 0 || sections.length === 0) return;
    setInlineError(null);

    const validPinnedIds = pinnedScoreSecIds.filter((id) => sections.some((s) => s.id === id));
    const hasPartialPin = validPinnedIds.length > 0 && validPinnedIds.length < sections.length;

    if (hasPartialPin) {
      const pinnedSecs = sections.filter((s) => validPinnedIds.includes(s.id));
      const unpinnedSecs = sections.filter((s) => !validPinnedIds.includes(s.id));
      const pinnedScoreSum = pinnedSecs.reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0);
      const remainingQuestions = unpinnedSecs.reduce((sum, s) => sum + s.totalQuestions, 0);

      if (pinnedScoreSum >= 10 || remainingQuestions <= 0) {
        setInlineError(
          'Tổng điểm phần đã chỉnh đã đạt hoặc vượt 10.0 điểm. Hãy giảm điểm phần đã chỉnh hoặc bấm nút "Đã cố định" để mở khóa chia đều toàn đề.'
        );
        return;
      }

      const remainingPool = 10 - pinnedScoreSum;
      const evenRemainingScore = Math.max(0.01, Number((remainingPool / remainingQuestions).toFixed(4)));
      const nextSecs = sections.map((s) =>
        validPinnedIds.includes(s.id) ? s : { ...s, scorePerQuestion: evenRemainingScore }
      );
      const currentSum = nextSecs.reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0);
      const diff = Number((10 - currentSum).toFixed(4));
      if (Math.abs(diff) >= 0.0005) {
        const adjustTargetIdx = nextSecs.findIndex((s) => !validPinnedIds.includes(s.id));
        if (adjustTargetIdx !== -1) {
          const tSec = nextSecs[adjustTargetIdx];
          nextSecs[adjustTargetIdx] = {
            ...tSec,
            scorePerQuestion: Math.max(
              0.01,
              Number(((tSec.totalQuestions * tSec.scorePerQuestion + diff) / tSec.totalQuestions).toFixed(4))
            ),
          };
        }
      }
      setSections(nextSecs);
      return;
    }

    // Chia đều thang 10.0 cho toàn bộ các phần khi chưa cố định cột nào
    const equalScore = Math.max(0.01, Number((10 / totalQuestions).toFixed(4)));
    const scaled = sections.map((s) => ({ ...s, scorePerQuestion: equalScore }));
    const currentSum = scaled.reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0);
    const diff = Number((10 - currentSum).toFixed(4));
    if (Math.abs(diff) >= 0.0005) {
      let targetIdx = scaled.findIndex((s) => s.totalQuestions === 1);
      if (targetIdx === -1) {
        targetIdx = scaled.reduce(
          (minIdx, s, idx, arr) => (s.totalQuestions < arr[minIdx].totalQuestions ? idx : minIdx),
          0
        );
      }
      const targetSec = scaled[targetIdx];
      const adjusted = Math.max(
        0.01,
        Number(((targetSec.totalQuestions * targetSec.scorePerQuestion + diff) / targetSec.totalQuestions).toFixed(4))
      );
      scaled[targetIdx] = { ...targetSec, scorePerQuestion: adjusted };
    }
    setSections(scaled);
  };

  const handleSave = () => {
    const parsedDur = Number(durationInput);
    const finalDur = Number.isFinite(parsedDur) && parsedDur >= 1
      ? Math.min(360, Math.round(parsedDur))
      : Math.max(1, Math.min(360, Number(duration) || 60));
    const normalizedSecs = sections.map((sec) => ({
      ...sec,
      answerMode: resolveSectionAnswerMode(sec, examStandard),
    }));
    onSaveBlueprint({
      ...blueprint,
      title: examTitle,
      durationMinutes: finalDur,
      totalScore: Number(totalScore.toFixed(2)),
      isCustom: true,
      examStandard,
      partNumberingMode,
      includeOmrDefault,
      sections: normalizedSecs,
    });
    onClose();
  };

  return (
    <div
      data-testid="aigen-blueprint-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/45 backdrop-blur-xs animate-in fade-in duration-200"
    >
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl max-h-[92vh] flex flex-col overflow-hidden text-slate-800">
        {/* Clean Light/Teal Header */}
        <div className="px-5 py-4 bg-gradient-to-r from-teal-50/90 via-white to-cyan-50/60 border-b border-slate-200 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#008689] text-white flex items-center justify-center shadow-xs shrink-0">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-extrabold text-sm sm:text-base text-slate-900 flex items-center gap-2 flex-wrap">
                <span>Thiết kế Cấu trúc Đề thi Đa phần (Blueprint)</span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-[#008689] border border-teal-200">
                  7 DẠNG CHUẨN
                </span>
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Phối hợp linh hoạt: Trắc nghiệm, Đúng/Sai 4 ý, Đọc hiểu / Đục lỗ Cloze, Trả lời ngắn, Ghép đôi & Tự luận
              </p>
            </div>
          </div>
          <button
            data-testid="aigen-blueprint-close-x-btn"
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
          {inlineError && (
            <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{inlineError}</span>
            </div>
          )}

          {/* Quick Presets */}
          <div className="p-3.5 rounded-xl bg-slate-50/80 border border-slate-200">
            <div className="flex items-center justify-between mb-2.5">
              <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                Mẫu đề thi chuẩn Quốc gia & Quốc tế (1-Chạm • Tròn 10.0 điểm):
              </span>
              <button
                data-testid="aigen-blueprint-default-preset-btn"
                type="button"
                onClick={() => handleApplyPreset('preset_university_mcq')}
                className="text-[11px] font-semibold text-slate-500 hover:text-[#008689] flex items-center gap-1 transition-colors cursor-pointer"
              >
                <RotateCcw className="w-3 h-3" />
                Mặc định (40 câu)
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {EXAM_PRESETS.map((preset) => {
                const pScore = preset.sections.reduce(
                  (acc, s) => acc + s.totalQuestions * s.scorePerQuestion,
                  0
                );
                const isSelected = selectedPresetId === preset.id;
                return (
                  <button
                    data-testid={`aigen-blueprint-preset-${preset.id}-btn`}
                    key={preset.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => handleApplyPreset(preset.id)}
                    className={`p-2.5 rounded-xl border transition-all text-left group cursor-pointer ${
                      isSelected
                        ? 'bg-teal-50/90 border-[#008689] ring-2 ring-[#008689]/25 shadow-xs'
                        : 'bg-white border-slate-200 hover:border-[#008689]/60 hover:bg-slate-50/50 hover:shadow-xs'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <div className={`font-bold text-xs ${isSelected ? 'text-[#006d70]' : 'text-slate-800 group-hover:text-[#008689]'}`}>
                        {preset.name}
                      </div>
                      {isSelected && (
                        <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full text-[9px] font-bold bg-[#008689] text-white shrink-0">
                          <Check className="w-2.5 h-2.5 stroke-[3]" />
                          Đang chọn
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-slate-500 mt-0.5 line-clamp-2">
                      {preset.description}
                    </div>
                    <div className="text-[10px] font-semibold text-[#008689] mt-1 flex items-center justify-between">
                      <span>{preset.sections.length} phần thi</span>
                      <span className={`px-1.5 py-0.5 rounded border ${isSelected ? 'bg-white border-[#008689]/30 text-[#006d70]' : 'bg-teal-50 border-teal-100'}`}>
                        {pScore.toFixed(1)}đ
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Standard & Numbering Mode Config Bar */}
          <div className="p-3.5 rounded-xl bg-teal-50/40 border border-teal-200/80 space-y-2.5">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
              <div className="lg:col-span-2 space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Chuẩn đề thi &amp; Quy cách Phiếu OMR:
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
                  {[
                    {
                      id: 'UNIVERSITY_ABCD' as ExamStandardMode,
                      tid: 'aigen-blueprint-standard-university-btn',
                      title: 'OMR A–D + Tự luận tách phần',
                      sub: 'ĐH / Phổ thông • OMR 100% A–D',
                    },
                    {
                      id: 'THPT_2025' as ExamStandardMode,
                      tid: 'aigen-blueprint-standard-thpt2025-btn',
                      title: 'Bộ GD&ĐT 2025 (THPT)',
                      sub: 'OMR ABCD + Đ/S + Số 4 ký tự',
                    },
                    {
                      id: 'GENERAL_PAPER' as ExamStandardMode,
                      tid: 'aigen-blueprint-standard-paper-btn',
                      title: 'Tiểu học / THCS (Làm giấy)',
                      sub: 'Làm trên đề • Mặc định tắt OMR',
                    },
                  ].map((stdOpt) => {
                    const active = examStandard === stdOpt.id;
                    return (
                      <button
                        key={stdOpt.id}
                        data-testid={stdOpt.tid}
                        type="button"
                        onClick={() => handleChangeExamStandard(stdOpt.id)}
                        className={`px-2.5 py-2 rounded-lg border text-left transition-all cursor-pointer ${
                          active
                            ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-2xs'
                            : 'bg-white/70 border-slate-200 text-slate-600 hover:border-[#008689]/50'
                        }`}
                      >
                        <div className="text-[11px] font-bold leading-tight">{stdOpt.title}</div>
                        <div className="text-[10px] text-slate-500 mt-0.5">{stdOpt.sub}</div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-1.5">
                <span className="text-[11px] font-bold text-slate-700 block">
                  Đánh số câu khi tách Phần II (Tự luận):
                </span>
                <div className="grid grid-cols-2 gap-1.5">
                  <button
                    data-testid="aigen-blueprint-numbering-restart-btn"
                    type="button"
                    onClick={() => setPartNumberingMode('restart')}
                    className={`px-2.5 py-2 rounded-lg border text-left transition-all cursor-pointer ${
                      partNumberingMode === 'restart'
                        ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-2xs'
                        : 'bg-white/70 border-slate-200 text-slate-600 hover:border-[#008689]/50'
                    }`}
                  >
                    <div className="text-[11px] font-bold">Từ Câu 1</div>
                    <div className="text-[10px] text-slate-500">Khớp 1–1 OMR</div>
                  </button>
                  <button
                    data-testid="aigen-blueprint-numbering-continuous-btn"
                    type="button"
                    onClick={() => setPartNumberingMode('continuous')}
                    className={`px-2.5 py-2 rounded-lg border text-left transition-all cursor-pointer ${
                      partNumberingMode === 'continuous'
                        ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-2xs'
                        : 'bg-white/70 border-slate-200 text-slate-600 hover:border-[#008689]/50'
                    }`}
                  >
                    <div className="text-[11px] font-bold">Nối tiếp</div>
                    <div className="text-[10px] text-slate-500">Câu 1 → Cuối đề</div>
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* Exam Info Row */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Tiêu đề / Tên bài thi:
              </label>
              <input
                data-testid="aigen-blueprint-title-input"
                type="text"
                value={examTitle}
                onChange={(e) => setExamTitle(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-medium focus:outline-none focus:border-[#008689]"
                placeholder="Ví dụ: Đề thi Kết thúc Học phần - Học kỳ I"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Thời gian làm bài (phút):
              </label>
              <input
                data-testid="aigen-blueprint-duration-input"
                type="number"
                min={1}
                max={360}
                value={durationInput}
                onChange={(e) => {
                  const rawVal = e.target.value;
                  setDurationInput(rawVal);
                  const n = Number(rawVal);
                  if (rawVal.trim() !== '' && Number.isFinite(n) && n >= 1) {
                    setDuration(Math.min(360, Math.round(n)));
                  }
                }}
                onBlur={() => {
                  const n = Number(durationInput);
                  const clamped = Number.isFinite(n) && n >= 1 ? Math.min(360, Math.round(n)) : 60;
                  setDuration(clamped);
                  setDurationInput(String(clamped));
                }}
                placeholder="VD: 15, 45, 90..."
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs font-medium focus:outline-none focus:border-[#008689]"
              />
            </div>
          </div>

          {/* Section List */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                Danh sách các Phần thi ({sections.length} phần)
              </h4>
              <button
                data-testid="aigen-blueprint-add-section-btn"
                type="button"
                onClick={handleAddSection}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Thêm phần thi</span>
              </button>
            </div>

            {sections.map((sec, idx) => {
              const typeMeta = QUESTION_TYPES_CATALOG.find((c) => c.type === sec.questionType);
              const supportedModes = getSupportedModesForType(sec.questionType);
              const currentMode = resolveSectionAnswerMode(sec, examStandard);
              const modeMeta = getAnswerModeMeta(currentMode);
              return (
                <div
                  key={sec.id}
                  className="p-3.5 rounded-xl border border-slate-200 bg-white shadow-2xs hover:border-teal-300 transition-all space-y-3"
                >
                  <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                    <div className="flex items-center gap-2 flex-1 min-w-0">
                      <span className="w-6 h-6 rounded-full bg-teal-50 border border-teal-200 text-[#008689] font-bold text-[11px] flex items-center justify-center shrink-0">
                        {idx + 1}
                      </span>
                      <input
                        data-testid={`aigen-blueprint-sec-title-${sec.id}-input`}
                        type="text"
                        value={sec.title}
                        onChange={(e) => handleUpdateSection(sec.id, { title: e.target.value })}
                        className="flex-1 min-w-0 w-full font-bold text-xs text-slate-800 bg-slate-50/60 border border-transparent hover:border-slate-300 focus:bg-white focus:border-[#008689] focus:outline-none px-2 py-1 rounded-lg"
                        placeholder="Tên phần thi (ví dụ: PHẦN I: TRẮC NGHIỆM)"
                      />
                    </div>

                    {/* Actions & Ordering */}
                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        data-testid={`aigen-blueprint-sec-up-${sec.id}-btn`}
                        type="button"
                        disabled={idx === 0}
                        onClick={() => handleMoveSection(idx, 'up')}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                        title="Chuyển lên"
                      >
                        <ArrowUp className="w-3.5 h-3.5" />
                      </button>
                      <button
                        data-testid={`aigen-blueprint-sec-down-${sec.id}-btn`}
                        type="button"
                        disabled={idx === sections.length - 1}
                        onClick={() => handleMoveSection(idx, 'down')}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 disabled:opacity-30 cursor-pointer"
                        title="Chuyển xuống"
                      >
                        <ArrowDown className="w-3.5 h-3.5" />
                      </button>
                      <button
                        data-testid={`aigen-blueprint-sec-remove-${sec.id}-btn`}
                        type="button"
                        onClick={() => handleRemoveSection(sec.id)}
                        className="p-1.5 rounded-lg text-rose-500 hover:text-rose-700 hover:bg-rose-50 cursor-pointer"
                        title="Xóa phần này"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Section Controls Grid */}
                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
                    <div className="sm:col-span-2">
                      <label className="block text-[11px] font-medium text-slate-500 mb-1">
                        Dạng câu hỏi:
                      </label>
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
                            else if (
                              examStandard === 'THPT_2025' &&
                              (nextType === 'TRUE_FALSE_GROUP' || nextType === 'SHORT_ANSWER')
                            ) {
                              nextMode = 'OMR_2025';
                            } else if (examStandard === 'GENERAL_PAPER' && nextSupported.includes('WRITTEN')) {
                              nextMode = 'WRITTEN';
                            } else if (nextSupported.includes(currentMode)) {
                              nextMode = currentMode;
                            }
                            const nextCloze = nextType === 'GROUP_PASSAGE' ? Boolean(sec.clozeMode) : false;
                            const autoText = getDefaultSectionTitleAndInstruction(nextType, nextMode, nextCloze);
                            const updates: Partial<ExamSection> = {
                              questionType: nextType,
                              answerMode: nextMode,
                              clozeMode: nextCloze,
                            };
                            if (!sec.title?.trim() || isAutoDefaultSectionTitle(sec.title)) {
                              updates.title = `PHẦN ${roman}: ${autoText.title}`;
                              updates.instruction = autoText.instruction;
                            }
                            setSelectedPresetId(null);
                            handleUpdateSection(sec.id, updates);
                          }}
                          className="w-full pl-8 pr-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 focus:outline-none focus:border-[#008689] appearance-none"
                        >
                          {QUESTION_TYPES_CATALOG.map((cat) => (
                            <option key={cat.type} value={cat.type}>
                              {cat.label}
                            </option>
                          ))}
                        </select>
                        <div className="absolute left-2.5 top-2 pointer-events-none">
                          {getQuestionTypeIcon(sec.questionType)}
                        </div>
                      </div>
                    </div>

                    <div>
                      <label className="block text-[11px] font-medium text-slate-500 mb-1">
                        Số lượng câu hỏi:
                      </label>
                      <input
                        data-testid={`aigen-blueprint-sec-count-${sec.id}-input`}
                        type="number"
                        min={1}
                        max={60}
                        value={sec.totalQuestions}
                        onChange={(e) => {
                          const rawVal = Number(e.target.value);
                          const safeVal = Number.isFinite(rawVal) ? Math.max(1, Math.min(60, Math.round(rawVal))) : 1;
                          handleUpdateSection(sec.id, {
                            totalQuestions: safeVal,
                          });
                        }}
                        className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold focus:outline-none focus:border-[#008689]"
                      />
                    </div>

                    <div>
                      <div className="flex items-center justify-between gap-1 mb-1">
                        <label className="block text-[11px] font-medium text-slate-500">
                          Điểm mỗi câu:
                        </label>
                        {sections.length > 1 && pinnedScoreSecIds.includes(sec.id) && (
                          <button
                            data-testid={`aigen-blueprint-sec-unpin-score-${sec.id}-btn`}
                            type="button"
                            onClick={() =>
                              setPinnedScoreSecIds((prev) => prev.filter((id) => id !== sec.id))
                            }
                            className="px-1.5 py-0.2 rounded text-[9.5px] font-bold bg-teal-50 text-[#008689] border border-teal-200 hover:bg-teal-100 cursor-pointer"
                            title="Phần này đang được giữ điểm cố định khi bấm Thang điểm 10. Bấm để bỏ cố định."
                          >
                            Đã giữ điểm ×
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
                          const nextVal = Number.isFinite(rawVal) ? Math.max(0.01, Math.min(10, rawVal)) : 0.25;
                          handleUpdateSection(sec.id, {
                            scorePerQuestion: nextVal,
                          });
                          setPinnedScoreSecIds((prev) => {
                            const withCur = prev.includes(sec.id) ? prev : [...prev, sec.id];
                            return withCur.length >= sections.length ? [sec.id] : withCur;
                          });
                        }}
                        className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold focus:outline-none focus:border-[#008689]"
                      />
                    </div>
                  </div>

                  {/* Answer Format Toggle (MCQ_OMR A-D vs OMR_2025 vs WRITTEN) */}
                  <div className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-2 rounded-lg bg-slate-50 border border-slate-200/80 text-[11px]">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="font-semibold text-slate-600">Hình thức làm bài:</span>
                      {supportedModes.map((mOpt) => {
                        const isM = currentMode === mOpt;
                        const labelText =
                          mOpt === 'MCQ_OMR'
                            ? 'Trắc nghiệm OMR (A–D)'
                            : mOpt === 'OMR_2025'
                            ? 'Tô máy Bộ GD 2025'
                            : 'Tự luận / Điền giấy';
                        const modeKey = mOpt === 'MCQ_OMR' ? 'mcq' : mOpt === 'OMR_2025' ? 'omr2025' : 'written';
                        return (
                          <button
                            key={mOpt}
                            data-testid={`aigen-blueprint-sec-mode-${modeKey}-${sec.id}-btn`}
                            type="button"
                            disabled={supportedModes.length === 1}
                            onClick={() => {
                              const roman = ROMAN_NUMERALS[idx] || String(idx + 1);
                              const autoText = getDefaultSectionTitleAndInstruction(
                                sec.questionType,
                                mOpt,
                                sec.clozeMode
                              );
                              setSelectedPresetId(null);
                              handleUpdateSection(sec.id, {
                                answerMode: mOpt,
                                ...(isAutoDefaultSectionTitle(sec.title)
                                  ? {
                                      title: `PHẦN ${roman}: ${autoText.title}`,
                                      instruction: autoText.instruction,
                                    }
                                  : {}),
                              });
                            }}
                            className={`px-2 py-1 rounded-md border font-semibold transition-all ${
                              supportedModes.length === 1 ? 'cursor-default' : 'cursor-pointer'
                            } ${
                              isM
                                ? mOpt === 'WRITTEN'
                                  ? 'bg-amber-100 text-amber-900 border-amber-300 shadow-2xs'
                                  : mOpt === 'OMR_2025'
                                  ? 'bg-emerald-100 text-emerald-900 border-emerald-300 shadow-2xs'
                                  : 'bg-blue-100 text-blue-900 border-blue-300 shadow-2xs'
                                : 'bg-white text-slate-600 border-slate-200 hover:border-slate-300'
                            }`}
                          >
                            {labelText}
                          </button>
                        );
                      })}
                    </div>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${modeMeta.badgeClass}`}>
                      {modeMeta.shortLabel}
                    </span>
                  </div>

                  {/* Type Helper + Optional Cloze Mode */}
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    {typeMeta && (
                      <p className="text-slate-500 flex-1 min-w-[200px]">
                        <span className="font-semibold text-slate-600">Gợi ý:</span> {typeMeta.shortDesc}
                      </p>
                    )}
                    {sec.questionType === 'GROUP_PASSAGE' && (
                      <button
                        data-testid={`aigen-blueprint-cloze-toggle-${sec.id}-btn`}
                        type="button"
                        onClick={() => handleUpdateSection(sec.id, { clozeMode: !sec.clozeMode })}
                        className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition-colors cursor-pointer shrink-0 ${
                          sec.clozeMode
                            ? 'bg-purple-100 text-purple-800 border-purple-300'
                            : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-purple-50'
                        }`}
                        title="Bật chế độ Đục lỗ Cloze (1)..(N) để giữ nguyên thứ tự câu khi trộn mã đề"
                      >
                        {sec.clozeMode ? '✓ Chế độ Đục lỗ Cloze (1)..(N)' : 'Chế độ: Đọc hiểu (Bấm để đổi Đục lỗ Cloze)'}
                      </button>
                    )}
                  </div>

                  {/* Sub-description & Instruction */}
                  <div>
                    <input
                      data-testid={`aigen-blueprint-sec-instruction-${sec.id}-input`}
                      type="text"
                      value={sec.instruction}
                      onChange={(e) => handleUpdateSection(sec.id, { instruction: e.target.value })}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 text-[11px] text-slate-600 placeholder-slate-400 focus:outline-none focus:border-[#008689] bg-slate-50/50"
                      placeholder="Lời dặn thí sinh (ví dụ: Đọc kỹ bài khóa sau và chọn đáp án chính xác...)"
                    />
                  </div>

                  {/* Per-section Bloom Override (Kế thừa tỷ lệ mặc định hoặc tùy chỉnh riêng) */}
                  <div className="pt-2 border-t border-slate-100 space-y-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <span className="text-[11px] font-semibold text-slate-600">
                        Độ khó nhận thức Bloom phần này:
                      </span>
                      <button
                        data-testid={`aigen-blueprint-sec-bloom-toggle-${sec.id}-btn`}
                        type="button"
                        onClick={() => {
                          if (sec.bloomDistribution) {
                            handleUpdateSection(sec.id, { bloomDistribution: undefined });
                          } else {
                            handleUpdateSection(sec.id, {
                              bloomDistribution: { ...activeDefaultRatio },
                            });
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition-colors cursor-pointer ${
                          sec.bloomDistribution
                            ? 'bg-teal-50 text-[#008689] border-teal-300'
                            : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                        }`}
                      >
                        {sec.bloomDistribution
                          ? 'Đang dùng Bloom riêng (Bấm về Mặc định)'
                          : `Đang kế thừa mặc định (${activeDefaultRatio.nhanBiet}/${activeDefaultRatio.thongHieu}/${activeDefaultRatio.vanDung}/${activeDefaultRatio.phanTich}%) — Bấm để chỉnh riêng`}
                      </button>
                    </div>

                    {sec.bloomDistribution && (() => {
                      const sb = sec.bloomDistribution as BloomRatioPct;
                      const secBloomSum =
                        (Number(sb.nhanBiet) || 0) +
                        (Number(sb.thongHieu) || 0) +
                        (Number(sb.vanDung) || 0) +
                        (Number(sb.phanTich) || 0);
                      return (
                        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 items-end bg-teal-50/40 border border-teal-100 rounded-xl p-2.5 text-[11px]">
                          {[
                            { k: 'nhanBiet' as const, label: 'Nhận biết %' },
                            { k: 'thongHieu' as const, label: 'Thông hiểu %' },
                            { k: 'vanDung' as const, label: 'Vận dụng %' },
                            { k: 'phanTich' as const, label: 'Phân tích %' },
                          ].map(({ k, label }) => (
                            <div key={k}>
                              <label className="block text-[10px] font-semibold text-slate-600 mb-0.5">
                                {label}
                              </label>
                              <input
                                data-testid={`aigen-blueprint-sec-bloom-${sec.id}-${k.toLowerCase()}-input`}
                                type="number"
                                min={0}
                                max={100}
                                step={5}
                                value={Number(sb[k] ?? 0)}
                                onChange={(e) => {
                                  const nextVal = Math.max(0, Math.min(100, Number(e.target.value) || 0));
                                  handleUpdateSection(sec.id, {
                                    bloomDistribution: { ...sb, [k]: nextVal },
                                  });
                                }}
                                className="w-full px-2 py-1 rounded-lg border border-slate-300 bg-white text-xs font-mono font-bold text-slate-800 focus:outline-none focus:border-[#008689]"
                              />
                            </div>
                          ))}
                          <div className="flex items-center justify-between sm:justify-end gap-1.5">
                            <span className={`font-mono font-bold ${secBloomSum === 100 ? 'text-emerald-700' : 'text-amber-700'}`}>
                              Tổng: {secBloomSum}%
                            </span>
                          </div>
                        </div>
                      );
                    })()}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Footer Summary */}
        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div>
              <span className="text-slate-500">Tổng số câu: </span>
              <strong className="text-slate-800 text-sm">{totalQuestions} câu</strong>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-slate-500">Tổng điểm: </span>
              <strong className={`text-sm ${isScoreBalanced ? 'text-emerald-700' : 'text-amber-700'}`}>
                {totalScore.toFixed(2)} điểm
              </strong>
              <button
                data-testid="aigen-blueprint-balance-score-btn"
                type="button"
                onClick={handleBalanceToTen}
                className={`px-2.5 py-0.5 rounded-lg border text-[10px] font-bold cursor-pointer transition-colors ${
                  isScoreBalanced
                    ? 'bg-teal-50 hover:bg-teal-100 text-[#008689] border-teal-200'
                    : 'bg-amber-100 hover:bg-amber-200 text-amber-900 border-amber-300'
                }`}
                title="Giữ nguyên các cột điểm bạn vừa chỉnh và tự động chia đều điểm còn lại cho các phần khác tròn thang điểm 10"
              >
                {pinnedScoreSecIds.length > 0 && pinnedScoreSecIds.length < sections.length
                  ? 'Thang điểm 10 (chia đều phần còn lại)'
                  : 'Chia đều thang 10.0đ'}
              </button>
            </div>
            <div>
              <span className="text-slate-500">Phân tách xuất đề: </span>
              <strong className="text-blue-700">TN OMR {omrQuestionCount}c ({omrTotalScore.toFixed(1)}đ)</strong>
              <span className="text-slate-400 mx-1">/</span>
              <strong className="text-amber-700">TL-Giấy {writtenQuestionCount}c ({writtenTotalScore.toFixed(1)}đ)</strong>
            </div>
            <div className="text-[11px] text-slate-600 bg-white px-2.5 py-1 rounded-lg border border-slate-200 font-mono">
              Bloom thực tế toàn đề:{' '}
              <strong className="text-[#008689]">
                {aggregateBloom.percentages.nhanBiet}/{aggregateBloom.percentages.thongHieu}/{aggregateBloom.percentages.vanDung}/{aggregateBloom.percentages.phanTich}%
              </strong>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              data-testid="aigen-blueprint-cancel-btn"
              type="button"
              onClick={onClose}
              className="px-4 py-1.5 rounded-xl border border-slate-300 text-slate-600 hover:bg-slate-100 text-xs font-medium transition-colors cursor-pointer"
            >
              Hủy bỏ
            </button>
            <button
              data-testid="aigen-blueprint-save-btn"
              type="button"
              onClick={handleSave}
              className="px-5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold shadow-xs flex items-center gap-1.5 transition-colors cursor-pointer"
            >
              <Check className="w-4 h-4" />
              <span>Áp dụng cấu trúc này</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ExamBlueprintModal;
