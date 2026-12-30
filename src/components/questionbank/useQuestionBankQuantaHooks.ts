import React, { useEffect, useRef } from 'react';
import { Question, UserProfile } from '../../types';
import { ExamStandardMode } from '../../types/examBlueprint';
import { applyNormalizedQuestionPatch } from '../../utils/questionPatchNormalizer';
import { ExportConfirmConfig } from './ExportConfigModal';
import { SavedExamItem } from './types';
import { getSavedExamsStorageKey } from './useSavedExamsStore';

interface UseQuestionBankQuantaHooksParams {
  workspaceRef: React.RefObject<HTMLDivElement | null>;
  currentUser?: UserProfile | null;
  savedExams: SavedExamItem[];
  setSavedExams: React.Dispatch<React.SetStateAction<SavedExamItem[]>>;
  activeQuestionsPool: Question[];
  setInternalLoadedQuestions: React.Dispatch<React.SetStateAction<Question[] | null>>;
  onLoadQuestions?: (questions: Question[]) => void;
  setSelectedIds: React.Dispatch<React.SetStateAction<string[]>>;
  expandedId: string | null;
  setExpandedId: (id: string | null) => void;
  setViewMode: (m: 'preview_paper' | 'question_list' | 'answer_key' | 'analytics') => void;
  setSearchQuery: (q: string) => void;
  setIsExamHistoryOpen: (open: boolean) => void;
  setExamTitle: (v: string) => void;
  setUniversityName: (v: string) => void;
  setFacultyName: (v: string) => void;
  setSubjectName: (v: string) => void;
  setExamDuration: (v: number) => void;
  setExamCodeCount: (v: number) => void;
  setDefaultIncludeAnswerKey: (v: boolean) => void;
  setDefaultIncludeExplanation: (v: boolean) => void;
  setIncludeOmrSheet: (v: boolean) => void;
  setExamStandard: (v: ExamStandardMode) => void;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  setExportPartScope: (v: 'all' | 'separate_sheets' | 'omr' | 'written') => void;
  activeExamCode: string;
  defaultIncludeAnswerKey: boolean;
  defaultIncludeExplanation: boolean;
  includeOmrSheet: boolean;
  targetExamQuestions: Question[];
  handleReshuffleCodes: () => void;
  handleLoadSavedExam: (item: SavedExamItem) => Promise<void>;
  handlePrintExamPaper: () => void;
  handleExportOmrOnly: (overrideOmrMode?: 'single_shared' | 'per_variant') => Promise<boolean>;
  handleQuickExportSavedExam: (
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
  ) => Promise<boolean>;
  handleConfirmExport: (cfg: ExportConfirmConfig) => Promise<boolean>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useQuestionBankQuantaHooks(p: UseQuestionBankQuantaHooksParams) {
  const onQBankActionRef = useRef<(e: Event) => void>(() => {});

  onQBankActionRef.current = (e: Event) => {
    const d = (e as CustomEvent)?.detail || {};
    const act = String(d.bankAction || '').toLowerCase();
    const preserveScroll = () => {
      const prevTop = p.workspaceRef.current?.scrollTop ?? 0;
      window.requestAnimationFrame(() => {
        if (p.workspaceRef.current) p.workspaceRef.current.scrollTop = prevTop;
      });
    };
    const examStorageKey = getSavedExamsStorageKey(p.currentUser?.id);
    const findSaved = () =>
      p.savedExams.find(
        (item) =>
          (d.examId && item.id === d.examId) ||
          (d.examTitle && item.title.toLowerCase().includes(String(d.examTitle).toLowerCase()))
      );

    if (d.deletedExamId || (act === 'delete' && d.examId)) {
      const targetExamId = String(d.deletedExamId || d.examId);
      preserveScroll();
      p.setSavedExams((prev) => {
        const next = prev.filter((item) => item.id !== targetExamId);
        try {
          localStorage.setItem(examStorageKey, JSON.stringify(next));
        } catch (err) {
          console.warn('Không cập nhật được kho đề cục bộ:', err);
        }
        return next;
      });
    }
    if (d.updatedExam && d.updatedExam.id) {
      const updExam = d.updatedExam;
      preserveScroll();
      p.setSavedExams((prev) => {
        const next = prev.map((item) => (item.id === updExam.id ? { ...item, ...updExam } : item));
        try {
          localStorage.setItem(examStorageKey, JSON.stringify(next));
        } catch (err) {
          console.warn('Không cập nhật được kho đề cục bộ:', err);
        }
        return next;
      });
    }
    if (d.updatedQuestion && d.updatedQuestion.id) {
      const updQ = d.updatedQuestion as Question;
      preserveScroll();
      const updatedPool = p.activeQuestionsPool.map((q) => (q.id === updQ.id ? applyNormalizedQuestionPatch(q, updQ) : q));
      p.setInternalLoadedQuestions(updatedPool);
      p.onLoadQuestions?.(updatedPool);
      p.setSavedExams((prev) => {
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
          } catch (err) {
            console.warn('Không đồng bộ được đề đã lưu:', err);
          }
        }
        return changed ? next : prev;
      });
    }
    if (d.deletedQuestionId) {
      const delQId = String(d.deletedQuestionId);
      preserveScroll();
      const updatedPool = p.activeQuestionsPool.filter((q) => q.id !== delQId);
      p.setInternalLoadedQuestions(updatedPool);
      p.onLoadQuestions?.(updatedPool);
      p.setSelectedIds((prev) => prev.filter((id) => id !== delQId));
      if (p.expandedId === delQId) p.setExpandedId(null);
      p.setSavedExams((prev) => {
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
          } catch (err) {
            console.warn('Không cập nhật được đề sau xóa câu:', err);
          }
        }
        return changed ? next : prev;
      });
    }

    if (act === 'filter') {
      p.setViewMode('question_list');
      if (typeof d.keyword === 'string') p.setSearchQuery(d.keyword);
    } else if (act === 'reshuffle') {
      p.handleReshuffleCodes();
    } else if (act === 'view') {
      const match = findSaved();
      if (match) void p.handleLoadSavedExam(match);
      else p.setIsExamHistoryOpen(true);
    } else if (act === 'export') {
      if (typeof d.claim === 'function') d.claim();
      if (typeof d.examTitle === 'string' && d.examTitle.trim()) p.setExamTitle(d.examTitle.trim());
      if (typeof d.universityName === 'string' && d.universityName.trim()) p.setUniversityName(d.universityName.trim());
      if (typeof d.facultyName === 'string' && d.facultyName.trim()) p.setFacultyName(d.facultyName.trim());
      const subj = typeof d.subject === 'string' ? d.subject : typeof d.subjectName === 'string' ? d.subjectName : '';
      if (subj.trim()) p.setSubjectName(subj.trim());
      const durVal = Number(d.duration ?? d.durationMinutes ?? 0);
      if (durVal > 0) p.setExamDuration(durVal);
      const codeCntVal = Number(d.codeCount ?? 0);
      if (codeCntVal > 0) p.setExamCodeCount(codeCntVal);
      if (typeof d.includeAnswerKey === 'boolean') p.setDefaultIncludeAnswerKey(d.includeAnswerKey);
      if (typeof d.includeExplanation === 'boolean') p.setDefaultIncludeExplanation(d.includeExplanation);
      if (typeof d.includeOmrSheet === 'boolean') p.setIncludeOmrSheet(d.includeOmrSheet);
      if (d.examStandard === 'UNIVERSITY_ABCD' || d.examStandard === 'THPT_2025' || d.examStandard === 'GENERAL_PAPER') {
        p.setExamStandard(d.examStandard);
      }
      if (d.partScope === 'all' || d.partScope === 'separate_sheets' || d.partScope === 'omr' || d.partScope === 'written') {
        p.setExportPartScope(d.partScope);
      }

      const fmt =
        d.format === 'print' ? 'print'
          : d.format === 'omr' ? 'omr'
          : d.format === 'pdf' ? 'pdf'
          : d.format === 'qti' ? 'qti'
          : d.format === 'moodle_xml' || d.format === 'moodlexml' ? 'moodle_xml'
          : d.format === 'bundle' ? 'bundle'
          : 'docx';
      const requestedOmrMode: 'single_shared' | 'per_variant' | undefined =
        d.omrMode === 'per_variant' || d.omrMode === 'single_shared' ? d.omrMode : undefined;

      if (fmt === 'omr') {
        void (async () => {
          const exportedOk = await p.handleExportOmrOnly(requestedOmrMode);
          if (typeof d.ack === 'function') {
            d.ack({ ok: exportedOk, status: exportedOk ? 'exported' : 'failed', error: exportedOk ? undefined : 'Xuất phiếu OMR thất bại.' });
          }
        })();
        return;
      }
      if (fmt === 'print') {
        if (p.targetExamQuestions.length === 0) {
          p.onShowToast('warning', 'Chưa có câu hỏi', 'Ngân hàng Đề hiện chưa có câu hỏi nào để in.');
          if (typeof d.ack === 'function') d.ack({ ok: false, status: 'empty', error: 'Ngân hàng Đề hiện chưa có câu hỏi nào để in.' });
          return;
        }
        p.handlePrintExamPaper();
        if (typeof d.ack === 'function') d.ack({ ok: true, status: 'printed' });
        return;
      }
      const match = findSaved();
      const explicitExamId = typeof d.examId === 'string' ? d.examId.trim() : '';
      if (explicitExamId && !match && !d.useWorkspace) {
        const notFoundMsg = 'Không tìm thấy đề thi tương ứng trong Ngân hàng Đề để xuất.';
        p.onShowToast('warning', 'Không tìm thấy đề thi', notFoundMsg);
        if (typeof d.ack === 'function') d.ack({ ok: false, status: 'not_found', error: notFoundMsg });
        return;
      }
      if (match && (fmt === 'docx' || fmt === 'pdf' || fmt === 'bundle')) {
        void (async () => {
          const exportedOk = await p.handleQuickExportSavedExam(match, fmt, {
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
            d.ack({ ok: exportedOk, status: exportedOk ? 'exported' : 'failed', error: exportedOk ? undefined : `Xuất đề "${match.title}" thất bại.` });
          }
        })();
      } else if (p.targetExamQuestions.length > 0) {
        const effAction: 'docx' | 'pdf' | 'qti' | 'moodle_xml' = fmt === 'bundle' ? 'qti' : fmt;
        const autoCfg: ExportConfirmConfig = {
          action: effAction,
          selectedCodes: [p.activeExamCode],
          mergeMode: 'single',
          includeAnswerKey: typeof d.includeAnswerKey === 'boolean' ? d.includeAnswerKey : p.defaultIncludeAnswerKey,
          includeExplanation: typeof d.includeExplanation === 'boolean' ? d.includeExplanation : p.defaultIncludeExplanation,
          includeOmrSheet: typeof d.includeOmrSheet === 'boolean' ? d.includeOmrSheet : p.includeOmrSheet,
          omrMode: requestedOmrMode || 'single_shared',
          partScope:
            d.partScope === 'all' || d.partScope === 'separate_sheets' || d.partScope === 'omr' || d.partScope === 'written'
              ? d.partScope
              : p.exportPartScope,
        };
        void (async () => {
          const exportedOk = await p.handleConfirmExport(autoCfg);
          if (typeof d.ack === 'function') {
            d.ack({ ok: exportedOk, status: exportedOk ? 'exported' : 'failed', error: exportedOk ? undefined : 'Xuất đề thi thất bại.' });
          }
        })();
      } else {
        p.onShowToast('warning', 'Chưa có câu hỏi', 'Ngân hàng Đề hiện chưa có câu hỏi nào đã duyệt để xuất.');
        if (typeof d.ack === 'function') d.ack({ ok: false, status: 'empty', error: 'Ngân hàng Đề hiện chưa có câu hỏi nào đã duyệt để xuất.' });
      }
    }
  };

  useEffect(() => {
    const onQBankAction = (e: Event) => onQBankActionRef.current(e);
    window.addEventListener('quanta:qbank-action', onQBankAction);
    return () => window.removeEventListener('quanta:qbank-action', onQBankAction);
  }, []);
}
