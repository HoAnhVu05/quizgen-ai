import React, { useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  Check,
  FileText,
  GripVertical,
  Layers,
  Plus,
  Shuffle,
  Sliders,
  Trash2,
  X,
} from 'lucide-react';
import { Question } from '../../types';
import { AnswerMode, ExamStandardMode, QuestionType } from '../../types/examBlueprint';
import {
  CustomExamPaperConfig,
  ShuffleMode,
} from '../../types/examPaperConfig';
import { resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import {
  computeExamPointsSummary,
  convertQuestionType,
  createBlankQuestion,
  getAvailableAnswerModesForType,
  getAnswerModeShortLabel,
  isValidOmr2025NumericAnswer,
  QUESTION_TYPE_OPTIONS,
} from '../../utils/questionConversionUtils';

export interface SectionStructureModalProps {
  isOpen: boolean;
  onClose: () => void;
  questions: Question[];
  onApplyQuestions: (updated: Question[], toastMsg?: string) => void;
  examStandard: ExamStandardMode;
  onExamStandardChange: (std: ExamStandardMode) => void;
  paperConfig: CustomExamPaperConfig;
  onPaperConfigChange: (next: CustomExamPaperConfig) => void;
  subjectName: string;
  initialFocusSectionKey?: string | null;
}

interface SectionGroup {
  key: string;
  title: string;
  questions: Question[];
}

function getSectionGroupKey(q: Question): string {
  const t = (q.sectionTitle || '').trim();
  return t || '__EMPTY_SECTION__';
}

function getDefaultSectionTitle(q: Question, examStandard: ExamStandardMode): string {
  const mode = resolveQuestionAnswerMode(q, examStandard);
  if (mode === 'WRITTEN') return 'CÂU HỎI TỰ LUẬN & LÀM TRÊN GIẤY';
  if (mode === 'OMR_2025') return 'CÂU HỎI CHUẨN BỘ GD&ĐT 2025';
  return 'CÂU HỎI TRẮC NGHIỆM KHÁCH QUAN';
}

export const SectionStructureModal: React.FC<SectionStructureModalProps> = ({
  isOpen,
  onClose,
  questions,
  onApplyQuestions,
  examStandard,
  onExamStandardChange,
  paperConfig,
  onPaperConfigChange,
  subjectName,
  initialFocusSectionKey,
}) => {
  const [activeTab, setActiveTab] = useState<'sections' | 'layout'>('sections');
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
  const modalBodyRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    if (isOpen) {
      setFocusedSectionKey(initialFocusSectionKey || null);
      setExpandedSecKey(initialFocusSectionKey || null);
      setActiveTab('sections');
    }
  }, [isOpen, initialFocusSectionKey]);

  const handleContainerDragOverAutoScroll = (e: React.DragEvent<HTMLDivElement>) => {
    if (dragSecIdx === null && !dragQuestionId) return;
    const box = modalBodyRef.current;
    if (!box) return;
    const rect = box.getBoundingClientRect();
    const edgeZone = 85;
    if (e.clientY - rect.top < edgeZone) {
      box.scrollTop = Math.max(0, box.scrollTop - 22);
    } else if (rect.bottom - e.clientY < edgeZone) {
      box.scrollTop = Math.min(box.scrollHeight, box.scrollTop + 22);
    }
  };

  const sections = useMemo<SectionGroup[]>(() => {
    const groups: SectionGroup[] = [];
    const map = new Map<string, SectionGroup>();
    for (const q of questions) {
      const k = getSectionGroupKey(q);
      const existing = map.get(k);
      if (existing) {
        existing.questions.push(q);
      } else {
        const g: SectionGroup = {
          key: k,
          title: (q.sectionTitle || '').trim() || getDefaultSectionTitle(q, examStandard),
          questions: [q],
        };
        map.set(k, g);
        groups.push(g);
      }
    }
    return groups;
  }, [questions, examStandard]);

  const pointsSummary = useMemo(() => computeExamPointsSummary(questions), [questions]);
  const focusedSectionObj = useMemo(
    () => (focusedSectionKey ? sections.find((s) => s.key === focusedSectionKey) || null : null),
    [sections, focusedSectionKey]
  );
  const visibleSections = focusedSectionObj ? [focusedSectionObj] : sections;
  const isSingleSectionMode = Boolean(focusedSectionObj);

  if (!isOpen) return null;

  const commitRenamedSection = (sec: SectionGroup, nextTitle: string) => {
    const clean = nextTitle.trim();
    if (!clean) {
      setEditingSecTitleKey(null);
      return;
    }
    const updated = questions.map((q) =>
      getSectionGroupKey(q) === sec.key ? { ...q, sectionTitle: clean } : q
    );
    onApplyQuestions(updated, `Đã đổi tên phần thành "${clean}".`);
    setEditingSecTitleKey(null);
    setExpandedSecKey(clean);
    if (focusedSectionKey === sec.key) {
      setFocusedSectionKey(clean);
    }
  };

  const reorderSectionTo = (fromIdx: number, toIdx: number) => {
    if (fromIdx === toIdx || fromIdx < 0 || toIdx < 0 || fromIdx >= sections.length || toIdx >= sections.length) {
      return;
    }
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
    if (!paperConfig.customSectionOrder) {
      onPaperConfigChange({ ...paperConfig, customSectionOrder: true });
    }
    onApplyQuestions(nextQuestions, `Đã di chuyển "${moved.title}" (tự động bật thứ tự phần tùy chỉnh).`);
  };

  const handleMoveSection = (secIndex: number, dir: -1 | 1) => {
    reorderSectionTo(secIndex, secIndex + dir);
  };

  const handleBatchConvertSection = (sec: SectionGroup) => {
    const firstQ = sec.questions[0];
    const targetType = batchTypeMap[sec.key] || (firstQ?.questionType as QuestionType) || 'SINGLE_CHOICE';
    const allowed = getAvailableAnswerModesForType(targetType);
    const chosenMode = batchModeMap[sec.key];
    const resolvedMode = chosenMode && allowed.includes(chosenMode) ? chosenMode : allowed[0];

    const updated = questions.map((q) => {
      if (getSectionGroupKey(q) !== sec.key) return q;
      const converted = convertQuestionType(q, targetType, resolvedMode);
      return {
        ...converted,
        sectionTitle: q.sectionTitle?.trim() ? q.sectionTitle : sec.title,
      };
    });
    onApplyQuestions(
      updated,
      `Đã chuyển toàn bộ ${sec.questions.length} câu trong "${sec.title}" sang dạng ${
        QUESTION_TYPE_OPTIONS.find((o) => o.value === targetType)?.shortLabel || targetType
      }.`
    );
  };

  const handleBatchPointsSection = (sec: SectionGroup) => {
    const uniquePts = Array.from(
      new Set(
        sec.questions
          .map((q) => (q.points !== undefined && Number(q.points) > 0 ? Number(q.points) : null))
          .filter((v): v is number => v !== null)
      )
    );
    const fallbackPts = uniquePts.length === 1 ? String(uniquePts[0]) : '';
    const raw = batchPtsMap[sec.key] ?? fallbackPts;
    const pts = Number.parseFloat(raw);
    if (!Number.isFinite(pts) || pts < 0) return;
    const updated = questions.map((q) =>
      getSectionGroupKey(q) === sec.key ? { ...q, points: Math.round(pts * 100) / 100 } : q
    );
    if (!paperConfig.showPoints) {
      onPaperConfigChange({ ...paperConfig, showPoints: true });
    }
    onApplyQuestions(updated, `Đã gán ${pts} điểm cho từng câu trong "${sec.title}".`);
  };

  const handleBatchLinesSection = (sec: SectionGroup) => {
    const firstLines = sec.questions[0]?.answerLines;
    const fallbackLines = firstLines !== undefined ? String(firstLines) : '3';
    const raw = batchLinesMap[sec.key] ?? fallbackLines;
    const lines = Number.parseInt(raw, 10);
    if (!Number.isFinite(lines) || lines < 0 || lines > 500) return;
    const updated = questions.map((q) =>
      getSectionGroupKey(q) === sec.key ? { ...q, answerLines: lines } : q
    );
    onApplyQuestions(updated, `Đã đặt ${lines} dòng chấm trả lời cho "${sec.title}".`);
  };

  const handleMoveQuestionInside = (qId: string, dir: -1 | 1) => {
    const idx = questions.findIndex((q) => q.id === qId);
    const targetIdx = idx + dir;
    if (idx < 0 || targetIdx < 0 || targetIdx >= questions.length) return;
    const next = [...questions];
    const [moved] = next.splice(idx, 1);
    next.splice(targetIdx, 0, moved);
    if (!paperConfig.customSectionOrder) {
      onPaperConfigChange({ ...paperConfig, customSectionOrder: true });
    }
    onApplyQuestions(next, 'Đã cập nhật thứ tự câu hỏi.');
  };

  const handleDropQuestion = (fromId: string, toId: string) => {
    if (!fromId || !toId || fromId === toId) return;
    const fromIdx = questions.findIndex((q) => q.id === fromId);
    const toIdx = questions.findIndex((q) => q.id === toId);
    if (fromIdx < 0 || toIdx < 0) return;
    const next = [...questions];
    const [moved] = next.splice(fromIdx, 1);
    const targetQ = questions[toIdx];
    const updatedMoved: Question = {
      ...moved,
      sectionTitle: targetQ.sectionTitle,
      sectionOrder: targetQ.sectionOrder,
    };
    const insertIdx = next.findIndex((q) => q.id === toId);
    next.splice(fromIdx < toIdx ? insertIdx + 1 : insertIdx, 0, updatedMoved);
    if (!paperConfig.customSectionOrder) {
      onPaperConfigChange({ ...paperConfig, customSectionOrder: true });
    }
    onApplyQuestions(next, 'Đã kéo thả sắp xếp lại vị trí câu hỏi.');
  };

  const handleAddQuestionToSection = (sec: SectionGroup) => {
    const firstQ = sec.questions[0];
    const qType = (firstQ?.questionType as QuestionType) || 'SINGLE_CHOICE';
    const aMode = resolveQuestionAnswerMode(firstQ || {}, examStandard);
    const created = createBlankQuestion({
      sectionId: firstQ?.sectionId,
      sectionTitle: sec.title,
      sectionOrder: firstQ?.sectionOrder,
      questionType: qType,
      answerMode: aMode,
      subjectName,
      points: firstQ?.points,
    });
    const lastSecIdx = questions.reduce((acc, q, i) => (getSectionGroupKey(q) === sec.key ? i : acc), -1);
    const next = [...questions];
    next.splice(lastSecIdx >= 0 ? lastSecIdx + 1 : next.length, 0, created);
    onApplyQuestions(next, `Đã thêm 1 câu hỏi mới vào "${sec.title}".`);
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
    if (!paperConfig.customSectionOrder) {
      onPaperConfigChange({ ...paperConfig, customSectionOrder: true });
    }
    onApplyQuestions([...questions, created], `Đã tạo phần mới "${title}" kèm 1 câu hỏi mẫu.`);
    setNewSectionName('');
    setExpandedSecKey(title);
  };

  const handleDeleteSection = (sec: SectionGroup) => {
    const next = questions.filter((q) => getSectionGroupKey(q) !== sec.key);
    if (next.length === 0) return;
    onApplyQuestions(next, `Đã xóa phần "${sec.title}" (${sec.questions.length} câu).`);
  };

  const handleDistribute10Points = () => {
    if (questions.length === 0) return;
    const perQ = Math.round((10 / questions.length) * 100) / 100;
    const updated = questions.map((q) => ({ ...q, points: perQ }));
    onPaperConfigChange({ ...paperConfig, showPoints: true });
    onApplyQuestions(updated, `Đã chia đều ${perQ} điểm/câu (Tổng ~10 điểm) và bật hiển thị điểm.`);
  };

  return (
    <div
      data-testid="qbank-structure-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-slate-900/60 backdrop-blur-xs"
    >
      <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl max-h-[90vh] flex flex-col overflow-hidden">
        {/* Modal Header */}
        <div className="px-5 py-4 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-teal-100 text-[#008689] flex items-center justify-center">
              <Sliders className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-bold text-slate-900">
                {isSingleSectionMode
                  ? `Tinh chỉnh Phần: ${focusedSectionObj?.title}`
                  : 'Quản lý Cấu trúc Toàn đề, Thứ tự Phần & Khung Đề'}
              </h3>
              <p className="text-[11px] text-slate-500">
                {isSingleSectionMode
                  ? 'Chỉ tập trung sửa các câu bên trong phần này (đổi tên, đổi dạng, gán điểm, đặt dòng, kéo thả thứ tự câu)'
                  : 'Kéo thả sắp xếp thứ tự các Phần trên toàn đề, thêm phần mới, chỉnh khung Header/Footer & trộn mã'}
              </p>
            </div>
          </div>
          <button
            data-testid="qbank-structure-close-x-btn"
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-200 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 2 Tabs or Single-Section Focus Banner */}
        <div className="px-5 pt-3 pb-2 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2">
          {isSingleSectionMode ? (
            <div className="flex items-center gap-2">
              <span className="px-2.5 py-1 rounded-lg bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold">
                Chế độ Chỉnh riêng Phần ({focusedSectionObj?.questions.length} câu)
              </span>
              <button
                data-testid="qbank-struct-show-all-sections-btn"
                type="button"
                onClick={() => setFocusedSectionKey(null)}
                className="text-xs font-semibold text-slate-600 hover:text-[#008689] hover:underline cursor-pointer"
              >
                ← Mở Cấu trúc Toàn đề ({sections.length} phần)
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-xl">
              <button
                data-testid="qbank-structure-tab-sections-btn"
                type="button"
                onClick={() => setActiveTab('sections')}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                  activeTab === 'sections' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
                }`}
              >
                <Layers className="w-3.5 h-3.5" />
                <span>Các Phần &amp; Câu hỏi ({sections.length} phần • {questions.length} câu)</span>
              </button>
              <button
                data-testid="qbank-structure-tab-layout-btn"
                type="button"
                onClick={() => setActiveTab('layout')}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                  activeTab === 'layout' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
                }`}
              >
                <FileText className="w-3.5 h-3.5" />
                <span>Khung Đề, Trộn Mã &amp; Điểm</span>
              </button>
            </div>
          )}
          {pointsSummary.hasExplicitPoints && (
            <span className="text-xs font-bold px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200">
              Tổng điểm hiện tại: {pointsSummary.totalPoints} điểm
            </span>
          )}
        </div>

        {/* Body */}
        <div
          ref={modalBodyRef}
          onDragOver={handleContainerDragOverAutoScroll}
          className="p-5 overflow-y-auto flex-1 space-y-4"
        >
          {activeTab === 'sections' ? (
            <>
              <div className="space-y-3">
                {visibleSections.map((sec) => {
                  const sIdx = Math.max(0, sections.findIndex((item) => item.key === sec.key));
                  const firstQ = sec.questions[0];
                  const selectedType = batchTypeMap[sec.key] || (firstQ?.questionType as QuestionType) || 'SINGLE_CHOICE';
                  const allowedModes = getAvailableAnswerModesForType(selectedType);
                  const selectedMode =
                    batchModeMap[sec.key] && allowedModes.includes(batchModeMap[sec.key])
                      ? batchModeMap[sec.key]
                      : resolveQuestionAnswerMode(firstQ || {}, examStandard);
                  const isExpanded = isSingleSectionMode || expandedSecKey === sec.key;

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
                    sec.questions.some((q) => resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN');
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
                      key={sec.key}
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
                      onDragLeave={() => {
                        if (dragOverSecIdx === sIdx) setDragOverSecIdx(null);
                      }}
                      onDrop={(e) => {
                        if (dragSecIdx === null) return;
                        e.preventDefault();
                        const from = dragSecIdx;
                        setDragSecIdx(null);
                        setDragOverSecIdx(null);
                        if (from !== sIdx) reorderSectionTo(from, sIdx);
                      }}
                      onDragEnd={() => {
                        setDragSecIdx(null);
                        setDragOverSecIdx(null);
                      }}
                      className={`rounded-xl border p-3.5 space-y-3 transition-all ${
                        dragOverSecIdx === sIdx
                          ? 'border-[#008689] ring-2 ring-teal-200 bg-teal-50/50'
                          : dragSecIdx === sIdx
                          ? 'opacity-60 border-teal-400 bg-slate-50/60'
                          : 'border-slate-200 bg-slate-50/60'
                      }`}
                    >
                      {/* Section Top Row: Grip + Title + Move Up/Down + Delete */}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 flex-1 min-w-[200px]">
                          {!isSingleSectionMode && (
                            <span
                              className="p-1 text-slate-400 hover:text-[#008689] cursor-grab active:cursor-grabbing shrink-0"
                              title="Kéo thả để đổi vị trí Phần"
                            >
                              <GripVertical className="w-4 h-4" />
                            </span>
                          )}
                          <span className="px-2 py-0.5 rounded bg-slate-800 text-white text-[10px] font-bold shrink-0">
                            Phần {sIdx + 1}
                          </span>
                          {editingSecTitleKey === sec.key ? (
                            <div className="flex items-center gap-1.5 flex-1">
                              <input
                                data-testid={`qbank-struct-sec-title-input-${sIdx}`}
                                type="text"
                                value={draftSecTitle}
                                onChange={(e) => setDraftSecTitle(e.target.value)}
                                className="flex-1 px-2.5 py-1 text-xs font-bold border border-teal-400 rounded-lg bg-white"
                              />
                              <button
                                data-testid={`qbank-struct-sec-title-save-${sIdx}-btn`}
                                type="button"
                                onClick={() => commitRenamedSection(sec, draftSecTitle)}
                                className="px-2.5 py-1 rounded-lg bg-[#008689] text-white text-xs font-bold cursor-pointer"
                              >
                                <Check className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          ) : (
                            <button
                              data-testid={`qbank-struct-sec-rename-${sIdx}-btn`}
                              type="button"
                              onClick={() => {
                                setEditingSecTitleKey(sec.key);
                                setDraftSecTitle(sec.title);
                              }}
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
                                className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                                title="Di chuyển Phần này lên trên"
                              >
                                <ArrowUp className="w-3.5 h-3.5" />
                              </button>
                              <button
                                data-testid={`qbank-struct-sec-down-${sIdx}-btn`}
                                type="button"
                                disabled={sIdx === sections.length - 1}
                                onClick={() => handleMoveSection(sIdx, 1)}
                                className="p-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer"
                                title="Di chuyển Phần này xuống dưới"
                              >
                                <ArrowDown className="w-3.5 h-3.5" />
                              </button>
                            </>
                          )}
                          <button
                            data-testid={`qbank-struct-sec-addq-${sIdx}-btn`}
                            type="button"
                            onClick={() => handleAddQuestionToSection(sec)}
                            className="px-2.5 py-1 rounded-lg border border-teal-200 bg-teal-50 text-[#008689] text-[11px] font-bold flex items-center gap-1 hover:bg-teal-100 cursor-pointer"
                            title="Thêm 1 câu hỏi mới vào Phần này"
                          >
                            <Plus className="w-3 h-3" /> Câu
                          </button>
                          {!isSingleSectionMode && sections.length > 1 && (
                            <button
                              data-testid={`qbank-struct-sec-del-${sIdx}-btn`}
                              type="button"
                              onClick={() => handleDeleteSection(sec)}
                              className="p-1.5 rounded-lg border border-rose-200 bg-rose-50 text-rose-600 hover:bg-rose-100 cursor-pointer"
                              title="Xóa toàn bộ Phần này"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Batch Controls: Convert Type + Mode + Points */}
                      <div className="grid grid-cols-1 md:grid-cols-12 gap-2 pt-2 border-t border-slate-200/80 items-end text-[11px]">
                        <div className="md:col-span-4 space-y-1">
                          <label className="font-bold text-slate-600 block">Đổi dạng cả Phần ({sec.questions.length} câu):</label>
                          <select
                            data-testid={`qbank-struct-sec-type-${sIdx}-select`}
                            value={selectedType}
                            onChange={(e) => {
                              const nextType = e.target.value as QuestionType;
                              setBatchTypeMap((prev) => ({ ...prev, [sec.key]: nextType }));
                              const nextAllowed = getAvailableAnswerModesForType(nextType);
                              setBatchModeMap((prev) => ({ ...prev, [sec.key]: nextAllowed[0] }));
                            }}
                            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                          >
                            {QUESTION_TYPE_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                          </select>
                        </div>

                        <div className="md:col-span-3 space-y-1">
                          <label className="font-bold text-slate-600 block">Hình thức trả lời:</label>
                          <select
                            data-testid={`qbank-struct-sec-mode-${sIdx}-select`}
                            value={allowedModes.includes(selectedMode) ? selectedMode : allowedModes[0]}
                            onChange={(e) =>
                              setBatchModeMap((prev) => ({ ...prev, [sec.key]: e.target.value as AnswerMode }))
                            }
                            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                          >
                            {allowedModes.map((m) => (
                              <option key={m} value={m}>{getAnswerModeShortLabel(m, selectedType)}</option>
                            ))}
                          </select>
                        </div>

                        <div className="md:col-span-2">
                          <button
                            data-testid={`qbank-struct-sec-apply-type-${sIdx}-btn`}
                            type="button"
                            onClick={() => handleBatchConvertSection(sec)}
                            className="w-full px-2.5 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-bold cursor-pointer"
                          >
                            Áp dụng dạng
                          </button>
                        </div>

                        <div className="md:col-span-3 space-y-1">
                          <label className="font-bold text-slate-600 flex items-center justify-between gap-1">
                            <span>Điểm/câu:</span>
                            <span className="text-[10px] font-extrabold text-emerald-700">
                              {secPtsSummary.hasExplicitPoints
                                ? `Tổng ${secPtsSummary.totalPoints}đ${uniformPtsStr ? ` (${uniformPtsStr}đ/câu)` : ''}`
                                : 'Chưa gán điểm'}
                            </span>
                          </label>
                          <div className="flex items-center gap-1.5">
                            <input
                              data-testid={`qbank-struct-sec-pts-${sIdx}-input`}
                              type="number"
                              step="0.25"
                              min={0}
                              placeholder={uniformPtsStr || '0.5'}
                              value={batchPtsMap[sec.key] ?? uniformPtsStr}
                              onChange={(e) => setBatchPtsMap((prev) => ({ ...prev, [sec.key]: e.target.value }))}
                              className="w-20 px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-bold text-slate-800"
                            />
                            <button
                              data-testid={`qbank-struct-sec-apply-pts-${sIdx}-btn`}
                              type="button"
                              onClick={() => handleBatchPointsSection(sec)}
                              className="px-2.5 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-bold cursor-pointer whitespace-nowrap"
                            >
                              Áp dụng điểm
                            </button>
                          </div>
                        </div>
                      </div>

                      {hasNonNumericOmr2025 && (
                        <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                          <strong>Lưu ý Ô OMR Bộ GD 2025:</strong> Chế độ này chỉ dùng để tô <strong>kết quả số tối đa 4 ký tự</strong> (VD: <code>2025</code>, <code>-1.5</code>). Phần này đang có đáp án dạng chữ dài — hãy chọn <strong>&quot;Làm trên giấy / Kẻ dòng chấm&quot;</strong> nếu muốn in chỗ viết tay.
                        </div>
                      )}

                      {/* Optional Essay Lines Batch (chỉ hiện với Phần Tự luận / Điền giấy) + Expand Questions Toggle */}
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        {hasWrittenInSection ? (
                          <div className="flex items-center gap-1.5">
                            <span className="text-slate-600 font-semibold">Số dòng chấm (...) mỗi câu:</span>
                            <input
                              data-testid={`qbank-struct-sec-lines-${sIdx}-input`}
                              type="number"
                              min={0}
                              max={500}
                              placeholder={currentLinesVal || '3'}
                              value={batchLinesMap[sec.key] ?? currentLinesVal}
                              onChange={(e) => setBatchLinesMap((prev) => ({ ...prev, [sec.key]: e.target.value }))}
                              className="w-16 px-2 py-1 rounded-lg border border-slate-300 bg-white font-semibold text-center"
                            />
                            <button
                              data-testid={`qbank-struct-sec-apply-lines-${sIdx}-btn`}
                              type="button"
                              onClick={() => handleBatchLinesSection(sec)}
                              className="px-2.5 py-1 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 font-bold cursor-pointer"
                            >
                              Áp dụng dòng
                            </button>
                          </div>
                        ) : (
                          <span className="text-[10.5px] text-slate-400 italic">
                            Phần thi tô phiếu OMR (không dùng dòng chấm viết tay)
                          </span>
                        )}

                        {!isSingleSectionMode && (
                          <button
                            data-testid={`qbank-struct-sec-expand-${sIdx}-btn`}
                            type="button"
                            onClick={() => setExpandedSecKey(isExpanded ? null : sec.key)}
                            className="text-[#008689] font-bold hover:underline cursor-pointer"
                          >
                            {isExpanded ? 'Thu gọn danh sách câu' : `Sắp xếp ${sec.questions.length} câu trong phần →`}
                          </button>
                        )}
                      </div>

                      {/* Individual Questions Reordering Inside Section */}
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
                              onDragLeave={() => {
                                if (dragOverQuestionId === q.id) setDragOverQuestionId(null);
                              }}
                              onDrop={(e) => {
                                if (!dragQuestionId) return;
                                e.preventDefault();
                                e.stopPropagation();
                                const fromQ = dragQuestionId;
                                setDragQuestionId(null);
                                setDragOverQuestionId(null);
                                if (fromQ !== q.id) handleDropQuestion(fromQ, q.id);
                              }}
                              onDragEnd={() => {
                                setDragQuestionId(null);
                                setDragOverQuestionId(null);
                              }}
                              className={`flex items-center justify-between gap-2 bg-white px-2.5 py-1.5 rounded-lg border text-xs transition-all cursor-grab active:cursor-grabbing ${
                                dragOverQuestionId === q.id
                                  ? 'border-[#008689] ring-1 ring-teal-300 bg-teal-50/40'
                                  : dragQuestionId === q.id
                                  ? 'opacity-50 border-teal-400'
                                  : 'border-slate-200'
                              }`}
                            >
                              <GripVertical className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                              <span className="truncate flex-1 font-medium text-slate-800">
                                <strong className="text-slate-500 mr-1">#{qIdx + 1}</strong>
                                {q.question}
                              </span>
                              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold shrink-0">
                                {QUESTION_TYPE_OPTIONS.find((o) => o.value === (q.questionType || 'SINGLE_CHOICE'))?.shortLabel}
                              </span>
                              <div className="flex items-center gap-1 shrink-0">
                                <button
                                  data-testid={`qbank-struct-q-up-${q.id}-btn`}
                                  type="button"
                                  onClick={() => handleMoveQuestionInside(q.id, -1)}
                                  className="p-1 rounded hover:bg-slate-100 text-slate-600 cursor-pointer"
                                  title="Đưa câu này lên trước"
                                >
                                  <ArrowUp className="w-3 h-3" />
                                </button>
                                <button
                                  data-testid={`qbank-struct-q-down-${q.id}-btn`}
                                  type="button"
                                  onClick={() => handleMoveQuestionInside(q.id, 1)}
                                  className="p-1 rounded hover:bg-slate-100 text-slate-600 cursor-pointer"
                                  title="Đưa câu này xuống sau"
                                >
                                  <ArrowDown className="w-3 h-3" />
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Add New Section Bar (Chỉ hiện ở Cấu trúc Toàn đề) */}
              {!isSingleSectionMode && (
              <div className="p-3.5 rounded-xl border border-dashed border-teal-300 bg-teal-50/40 flex flex-wrap items-center gap-2 text-xs">
                <input
                  data-testid="qbank-struct-new-sec-name-input"
                  type="text"
                  value={newSectionName}
                  onChange={(e) => setNewSectionName(e.target.value)}
                  placeholder="Tên phần mới (VD: PHẦN III: BÀI TẬP TỰ LUẬN NÂNG CAO)..."
                  className="flex-1 min-w-[200px] px-3 py-2 rounded-lg border border-teal-200 bg-white font-semibold"
                />
                <select
                  data-testid="qbank-struct-new-sec-type-select"
                  value={newSectionType}
                  onChange={(e) => setNewSectionType(e.target.value as QuestionType)}
                  className="px-2.5 py-2 rounded-lg border border-teal-200 bg-white font-semibold"
                >
                  {QUESTION_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.shortLabel}</option>
                  ))}
                </select>
                <button
                  data-testid="qbank-struct-add-section-btn"
                  type="button"
                  onClick={handleAddNewSection}
                  className="px-3.5 py-2 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-bold flex items-center gap-1.5 cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" /> Thêm Phần mới
                </button>
              </div>
              )}
            </>
          ) : (
            <div className="space-y-4 text-xs">
              {/* Order & Shuffle Controls */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <span className="font-bold text-slate-800 block">Thứ tự các Phần khi Preview &amp; Xuất PDF/Word:</span>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      data-testid="qbank-struct-order-auto-btn"
                      type="button"
                      onClick={() => onPaperConfigChange({ ...paperConfig, customSectionOrder: false })}
                      className={`p-2 rounded-lg border text-left cursor-pointer ${
                        !paperConfig.customSectionOrder
                          ? 'bg-white border-[#008689] text-[#008689] font-bold shadow-2xs'
                          : 'bg-white/60 border-slate-200 text-slate-600'
                      }`}
                    >
                      Tự động chuẩn OMR
                      <span className="block text-[10px] font-normal text-slate-500 mt-0.5">
                        Tự gom Phần OMR trước, Tự luận sau
                      </span>
                    </button>
                    <button
                      data-testid="qbank-struct-order-custom-btn"
                      type="button"
                      onClick={() => onPaperConfigChange({ ...paperConfig, customSectionOrder: true })}
                      className={`p-2 rounded-lg border text-left cursor-pointer ${
                        paperConfig.customSectionOrder
                          ? 'bg-white border-[#008689] text-[#008689] font-bold shadow-2xs'
                          : 'bg-white/60 border-slate-200 text-slate-600'
                      }`}
                    >
                      Theo thứ tự tự sắp xếp
                      <span className="block text-[10px] font-normal text-slate-500 mt-0.5">
                        Giữ nguyên vị trí Phần bạn vừa đổi ↑/↓
                      </span>
                    </button>
                  </div>
                </div>

                <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <label className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Shuffle className="w-3.5 h-3.5 text-[#008689]" /> Chế độ trộn khi tạo nhiều Mã đề:
                  </label>
                  <select
                    data-testid="qbank-struct-shuffle-mode-select"
                    value={paperConfig.shuffleMode}
                    onChange={(e) =>
                      onPaperConfigChange({ ...paperConfig, shuffleMode: e.target.value as ShuffleMode })
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white font-semibold"
                  >
                    <option value="shuffle_all">Trộn cả thứ tự câu hỏi + đáp án A–D</option>
                    <option value="options_only">Giữ thứ tự câu hỏi, chỉ trộn đáp án A–D</option>
                    <option value="keep_order">Giữ nguyên 100% thứ tự câu &amp; đáp án gốc</option>
                  </select>
                </div>
              </div>

              {/* Exam Standard & Points */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <label className="font-bold text-slate-800 block">Chuẩn Định dạng &amp; Phiếu OMR:</label>
                  <select
                    data-testid="qbank-struct-standard-select"
                    value={examStandard}
                    onChange={(e) => onExamStandardChange(e.target.value as ExamStandardMode)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white font-semibold"
                  >
                    <option value="UNIVERSITY_ABCD">Đại học / Trắc nghiệm OMR A–B–C–D</option>
                    <option value="THPT_2025">Chuẩn Bộ GD&amp;ĐT 2025 (Đ/S &amp; Số 4 ký tự)</option>
                    <option value="GENERAL_PAPER">Đề Tự luận / Làm bài trên giấy (Không OMR)</option>
                  </select>
                </div>

                <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                  <span className="font-bold text-slate-800 block">Thang điểm trên đề thi:</span>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
                      <input
                        data-testid="qbank-struct-show-points-checkbox"
                        type="checkbox"
                        checked={Boolean(paperConfig.showPoints)}
                        onChange={(e) =>
                          onPaperConfigChange({ ...paperConfig, showPoints: e.target.checked })
                        }
                        className="rounded text-[#008689]"
                      />
                      <span>Hiện điểm cạnh câu hỏi ({pointsSummary.totalPoints}đ)</span>
                    </label>
                    <button
                      data-testid="qbank-struct-equal-10pts-btn"
                      type="button"
                      onClick={handleDistribute10Points}
                      className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold cursor-pointer"
                    >
                      Chia đều thang 10
                    </button>
                  </div>
                </div>
              </div>

              {/* Editable Header / Banner / Footer */}
              <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-3">
                <span className="font-bold text-slate-800 block">
                  Tùy biến chữ Header, Banner Phần I/II &amp; Chân trang A4 (để trống = tự động theo ngôn ngữ):
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="font-semibold text-slate-600 block mb-1">Banner Phần I (OMR):</label>
                    <input
                      data-testid="qbank-struct-part1-title-input"
                      type="text"
                      value={paperConfig.part1Title || ''}
                      onChange={(e) => onPaperConfigChange({ ...paperConfig, part1Title: e.target.value })}
                      placeholder="VD: PHẦN I: TRẮC NGHIỆM KHÁCH QUAN..."
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-600 block mb-1">Banner Phần II (Tự luận):</label>
                    <input
                      data-testid="qbank-struct-part2-title-input"
                      type="text"
                      value={paperConfig.part2Title || ''}
                      onChange={(e) => onPaperConfigChange({ ...paperConfig, part2Title: e.target.value })}
                      placeholder="VD: PHẦN II: TỰ LUẬN & BÀI TẬP..."
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-600 block mb-1">Nhãn Họ tên thí sinh:</label>
                    <input
                      data-testid="qbank-struct-stu-name-input"
                      type="text"
                      value={paperConfig.studentNameLabel || ''}
                      onChange={(e) => onPaperConfigChange({ ...paperConfig, studentNameLabel: e.target.value })}
                      placeholder="VD: Họ và tên sinh viên:"
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
                    />
                  </div>
                  <div>
                    <label className="font-semibold text-slate-600 block mb-1">Nhãn Mã số &amp; Hộp Mã đề:</label>
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        data-testid="qbank-struct-stu-id-input"
                        type="text"
                        value={paperConfig.studentIdLabel || ''}
                        onChange={(e) => onPaperConfigChange({ ...paperConfig, studentIdLabel: e.target.value })}
                        placeholder="MSSV:"
                        className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
                      />
                      <input
                        data-testid="qbank-struct-code-label-input"
                        type="text"
                        value={paperConfig.codeLabel || ''}
                        onChange={(e) => onPaperConfigChange({ ...paperConfig, codeLabel: e.target.value })}
                        placeholder="MÃ ĐỀ:"
                        className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white"
                      />
                    </div>
                  </div>
                </div>
                <div>
                  <label className="font-semibold text-slate-600 block mb-1">Ghi chú cuối tờ đề (Footer):</label>
                  <input
                    data-testid="qbank-struct-footer-note-input"
                    type="text"
                    value={paperConfig.footerNote || ''}
                    onChange={(e) => onPaperConfigChange({ ...paperConfig, footerNote: e.target.value })}
                    placeholder="VD: — HẾT (Sinh viên được sử dụng tài liệu giấy) —"
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                  />
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
          <button
            data-testid="qbank-structure-done-btn"
            type="button"
            onClick={onClose}
            className="px-5 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold cursor-pointer"
          >
            Hoàn tất
          </button>
        </div>
      </div>
    </div>
  );
};
