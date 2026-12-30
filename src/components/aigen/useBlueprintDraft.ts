import { useEffect, useState } from 'react';
import {
  BloomRatioPct,
  computeAggregateBlueprintBloom,
  DEFAULT_BLOOM_RATIO_PCT,
  EXAM_PRESETS,
  ExamBlueprint,
  ExamSection,
  ExamStandardMode,
  PartNumberingMode,
  QuestionType,
} from '../../types/examBlueprint';
import {
  getDefaultSectionTitleAndInstruction,
  resolveSectionAnswerMode,
} from '../../utils/examPartitionUtils';

export const ROMAN_NUMERALS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];

export const isAutoDefaultSectionTitle = (title: string): boolean =>
  /^(?:PHẦN|PART)\s+[IVX0-9]+\s*:\s*(?:CÂU HỎI MỚI|CÂU TRẮC NGHIỆM|PHẦN |TRẮC NGHIỆM|CÂU HỎI ĐÚNG|ĐÁNH GIÁ ĐÚNG|ĐÚNG \/ SAI|CÂU HỎI TỔ HỢP|PHÂN TÍCH NHIỀU|CÂU HỎI GHÉP ĐÔI|GHÉP ĐÔI|CÂU HỎI ĐỌC HIỂU|BÀI ĐỌC|ĐỌC ĐIỀN|ĐỌC HIỂU|ĐỤC LỖ|CÂU HỎI TỰ LUẬN|TỰ LUẬN|ĐIỀN KHUYẾT)/i.test(
    (title || '').trim()
  ) ||
  /^(?:PHẦN\s+(?:TRẮC NGHIỆM|ĐÁNH GIÁ|ĐÚNG|PHÂN TÍCH|GHÉP ĐÔI|ĐỌC|ĐỤC LỖ|BÀI ĐỌC|TỰ LUẬN|CÂU TRẮC NGHIỆM))/i.test(
    (title || '').trim()
  );

export function useBlueprintDraft(
  isOpen: boolean,
  blueprint: ExamBlueprint,
  defaultBloomRatio: BloomRatioPct = DEFAULT_BLOOM_RATIO_PCT,
  onSaveBlueprint: (newBlueprint: ExamBlueprint) => void,
  onClose: () => void
) {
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
    if (!isOpen) return;
    const initialSecs = blueprint.sections || [];
    const initialStd = blueprint.examStandard || 'UNIVERSITY_ABCD';
    const initialDur = blueprint.durationMinutes || 60;
    setSections(initialSecs);
    setExamTitle(blueprint.title || 'Đề thi Đa phần Chuẩn hóa');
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
  }, [isOpen, blueprint]);

  const totalQuestions = sections.reduce((sum, s) => sum + (s.totalQuestions || 0), 0);
  const totalScore = sections.reduce((sum, s) => sum + (s.totalQuestions || 0) * (s.scorePerQuestion || 0), 0);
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

  const handleApplyPreset = (presetId: string) => {
    const preset = EXAM_PRESETS.find((p) => p.id === presetId);
    if (!preset) return;
    setSections(preset.sections.map((s, idx) => ({ ...s, id: `sec-${Date.now()}-${idx + 1}`, questions: [] })));
    setExamStandard(preset.examStandard);
    setIncludeOmrDefault(preset.includeOmrDefault !== undefined ? preset.includeOmrDefault : preset.examStandard !== 'GENERAL_PAPER');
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
          const nextMode = nextStd === 'THPT_2025' ? 'OMR_2025' : nextStd === 'GENERAL_PAPER' ? 'WRITTEN' : sec.answerMode || 'WRITTEN';
          const autoText = getDefaultSectionTitleAndInstruction(sec.questionType, nextMode, sec.clozeMode);
          return {
            ...sec,
            answerMode: nextMode,
            ...(isAutoDefaultSectionTitle(sec.title) ? { title: `PHẦN ${roman}: ${autoText.title}`, instruction: autoText.instruction } : {}),
          };
        }
        return sec;
      })
    );
  };

  const handleAddSection = () => {
    const nextOrder = sections.length + 1;
    const roman = ROMAN_NUMERALS[nextOrder - 1] || String(nextOrder);
    const defaultMode = examStandard === 'GENERAL_PAPER' ? 'WRITTEN' : 'MCQ_OMR';
    const defaultType: QuestionType = defaultMode === 'WRITTEN' ? 'SHORT_ANSWER' : 'SINGLE_CHOICE';
    const autoText = getDefaultSectionTitleAndInstruction(defaultType, defaultMode);
    setSections([
      ...sections,
      {
        id: `sec-${Date.now()}-${nextOrder}`,
        order: nextOrder,
        title: `PHẦN ${roman}: ${autoText.title}`,
        instruction: autoText.instruction,
        questionType: defaultType,
        answerMode: defaultMode,
        scorePerQuestion: 0.25,
        totalQuestions: 10,
        questions: [],
      },
    ]);
    setSelectedPresetId(null);
    setInlineError(null);
  };

  const renumberAutoSectionTitles = (list: ExamSection[]): ExamSection[] =>
    list.map((s, i) => {
      const roman = ROMAN_NUMERALS[i] || String(i + 1);
      const nextTitle = isAutoDefaultSectionTitle(s.title)
        ? s.title.replace(/^(PHẦN|PART)\s+[IVX0-9]+(\s*:)/i, `$1 ${roman}$2`)
        : s.title;
      return { ...s, order: i + 1, title: nextTitle };
    });

  const handleRemoveSection = (secId: string) => {
    if (sections.length <= 1) {
      setInlineError('Đề thi phải có ít nhất 1 phần thi.');
      return;
    }
    setInlineError(null);
    setSelectedPresetId(null);
    setSections(renumberAutoSectionTitles(sections.filter((s) => s.id !== secId)));
    setPinnedScoreSecIds((prev) => prev.filter((id) => id !== secId));
  };

  const handleMoveSection = (idx: number, dir: 'up' | 'down') => {
    const targetIdx = dir === 'up' ? idx - 1 : idx + 1;
    if (targetIdx < 0 || targetIdx >= sections.length) return;
    const next = [...sections];
    [next[idx], next[targetIdx]] = [next[targetIdx], next[idx]];
    setSelectedPresetId(null);
    setSections(renumberAutoSectionTitles(next));
  };

  const handleUpdateSection = (secId: string, updates: Partial<ExamSection>) => {
    setSections((prev) => prev.map((s) => (s.id === secId ? { ...s, ...updates } : s)));
  };

  const handleBalanceToTen = () => {
    if (totalQuestions <= 0 || sections.length === 0) return;
    setInlineError(null);
    const validPinnedIds = pinnedScoreSecIds.filter((id) => sections.some((s) => s.id === id));
    const hasPartialPin = validPinnedIds.length > 0 && validPinnedIds.length < sections.length;

    if (hasPartialPin) {
      const pinnedScoreSum = sections.filter((s) => validPinnedIds.includes(s.id)).reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0);
      const remainingQuestions = sections.filter((s) => !validPinnedIds.includes(s.id)).reduce((sum, s) => sum + s.totalQuestions, 0);
      if (pinnedScoreSum >= 10 || remainingQuestions <= 0) {
        setInlineError('Tổng điểm phần đã chỉnh đã đạt hoặc vượt 10.0 điểm. Hãy giảm điểm hoặc bỏ giữ cố định để chia đều.');
        return;
      }
      const evenScore = Math.max(0.01, Number(((10 - pinnedScoreSum) / remainingQuestions).toFixed(4)));
      const nextSecs = sections.map((s) => (validPinnedIds.includes(s.id) ? s : { ...s, scorePerQuestion: evenScore }));
      const diff = Number((10 - nextSecs.reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0)).toFixed(4));
      if (Math.abs(diff) >= 0.0005) {
        const idx = nextSecs.findIndex((s) => !validPinnedIds.includes(s.id) && s.totalQuestions > 0);
        if (idx !== -1) {
          const t = nextSecs[idx];
          nextSecs[idx] = { ...t, scorePerQuestion: Math.max(0.01, Number(((t.totalQuestions * t.scorePerQuestion + diff) / t.totalQuestions).toFixed(4))) };
        }
      }
      setSections(nextSecs);
      return;
    }

    const equalScore = Math.max(0.01, Number((10 / totalQuestions).toFixed(4)));
    const scaled = sections.map((s) => ({ ...s, scorePerQuestion: equalScore }));
    const diff = Number((10 - scaled.reduce((sum, s) => sum + s.totalQuestions * s.scorePerQuestion, 0)).toFixed(4));
    if (Math.abs(diff) >= 0.0005) {
      let targetIdx = scaled.findIndex((s) => s.totalQuestions === 1);
      if (targetIdx === -1) {
        const validIndices = scaled.map((s, i) => (s.totalQuestions > 0 ? i : -1)).filter((i) => i >= 0);
        if (validIndices.length > 0) {
          targetIdx = validIndices.reduce((m, i) => (scaled[i].totalQuestions < scaled[m].totalQuestions ? i : m), validIndices[0]);
        }
      }
      if (targetIdx !== -1 && scaled[targetIdx].totalQuestions > 0) {
        const t = scaled[targetIdx];
        scaled[targetIdx] = { ...t, scorePerQuestion: Math.max(0.01, Number(((t.totalQuestions * t.scorePerQuestion + diff) / t.totalQuestions).toFixed(4))) };
      }
    }
    setSections(scaled);
  };

  const handleSave = () => {
    if (sections.length === 0 || totalQuestions <= 0) {
      setInlineError('Đề thi phải có ít nhất 1 phần và tổng số câu lớn hơn 0.');
      return;
    }
    const parsedDur = Number(durationInput);
    const finalDur = Number.isFinite(parsedDur) && parsedDur >= 1 ? Math.min(360, Math.round(parsedDur)) : Math.max(1, Math.min(360, Number(duration) || 60));
    onSaveBlueprint({
      ...blueprint,
      title: examTitle,
      durationMinutes: finalDur,
      totalScore: Number(totalScore.toFixed(2)),
      isCustom: true,
      examStandard,
      partNumberingMode,
      includeOmrDefault,
      sections: sections.map((sec) => ({ ...sec, answerMode: resolveSectionAnswerMode(sec, examStandard) })),
    });
    onClose();
  };

  return {
    sections, examTitle, setExamTitle, duration, setDuration, durationInput, setDurationInput,
    examStandard, partNumberingMode, setPartNumberingMode, inlineError,
    selectedPresetId, setSelectedPresetId, pinnedScoreSecIds, setPinnedScoreSecIds,
    totalQuestions, totalScore, isScoreBalanced, activeDefaultRatio, aggregateBloom,
    omrQuestionCount, writtenQuestionCount, omrTotalScore, writtenTotalScore,
    handleApplyPreset, handleChangeExamStandard, handleAddSection, handleRemoveSection,
    handleMoveSection, handleUpdateSection, handleBalanceToTen, handleSave,
  };
}
