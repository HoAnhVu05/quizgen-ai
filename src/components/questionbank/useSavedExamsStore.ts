import { useCallback, useEffect, useRef, useState } from 'react';
import { Question, UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { SavedExamItem } from './types';

export function getSavedExamsStorageKey(uid?: string) {
  return `quizgen_saved_exams_${uid || 'guest'}`;
}

export function triggerExamBlobDownload(blob: Blob, filename: string) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(url), 1500);
}

interface UseSavedExamsStoreParams {
  currentUser?: UserProfile | null;
  examTitle: string;
  subjectName: string;
  facultyName: string;
  universityName: string;
  examDuration: number;
  examCodeCount: number;
  availableCodes: string[];
  activeExamCode: string;
  activeExamId: string;
  setActiveExamId: (id: string) => void;
  targetExamQuestions: Question[];
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useSavedExamsStore({
  currentUser,
  examTitle,
  subjectName,
  facultyName,
  universityName,
  examDuration,
  examCodeCount,
  availableCodes,
  activeExamCode,
  activeExamId,
  setActiveExamId,
  targetExamQuestions,
  onShowToast,
}: UseSavedExamsStoreParams) {
  const [isSavingExam, setIsSavingExam] = useState(false);
  const savedExamIdBySignatureRef = useRef<Record<string, string>>({});

  const [savedExams, setSavedExams] = useState<SavedExamItem[]>(() => {
    try {
      const stored = localStorage.getItem(getSavedExamsStorageKey(currentUser?.id));
      return stored ? JSON.parse(stored) : [];
    } catch {
      return [];
    }
  });
  const savedExamsRef = useRef<SavedExamItem[]>(savedExams);
  savedExamsRef.current = savedExams;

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
                const parsedTs = e.createdAt ? Date.parse(e.createdAt) : NaN;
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
                  createdAtTs: Number.isFinite(parsedTs) ? parsedTs : 0,
                  format: e.format || 'docx',
                });
              }
            });
            return Array.from(map.values()).sort((a, b) => {
              const tsDiff = (b.createdAtTs || 0) - (a.createdAtTs || 0);
              return tsDiff !== 0 ? tsDiff : b.id.localeCompare(a.id);
            });
          });
        }
      }
    } catch (err) {
      console.warn('Không tải được danh sách đề thi đã lưu:', err);
    }
  }, [currentUser?.id]);

  useEffect(() => {
    try {
      const stored = localStorage.getItem(getSavedExamsStorageKey(currentUser?.id));
      setSavedExams(stored ? JSON.parse(stored) : []);
    } catch {
      setSavedExams([]);
    }
    void fetchSavedExams();
  }, [currentUser?.id, fetchSavedExams]);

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
      createdAtTs: Date.now(),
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
        onShowToast('error', 'Lưu đề thi thất bại', saveRes.error || 'Không thể lưu đề thi lên máy chủ. Vui lòng thử lại.');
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
      } catch (err) {
        console.warn('Không tải được chi tiết đề thi:', err);
      }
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
      triggerExamBlobDownload(exportRes.data.blob, exportRes.data.filename || quickFilename);
      onShowToast('success', `Đã xuất ${format.toUpperCase()}`, `Đã xuất trực tiếp đề "${item.title}" (${examQs.length} câu).`);
      return true;
    } catch (err: any) {
      onShowToast('error', 'Xuất đề thất bại', err?.message || 'Không thể kết nối máy chủ xuất đề.');
      return false;
    }
  };

  const handleDeleteSavedExam = async (id: string) => {
    const userExamsKey = getSavedExamsStorageKey(currentUser?.id);
    const snapshot = savedExamsRef.current;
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

  return {
    savedExams,
    setSavedExams,
    isSavingExam,
    saveExamToStorageAndApi,
    handleQuickExportSavedExam,
    handleDeleteSavedExam,
  };
}
