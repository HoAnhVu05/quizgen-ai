import { useEffect, useMemo, useRef, useState } from 'react';
import { BloomLevel, Question, UserProfile } from '../../types';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig, DEFAULT_CUSTOM_PAPER_CONFIG } from '../../types/examPaperConfig';
import {
  detectExamLanguage,
  ExamLanguage,
  normalizeSectionHeaderForExam,
  partitionExamQuestions,
} from '../../utils/examPartitionUtils';
import { buildExamVariants } from './examShuffleUtils';
import { SavedExamItem } from './types';
import { getSavedExamsStorageKey } from './useSavedExamsStore';

export function filterBankEligibleQuestions(list: Question[]): Question[] {
  if (!Array.isArray(list)) return [];
  return list.filter((q) => q && (q.status === 'approved' || q.status === 'locked_for_exam'));
}

const readMeta = (key: string) => {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
};

interface UseExamVariantsStateParams {
  questions: Question[];
  currentUser?: UserProfile | null;
  onLoadQuestions?: (questions: Question[]) => void;
  syncEpoch?: number;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useExamVariantsState({
  questions,
  currentUser,
  onLoadQuestions,
  syncEpoch = 0,
  onShowToast,
}: UseExamVariantsStateParams) {
  const activeExamMetaKey = `quizgen_active_exam_meta_${currentUser?.id || 'guest'}`;
  const initMeta = useMemo(() => readMeta(activeExamMetaKey), [activeExamMetaKey]);

  const [internalLoadedQuestions, setInternalLoadedQuestions] = useState<Question[] | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSubject, setSelectedSubject] = useState<string>('all');
  const [selectedBloom, setSelectedBloom] = useState<'all' | BloomLevel>('all');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [itemsPerPage, setItemsPerPage] = useState<number>(10);
  const [shuffleCounter, setShuffleCounter] = useState<number>(1);

  const [activeExamId, setActiveExamId] = useState<string>(() => (initMeta?.activeExamId ? String(initMeta.activeExamId) : ''));
  const [examTitle, setExamTitle] = useState(() => (initMeta?.examTitle ? String(initMeta.examTitle) : 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN'));
  const [universityName, setUniversityName] = useState<string>(() => (initMeta?.universityName ? String(initMeta.universityName) : currentUser?.university || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM (UTH)'));
  const [facultyName, setFacultyName] = useState<string>(() => (initMeta?.facultyName ? String(initMeta.facultyName) : currentUser?.faculty || currentUser?.department || 'KHOA CÔNG NGHỆ THÔNG TIN'));
  const [subjectName, setSubjectName] = useState<string>(() => {
    if (initMeta?.subjectName) return String(initMeta.subjectName);
    return questions.length > 0 && questions[0]?.textbookName ? questions[0].textbookName.replace(/\.[^/.]+$/, '') : '';
  });
  const [examDuration, setExamDuration] = useState<number>(() => (Number(initMeta?.examDuration) > 0 ? Number(initMeta.examDuration) : 60));
  const [examStandard, setExamStandard] = useState<ExamStandardMode>(() => (initMeta?.examStandard ? (initMeta.examStandard as ExamStandardMode) : 'UNIVERSITY_ABCD'));
  const [partNumberingMode, setPartNumberingMode] = useState<PartNumberingMode>(() => (initMeta?.partNumberingMode === 'continuous' || initMeta?.partNumberingMode === 'restart' ? initMeta.partNumberingMode : 'restart'));
  const [includeOmrSheet, setIncludeOmrSheet] = useState<boolean>(() => {
    if (typeof initMeta?.includeOmrDefault === 'boolean') return initMeta.includeOmrDefault;
    return initMeta?.examStandard !== 'GENERAL_PAPER';
  });
  const [exportPartScope, setExportPartScope] = useState<'all' | 'separate_sheets' | 'omr' | 'written'>('all');
  const [defaultIncludeAnswerKey, setDefaultIncludeAnswerKey] = useState<boolean>(true);
  const [defaultIncludeExplanation, setDefaultIncludeExplanation] = useState<boolean>(true);
  const [examLanguageMode, setExamLanguageMode] = useState<'auto' | ExamLanguage>(() => (initMeta?.examLanguageMode === 'vi' || initMeta?.examLanguageMode === 'en' ? initMeta.examLanguageMode : 'auto'));
  const [customPaperConfig, setCustomPaperConfig] = useState<CustomExamPaperConfig>(() => ({ ...DEFAULT_CUSTOM_PAPER_CONFIG, ...(initMeta?.customPaperConfig || {}) }));
  const [customExamCodes, setCustomExamCodes] = useState<string[]>(() => {
    if (Array.isArray(initMeta?.customExamCodes) && initMeta.customExamCodes.length > 0) {
      return initMeta.customExamCodes.map((c: any) => String(c || '').trim()).filter(Boolean).slice(0, 12);
    }
    const cnt = Number(initMeta?.examCodeCount) || 4;
    return Array.from({ length: Math.max(1, Math.min(8, cnt)) }, (_, i) => String(101 + i));
  });
  const [activeExamCode, setActiveExamCode] = useState<string>('101');

  const examCodeCount = customExamCodes.length;
  const availableCodes = customExamCodes;
  const setExamCodeCount = (count: number) => {
    const nextCount = Math.max(1, Math.min(12, Math.round(count) || 4));
    setCustomExamCodes((prev) => {
      if (prev.length >= nextCount) return prev.slice(0, nextCount);
      const next = [...prev];
      let seq = 101;
      while (next.length < nextCount) {
        if (!next.includes(String(seq))) next.push(String(seq));
        seq += 1;
      }
      return next;
    });
  };

  useEffect(() => { setCurrentPage(1); }, [searchQuery, selectedSubject, selectedBloom]);
  useEffect(() => { if (!availableCodes.includes(activeExamCode)) setActiveExamCode(availableCodes[0] || '101'); }, [availableCodes, activeExamCode]);
  useEffect(() => {
    if (currentUser?.university) setUniversityName((p) => p || currentUser.university || '');
    if (currentUser?.faculty || currentUser?.department) setFacultyName((p) => p || currentUser.faculty || currentUser.department || '');
  }, [currentUser]);
  useEffect(() => { if (!subjectName && questions.length > 0 && questions[0]?.textbookName) setSubjectName(questions[0].textbookName.replace(/\.[^/.]+$/, '')); }, [questions, subjectName]);
  useEffect(() => { if (selectedSubject !== 'all') setSubjectName(selectedSubject.replace(/\.[^/.]+$/, '')); }, [selectedSubject]);
  useEffect(() => { setInternalLoadedQuestions(null); }, [questions]);

  const isApplyingSyncMetaRef = useRef(false);
  useEffect(() => {
    if (!syncEpoch) return;
    const parsed = readMeta(activeExamMetaKey);
    if (!parsed) return;
    isApplyingSyncMetaRef.current = true;
    if (parsed.examTitle) setExamTitle(String(parsed.examTitle));
    if (parsed.subjectName !== undefined) setSubjectName(String(parsed.subjectName || ''));
    if (parsed.facultyName) setFacultyName(String(parsed.facultyName));
    if (parsed.universityName) setUniversityName(String(parsed.universityName));
    if (Number(parsed.examDuration) > 0) setExamDuration(Number(parsed.examDuration));
    if (Array.isArray(parsed.customExamCodes) && parsed.customExamCodes.length > 0) {
      setCustomExamCodes(parsed.customExamCodes.map((c: any) => String(c || '').trim()).filter(Boolean).slice(0, 12));
    } else if (Number(parsed.examCodeCount) > 0) setExamCodeCount(Number(parsed.examCodeCount));
  }, [syncEpoch, activeExamMetaKey]);

  const didInitExamMetaRef = useRef(false);
  useEffect(() => {
    if (!didInitExamMetaRef.current) { didInitExamMetaRef.current = true; return; }
    if (isApplyingSyncMetaRef.current) { isApplyingSyncMetaRef.current = false; return; }
    try {
      const existingParsed = readMeta(activeExamMetaKey) || {};
      localStorage.setItem(activeExamMetaKey, JSON.stringify({
        ...existingParsed, examTitle, subjectName, facultyName, universityName, examDuration, examCodeCount,
        customExamCodes, examStandard, partNumberingMode, includeOmrDefault: includeOmrSheet,
        examLanguageMode, customPaperConfig, activeExamId,
      }));
      window.dispatchEvent(new CustomEvent('quizgen:exam-meta-changed'));
    } catch {}
  }, [examTitle, subjectName, facultyName, universityName, examDuration, examCodeCount, customExamCodes, examStandard, partNumberingMode, includeOmrSheet, examLanguageMode, customPaperConfig, activeExamId, activeExamMetaKey]);

  useEffect(() => {
    if ((!questions || questions.length === 0) && !internalLoadedQuestions && onLoadQuestions && currentUser?.id) {
      try {
        const uid = currentUser.id;
        const savedStr = localStorage.getItem(`quizgen_questions_${uid}`) || localStorage.getItem(`quizgen_pending_review_questions_${uid}`) || sessionStorage.getItem(`quizgen_pending_review_questions_${uid}`);
        const loaded = savedStr ? JSON.parse(savedStr) : null;
        if (Array.isArray(loaded) && loaded.length > 0) onLoadQuestions(loaded);
      } catch {}
    }
  }, [questions?.length, internalLoadedQuestions, onLoadQuestions, currentUser?.id]);

  const activeQuestionsPool = internalLoadedQuestions !== null ? internalLoadedQuestions : questions;
  const effectivePool = useMemo(() => filterBankEligibleQuestions(activeQuestionsPool), [activeQuestionsPool]);
  const subjects = Array.from(new Set(effectivePool.map((q) => q.textbookName)));
  const filteredQuestions = effectivePool.filter((q) => {
    const matchSearch = q.question.toLowerCase().includes(searchQuery.toLowerCase()) || q.chapter.toLowerCase().includes(searchQuery.toLowerCase());
    return matchSearch && (selectedSubject === 'all' || q.textbookName === selectedSubject) && (selectedBloom === 'all' || q.bloomLevel === selectedBloom);
  });
  const totalFiltered = filteredQuestions.length;
  const totalPages = Math.max(1, Math.ceil(totalFiltered / itemsPerPage));
  const currentDisplayPage = Math.min(currentPage, totalPages);
  const paginatedQuestions = useMemo(() => filteredQuestions.slice((currentDisplayPage - 1) * itemsPerPage, currentDisplayPage * itemsPerPage), [filteredQuestions, currentDisplayPage, itemsPerPage]);
  const targetExamQuestions = useMemo(() => {
    if (selectedIds.length === 0) return effectivePool;
    const activeSelected = effectivePool.filter((q) => selectedIds.includes(q.id));
    return activeSelected.length > 0 ? activeSelected : effectivePool;
  }, [effectivePool, selectedIds]);
  const examVariants = useMemo(() => buildExamVariants(availableCodes, targetExamQuestions, shuffleCounter, examStandard, { preserveSectionOrder: customPaperConfig.customSectionOrder, shuffleMode: customPaperConfig.shuffleMode }), [availableCodes, targetExamQuestions, shuffleCounter, examStandard, customPaperConfig.customSectionOrder, customPaperConfig.shuffleMode]);
  const activeVariantQuestions = examVariants[activeExamCode] || [];
  const resolvedSubjectName = subjectName || (selectedSubject !== 'all' ? selectedSubject.replace(/\.[^/.]+$/, '') : targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần');

  const handleReshuffleCodes = () => {
    setShuffleCounter((c) => c + 1);
    onShowToast('success', `Đã trộn mới ${examCodeCount} Mã đề (${availableCodes.join(', ')})`, `Thuật toán Fisher-Yates đã hoán vị thứ tự câu hỏi và phương án A/B/C/D cho cả ${examCodeCount} mã đề.`);
  };

  const handleQuickEditQuestion = (
    questionId: string,
    updatedData: any,
    setSavedExams: React.Dispatch<React.SetStateAction<SavedExamItem[]>>
  ) => {
    const base = internalLoadedQuestions?.length ? internalLoadedQuestions : questions;
    const updated = base.map((q) => {
      if (q.id === questionId) {
        if (typeof updatedData === 'string') return { ...q, question: updatedData };
        let mergedOptions = q.options;
        if (Array.isArray(updatedData.options)) {
          const existingOpts = q.options || [];
          const nextCorrectId = updatedData.correctAnswerId || q.correctAnswerId;
          const nextCorrectIds: string[] = Array.isArray(updatedData.correctAnswerIds) ? updatedData.correctAnswerIds : nextCorrectId ? [nextCorrectId] : [];
          const isMultiQ = (updatedData.questionType || q.questionType) === 'MULTIPLE_RESPONSE';
          const updatedOpts = existingOpts.filter((eo) => updatedData.options.some((uo: any) => uo.id === eo.id)).map((eo) => {
            const found = updatedData.options.find((uo: any) => uo.id === eo.id);
            const isCorr = isMultiQ ? nextCorrectIds.includes(eo.id) : eo.id === nextCorrectId;
            return found ? { ...eo, label: found.label || eo.label, text: found.text, isCorrect: isCorr } : { ...eo, isCorrect: isCorr };
          });
          updatedData.options.forEach((uo: any) => {
            if (!updatedOpts.some((eo) => eo.id === uo.id)) updatedOpts.push({ id: uo.id, label: uo.label, text: uo.text, isCorrect: isMultiQ ? nextCorrectIds.includes(uo.id) : uo.id === nextCorrectId });
          });
          mergedOptions = updatedOpts.length > 0 ? updatedOpts : updatedData.options;
        }
        return { ...q, ...updatedData, options: mergedOptions };
      }
      if (updatedData?.passageData && q.passageData?.id && q.passageData.id === updatedData.passageData.id) {
        return { ...q, passageData: { ...q.passageData, ...updatedData.passageData } };
      }
      return q;
    });
    setInternalLoadedQuestions(updated); onLoadQuestions?.(updated);
    const updatedById = new Map(updated.map((item) => [item.id, item]));
    setSavedExams((prev) => {
      let changed = false;
      const nextSaved = prev.map((exam) => {
        if (!Array.isArray(exam.questions) || exam.questions.length === 0) return exam;
        let examChanged = false;
        const nextExamQs = exam.questions.map((eq) => { const m = updatedById.get(eq.id); if (m) { examChanged = true; return m; } return eq; });
        if (!examChanged) return exam;
        changed = true;
        return { ...exam, questions: nextExamQs };
      });
      if (changed) { try { localStorage.setItem(getSavedExamsStorageKey(currentUser?.id), JSON.stringify(nextSaved)); } catch {} }
      return changed ? nextSaved : prev;
    });
    onShowToast('success', 'Đã cập nhật câu hỏi', 'Nội dung câu hỏi, đáp án và giải thích đã được lưu thành công.');
  };

  const handleRenameSectionTitle = (oldSectionTitle: string, newSectionTitle: string) => {
    const cleanNew = newSectionTitle.trim();
    if (!cleanNew) return;
    const base = internalLoadedQuestions?.length ? internalLoadedQuestions : questions;
    const effectiveLang = examLanguageMode === 'auto' ? detectExamLanguage(base, subjectName, examTitle) : examLanguageMode;
    const isMixed = partitionExamQuestions(base, examStandard, customPaperConfig.customSectionOrder).hasMixedParts;
    const normalizedOld = normalizeSectionHeaderForExam(oldSectionTitle, isMixed, effectiveLang);
    const updated = base.map((q) => {
      const rawSec = (q.sectionTitle || '').trim();
      const matched = (oldSectionTitle === '__EMPTY_SECTION__' && !rawSec) || rawSec === oldSectionTitle || (normalizedOld && normalizeSectionHeaderForExam(q.sectionTitle, isMixed, effectiveLang) === normalizedOld);
      return matched ? { ...q, sectionTitle: cleanNew } : q;
    });
    setInternalLoadedQuestions(updated); onLoadQuestions?.(updated);
    onShowToast('success', 'Đã đổi tên tiêu đề phần', `Tiêu đề phần mới: "${cleanNew}" đã áp dụng cho toàn bộ mã đề.`);
  };

  const handleApplyStructuredQuestions = (updated: Question[], toastMsg?: string) => {
    setInternalLoadedQuestions(updated); onLoadQuestions?.(updated);
    if (toastMsg) onShowToast('success', 'Đã cập nhật cấu trúc đề thi', toastMsg);
  };

  const handleDeleteQuestion = (questionId: string) => {
    const updated = activeQuestionsPool.filter((q) => q.id !== questionId);
    setInternalLoadedQuestions(updated);
    if (currentUser?.id) {
      try {
        localStorage.setItem(`quizgen_questions_${currentUser.id}`, JSON.stringify(updated));
        localStorage.setItem(`quizgen_pending_review_questions_${currentUser.id}`, JSON.stringify(updated));
      } catch {}
    }
    onLoadQuestions?.(updated);
    setSelectedIds((prev) => prev.filter((id) => id !== questionId));
    if (expandedId === questionId) setExpandedId(null);
    onShowToast('info', 'Đã xóa câu hỏi', 'Câu hỏi đã được gỡ khỏi ngân hàng đề hiện tại.');
  };

  return {
    internalLoadedQuestions, setInternalLoadedQuestions, searchQuery, setSearchQuery,
    selectedSubject, setSelectedSubject, selectedBloom, setSelectedBloom,
    expandedId, setExpandedId, selectedIds, setSelectedIds,
    currentPage, setCurrentPage, itemsPerPage, setItemsPerPage,
    activeExamId, setActiveExamId, examTitle, setExamTitle,
    universityName, setUniversityName, facultyName, setFacultyName,
    subjectName, setSubjectName, examDuration, setExamDuration,
    examStandard, setExamStandard, partNumberingMode, setPartNumberingMode,
    includeOmrSheet, setIncludeOmrSheet, exportPartScope, setExportPartScope,
    defaultIncludeAnswerKey, setDefaultIncludeAnswerKey, defaultIncludeExplanation, setDefaultIncludeExplanation,
    examLanguageMode, setExamLanguageMode, customPaperConfig, setCustomPaperConfig,
    customExamCodes, setCustomExamCodes, activeExamCode, setActiveExamCode,
    examCodeCount, availableCodes, setExamCodeCount,
    activeQuestionsPool, effectivePool, subjects, filteredQuestions,
    totalFiltered, totalPages, paginatedQuestions, targetExamQuestions,
    examVariants, activeVariantQuestions, resolvedSubjectName,
    handleReshuffleCodes, handleQuickEditQuestion, handleRenameSectionTitle,
    handleApplyStructuredQuestions, handleDeleteQuestion,
  };
}
