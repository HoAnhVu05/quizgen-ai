import React, { useState, useMemo, useEffect, useCallback, useRef } from 'react';
import { Question, BloomLevel, UserProfile } from '../types';
import { ExamStandardMode, PartNumberingMode } from '../types/examBlueprint';
import { CustomExamPaperConfig, DEFAULT_CUSTOM_PAPER_CONFIG } from '../types/examPaperConfig';
import {
  detectExamLanguage,
  ExamLanguage,
  normalizeSectionHeaderForExam,
  partitionExamQuestions,
  resolveQuestionAnswerMode,
} from '../utils/examPartitionUtils';
import { createBlankQuestion } from '../utils/questionConversionUtils';
import { applyNormalizedQuestionPatch } from '../utils/questionPatchNormalizer';
import apiClient, { API_BASE } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import { ImageLightboxModal } from './ImageLightboxModal';
import { cleanMathForPlainText } from '../utils/vietnameseFontUtils';
import { getCachedSystemConfig } from '../utils/systemConfig';
import { ModuleMaintenanceNotice } from './common/ModuleMaintenanceNotice';
import { AssignToStudyGroupModal } from './lecturer/AssignToStudyGroupModal';
import { useQuantaStateObserver } from '../hooks/useQuantaAction';
import {
  SavedExamItem,
  ExamStudioHeader,
  PaperPreviewView,
  AnswerKeyView,
  QuestionListView,
  ExamAnalyticsView,
  SavedExamsModal,
  QuestionDetailModal,
  SectionStructureModal,
  buildExamVariants,
  ExamVariantQuestion,
} from './questionbank';
import {
  ExportConfigModal,
  ExportActionType,
  ExportConfirmConfig,
} from './questionbank/ExportConfigModal';

export type { SavedExamItem };

export function filterBankEligibleQuestions(list: Question[]): Question[] {
  if (!Array.isArray(list)) return [];
  return list.filter((q) => q && (q.status === 'approved' || q.status === 'locked_for_exam'));
}

interface QuestionBankScreenProps {
  questions: Question[];
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
  currentUser?: UserProfile | null;
  onNavigate?: (screen: any) => void;
  onLoadQuestions?: (questions: Question[]) => void;
  syncEpoch?: number;
}

export const QuestionBankScreen: React.FC<QuestionBankScreenProps> = ({
  questions,
  onShowToast,
  currentUser,
  onNavigate,
  onLoadQuestions,
  syncEpoch = 0,
}) => {
  const [internalLoadedQuestions, setInternalLoadedQuestions] = useState<Question[] | null>(null);
  const workspaceRef = useRef<HTMLDivElement>(null);
  const [viewMode, setViewMode] = useState<'preview_paper' | 'question_list' | 'answer_key' | 'analytics'>(
    'preview_paper'
  );
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSubject, setSelectedSubject] = useState<string>('all');
  const [selectedBloom, setSelectedBloom] = useState<'all' | BloomLevel>('all');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [isExporting, setIsExporting] = useState<string | null>(null);
  const [detailQuestion, setDetailQuestion] = useState<Question | null>(null);
  const [detailInitialEdit, setDetailInitialEdit] = useState(false);

  // Pagination state
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [itemsPerPage, setItemsPerPage] = useState<number>(10);

  // Lightbox modal state
  const [lightboxData, setLightboxData] = useState<{
    isOpen: boolean;
    url: string;
    caption?: string;
  }>({
    isOpen: false,
    url: '',
    caption: '',
  });
  const [showQtiMaintenanceModal, setShowQtiMaintenanceModal] = useState(false);
  const [pendingExportAction, setPendingExportAction] = useState<ExportActionType | null>(null);
  const [isSavingExam, setIsSavingExam] = useState(false);
  const [assignTarget, setAssignTarget] = useState<{ questions: Question[]; title: string } | null>(null);
  const [activeExamId, setActiveExamId] = useState<string>(() => {
    try {
      const uid = currentUser?.id || 'guest';
      const raw = localStorage.getItem(`quizgen_active_exam_meta_${uid}`);
      const parsed = raw ? JSON.parse(raw) : null;
      return parsed?.activeExamId ? String(parsed.activeExamId) : '';
    } catch {
      return '';
    }
  });
  const [activePrintJob, setActivePrintJob] = useState<{
    codes: string[];
    includeAnswerKey: boolean;
    includeExplanation: boolean;
    variants: Record<string, ExamVariantQuestion[]>;
  } | null>(null);

  // Tự động trở về trang 1 khi lọc hoặc tìm kiếm
  useEffect(() => {
    setCurrentPage(1);
  }, [searchQuery, selectedSubject, selectedBloom]);

  // Exam Paper Configuration for the Lecturer
  const activeExamMetaKey = `quizgen_active_exam_meta_${currentUser?.id || 'guest'}`;
  const [examTitle, setExamTitle] = useState(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.examTitle) return String(parsed.examTitle);
    } catch {}
    return 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN';
  });
  const [universityName, setUniversityName] = useState<string>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.universityName) return String(parsed.universityName);
    } catch {}
    return currentUser?.university || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM (UTH)';
  });
  const [facultyName, setFacultyName] = useState<string>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.facultyName) return String(parsed.facultyName);
    } catch {}
    return currentUser?.faculty || currentUser?.department || 'KHOA CÔNG NGHỆ THÔNG TIN';
  });
  const [subjectName, setSubjectName] = useState<string>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.subjectName) return String(parsed.subjectName);
    } catch {}
    if (questions.length > 0 && questions[0]?.textbookName) {
      return questions[0].textbookName.replace(/\.[^/.]+$/, '');
    }
    return '';
  });
  const [examDuration, setExamDuration] = useState<number>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.examDuration && Number(parsed.examDuration) > 0) return Number(parsed.examDuration);
    } catch {}
    return 60;
  });
  const [examStandard, setExamStandard] = useState<ExamStandardMode>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.examStandard) return parsed.examStandard as ExamStandardMode;
    } catch {}
    return 'UNIVERSITY_ABCD';
  });
  const [partNumberingMode, setPartNumberingMode] = useState<PartNumberingMode>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.partNumberingMode === 'continuous' || parsed?.partNumberingMode === 'restart') {
        return parsed.partNumberingMode;
      }
    } catch {}
    return 'restart';
  });
  const [includeOmrSheet, setIncludeOmrSheet] = useState<boolean>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (typeof parsed?.includeOmrDefault === 'boolean') return parsed.includeOmrDefault;
      if (parsed?.examStandard === 'GENERAL_PAPER') return false;
    } catch {}
    return true;
  });
  const [exportPartScope, setExportPartScope] = useState<'all' | 'separate_sheets' | 'omr' | 'written'>('all');
  const [defaultIncludeAnswerKey, setDefaultIncludeAnswerKey] = useState<boolean>(true);
  const [defaultIncludeExplanation, setDefaultIncludeExplanation] = useState<boolean>(true);
  const [examLanguageMode, setExamLanguageMode] = useState<'auto' | ExamLanguage>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.examLanguageMode === 'vi' || parsed?.examLanguageMode === 'en' || parsed?.examLanguageMode === 'auto') {
        return parsed.examLanguageMode;
      }
    } catch {}
    return 'auto';
  });
  const [customPaperConfig, setCustomPaperConfig] = useState<CustomExamPaperConfig>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed?.customPaperConfig && typeof parsed.customPaperConfig === 'object') {
        return { ...DEFAULT_CUSTOM_PAPER_CONFIG, ...parsed.customPaperConfig };
      }
    } catch {}
    return { ...DEFAULT_CUSTOM_PAPER_CONFIG };
  });
  const [isStructureModalOpen, setIsStructureModalOpen] = useState(false);
  const [focusSectionKey, setFocusSectionKey] = useState<string | null>(null);
  const [customExamCodes, setCustomExamCodes] = useState<string[]>(() => {
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (Array.isArray(parsed?.customExamCodes) && parsed.customExamCodes.length > 0) {
        return parsed.customExamCodes.map((c: any) => String(c || '').trim()).filter(Boolean).slice(0, 12);
      }
      const cnt = Number(parsed?.examCodeCount) || 4;
      return Array.from({ length: Math.max(1, Math.min(8, cnt)) }, (_, i) => String(101 + i));
    } catch {}
    return ['101', '102', '103', '104'];
  });
  const examCodeCount = customExamCodes.length;
  const setExamCodeCount = (count: number) => {
    const nextCount = Math.max(1, Math.min(12, Math.round(count) || 4));
    setCustomExamCodes((prev) => {
      if (prev.length >= nextCount) return prev.slice(0, nextCount);
      const next = [...prev];
      let seq = 101;
      while (next.length < nextCount) {
        const candidate = String(seq);
        if (!next.includes(candidate)) next.push(candidate);
        seq += 1;
      }
      return next;
    });
  };
  const availableCodes = customExamCodes;

  const [activeExamCode, setActiveExamCode] = useState<string>('101');

  useQuantaStateObserver(
    'step4_bank',
    () => ({
      viewMode,
      totalQuestions: (internalLoadedQuestions ?? questions).length,
      examTitle,
      subjectName,
      examDuration,
      examStandard,
      examCodeCount,
      activeExamCode,
      includeOmrSheet,
      isExporting,
    }),
    [
      viewMode,
      internalLoadedQuestions,
      questions.length,
      examTitle,
      subjectName,
      examDuration,
      examStandard,
      examCodeCount,
      activeExamCode,
      includeOmrSheet,
      isExporting,
    ]
  );

  useEffect(() => {
    if (!availableCodes.includes(activeExamCode)) {
      setActiveExamCode(availableCodes[0] || '101');
    }
  }, [availableCodes, activeExamCode]);

  const [isExamHistoryOpen, setIsExamHistoryOpen] = useState(false);
  const getSavedExamsStorageKey = (uid?: string) => `quizgen_saved_exams_${uid || 'guest'}`;

  const [savedExams, setSavedExams] = useState<SavedExamItem[]>(() => {
    try {
      const key = getSavedExamsStorageKey(currentUser?.id);
      const stored = localStorage.getItem(key);
      return stored ? JSON.parse(stored) : [];
    } catch {
      return [];
    }
  });

  const fetchSavedExams = useCallback(async () => {
    const uid = currentUser?.id;
    try {
      const queryParam = uid ? `?user_id=${encodeURIComponent(uid)}` : '';
      const headers: Record<string, string> = {};
      if (uid) headers['X-User-Id'] = uid;
      const res = await apiClient.fetch(`${API_BASE}/exams${queryParam}`, { headers });
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data)) {
          setSavedExams((prev) => {
            const map = new Map<string, SavedExamItem>();
            prev.forEach((e) => map.set(e.id, e));
            data.forEach((e: any) => {
              const eid = e.id;
              if (!map.has(eid)) {
                map.set(eid, {
                  id: eid,
                  title: e.title || 'Đề kiểm tra',
                  subject: e.subject || 'Học phần',
                  faculty: e.faculty || '',
                  university: e.university || '',
                  durationMinutes: e.durationMinutes || 60,
                  examCodeCount: Array.isArray(e.examCodes) ? e.examCodes.length : 4,
                  examCodes: Array.isArray(e.examCodes) ? e.examCodes : ['101', '102', '103', '104'],
                  questionCount: e.questionCount || (Array.isArray(e.selectedQuestionIds) ? e.selectedQuestionIds.length : 0),
                  createdAt: e.createdAt ? new Date(e.createdAt).toLocaleString('vi-VN') : 'Gần đây',
                  format: e.format || 'docx',
                });
              }
            });
            return Array.from(map.values()).sort((a, b) => (b.id > a.id ? 1 : -1));
          });
        }
      }
    } catch {}
  }, [currentUser?.id, API_BASE]);

  // Khi currentUser thay đổi, nạp lại kho đề thi của đúng user đó
  useEffect(() => {
    const key = getSavedExamsStorageKey(currentUser?.id);
    try {
      const stored = localStorage.getItem(key);
      setSavedExams(stored ? JSON.parse(stored) : []);
    } catch {
      setSavedExams([]);
    }
    void fetchSavedExams();
  }, [currentUser?.id, fetchSavedExams]);

  const savedExamIdBySignatureRef = useRef<Record<string, string>>({});

  const saveExamToStorageAndApi = async (exportFormat: string, opts?: { notify?: boolean }): Promise<SavedExamItem | null> => {
    const signature = `${examTitle}|${subjectName || ''}|${targetExamQuestions.map((q) => q.id).join(',')}`;
    const existingSigId = savedExamIdBySignatureRef.current[signature];
    const newExamId = activeExamId || existingSigId || `exam-${Date.now()}`;
    savedExamIdBySignatureRef.current[signature] = newExamId;
    const newRecord: SavedExamItem = {
      id: newExamId,
      title: examTitle,
      subject: subjectName || 'Chưa đặt tên học phần',
      faculty: facultyName,
      university: universityName,
      durationMinutes: examDuration,
      examCodeCount,
      examCodes: availableCodes,
      questionCount: targetExamQuestions.length,
      questions: targetExamQuestions,
      createdAt: new Date().toLocaleString('vi-VN'),
      format: exportFormat,
    };

    const userExamsKey = getSavedExamsStorageKey(currentUser?.id);
    setIsSavingExam(true);
    try {
      const saveRes = await runCommand('exam.export', {
        bankAction: 'save',
        mode: 'api',
        executeApi: true,
        userId: currentUser?.id,
        payload: {
          id: newExamId,
          userId: currentUser?.id,
          user_id: currentUser?.id,
          userEmail: currentUser?.email,
          title: examTitle,
          subject: subjectName || 'Chưa đặt tên học phần',
          faculty: facultyName,
          university: universityName,
          durationMinutes: examDuration,
          examCodes: availableCodes,
          selectedQuestionIds: targetExamQuestions.map((q) => q.id),
          format: exportFormat,
          questions: targetExamQuestions,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (!saveRes.ok) {
        onShowToast(
          'error',
          'Lưu đề thi thất bại',
          saveRes.error || 'Không thể lưu đề thi lên máy chủ. Vui lòng thử lại.',
        );
        return null;
      }

      const persistedId = String(saveRes.data?.examId || newExamId);
      const persistedRecord: SavedExamItem = { ...newRecord, id: persistedId };
      savedExamIdBySignatureRef.current[signature] = persistedId;
      setActiveExamId(persistedId);
      setSavedExams((prev) => {
        const next = [persistedRecord, ...prev.filter((e) => e.id !== persistedRecord.id)].slice(0, 50);
        try {
          localStorage.setItem(userExamsKey, JSON.stringify(next));
        } catch (err) {
          console.warn('Không lưu được kho đề cục bộ:', err);
        }
        return next;
      });
      if (opts?.notify) {
        onShowToast('success', 'Đã lưu đề thi', `Đề "${examTitle}" (${targetExamQuestions.length} câu) đã được lưu vào Kho Đề.`);
      }
      return persistedRecord;
    } catch (err: any) {
      onShowToast('error', 'Lưu đề thi thất bại', err?.message || 'Không thể kết nối máy chủ để lưu đề thi.');
      return null;
    } finally {
      setIsSavingExam(false);
    }
  };

  const handleSaveExamFromHeader = async () => {
    if (targetExamQuestions.length === 0) {
      onShowToast('warning', 'Chưa có câu hỏi', 'Cần ít nhất 1 câu hỏi đã duyệt để lưu đề thi.');
      return;
    }
    await saveExamToStorageAndApi('docx', { notify: true });
  };

  const handleAssignToGroupFromHeader = async () => {
    if (targetExamQuestions.length === 0) {
      onShowToast('warning', 'Chưa có câu hỏi', 'Cần ít nhất 1 câu hỏi đã duyệt để giao cho lớp học.');
      return;
    }
    const saved = await saveExamToStorageAndApi('docx', { notify: false });
    setIsExamHistoryOpen(false);
    setAssignTarget({
      questions: saved?.questions || targetExamQuestions,
      title: saved?.title || examTitle || 'Đề ôn tập / Thi thử',
    });
  };

  const handleLoadSavedExam = async (item: SavedExamItem) => {
    setActiveExamId(item.id);
    setExamTitle(item.title);
    setSubjectName(item.subject);
    if (item.university) setUniversityName(item.university);
    if (item.faculty) setFacultyName(item.faculty);
    if (item.durationMinutes) setExamDuration(item.durationMinutes);
    if (Array.isArray(item.examCodes) && item.examCodes.length > 0) {
      setCustomExamCodes(item.examCodes.map((c) => String(c)));
    } else if (item.examCodeCount) {
      setExamCodeCount(item.examCodeCount);
    }

    let examQs: Question[] = [];
    if (item.questions && item.questions.length > 0) {
      examQs = item.questions;
    } else {
      try {
        const res = await apiClient.fetch(`${API_BASE}/exams/${item.id}`);
        if (res.ok) {
          const detail = await res.json();
          if (Array.isArray(detail?.questions) && detail.questions.length > 0) {
            examQs = detail.questions;
          }
        }
      } catch {}
    }

    if (examQs.length > 0) {
      setInternalLoadedQuestions(examQs);
      onLoadQuestions?.(examQs);
      setSelectedIds(examQs.map((q) => q.id));
      setSelectedSubject('all');
      setViewMode('preview_paper');
      setIsExamHistoryOpen(false);
      onShowToast(
        'success',
        'Đã nạp đề thi thành công',
        `Đã nạp ${examQs.length} câu hỏi từ đề "${item.title}" và chuyển sang bản xem trước A4.`
      );
    } else {
      onShowToast(
        'warning',
        'Không tìm thấy câu hỏi chi tiết',
        `Bản ghi "${item.title}" chỉ còn siêu dữ liệu cũ và không lưu danh sách câu hỏi để nạp lại.`
      );
    }
  };

  const handleQuickExportSavedExam = async (
    item: SavedExamItem,
    format: 'docx' | 'pdf' | 'bundle',
    overrides?: {
      examTitle?: string;
      universityName?: string;
      facultyName?: string;
      subject?: string;
      duration?: number;
      includeAnswerKey?: boolean;
      includeExplanation?: boolean;
      includeOmrSheet?: boolean;
    }
  ): Promise<boolean> => {
    let examQs: Question[] = [];
    if (item.questions && item.questions.length > 0) {
      examQs = item.questions;
    } else {
      try {
        const res = await apiClient.fetch(`${API_BASE}/exams/${item.id}`);
        if (res.ok) {
          const detail = await res.json();
          if (Array.isArray(detail?.questions)) examQs = detail.questions;
        }
      } catch {}
    }
    if (examQs.length === 0) {
      onShowToast('warning', 'Thiếu dữ liệu câu hỏi', `Đề "${item.title}" chưa có câu hỏi chi tiết để xuất ${format.toUpperCase()}.`);
      return false;
    }

    const resolvedTitle = overrides?.examTitle || item.title;
    const resolvedUni = overrides?.universityName || item.university || universityName;
    const resolvedFac = overrides?.facultyName || item.faculty || facultyName;
    const resolvedSub = overrides?.subject || item.subject || subjectName;
    const resolvedDur = overrides?.duration || item.durationMinutes || examDuration || 60;
    const resolvedAns = overrides?.includeAnswerKey !== undefined ? overrides.includeAnswerKey : true;
    const resolvedExp = overrides?.includeExplanation !== undefined ? overrides.includeExplanation : true;
    const resolvedOmr = overrides?.includeOmrSheet !== undefined ? overrides.includeOmrSheet : (format === 'pdf' || format === 'docx');

    const codeToExport = (item.examCodes && item.examCodes[0]) || activeExamCode || '101';
    try {
      const ext = format === 'pdf' ? 'pdf' : format === 'bundle' ? 'zip' : 'docx';
      const quickFilename = `QuizGen_AI_${resolvedTitle.replace(/[^\w\s-]/g, '').slice(0, 28) || 'DeThi'}_${codeToExport}.${ext}`;
      const exportRes = await runCommand('exam.export', {
        bankAction: 'export',
        mode: 'api',
        executeApi: true,
        format,
        examId: item.id,
        examTitle: resolvedTitle,
        userId: currentUser?.id,
        filename: quickFilename,
        payload: {
          format,
          examCode: codeToExport,
          exam_code: codeToExport,
          code: codeToExport,
          universityName: resolvedUni,
          facultyName: resolvedFac,
          university: resolvedUni,
          faculty: resolvedFac,
          subjectName: resolvedSub,
          subject: resolvedSub,
          examTitle: resolvedTitle,
          durationMinutes: resolvedDur,
          config: {
            universityName: resolvedUni,
            facultyName: resolvedFac,
            subjectName: resolvedSub,
            examTitle: resolvedTitle,
            durationMinutes: resolvedDur,
            examCode: codeToExport,
            examCodes: item.examCodes || availableCodes,
            includeAnswerKey: resolvedAns,
            includeExplanation: resolvedExp,
            includeOmrSheet: resolvedOmr,
            format,
          },
          questions: examQs,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!exportRes.ok || !exportRes.data?.blob) throw new Error('Xuất file thất bại.');
      triggerDownload(exportRes.data.blob, exportRes.data.filename || quickFilename);
      onShowToast('success', `Đã xuất ${format.toUpperCase()}`, `Đã xuất trực tiếp đề "${item.title}" (${examQs.length} câu).`);
      return true;
    } catch (err: any) {
      onShowToast('error', 'Xuất đề thất bại', err?.message || 'Không thể kết nối máy chủ xuất đề.');
      return false;
    }
  };

  const handleDeleteSavedExam = async (id: string) => {
    const userExamsKey = getSavedExamsStorageKey(currentUser?.id);
    const snapshot = savedExams;
    setSavedExams((prev) => {
      const next = prev.filter((e) => e.id !== id);
      try {
        localStorage.setItem(userExamsKey, JSON.stringify(next));
      } catch (err) {
        console.warn('Không cập nhật được kho đề cục bộ:', err);
      }
      return next;
    });
    try {
      const delRes = await runCommand('exam.export', {
        bankAction: 'delete',
        mode: 'api',
        executeApi: true,
        examId: id,
        userId: currentUser?.id,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!delRes.ok) {
        setSavedExams(snapshot);
        try {
          localStorage.setItem(userExamsKey, JSON.stringify(snapshot));
        } catch (err) {
          console.warn('Không khôi phục được kho đề cục bộ:', err);
        }
        onShowToast('error', 'Xóa đề thi thất bại', delRes.error || 'Không thể xóa đề thi trên máy chủ.');
        return;
      }
      if (activeExamId === id) setActiveExamId('');
      onShowToast('info', 'Đã xóa bản ghi đề thi', 'Đã xóa đề thi khỏi danh sách đã lưu.');
    } catch (err: any) {
      setSavedExams(snapshot);
      try {
        localStorage.setItem(userExamsKey, JSON.stringify(snapshot));
      } catch (storageErr) {
        console.warn('Không khôi phục được kho đề cục bộ:', storageErr);
      }
      onShowToast('error', 'Xóa đề thi thất bại', err?.message || 'Lỗi kết nối máy chủ khi xóa đề thi.');
    }
  };

  const [shuffleCounter, setShuffleCounter] = useState<number>(1);

  useEffect(() => {
    if (currentUser?.university) {
      setUniversityName((prev) => prev || currentUser.university || '');
    }
    if (currentUser?.faculty || currentUser?.department) {
      setFacultyName((prev) => prev || currentUser.faculty || currentUser.department || '');
    }
  }, [currentUser]);

  useEffect(() => {
    if (!subjectName && questions.length > 0 && questions[0]?.textbookName) {
      setSubjectName(questions[0].textbookName.replace(/\.[^/.]+$/, ''));
    }
  }, [questions, subjectName]);

  useEffect(() => {
    if (selectedSubject !== 'all') {
      setSubjectName(selectedSubject.replace(/\.[^/.]+$/, ''));
    }
  }, [selectedSubject]);

  const isApplyingSyncMetaRef = useRef(false);
  // Đồng bộ meta đề thi từ cloud sync khi thiết bị khác vừa cập nhật
  useEffect(() => {
    if (!syncEpoch) return;
    try {
      const raw = localStorage.getItem(activeExamMetaKey);
      const parsed = raw ? JSON.parse(raw) : null;
      if (parsed) {
        isApplyingSyncMetaRef.current = true;
        if (parsed.examTitle) setExamTitle(String(parsed.examTitle));
        if (parsed.subjectName !== undefined) setSubjectName(String(parsed.subjectName || ''));
        if (parsed.facultyName) setFacultyName(String(parsed.facultyName));
        if (parsed.universityName) setUniversityName(String(parsed.universityName));
        if (parsed.examDuration && Number(parsed.examDuration) > 0) setExamDuration(Number(parsed.examDuration));
        if (Array.isArray(parsed.customExamCodes) && parsed.customExamCodes.length > 0) {
          setCustomExamCodes(parsed.customExamCodes.map((c: any) => String(c || '').trim()).filter(Boolean).slice(0, 12));
        } else if (parsed.examCodeCount && Number(parsed.examCodeCount) > 0) {
          setExamCodeCount(Number(parsed.examCodeCount));
        }
      }
    } catch {}
  }, [syncEpoch, activeExamMetaKey]);

  const didInitExamMetaRef = useRef(false);
  useEffect(() => {
    if (!didInitExamMetaRef.current) {
      didInitExamMetaRef.current = true;
      return;
    }
    if (isApplyingSyncMetaRef.current) {
      isApplyingSyncMetaRef.current = false;
      return;
    }
    try {
      const existingRaw = localStorage.getItem(activeExamMetaKey);
      const existingParsed = existingRaw ? JSON.parse(existingRaw) : {};
      localStorage.setItem(
        activeExamMetaKey,
        JSON.stringify({
          ...existingParsed,
          examTitle,
          subjectName,
          facultyName,
          universityName,
          examDuration,
          examCodeCount,
          customExamCodes,
          examStandard,
          partNumberingMode,
          includeOmrDefault: includeOmrSheet,
          examLanguageMode,
          customPaperConfig,
          activeExamId,
        })
      );
      window.dispatchEvent(new CustomEvent('quizgen:exam-meta-changed'));
    } catch {}
  }, [examTitle, subjectName, facultyName, universityName, examDuration, examCodeCount, customExamCodes, examStandard, partNumberingMode, includeOmrSheet, examLanguageMode, customPaperConfig, activeExamId, activeExamMetaKey]);

  useEffect(() => {
    setInternalLoadedQuestions(null);
  }, [questions]);

  // Tự động khôi phục bộ câu hỏi của đúng user nếu F5 trực tiếp tại Bước 4
  useEffect(() => {
    if ((!questions || questions.length === 0) && !internalLoadedQuestions && onLoadQuestions && currentUser?.id) {
      try {
        const uid = currentUser.id;
        const pendingKey = `quizgen_pending_review_questions_${uid}`;
        const questionsKey = `quizgen_questions_${uid}`;
        const savedStr =
          localStorage.getItem(questionsKey) ||
          localStorage.getItem(pendingKey) ||
          sessionStorage.getItem(pendingKey);
        if (savedStr) {
          const loaded = JSON.parse(savedStr);
          if (Array.isArray(loaded) && loaded.length > 0) {
            onLoadQuestions(loaded);
          }
        }
      } catch {}
    }
  }, [questions?.length, internalLoadedQuestions, onLoadQuestions, currentUser?.id]);

  const activeQuestionsPool =
    internalLoadedQuestions !== null
      ? internalLoadedQuestions
      : questions;
  const effectivePool = useMemo(
    () => filterBankEligibleQuestions(activeQuestionsPool),
    [activeQuestionsPool]
  );

  const subjects = Array.from(new Set(effectivePool.map((q) => q.textbookName)));

  const filteredQuestions = effectivePool.filter((q) => {
    const matchSearch =
      q.question.toLowerCase().includes(searchQuery.toLowerCase()) ||
      q.chapter.toLowerCase().includes(searchQuery.toLowerCase());
    const matchSubject = selectedSubject === 'all' || q.textbookName === selectedSubject;
    const matchBloom = selectedBloom === 'all' || q.bloomLevel === selectedBloom;
    return matchSearch && matchSubject && matchBloom;
  });

  const totalFiltered = filteredQuestions.length;
  const totalPages = Math.max(1, Math.ceil(totalFiltered / itemsPerPage));
  const currentDisplayPage = Math.min(currentPage, totalPages);
  const paginatedQuestions = useMemo(() => {
    const start = (currentDisplayPage - 1) * itemsPerPage;
    return filteredQuestions.slice(start, start + itemsPerPage);
  }, [filteredQuestions, currentDisplayPage, itemsPerPage]);

  const targetExamQuestions = useMemo(() => {
    if (selectedIds.length === 0) return effectivePool;
    const activeSelected = effectivePool.filter((q) => selectedIds.includes(q.id));
    return activeSelected.length > 0 ? activeSelected : effectivePool;
  }, [effectivePool, selectedIds]);

  // Generate shuffled exam variants with dynamic codes (101..10N), preserving Part/Section structure & configured shuffle mode
  const examVariants = useMemo(
    () =>
      buildExamVariants(availableCodes, targetExamQuestions, shuffleCounter, examStandard, {
        preserveSectionOrder: customPaperConfig.customSectionOrder,
        shuffleMode: customPaperConfig.shuffleMode,
      }),
    [availableCodes, targetExamQuestions, shuffleCounter, examStandard, customPaperConfig.customSectionOrder, customPaperConfig.shuffleMode]
  );

  const activeVariantQuestions = examVariants[activeExamCode] || [];

  const handleToggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSelectAll = () => {
    if (selectedIds.length === filteredQuestions.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(filteredQuestions.map((q) => q.id));
    }
  };

  const handleReshuffleCodes = () => {
    setShuffleCounter((c) => c + 1);
    onShowToast(
      'success',
      `Đã trộn mới ${examCodeCount} Mã đề (${availableCodes.join(', ')})`,
      `Thuật toán Fisher-Yates đã hoán vị thứ tự câu hỏi và phương án A/B/C/D cho cả ${examCodeCount} mã đề.`
    );
  };

  const handleQuickEditQuestion = (questionId: string, updatedData: any) => {
    const base =
      internalLoadedQuestions && internalLoadedQuestions.length > 0
        ? internalLoadedQuestions
        : questions;
    const updated = base.map((q) => {
      if (q.id === questionId) {
        if (typeof updatedData === 'string') {
          return { ...q, question: updatedData };
        }
        let mergedOptions = q.options;
        if (Array.isArray(updatedData.options)) {
          const existingOpts = q.options || [];
          const nextCorrectId = updatedData.correctAnswerId || q.correctAnswerId;
          const nextCorrectIds: string[] = Array.isArray(updatedData.correctAnswerIds)
            ? updatedData.correctAnswerIds
            : nextCorrectId
            ? [nextCorrectId]
            : [];
          const isMultiQ =
            (updatedData.questionType || q.questionType) === 'MULTIPLE_RESPONSE' ||
            nextCorrectIds.length > 1;
          // Preserve master option order when updating existing option texts AND refresh isCorrect cleanly
          const updatedOpts = existingOpts
            .filter((eo) => updatedData.options.some((uo: any) => uo.id === eo.id))
            .map((eo) => {
              const found = updatedData.options.find((uo: any) => uo.id === eo.id);
              const isCorr = isMultiQ ? nextCorrectIds.includes(eo.id) : eo.id === nextCorrectId;
              return found ? { ...eo, text: found.text, isCorrect: isCorr } : { ...eo, isCorrect: isCorr };
            });
          // Append newly added options
          updatedData.options.forEach((uo: any) => {
            if (!updatedOpts.some((eo) => eo.id === uo.id)) {
              const isCorr = isMultiQ ? nextCorrectIds.includes(uo.id) : uo.id === nextCorrectId;
              updatedOpts.push({ id: uo.id, label: uo.label, text: uo.text, isCorrect: isCorr });
            }
          });
          mergedOptions = updatedOpts.length > 0 ? updatedOpts : updatedData.options;
        }
        return {
          ...q,
          ...updatedData,
          options: mergedOptions,
        };
      }
      if (
        updatedData &&
        typeof updatedData === 'object' &&
        updatedData.passageData &&
        q.passageData?.id &&
        q.passageData.id === updatedData.passageData.id
      ) {
        return {
          ...q,
          passageData: {
            ...q.passageData,
            ...updatedData.passageData,
          },
        };
      }
      return q;
    });
    setInternalLoadedQuestions(updated);
    if (onLoadQuestions) {
      onLoadQuestions(updated);
    }
    // Đồng bộ câu hỏi vừa sửa sang cả các đề thi đã lưu có chứa cùng câu hỏi
    const updatedById = new Map(updated.map((item) => [item.id, item]));
    setSavedExams((prev) => {
      let changed = false;
      const nextSaved = prev.map((exam) => {
        if (!Array.isArray(exam.questions) || exam.questions.length === 0) return exam;
        let examChanged = false;
        const nextExamQs = exam.questions.map((eq) => {
          const matched = updatedById.get(eq.id);
          if (matched) {
            examChanged = true;
            return matched;
          }
          return eq;
        });
        if (!examChanged) return exam;
        changed = true;
        return { ...exam, questions: nextExamQs };
      });
      if (changed) {
        try {
          localStorage.setItem(getSavedExamsStorageKey(currentUser?.id), JSON.stringify(nextSaved));
        } catch {}
      }
      return changed ? nextSaved : prev;
    });
    // Không tăng shuffleCounter để tránh làm xáo trộn thứ tự toàn bộ câu hỏi và đáp án khi người dùng bấm Lưu sửa nhanh
    onShowToast('success', 'Đã cập nhật câu hỏi', 'Nội dung câu hỏi, đáp án và giải thích đã được lưu thành công.');
  };

  const handleRenameSectionTitle = (oldSectionTitle: string, newSectionTitle: string) => {
    const cleanNew = newSectionTitle.trim();
    if (!cleanNew) return;
    const base =
      internalLoadedQuestions && internalLoadedQuestions.length > 0
        ? internalLoadedQuestions
        : questions;
    const effectiveLang =
      examLanguageMode === 'auto'
        ? detectExamLanguage(base, subjectName, examTitle)
        : examLanguageMode;
    const isMixed = partitionExamQuestions(base, examStandard, customPaperConfig.customSectionOrder).hasMixedParts;
    const normalizedOld = normalizeSectionHeaderForExam(oldSectionTitle, isMixed, effectiveLang);
    const updated = base.map((q) => {
      const rawSec = (q.sectionTitle || '').trim();
      const qNorm = normalizeSectionHeaderForExam(q.sectionTitle, isMixed, effectiveLang);
      const matched =
        (oldSectionTitle === '__EMPTY_SECTION__' && !rawSec) ||
        rawSec === oldSectionTitle ||
        (normalizedOld && qNorm === normalizedOld);
      if (matched) {
        return { ...q, sectionTitle: cleanNew };
      }
      return q;
    });
    setInternalLoadedQuestions(updated);
    if (onLoadQuestions) {
      onLoadQuestions(updated);
    }
    onShowToast('success', 'Đã đổi tên tiêu đề phần', `Tiêu đề phần mới: "${cleanNew}" đã áp dụng cho toàn bộ mã đề.`);
  };

  const handleApplyStructuredQuestions = (updated: Question[], toastMsg?: string) => {
    setInternalLoadedQuestions(updated);
    if (onLoadQuestions) {
      onLoadQuestions(updated);
    }
    if (toastMsg) {
      onShowToast('success', 'Đã cập nhật cấu trúc đề thi', toastMsg);
    }
  };

  const handleAddQuestionInStudio = () => {
    const base =
      internalLoadedQuestions && internalLoadedQuestions.length > 0
        ? internalLoadedQuestions
        : questions;
    const lastSecTitle = base[base.length - 1]?.sectionTitle;
    const blankQ = createBlankQuestion({
      sectionTitle: lastSecTitle,
      questionType: 'SINGLE_CHOICE',
      subjectName: resolvedSubjectName,
    });
    const next = [...base, blankQ];
    handleApplyStructuredQuestions(next, 'Đã thêm 1 câu hỏi mới ở cuối đề. Bấm "Sửa" trên câu vừa thêm để biên tập.');
  };

  const handleDeleteQuestion = (questionId: string) => {
    const updated = activeQuestionsPool.filter((q) => q.id !== questionId);
    setInternalLoadedQuestions(updated);
    if (currentUser?.id) {
      try {
        const uid = currentUser.id;
        localStorage.setItem(`quizgen_questions_${uid}`, JSON.stringify(updated));
        localStorage.setItem(`quizgen_pending_review_questions_${uid}`, JSON.stringify(updated));
      } catch (err) {
        console.warn('Không lưu được danh sách câu hỏi sau khi xóa:', err);
      }
    }
    if (onLoadQuestions) {
      onLoadQuestions(updated);
    }
    setSelectedIds((prev) => prev.filter((id) => id !== questionId));
    if (expandedId === questionId) setExpandedId(null);
    onShowToast('info', 'Đã xóa câu hỏi', 'Câu hỏi đã được gỡ khỏi ngân hàng đề hiện tại.');
  };

  const triggerDownload = (blob: Blob, filename: string) => {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  const handlePrintExamPaper = () => {
    if (activeVariantQuestions.length === 0) {
      onShowToast('warning', 'Không có câu hỏi để in', 'Vui lòng nạp hoặc tạo câu hỏi trước khi in tờ đề.');
      return;
    }
    setPendingExportAction('print');
  };

  useEffect(() => {
    if (!activePrintJob) return;
    const timer = setTimeout(() => {
      const sourceEl = document.getElementById('quizgen-multi-print-source') || document.getElementById('printable-exam-paper');
      if (!sourceEl) {
        setActivePrintJob(null);
        return;
      }
      let printMount = document.getElementById('quizgen-dedicated-print-mount');
      if (!printMount) {
        printMount = document.createElement('div');
        printMount.id = 'quizgen-dedicated-print-mount';
        document.body.appendChild(printMount);
      }
      const clonedPrintContent = sourceEl.cloneNode(true) as HTMLElement;
      clonedPrintContent.classList.remove('hidden');
      printMount.replaceChildren(...Array.from(clonedPrintContent.childNodes));
      document.body.classList.add('quizgen-printing-exam');

      let cleaned = false;
      const cleanUp = () => {
        if (cleaned) return;
        cleaned = true;
        document.body.classList.remove('quizgen-printing-exam');
        if (printMount && printMount.parentNode) {
          printMount.parentNode.removeChild(printMount);
        }
        window.removeEventListener('afterprint', cleanUp);
        setActivePrintJob(null);
      };
      window.addEventListener('afterprint', cleanUp);
      window.print();
      setTimeout(cleanUp, 3000);
    }, 180);
    return () => clearTimeout(timer);
  }, [activePrintJob]);

  const handleDownloadAnswerKey = () => {
    const lines = [
      `QUIZGEN AI — BẢNG ĐÁP ÁN CHẤM THI & GIẢI THÍCH CHI TIẾT (${availableCodes.length} MÃ ĐỀ: ${availableCodes.join(', ')})`,
      `Đơn vị: ${universityName || 'TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM (UTH)'} — ${facultyName || 'KHOA CÔNG NGHỆ THÔNG TIN'}`,
      `Kỳ thi: ${examTitle}`,
      `Học phần: ${subjectName || (selectedSubject !== 'all' ? selectedSubject.replace(/\.[^/.]+$/, '') : targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần')}`,
      `Giảng viên: ${currentUser?.academicTitle || ''} ${currentUser?.fullName || 'Giảng viên'}`,
      `Ngày xuất: ${new Date().toLocaleString('vi-VN')}`,
      '========================================================================',
      'I. BẢNG ĐÁP ÁN NHANH THEO MÃ ĐỀ:',
      `Câu\t${availableCodes.map((c) => `Mã ${c}`).join('\t')}`,
      ...targetExamQuestions.map(
        (_, i) =>
          `Câu ${i + 1}\t  ${availableCodes.map((c) => examVariants[c]?.[i]?.correctLabel || 'A').join('\t  ')}`
      ),
      '\r\n========================================================================',
      'II. LỜI GIẢI CHI TIẾT (THEO MÃ ĐỀ ĐANG CHỌN ' + activeExamCode + '):',
      ...activeVariantQuestions.map(
        (q, i) => {
          const rubricStr = q.essayRubric?.length
            ? `\r\n- Thang điểm Rubric: ${q.essayRubric.map((r) => `${cleanMathForPlainText(r.step)} (${r.score}đ)`).join('; ')}`
            : '';
          const sampleStr = q.sampleAnswer ? `\r\n- Bài giải mẫu: ${cleanMathForPlainText(q.sampleAnswer)}` : '';
          const tfStr = q.statements?.length
            ? `\r\n- Chi tiết ý Đúng/Sai: ${q.statements.map((s, idx) => `${s.label || String.fromCharCode(97 + idx)}) ${cleanMathForPlainText(s.text)} [${s.isCorrect ? 'ĐÚNG' : 'SAI'}]`).join(' | ')}`
            : '';
          const matchStr = q.matchingPairs?.length
            ? `\r\n- Cặp ghép nối: ${q.matchingPairs.map((p, idx) => `${idx + 1}. ${cleanMathForPlainText(p.leftText)} ↔ ${cleanMathForPlainText(p.rightText)}`).join(' | ')}`
            : '';
          return `Câu ${i + 1} (Đáp án đúng: ${q.correctLabel}) [${q.bloomLevel}]:\r\n- Câu hỏi: ${cleanMathForPlainText(q.question)}${tfStr}${matchStr}${sampleStr}${rubricStr}\r\n- Giải thích: ${cleanMathForPlainText(q.explanation || '')}\r\n`;
        }
      ),
    ].join('\r\n');

    const blob = new Blob(['\uFEFF' + lines], { type: 'text/plain;charset=utf-8' });
    triggerDownload(blob, `QuizGen_AI_DapAn_${availableCodes.length}MaDe_${Date.now()}.txt`);
    onShowToast(
      'success',
      `Đã tải Bảng Đáp Án Chấm Thi (${availableCodes.length} Mã đề)`,
      `Tệp đáp án tổng hợp của ${availableCodes.length} mã đề (${availableCodes.join(', ')}) kèm lời giải đã được tải xuống.`
    );
  };

  const handleExportOmrOnly = async (overrideOmrMode?: 'single_shared' | 'per_variant'): Promise<boolean> => {
    if (targetExamQuestions.length === 0) {
      onShowToast('warning', 'Chưa có câu hỏi', 'Không có câu hỏi đã duyệt nào để xuất phiếu OMR.');
      return false;
    }
    setIsExporting('omr');
    try {
      const currentSubject =
        subjectName ||
        (selectedSubject !== 'all'
          ? selectedSubject.replace(/\.[^/.]+$/, '')
          : targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần');
      const resolvedOmrMode = overrideOmrMode || (availableCodes.length > 1 ? 'single_shared' : 'per_variant');
      const filename = `QuizGen_AI_Phieu_OMR_${availableCodes[0] || '101'}_${Date.now()}.pdf`;
      const exportRes = await runCommand('exam.export', {
        bankAction: 'export',
        mode: 'api',
        executeApi: true,
        format: 'omr',
        examTitle,
        userId: currentUser?.id,
        filename,
        payload: {
          format: 'omr',
          examCode: activeExamCode || availableCodes[0] || '101',
          selectedCodes: availableCodes,
          omrMode: resolvedOmrMode,
          sharedBlankCode: resolvedOmrMode === 'single_shared',
          universityName,
          facultyName,
          subjectName: currentSubject,
          examTitle,
          durationMinutes: examDuration,
          examStandard,
          partNumberingMode,
          includeOmrSheet: true,
          config: {
            universityName,
            facultyName,
            subjectName: currentSubject,
            examTitle,
            durationMinutes: examDuration,
            examCode: activeExamCode || availableCodes[0] || '101',
            examCodes: availableCodes,
            selectedCodes: availableCodes,
            examStandard,
            partNumberingMode,
            includeOmrSheet: true,
            omrMode: resolvedOmrMode,
            format: 'omr',
          },
          questions: activeVariantQuestions.length > 0 ? activeVariantQuestions : targetExamQuestions,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!exportRes.ok || !exportRes.data?.blob) {
        throw new Error(exportRes.error || 'Không xuất được phiếu OMR từ máy chủ.');
      }
      triggerDownload(exportRes.data.blob, exportRes.data.filename || filename);
      onShowToast('success', 'Đã tải Phiếu Tô OMR', 'Phiếu trả lời OMR chuẩn khổ A4 đã được tải xuống.');
      return true;
    } catch (err: any) {
      onShowToast('error', 'Xuất phiếu OMR thất bại', err?.message || 'Không thể kết nối máy chủ xuất OMR.');
      return false;
    } finally {
      setIsExporting(null);
    }
  };

  const handleExport = (format: 'docx' | 'pdf' | 'qti') => {
    if (
      format === 'qti' &&
      !getCachedSystemConfig().feature_flags.qti_export_enabled &&
      currentUser?.role !== 'admin'
    ) {
      setShowQtiMaintenanceModal(true);
      return;
    }
    if (targetExamQuestions.length === 0) {
      onShowToast('warning', 'Chưa có câu hỏi', 'Không có câu hỏi nào phù hợp để xuất đề thi.');
      return;
    }
    setPendingExportAction(format);
  };

  const handleConfirmExport = async (cfg: ExportConfirmConfig): Promise<boolean> => {
    const activeScope = cfg.partScope || exportPartScope;
    if (activeScope !== exportPartScope) {
      setExportPartScope(activeScope);
    }

    if (cfg.action === 'print') {
      setPendingExportAction(null);
      setActivePrintJob({
        codes: cfg.selectedCodes,
        includeAnswerKey: cfg.includeAnswerKey,
        includeExplanation: cfg.includeExplanation,
        variants: examVariants,
      });
      return true;
    }

    const format = cfg.action;
    const scopeSuffix =
      activeScope === 'separate_sheets'
        ? '_Tach2To'
        : activeScope === 'omr'
        ? '_TracNghiem'
        : activeScope === 'written'
        ? '_TuLuan'
        : '';
    const isMultiZip =
      ((cfg.selectedCodes.length > 1 || activeScope === 'separate_sheets') && cfg.mergeMode === 'zip') ||
      (format === 'qti' && cfg.selectedCodes.length > 1);
    const codeTag = cfg.selectedCodes.length === 1 ? `MaDe${cfg.selectedCodes[0]}` : `${cfg.selectedCodes.length}MaDe`;
    const filename =
      format === 'pdf'
        ? isMultiZip
          ? `QuizGen_AI_BoDe_PDF${scopeSuffix}_${codeTag}_${Date.now()}.zip`
          : `QuizGen_AI_DeThi_OMR${scopeSuffix}_${codeTag}_${Date.now()}.pdf`
        : format === 'qti'
        ? `QuizGen_AI_Moodle_QTI_${codeTag}_${Date.now()}.zip`
        : isMultiZip
        ? `QuizGen_AI_BoDe_Word${scopeSuffix}_${codeTag}_${Date.now()}.zip`
        : `QuizGen_AI_DeThi_Word${scopeSuffix}_${codeTag}_${Date.now()}.docx`;

    setIsExporting(format);
    try {
      const currentSubject =
        subjectName ||
        (selectedSubject !== 'all'
          ? selectedSubject.replace(/\.[^/.]+$/, '')
          : targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần');

      const scopeFilter = (list: ExamVariantQuestion[]) => {
        const partitioned = partitionExamQuestions(
          list as unknown as Question[],
          examStandard,
          customPaperConfig.customSectionOrder
        );
        return activeScope === 'omr'
          ? partitioned.omrQuestions
          : activeScope === 'written'
          ? partitioned.writtenQuestions
          : partitioned.orderedQuestions;
      };

      const selectedVariantsPayload = cfg.selectedCodes.map((code) => ({
        examCode: code,
        questions: scopeFilter(examVariants[code] || activeVariantQuestions),
      }));

      const primaryQuestions = selectedVariantsPayload[0]?.questions || [];
      if (primaryQuestions.length === 0) {
        onShowToast('warning', 'Không có câu hỏi thuộc phần đã chọn', 'Vui lòng chuyển phạm vi về Đầy đủ hoặc phần còn lại để xuất file.');
        return false;
      }

      const shouldIncludeOmr =
        (format === 'pdf' || format === 'docx') &&
        cfg.includeOmrSheet &&
        activeScope !== 'written' &&
        primaryQuestions.some((q) => resolveQuestionAnswerMode(q as any, examStandard) !== 'WRITTEN');

      const resolvedOmrMode = cfg.omrMode || 'single_shared';
      const exportRes = await runCommand('exam.export', {
        bankAction: 'export',
        mode: 'api',
        executeApi: true,
        format,
        examTitle,
        userId: currentUser?.id,
        filename,
        payload: {
          format,
          examCode: cfg.selectedCodes[0] || activeExamCode,
          exam_code: cfg.selectedCodes[0] || activeExamCode,
          code: cfg.selectedCodes[0] || activeExamCode,
          selectedCodes: cfg.selectedCodes,
          mergeMode: cfg.mergeMode,
          includeAnswerKey: cfg.includeAnswerKey,
          includeExplanation: cfg.includeExplanation,
          includeOmrSheet: shouldIncludeOmr,
          omrMode: resolvedOmrMode,
          universityName,
          facultyName,
          university: universityName,
          faculty: facultyName,
          subjectName: currentSubject,
          subject: currentSubject,
          examTitle,
          durationMinutes: examDuration,
          examStandard,
          partNumberingMode,
          variants: selectedVariantsPayload,
          config: {
            universityName,
            facultyName,
            university: universityName,
            faculty: facultyName,
            subjectName: currentSubject,
            subject: currentSubject,
            examTitle,
            durationMinutes: examDuration,
            examCode: cfg.selectedCodes[0] || activeExamCode,
            exam_code: cfg.selectedCodes[0] || activeExamCode,
            examCodeCount: availableCodes.length,
            examCodes: availableCodes,
            selectedCodes: cfg.selectedCodes,
            mergeMode: cfg.mergeMode,
            examStandard,
            partNumberingMode,
            exportPartScope: activeScope,
            examLanguage: examLanguageMode === 'auto'
              ? detectExamLanguage(primaryQuestions, currentSubject, examTitle)
              : examLanguageMode,
            customPaperConfig: {
              ...customPaperConfig,
              separatePartSheets: activeScope === 'separate_sheets',
            },
            shuffleQuestions: false,
            shuffleOptions: false,
            includeAnswerKey: cfg.includeAnswerKey,
            includeExplanation: cfg.includeExplanation,
            includeOmrSheet: shouldIncludeOmr,
            omrMode: resolvedOmrMode,
            baseExamCode: Number(cfg.selectedCodes[0] || activeExamCode) || 101,
            format,
          },
          questions: primaryQuestions,
        },
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });

      if (exportRes.data?.httpStatus === 403 && format === 'qti') {
        setPendingExportAction(null);
        setShowQtiMaintenanceModal(true);
        return false;
      }

      if (!exportRes.ok || !exportRes.data?.blob) {
        throw new Error(exportRes.error || `Máy chủ xuất đề phản hồi mã lỗi ${exportRes.data?.httpStatus || 500}.`);
      }

      void saveExamToStorageAndApi(format);
      triggerDownload(exportRes.data.blob, exportRes.data.filename || filename);
      setPendingExportAction(null);

      const formatLabels = {
        docx: 'Đề thi Microsoft Word (.docx)',
        pdf: 'Đề thi PDF Vector & OMR',
        qti: 'Gói câu hỏi LMS Moodle/QTI (.zip)',
      };

      onShowToast(
        'success',
        `Đã tải ${formatLabels[format]}`,
        `Đã xuất thành công "${filename}" (${cfg.selectedCodes.length} mã đề • ${primaryQuestions.length} câu/đề).`
      );
      return true;
    } catch (err: any) {
      onShowToast(
        'error',
        'Lỗi xuất đề thi từ máy chủ',
        err?.message || 'Không thể kết nối dịch vụ xuất bản đề thi. Vui lòng thử lại sau.'
      );
      return false;
    } finally {
      setIsExporting(null);
    }
  };

  const onQBankActionRef = useRef<(e: Event) => void>(() => {});
  onQBankActionRef.current = (e: Event) => {
      const d = (e as CustomEvent)?.detail || {};
      const act = String(d.bankAction || '').toLowerCase();
      const preserveScroll = () => {
        const prevTop = workspaceRef.current?.scrollTop ?? 0;
        window.requestAnimationFrame(() => {
          if (workspaceRef.current) {
            workspaceRef.current.scrollTop = prevTop;
          }
        });
      };
      const examStorageKey = getSavedExamsStorageKey(currentUser?.id);
      const findSaved = () =>
        savedExams.find(
          (item) =>
            (d.examId && item.id === d.examId) ||
            (d.examTitle && item.title.toLowerCase().includes(String(d.examTitle).toLowerCase()))
        );
      if (d.deletedExamId || (act === 'delete' && d.examId)) {
        const targetExamId = String(d.deletedExamId || d.examId);
        preserveScroll();
        setSavedExams((prev) => {
          const next = prev.filter((item) => item.id !== targetExamId);
          try {
            localStorage.setItem(examStorageKey, JSON.stringify(next));
          } catch {}
          return next;
        });
      }
      if (d.updatedExam && d.updatedExam.id) {
        const updExam = d.updatedExam;
        preserveScroll();
        setSavedExams((prev) => {
          const next = prev.map((item) => (item.id === updExam.id ? { ...item, ...updExam } : item));
          try {
            localStorage.setItem(examStorageKey, JSON.stringify(next));
          } catch {}
          return next;
        });
      }
      if (d.updatedQuestion && d.updatedQuestion.id) {
        const updQ = d.updatedQuestion as Question;
        preserveScroll();
        const updatedPool = activeQuestionsPool.map((q) =>
          q.id === updQ.id ? applyNormalizedQuestionPatch(q, updQ) : q
        );
        setInternalLoadedQuestions(updatedPool);
        if (onLoadQuestions) {
          onLoadQuestions(updatedPool);
        }
        setSavedExams((prev) => {
          let changed = false;
          const next = prev.map((exam) => {
            if (!Array.isArray(exam.questions) || exam.questions.length === 0) return exam;
            let examChanged = false;
            const nextQs = exam.questions.map((eq) => {
              if (eq.id === updQ.id) {
                examChanged = true;
                return applyNormalizedQuestionPatch(eq, updQ);
              }
              return eq;
            });
            if (!examChanged) return exam;
            changed = true;
            return { ...exam, questions: nextQs };
          });
          if (changed) {
            try {
              localStorage.setItem(examStorageKey, JSON.stringify(next));
            } catch {}
          }
          return changed ? next : prev;
        });
      }
      if (d.deletedQuestionId) {
        const delQId = String(d.deletedQuestionId);
        preserveScroll();
        const updatedPool = activeQuestionsPool.filter((q) => q.id !== delQId);
        setInternalLoadedQuestions(updatedPool);
        if (onLoadQuestions) {
          onLoadQuestions(updatedPool);
        }
        setSelectedIds((prev) => prev.filter((id) => id !== delQId));
        if (expandedId === delQId) setExpandedId(null);
        setSavedExams((prev) => {
          let changed = false;
          const next = prev.map((exam) => {
            if (!Array.isArray(exam.questions) || exam.questions.length === 0) return exam;
            const filtered = exam.questions.filter((eq) => eq.id !== delQId);
            if (filtered.length === exam.questions.length) return exam;
            changed = true;
            return { ...exam, questions: filtered, questionCount: filtered.length };
          });
          if (changed) {
            try {
              localStorage.setItem(examStorageKey, JSON.stringify(next));
            } catch {}
          }
          return changed ? next : prev;
        });
      }
      if (act === 'filter') {
        setViewMode('question_list');
        if (typeof d.keyword === 'string') setSearchQuery(d.keyword);
      } else if (act === 'reshuffle') {
        handleReshuffleCodes();
      } else if (act === 'view') {
        const match = findSaved();
        if (match) void handleLoadSavedExam(match);
        else setIsExamHistoryOpen(true);
      } else if (act === 'export') {
        if (typeof d.claim === 'function') d.claim();
        if (typeof d.examTitle === 'string' && d.examTitle.trim()) setExamTitle(d.examTitle.trim());
        if (typeof d.universityName === 'string' && d.universityName.trim()) setUniversityName(d.universityName.trim());
        if (typeof d.facultyName === 'string' && d.facultyName.trim()) setFacultyName(d.facultyName.trim());
        const subj = typeof d.subject === 'string' ? d.subject : typeof d.subjectName === 'string' ? d.subjectName : '';
        if (subj.trim()) setSubjectName(subj.trim());
        const durVal = Number(d.duration ?? d.durationMinutes ?? 0);
        if (durVal > 0) setExamDuration(durVal);
        const codeCntVal = Number(d.codeCount ?? 0);
        if (codeCntVal > 0) setExamCodeCount(codeCntVal);
        if (typeof d.includeAnswerKey === 'boolean') setDefaultIncludeAnswerKey(d.includeAnswerKey);
        if (typeof d.includeExplanation === 'boolean') setDefaultIncludeExplanation(d.includeExplanation);
        if (typeof d.includeOmrSheet === 'boolean') setIncludeOmrSheet(d.includeOmrSheet);
        if (d.examStandard === 'UNIVERSITY_ABCD' || d.examStandard === 'THPT_2025' || d.examStandard === 'GENERAL_PAPER') {
          setExamStandard(d.examStandard);
        }
        if (d.partScope === 'all' || d.partScope === 'separate_sheets' || d.partScope === 'omr' || d.partScope === 'written') {
          setExportPartScope(d.partScope);
        }

        const fmt =
          d.format === 'print'
            ? 'print'
            : d.format === 'omr'
            ? 'omr'
            : d.format === 'pdf'
            ? 'pdf'
            : d.format === 'qti'
            ? 'qti'
            : d.format === 'bundle'
            ? 'bundle'
            : 'docx';
        const requestedOmrMode: 'single_shared' | 'per_variant' | undefined =
          d.omrMode === 'per_variant' || d.omrMode === 'single_shared' ? d.omrMode : undefined;
        if (fmt === 'omr') {
          void (async () => {
            const exportedOk = await handleExportOmrOnly(requestedOmrMode);
            if (typeof d.ack === 'function') {
              d.ack({ ok: exportedOk, status: exportedOk ? 'exported' : 'failed', error: exportedOk ? undefined : 'Xuất phiếu OMR thất bại.' });
            }
          })();
          return;
        }
        if (fmt === 'print') {
          if (targetExamQuestions.length === 0) {
            onShowToast('warning', 'Chưa có câu hỏi', 'Ngân hàng Đề hiện chưa có câu hỏi nào để in.');
            if (typeof d.ack === 'function') d.ack({ ok: false, status: 'empty', error: 'Ngân hàng Đề hiện chưa có câu hỏi nào để in.' });
            return;
          }
          handlePrintExamPaper();
          if (typeof d.ack === 'function') d.ack({ ok: true, status: 'printed' });
          return;
        }
        const match = findSaved();
        const explicitExamId = typeof d.examId === 'string' ? d.examId.trim() : '';
        if (explicitExamId && !match && !d.useWorkspace) {
          const notFoundMsg = 'Không tìm thấy đề thi tương ứng trong Ngân hàng Đề để xuất.';
          onShowToast('warning', 'Không tìm thấy đề thi', notFoundMsg);
          if (typeof d.ack === 'function') {
            d.ack({ ok: false, status: 'not_found', error: notFoundMsg });
          }
          return;
        }
        if (match && (fmt === 'docx' || fmt === 'pdf' || fmt === 'bundle')) {
          void (async () => {
            const exportedOk = await handleQuickExportSavedExam(match, fmt, {
              examTitle: typeof d.examTitle === 'string' && d.examTitle.trim() ? d.examTitle.trim() : undefined,
              universityName: typeof d.universityName === 'string' && d.universityName.trim() ? d.universityName.trim() : undefined,
              facultyName: typeof d.facultyName === 'string' && d.facultyName.trim() ? d.facultyName.trim() : undefined,
              subject: subj.trim() || undefined,
              duration: durVal > 0 ? durVal : undefined,
              includeAnswerKey: typeof d.includeAnswerKey === 'boolean' ? d.includeAnswerKey : undefined,
              includeExplanation: typeof d.includeExplanation === 'boolean' ? d.includeExplanation : undefined,
              includeOmrSheet: typeof d.includeOmrSheet === 'boolean' ? d.includeOmrSheet : undefined,
            });
            if (typeof d.ack === 'function') {
              d.ack({
                ok: exportedOk,
                status: exportedOk ? 'exported' : 'failed',
                error: exportedOk ? undefined : `Xuất đề "${match.title}" thất bại.`,
              });
            }
          })();
        } else if (targetExamQuestions.length > 0) {
          const effAction: 'docx' | 'pdf' | 'qti' = fmt === 'bundle' ? 'qti' : fmt;
          const autoCfg: ExportConfirmConfig = {
            action: effAction,
            selectedCodes: [activeExamCode],
            mergeMode: 'single',
            includeAnswerKey: typeof d.includeAnswerKey === 'boolean' ? d.includeAnswerKey : defaultIncludeAnswerKey,
            includeExplanation: typeof d.includeExplanation === 'boolean' ? d.includeExplanation : defaultIncludeExplanation,
            includeOmrSheet: typeof d.includeOmrSheet === 'boolean' ? d.includeOmrSheet : includeOmrSheet,
            omrMode: requestedOmrMode || 'single_shared',
            partScope:
              d.partScope === 'all' || d.partScope === 'separate_sheets' || d.partScope === 'omr' || d.partScope === 'written'
                ? d.partScope
                : exportPartScope,
          };
          void (async () => {
            const exportedOk = await handleConfirmExport(autoCfg);
            if (typeof d.ack === 'function') {
              d.ack({
                ok: exportedOk,
                status: exportedOk ? 'exported' : 'failed',
                error: exportedOk ? undefined : 'Xuất đề thi thất bại.',
              });
            }
          })();
        } else {
          onShowToast('warning', 'Chưa có câu hỏi', 'Ngân hàng Đề hiện chưa có câu hỏi nào đã duyệt để xuất.');
          if (typeof d.ack === 'function') d.ack({ ok: false, status: 'empty', error: 'Ngân hàng Đề hiện chưa có câu hỏi nào đã duyệt để xuất.' });
        }
      }
  };

  useEffect(() => {
    const onQBankAction = (e: Event) => onQBankActionRef.current(e);
    window.addEventListener('quanta:qbank-action', onQBankAction);
    return () => window.removeEventListener('quanta:qbank-action', onQBankAction);
  }, []);

  const resolvedSubjectName =
    subjectName ||
    (selectedSubject !== 'all'
      ? selectedSubject.replace(/\.[^/.]+$/, '')
      : targetExamQuestions[0]?.textbookName?.replace(/\.[^/.]+$/, '') || 'Chưa đặt tên học phần');

  return (
    <div ref={workspaceRef} data-testid="qbank-main-workspace" className="flex-1 overflow-y-auto p-3 sm:p-5 md:p-6 space-y-3.5 sm:space-y-5">
      {/* Top Studio Header & Direct Output Bar for Lecturer */}
      <ExamStudioHeader
        universityName={universityName}
        onUniversityNameChange={setUniversityName}
        facultyName={facultyName}
        onFacultyNameChange={setFacultyName}
        subjectName={subjectName}
        onSubjectNameChange={setSubjectName}
        subjects={subjects}
        examTitle={examTitle}
        onExamTitleChange={setExamTitle}
        examCodeCount={examCodeCount}
        onExamCodeCountChange={setExamCodeCount}
        availableCodes={availableCodes}
        onCustomCodesChange={setCustomExamCodes}
        examDuration={examDuration}
        onExamDurationChange={setExamDuration}
        onReshuffleCodes={handleReshuffleCodes}
        savedExams={savedExams}
        onOpenExamHistory={() => setIsExamHistoryOpen(true)}
        targetQuestionsCount={targetExamQuestions.length}
        isExporting={isExporting}
        onExport={handleExport}
        onExportOmr={() => { void handleExportOmrOnly(); }}
        onSaveExam={() => { void handleSaveExamFromHeader(); }}
        onAssignToGroup={() => { void handleAssignToGroupFromHeader(); }}
        isSavingExam={isSavingExam}
        onDownloadAnswerKey={handleDownloadAnswerKey}
        viewMode={viewMode}
        onViewModeChange={setViewMode}
        availableCodesCount={availableCodes.length}
        filteredQuestionsCount={filteredQuestions.length}
      />

      {effectivePool.length === 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50/80 px-5 py-6 text-center space-y-2">
          <p className="text-sm font-bold text-amber-900">
            Chưa có câu hỏi nào đã được chốt duyệt để lập đề thi
          </p>
          <p className="text-xs text-amber-800/90 max-w-xl mx-auto">
            Bước 4 chỉ nhận các câu hỏi ở trạng thái Đã duyệt (approved) hoặc Đã khóa đề (locked_for_exam). Các câu chờ duyệt hoặc đã loại bỏ sẽ không được đưa vào đề thi hay phiếu OMR.
          </p>
          {onNavigate && (
            <button
              type="button"
              data-testid="qbank-empty-back-review-btn"
              onClick={() => onNavigate('review')}
              className="mt-1 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
            >
              Quay lại Bước 3: Kiểm duyệt câu hỏi
            </button>
          )}
        </div>
      )}

      {/* VIEW 1: LIVE A4 EXAM PAPER PREVIEW + OMR SHEET */}
      {viewMode === 'preview_paper' && (
        <PaperPreviewView
          activeExamCode={activeExamCode}
          availableCodes={availableCodes}
          onSelectExamCode={setActiveExamCode}
          onPrint={handlePrintExamPaper}
          universityName={universityName}
          facultyName={facultyName}
          examTitle={examTitle}
          subjectName={resolvedSubjectName}
          examDuration={examDuration}
          activeVariantQuestions={activeVariantQuestions}
          onImageClick={(url, caption) =>
            setLightboxData({ isOpen: true, url, caption })
          }
          onViewAnswerKey={() => setViewMode('answer_key')}
          onQuickEditQuestion={handleQuickEditQuestion}
          onDeleteQuestion={handleDeleteQuestion}
          onRenameSectionTitle={handleRenameSectionTitle}
          printConfig={activePrintJob}
          examStandard={examStandard}
          partNumberingMode={partNumberingMode}
          onPartNumberingModeChange={setPartNumberingMode}
          includeOmrSheet={includeOmrSheet}
          onIncludeOmrSheetChange={setIncludeOmrSheet}
          exportPartScope={exportPartScope}
          onExportPartScopeChange={setExportPartScope}
          examLanguageMode={examLanguageMode}
          onExamLanguageModeChange={setExamLanguageMode}
          customPaperConfig={customPaperConfig}
          onQuickPaperConfigChange={(patch) => setCustomPaperConfig((prev) => ({ ...prev, ...patch }))}
          onOpenStructureModal={(secKey) => {
            setFocusSectionKey(secKey || null);
            setIsStructureModalOpen(true);
          }}
          onAddQuestion={handleAddQuestionInStudio}
        />
      )}

      {/* VIEW 2: ANSWER KEY MATRIX FOR ALL DYNAMIC EXAM CODES */}
      {viewMode === 'answer_key' && (
        <AnswerKeyView
          availableCodes={availableCodes}
          targetExamQuestions={targetExamQuestions}
          examVariants={examVariants}
          onDownloadAnswerKey={handleDownloadAnswerKey}
        />
      )}

      {/* VIEW 3: QUESTION BANK LIST & FILTERS */}
      {viewMode === 'question_list' && (
        <QuestionListView
          searchQuery={searchQuery}
          onSearchQueryChange={setSearchQuery}
          selectedSubject={selectedSubject}
          onSubjectChange={setSelectedSubject}
          subjects={subjects}
          totalPoolCount={effectivePool.length}
          selectedBloom={selectedBloom}
          onBloomChange={setSelectedBloom}
          filteredQuestions={filteredQuestions}
          paginatedQuestions={paginatedQuestions}
          selectedIds={selectedIds}
          onToggleSelect={handleToggleSelect}
          onSelectAll={handleSelectAll}
          currentPage={currentPage}
          totalPages={totalPages}
          totalFiltered={totalFiltered}
          itemsPerPage={itemsPerPage}
          onPageChange={setCurrentPage}
          onItemsPerPageChange={setItemsPerPage}
          expandedId={expandedId}
          onToggleExpand={(id) => setExpandedId(expandedId === id ? null : id)}
          onViewDetail={(q) => {
            setDetailInitialEdit(false);
            setDetailQuestion(q);
          }}
          onEditQuestion={(q) => {
            setDetailInitialEdit(true);
            setDetailQuestion(q);
          }}
          onDeleteQuestion={handleDeleteQuestion}
          onImageClick={(url, caption) =>
            setLightboxData({ isOpen: true, url, caption })
          }
        />
      )}

      {/* VIEW 4: EXAM ANALYTICS & BLOOM MATRIX */}
      {viewMode === 'analytics' && (
        <ExamAnalyticsView
          questions={targetExamQuestions}
          examDuration={examDuration}
          subjectName={resolvedSubjectName}
          universityName={universityName}
        />
      )}

      {/* MODAL: KHO ĐỀ THI ĐÃ SINH & LỊCH SỬ ĐÓNG GÓI */}
      <SavedExamsModal
        isOpen={isExamHistoryOpen}
        onClose={() => setIsExamHistoryOpen(false)}
        savedExams={savedExams}
        onLoadExam={handleLoadSavedExam}
        onDeleteExam={handleDeleteSavedExam}
        onQuickExportExam={(exam, format) => { void handleQuickExportSavedExam(exam, format); }}
        onOpenAssignModal={(target) => setAssignTarget(target)}
        currentUser={currentUser}
        onShowToast={onShowToast}
      />

      {/* MODAL: QUẢN LÝ CẤU TRÚC PHẦN, CHUYỂN DẠNG & KHUNG ĐỀ */}
      <SectionStructureModal
        isOpen={isStructureModalOpen}
        onClose={() => setIsStructureModalOpen(false)}
        questions={effectivePool}
        onApplyQuestions={handleApplyStructuredQuestions}
        examStandard={examStandard}
        onExamStandardChange={(std) => setExamStandard(std)}
        paperConfig={customPaperConfig}
        onPaperConfigChange={setCustomPaperConfig}
        subjectName={resolvedSubjectName}
        initialFocusSectionKey={focusSectionKey}
      />

      {/* MODAL: XEM NỘI DUNG TRỰC TIẾP CÂU HỎI & CĂN CỨ RAG */}
      <QuestionDetailModal
        isOpen={!!detailQuestion}
        question={detailQuestion}
        initialEditMode={detailInitialEdit}
        onClose={() => {
          setDetailQuestion(null);
          setDetailInitialEdit(false);
        }}
        onSave={(updatedQ) => {
          handleQuickEditQuestion(updatedQ.id, updatedQ);
          setDetailQuestion(updatedQ);
        }}
      />

      {/* Image Lightbox Modal */}
      <ImageLightboxModal
        isOpen={lightboxData.isOpen}
        imageUrl={lightboxData.url}
        imageCaption={lightboxData.caption}
        onClose={() => setLightboxData({ isOpen: false, url: '', caption: '' })}
      />

      {/* Custom Export & Print Configuration Modal */}
      {(() => {
        const modalPart = partitionExamQuestions(targetExamQuestions, examStandard, customPaperConfig.customSectionOrder);
        return (
          <ExportConfigModal
            isOpen={pendingExportAction !== null}
            initialAction={pendingExportAction}
            availableCodes={availableCodes}
            activeExamCode={activeExamCode}
            hasOmrQuestions={modalPart.omrQuestions.length > 0}
            omrCount={modalPart.omrQuestions.length}
            writtenCount={modalPart.writtenQuestions.length}
            defaultPartScope={exportPartScope}
            defaultIncludeOmr={includeOmrSheet}
            defaultIncludeAnswerKey={defaultIncludeAnswerKey}
            defaultIncludeExplanation={defaultIncludeExplanation}
            isExporting={isExporting !== null}
            onClose={() => setPendingExportAction(null)}
            onConfirm={handleConfirmExport}
          />
        );
      })()}

      {/* QTI Maintenance Modal */}
      {showQtiMaintenanceModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden animate-in zoom-in-95 duration-150">
            <ModuleMaintenanceNotice
              moduleName="Xuất QTI LMS"
              compact
              actionSlot={
                <button
                  type="button"
                  data-testid="maintenance-qti-close-btn"
                  onClick={() => setShowQtiMaintenanceModal(false)}
                  className="px-5 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-xs transition-colors cursor-pointer"
                >
                  Đã hiểu
                </button>
              }
            />
          </div>
        </div>
      )}

      <AssignToStudyGroupModal
        isOpen={!!assignTarget}
        onClose={() => setAssignTarget(null)}
        currentUser={currentUser || null}
        questions={assignTarget?.questions || []}
        defaultTitle={assignTarget?.title || 'Đề ôn tập / Thi thử'}
        onShowToast={onShowToast}
      />
    </div>
  );
};
