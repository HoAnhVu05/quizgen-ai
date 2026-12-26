import React, { useMemo, useState } from 'react';
import { Question, QuestionType } from '../../types';
import { AnswerMode, ExamStandardMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import {
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import {
  convertQuestionType,
  createBlankQuestion,
  getAvailableAnswerModesForType,
} from '../../utils/questionConversionUtils';

function getDefaultSectionTitle(q: Question, std: ExamStandardMode): string {
  const mode = resolveQuestionAnswerMode(q, std);
  if (q.questionType === 'ESSAY') return 'PHẦN TỰ LUẬN';
  if (q.questionType === 'TRUE_FALSE_GROUP') return 'PHẦN TRẮC NGHIỆM ĐÚNG/SAI';
  if (q.questionType === 'SHORT_ANSWER') return mode === 'OMR_2025' ? 'PHẦN TRẢ LỜI NGẮN (OMR)' : 'PHẦN TRẢ LỜI NGẮN';
  if (q.questionType === 'MATCHING') return 'PHẦN GHÉP ĐÔI';
  if (q.questionType === 'GROUP_PASSAGE') return 'PHẦN ĐỌC HIỂU';
  return 'PHẦN TRẮC NGHIỆM KHÁCH QUAN';
}

export interface SectionGroup {
  key: string;
  title: string;
  questions: Question[];
}

export function distribute10Points<T extends { points?: number }>(items: T[]): T[] {
  if (!Array.isArray(items) || items.length === 0) return [];
  if (items.length === 1) return [{ ...items[0], points: 10 }];
  const base = Math.round((10 / items.length) * 100) / 100;
  const last = Math.round((10 - base * (items.length - 1)) * 100) / 100;
  return items.map((q, idx) => ({
    ...q,
    points: idx === items.length - 1 ? last : base,
  }));
}

export function getSectionGroupKey(q: Question): string {
  const t = (q.sectionTitle || '').trim();
  if (t) return t;
  return `__AUTO_${q.questionType || 'SINGLE_CHOICE'}`;
}

export function computeExamPointsSummary(questions: Question[]): {
  totalPoints: number;
  hasExplicitPoints: boolean;
} {
  let sum = 0;
  let explicit = false;
  for (const q of questions) {
    if (typeof q.points === 'number' && Number.isFinite(q.points) && q.points > 0) {
      sum += q.points;
      explicit = true;
    }
  }
  return {
    totalPoints: Math.round(sum * 100) / 100,
    hasExplicitPoints: explicit,
  };
}

interface UseSectionStructureDraftParams {
  isOpen: boolean;
  questions: Question[];
  examStandard: ExamStandardMode;
  paperConfig: CustomExamPaperConfig;
  subjectName?: string;
  initialFocusSectionKey?: string | null;
  onApplyQuestions: (updated: Question[], toastMsg?: string) => void;
  onExamStandardChange: (std: ExamStandardMode) => void;
  onPaperConfigChange: (cfg: CustomExamPaperConfig) => void;
  onClose: () => void;
}

export function useSectionStructureDraft({
  isOpen,
  questions,
  examStandard,
  paperConfig,
  subjectName,
  initialFocusSectionKey,
  onApplyQuestions,
  onExamStandardChange,
  onPaperConfigChange,
  onClose,
}: UseSectionStructureDraftParams) {
  const [activeTab, setActiveTab] = useState<'sections' | 'layout'>('sections');
  const [draftQuestions, setDraftQuestions] = useState<Question[]>(questions);
  const [draftExamStandard, setDraftExamStandard] = useState<ExamStandardMode>(examStandard);
  const [draftPaperConfig, setDraftPaperConfig] = useState<CustomExamPaperConfig>(paperConfig);
  const [editingSecTitleKey, setEditingSecTitleKey] = useState<string | null>(null);
  const [draftSecTitle, setDraftSecTitle] = useState('');
  const [batchTypeMap, setBatchTypeMap] = useState<Record<string, QuestionType>>({});
  const [batchModeMap, setBatchModeMap] = useState<Record<string, AnswerMode>>({});
  const [batchPtsMap, setBatchPtsMap] = useState<Record<string, string>>({});
  const [batchLinesMap, setBatchLinesMap] = useState<Record<string, string>>({});
  const [expandedSecKey, setExpandedSecKey] = useState<string | null>(initialFocusSectionKey || null);
  const [newSectionName, setNewSectionName] = useState('');
  const [newSectionType, setNewSectionType] = useState<QuestionType>('ESSAY');
  const [dragSecIdx, setDragSecIdx] = useState<number | null>(null);
  const [dragOverSecIdx, setDragOverSecIdx] = useState<number | null>(null);
  const [dragQuestionId, setDragQuestionId] = useState<string | null>(null);
  const [dragOverQuestionId, setDragOverQuestionId] = useState<string | null>(null);
  const [focusedSectionKey, setFocusedSectionKey] = useState<string | null>(initialFocusSectionKey || null);

  React.useEffect(() => {
    if (isOpen) {
      setDraftQuestions(questions);
      setDraftExamStandard(examStandard);
      setDraftPaperConfig(paperConfig);
      setEditingSecTitleKey(null);
      setBatchTypeMap({});
      setBatchModeMap({});
      setBatchPtsMap({});
      setBatchLinesMap({});
      setFocusedSectionKey(initialFocusSectionKey || null);
      setExpandedSecKey(initialFocusSectionKey || null);
      setActiveTab('sections');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, initialFocusSectionKey]);

  const sections = useMemo<SectionGroup[]>(() => {
    const groups: SectionGroup[] = [];
    const map = new Map<string, SectionGroup>();
    for (const q of draftQuestions) {
      const k = getSectionGroupKey(q);
      const existing = map.get(k);
      if (existing) {
        existing.questions.push(q);
      } else {
        const g: SectionGroup = {
          key: k,
          title: (q.sectionTitle || '').trim() || getDefaultSectionTitle(q, draftExamStandard),
          questions: [q],
        };
        map.set(k, g);
        groups.push(g);
      }
    }
    return groups;
  }, [draftQuestions, draftExamStandard]);

  const pointsSummary = useMemo(() => computeExamPointsSummary(draftQuestions), [draftQuestions]);
  const focusedSectionObj = useMemo(
    () => (focusedSectionKey ? sections.find((s) => s.key === focusedSectionKey) || null : null),
    [sections, focusedSectionKey]
  );
  const visibleSections = focusedSectionObj ? [focusedSectionObj] : sections;
  const isSingleSectionMode = Boolean(focusedSectionObj);

  const handleSaveAndClose = () => {
    if (draftExamStandard !== examStandard) onExamStandardChange(draftExamStandard);
    onPaperConfigChange(draftPaperConfig);
    onApplyQuestions(draftQuestions, 'Đã lưu cấu trúc phần, điểm số và khung đề thi.');
    onClose();
  };

  const commitRenamedSection = (sec: SectionGroup, nextTitle: string) => {
    const clean = nextTitle.trim();
    if (!clean) {
      setEditingSecTitleKey(null);
      return;
    }
    setDraftQuestions((prev) =>
      prev.map((q) => (getSectionGroupKey(q) === sec.key ? { ...q, sectionTitle: clean } : q))
    );
    setEditingSecTitleKey(null);
    setExpandedSecKey(clean);
    if (focusedSectionKey === sec.key) setFocusedSectionKey(clean);
  };

  const reorderSectionTo = (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0 || fromIdx >= sections.length || toIdx >= sections.length) return;
    const reordered = [...sections];
    const [moved] = reordered.splice(fromIdx, 1);
    reordered.splice(toIdx, 0, moved);
    const nextQuestions: Question[] = [];
    reordered.forEach((sec, idx) => {
      sec.questions.forEach((q) => {
        nextQuestions.push({
          ...q,
          sectionOrder: idx + 1,
          sectionTitle: q.sectionTitle?.trim() ? q.sectionTitle : sec.title,
        });
      });
    });
    if (!draftPaperConfig.customSectionOrder) {
      setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: true }));
    }
    setDraftQuestions(nextQuestions);
  };

  const handleMoveSection = (secIndex: number, dir: -1 | 1) => reorderSectionTo(secIndex, secIndex + dir);

  const applySectionTypeAndMode = (sec: SectionGroup, targetType: QuestionType, chosenMode: AnswerMode) => {
    const allowed = getAvailableAnswerModesForType(targetType);
    const resolvedMode = chosenMode && allowed.includes(chosenMode) ? chosenMode : allowed[0];
    setDraftQuestions((prev) =>
      prev.map((q) => {
        if (getSectionGroupKey(q) !== sec.key) return q;
        const converted = convertQuestionType(q, targetType, resolvedMode);
        return { ...converted, sectionTitle: q.sectionTitle?.trim() ? q.sectionTitle : sec.title };
      })
    );
  };

  const applySectionPoints = (sec: SectionGroup, rawVal: string) => {
    const pts = Number.parseFloat(rawVal);
    if (!Number.isFinite(pts) || pts < 0) return;
    setDraftQuestions((prev) =>
      prev.map((q) => (getSectionGroupKey(q) === sec.key ? { ...q, points: Math.round(pts * 100) / 100 } : q))
    );
    if (pts > 0 && !draftPaperConfig.showPoints) {
      setDraftPaperConfig((prev) => ({ ...prev, showPoints: true }));
    }
  };

  const applySectionLines = (sec: SectionGroup, rawVal: string) => {
    const lines = Number.parseInt(rawVal, 10);
    if (!Number.isFinite(lines) || lines < 0 || lines > 500) return;
    setDraftQuestions((prev) =>
      prev.map((q) => (getSectionGroupKey(q) === sec.key ? { ...q, answerLines: lines } : q))
    );
  };

  const handleMoveQuestionInside = (qId: string, dir: -1 | 1) => {
    const idx = draftQuestions.findIndex((q) => q.id === qId);
    const targetIdx = idx + dir;
    if (idx < 0 || targetIdx < 0 || targetIdx >= draftQuestions.length) return;
    const next = [...draftQuestions];
    const [moved] = next.splice(idx, 1);
    next.splice(targetIdx, 0, moved);
    if (!draftPaperConfig.customSectionOrder) {
      setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: true }));
    }
    setDraftQuestions(next);
  };

  const handleDropQuestion = (fromId: string, toId: string) => {
    if (!fromId || !toId || fromId === toId) return;
    const fromIdx = draftQuestions.findIndex((q) => q.id === fromId);
    const toIdx = draftQuestions.findIndex((q) => q.id === toId);
    if (fromIdx < 0 || toIdx < 0) return;
    const next = [...draftQuestions];
    const [moved] = next.splice(fromIdx, 1);
    const targetQ = draftQuestions[toIdx];
    const updatedMoved: Question = {
      ...moved,
      sectionId: targetQ.sectionId,
      sectionTitle: targetQ.sectionTitle,
      sectionOrder: targetQ.sectionOrder,
    };
    const insertIdx = next.findIndex((q) => q.id === toId);
    next.splice(fromIdx < toIdx ? insertIdx + 1 : insertIdx, 0, updatedMoved);
    if (!draftPaperConfig.customSectionOrder) {
      setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: true }));
    }
    setDraftQuestions(next);
  };

  const handleAddQuestionToSection = (sec: SectionGroup) => {
    const firstQ = sec.questions[0];
    const qType = (firstQ?.questionType as QuestionType) || 'SINGLE_CHOICE';
    const aMode = resolveQuestionAnswerMode(firstQ || {}, draftExamStandard);
    const created = createBlankQuestion({
      sectionId: firstQ?.sectionId,
      sectionTitle: sec.title,
      sectionOrder: firstQ?.sectionOrder,
      questionType: qType,
      answerMode: aMode,
      subjectName,
      points: firstQ?.points,
    });
    const lastSecIdx = draftQuestions.reduce((acc, q, i) => (getSectionGroupKey(q) === sec.key ? i : acc), -1);
    const next = [...draftQuestions];
    next.splice(lastSecIdx >= 0 ? lastSecIdx + 1 : next.length, 0, created);
    setDraftQuestions(next);
  };

  const handleAddNewSection = () => {
    const title = newSectionName.trim() || `PHẦN ${sections.length + 1}: NỘI DUNG BỔ SUNG`;
    const created = createBlankQuestion({
      sectionId: `sec-custom-${Date.now()}`,
      sectionTitle: title,
      sectionOrder: sections.length + 1,
      questionType: newSectionType,
      subjectName,
    });
    if (!draftPaperConfig.customSectionOrder) {
      setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: true }));
    }
    setDraftQuestions((prev) => [...prev, created]);
    setNewSectionName('');
    setExpandedSecKey(title);
  };

  const handleDeleteSection = (sec: SectionGroup) => {
    const next = draftQuestions.filter((q) => getSectionGroupKey(q) !== sec.key);
    if (next.length === 0) return;
    setDraftQuestions(next);
  };

  const handleDistribute10Points = () => {
    if (draftQuestions.length === 0) return;
    setDraftPaperConfig((prev) => ({ ...prev, showPoints: true }));
    setDraftQuestions(distribute10Points(draftQuestions));
  };

  return {
    activeTab, setActiveTab,
    draftQuestions, draftExamStandard, setDraftExamStandard,
    draftPaperConfig, setDraftPaperConfig,
    editingSecTitleKey, setEditingSecTitleKey,
    draftSecTitle, setDraftSecTitle,
    batchTypeMap, setBatchTypeMap,
    batchModeMap, setBatchModeMap,
    batchPtsMap, setBatchPtsMap,
    batchLinesMap, setBatchLinesMap,
    expandedSecKey, setExpandedSecKey,
    newSectionName, setNewSectionName,
    newSectionType, setNewSectionType,
    dragSecIdx, setDragSecIdx,
    dragOverSecIdx, setDragOverSecIdx,
    dragQuestionId, setDragQuestionId,
    dragOverQuestionId, setDragOverQuestionId,
    focusedSectionKey, setFocusedSectionKey,
    sections, pointsSummary, focusedSectionObj, visibleSections, isSingleSectionMode,
    handleSaveAndClose, commitRenamedSection, reorderSectionTo, handleMoveSection,
    applySectionTypeAndMode, applySectionPoints, applySectionLines,
    handleMoveQuestionInside, handleDropQuestion, handleAddQuestionToSection,
    handleAddNewSection, handleDeleteSection, handleDistribute10Points,
  };
}
