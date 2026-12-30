import { useEffect, useRef, useState } from 'react';
import { Question, QuestionStatus, ScreenId, UserProfile } from '../types';
import apiClient, { API_BASE } from '../services/apiClient';
import { runCommand } from '../services/quantaCommandRegistry';
import {
  filterCleanQuestions,
  pullWorkspaceFromServer,
  pushWorkspaceToServer,
  readLocalExamMeta,
  readLocalUpdatedAt,
  writeLocalExamMeta,
  writeLocalUpdatedAt,
} from '../utils/workspaceSync';

export const getUserQuestionStorageKey = (uid?: string) => (uid ? `quizgen_questions_${uid}` : 'quizgen_questions');
export const getUserPendingQuestionStorageKey = (uid?: string) => (uid ? `quizgen_pending_review_questions_${uid}` : 'quizgen_pending_review_questions');

function loadQuestionsFromStorage(uid?: string): Question[] {
  try {
    const pendingStr = localStorage.getItem(getUserPendingQuestionStorageKey(uid));
    if (pendingStr) {
      const pending = JSON.parse(pendingStr);
      if (Array.isArray(pending) && pending.length > 0) return pending;
    }
    const saved = localStorage.getItem(getUserQuestionStorageKey(uid));
    if (saved) {
      const parsed = JSON.parse(saved);
      if (Array.isArray(parsed) && parsed.length > 0) {
        const filtered = parsed.filter((q: any) => q && !q.id?.startsWith('q-init-') && !['q-1', 'q-2', 'q-3', 'q-4'].includes(q.id) && q.textbookName !== 'GiaoTrinh_Chung.pdf');
        if (filtered.length > 0) return filtered;
      }
    }
    const sources = [uid ? `quizgen_saved_exams_${uid}` : 'quizgen_saved_exams', uid ? `quizgen_generation_history_${uid}` : 'quizgen_generation_history'];
    for (const key of sources) {
      const raw = localStorage.getItem(key);
      if (!raw) continue;
      const list = JSON.parse(raw);
      if (!Array.isArray(list) || list.length === 0) continue;
      const map = new Map<string, Question>();
      list.forEach((item: any) => { if (Array.isArray(item.questions)) item.questions.forEach((q: any) => { if (q?.id) map.set(q.id, q); }); });
      if (map.size > 0) {
        const recovered = Array.from(map.values());
        try { localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(recovered)); } catch {}
        return recovered;
      }
    }
  } catch {}
  return [];
}

interface UseWorkspaceQuestionsSyncParams {
  initialUserId?: string;
  currentUser: UserProfile | null;
  isAuthenticated: boolean;
  setCurrentScreen: (s: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useWorkspaceQuestionsSync({
  initialUserId, currentUser, isAuthenticated, setCurrentScreen, onShowToast,
}: UseWorkspaceQuestionsSyncParams) {
  const [questions, setQuestions] = useState<Question[]>(() => loadQuestionsFromStorage(initialUserId));
  const [activeReviewQuestion, setActiveReviewQuestion] = useState<Question | null>(null);
  const [workspaceSyncEpoch, setWorkspaceSyncEpoch] = useState(0);

  const hasInitialWorkspaceSyncedRef = useRef<string | null>(null);
  const skipNextCloudPushRef = useRef(false);
  const lastWorkspacePullRef = useRef(0);
  const cloudPushTimerRef = useRef<number | null>(null);
  const questionsRef = useRef<Question[]>(questions);
  questionsRef.current = questions;

  useEffect(() => {
    if (!currentUser?.id) { setQuestions([]); return; }
    setQuestions(loadQuestionsFromStorage(currentUser.id));
  }, [currentUser?.id]);

  useEffect(() => {
    const uid = currentUser?.id;
    if (questions.length > 0) {
      try {
        localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(questions));
        localStorage.setItem(getUserPendingQuestionStorageKey(uid), JSON.stringify(questions));
      } catch (e) {
        console.warn('[Auto-Save] Lỗi lưu nháp câu hỏi:', e);
      }
    } else if (isAuthenticated && uid && hasInitialWorkspaceSyncedRef.current === uid) {
      try {
        localStorage.setItem(getUserQuestionStorageKey(uid), '[]');
        localStorage.setItem(getUserPendingQuestionStorageKey(uid), '[]');
      } catch {}
    }
    if (!isAuthenticated || !uid) return;
    if (skipNextCloudPushRef.current) { skipNextCloudPushRef.current = false; return; }
    if (hasInitialWorkspaceSyncedRef.current !== uid) return;
    const nowMs = Date.now();
    writeLocalUpdatedAt(uid, nowMs);
    if (cloudPushTimerRef.current) window.clearTimeout(cloudPushTimerRef.current);
    cloudPushTimerRef.current = window.setTimeout(() => {
      void pushWorkspaceToServer(API_BASE, uid, questions, readLocalExamMeta(uid), nowMs);
    }, 600);
    return () => {
      if (cloudPushTimerRef.current) {
        window.clearTimeout(cloudPushTimerRef.current);
        cloudPushTimerRef.current = null;
      }
    };
  }, [questions, isAuthenticated, currentUser?.id]);

  useEffect(() => {
    if (!isAuthenticated || !currentUser?.id || currentUser.role === 'student' || currentUser.role === 'admin') {
      hasInitialWorkspaceSyncedRef.current = null;
      return;
    }
    const uid = currentUser.id;
    let isCancelled = false;

    const readCurrentLocalQs = (): Question[] => {
      if (questionsRef.current.length > 0) return filterCleanQuestions(questionsRef.current);
      try {
        const raw = localStorage.getItem(getUserPendingQuestionStorageKey(uid)) || localStorage.getItem(getUserQuestionStorageKey(uid));
        if (raw) return filterCleanQuestions(JSON.parse(raw));
      } catch {}
      return [];
    };

    const syncWorkspace = async (isInitialMount: boolean) => {
      const now = Date.now();
      if (!isInitialMount && now - lastWorkspacePullRef.current < 6000) return;
      lastWorkspacePullRef.current = now;
      const localQs = readCurrentLocalQs();
      const localUpdatedAt = readLocalUpdatedAt(uid);
      const server = await pullWorkspaceFromServer(API_BASE, uid);
      if (isCancelled) return;

      if (server && server.questions.length > 0 && (localQs.length === 0 || server.updatedAtMs > localUpdatedAt + 500)) {
        skipNextCloudPushRef.current = true;
        writeLocalUpdatedAt(uid, server.updatedAtMs);
        try {
          localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(server.questions));
          localStorage.setItem(getUserPendingQuestionStorageKey(uid), JSON.stringify(server.questions));
        } catch {}
        if (server.examMeta) { writeLocalExamMeta(uid, server.examMeta); setWorkspaceSyncEpoch((e) => e + 1); }
        setQuestions(server.questions);
        hasInitialWorkspaceSyncedRef.current = uid;
        if (localQs.length === 0) onShowToast('info', 'Đã đồng bộ bộ câu hỏi', `Đã tải ${server.questions.length} câu hỏi từ tài khoản của bạn.`);
        return;
      }
      if (localQs.length > 0 && (!server || server.questions.length === 0 || localUpdatedAt > server.updatedAtMs + 500)) {
        const stamp = localUpdatedAt || Date.now();
        writeLocalUpdatedAt(uid, stamp);
        await pushWorkspaceToServer(API_BASE, uid, localQs, readLocalExamMeta(uid), stamp);
        if (!isCancelled) hasInitialWorkspaceSyncedRef.current = uid;
        return;
      }
      if (server?.examMeta && server.updatedAtMs > localUpdatedAt + 500) {
        writeLocalUpdatedAt(uid, server.updatedAtMs); writeLocalExamMeta(uid, server.examMeta); setWorkspaceSyncEpoch((e) => e + 1);
      }
      if (localQs.length === 0 && (!server || server.questions.length === 0)) {
        try {
          const res = await apiClient.fetch(`${API_BASE}/questions?user_id=${encodeURIComponent(uid)}`, { headers: { 'X-User-Id': uid } });
          if (res.ok && !isCancelled) {
            const clean = filterCleanQuestions(await res.json());
            if (clean.length > 0) {
              skipNextCloudPushRef.current = true;
              writeLocalUpdatedAt(uid, Date.now());
              try {
                localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(clean));
                localStorage.setItem(getUserPendingQuestionStorageKey(uid), JSON.stringify(clean));
              } catch {}
              setQuestions(clean);
            }
          }
        } catch {}
      }
      hasInitialWorkspaceSyncedRef.current = uid;
    };

    void syncWorkspace(true);
    const onFocus = () => { if (document.visibilityState === 'visible') void syncWorkspace(false); };
    const onMetaChanged = () => {
      const stamp = Date.now();
      writeLocalUpdatedAt(uid, stamp);
      if (cloudPushTimerRef.current) window.clearTimeout(cloudPushTimerRef.current);
      cloudPushTimerRef.current = window.setTimeout(() => {
        void pushWorkspaceToServer(API_BASE, uid, questionsRef.current, readLocalExamMeta(uid), stamp);
      }, 600);
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    window.addEventListener('quizgen:exam-meta-changed', onMetaChanged);
    return () => { isCancelled = true; window.removeEventListener('focus', onFocus); document.removeEventListener('visibilitychange', onFocus); window.removeEventListener('quizgen:exam-meta-changed', onMetaChanged); };
  }, [isAuthenticated, currentUser?.id, currentUser?.role, onShowToast]);

  const persistQuestions = (next: Question[]) => {
    try {
      const uid = currentUser?.id;
      localStorage.setItem(getUserQuestionStorageKey(uid), JSON.stringify(next));
      localStorage.setItem(getUserPendingQuestionStorageKey(uid), JSON.stringify(next));
    } catch {}
  };

  const handleUpdateQuestion = async (updated: Question) => {
    const next = questionsRef.current.map((q) => (q.id === updated.id ? updated : q));
    questionsRef.current = next;
    setQuestions(next);
    persistQuestions(next);
    try {
      const cmdRes = await runCommand('exam.review', {
        action: 'patch_question', questionId: updated.id, userId: currentUser?.id,
        patch: {
          question: updated.question, questionType: updated.questionType, answerMode: updated.answerMode,
          points: updated.points, sectionId: updated.sectionId, sectionTitle: updated.sectionTitle,
          sectionOrder: updated.sectionOrder, examStandard: updated.examStandard, passageData: updated.passageData,
          options: updated.options, correctAnswerId: updated.correctAnswerId, correctAnswerIds: updated.correctAnswerIds,
          shortAnswer: updated.shortAnswer, sampleAnswer: updated.sampleAnswer, essayRubric: updated.essayRubric,
          statements: updated.statements, matchingPairs: updated.matchingPairs, answerLines: updated.answerLines,
          answerLineSpacing: updated.answerLineSpacing, answerLineWidthPct: updated.answerLineWidthPct,
          explanation: updated.explanation, bloomLevel: updated.bloomLevel, confidenceScore: updated.confidenceScore,
          textbookName: updated.textbookName, chapter: updated.chapter, status: updated.status,
          sourceChunkId: updated.sourceChunkId, imageUrl: updated.imageUrl, imageCaption: updated.imageCaption,
          imageWidthPct: updated.imageWidthPct, imagePositionPct: updated.imagePositionPct,
          imageAlign: updated.imageAlign, imageOffsetPct: updated.imageOffsetPct, hasFormula: updated.hasFormula,
        },
        skipVisual: true, skipNavigate: true, silentSync: true, skipStorageSync: true,
      });
      if (!cmdRes.ok) onShowToast('warning', 'Chưa đồng bộ được lên máy chủ', cmdRes.error || 'Thay đổi đã lưu cục bộ.');
    } catch (err: any) {
      onShowToast('warning', 'Lỗi đồng bộ câu hỏi', err?.message || 'Thay đổi đã lưu cục bộ.');
    }
  };

  const handleBatchApprove = async () => {
    const pendingIds = questionsRef.current.filter((q) => q.status === 'pending').map((q) => q.id);
    if (pendingIds.length === 0) return;
    const next = questionsRef.current.map((q) => (q.status === 'pending' ? { ...q, status: 'approved' as QuestionStatus } : q));
    questionsRef.current = next;
    setQuestions(next);
    persistQuestions(next);
    try {
      const cmdRes = await runCommand('exam.review', { action: 'approve_all', questionIds: pendingIds, includeLecturerId: false, skipVisual: true, skipNavigate: true, silentSync: true, skipStorageSync: true });
      if (!cmdRes.ok) onShowToast('warning', 'Chưa đồng bộ duyệt hàng loạt', cmdRes.error || 'Trạng thái đã lưu cục bộ.');
    } catch (err: any) {
      onShowToast('warning', 'Chưa đồng bộ duyệt hàng loạt', err?.message || 'Trạng thái đã lưu cục bộ.');
    }
  };

  const handleGenerateSuccess = (newQuestions?: Question[], targetScreen?: ScreenId, opts?: { append?: boolean }) => {
    if (newQuestions && newQuestions.length > 0) {
      const merged = opts?.append
        ? (() => {
            const existingIds = new Set(questions.map((q) => String(q.id || '')));
            const stamp = Date.now().toString(36);
            return [...questions, ...newQuestions.map((q, idx) => {
              const rawId = String(q.id || `q-${stamp}-${idx}`);
              const uniqueId = existingIds.has(rawId) ? `${rawId}-app-${stamp}-${idx}` : rawId;
              existingIds.add(uniqueId);
              return uniqueId === q.id ? q : { ...q, id: uniqueId };
            })];
          })()
        : newQuestions;
      setQuestions(merged); persistQuestions(merged);
    }
    const dest = targetScreen || 'review';
    setCurrentScreen(dest);
    try { localStorage.setItem('quizgen_active_screen', dest); sessionStorage.setItem('quizgen_active_screen', dest); } catch {}
  };

  const loadReviewQuestions = (loadedQs: Question[]) => { setQuestions(loadedQs); persistQuestions(loadedQs); };
  const loadBankQuestions = (loadedQs: Question[]) => { writeLocalUpdatedAt(currentUser?.id, Date.now()); setQuestions(loadedQs); persistQuestions(loadedQs); };

  return {
    questions, setQuestions, activeReviewQuestion, setActiveReviewQuestion, workspaceSyncEpoch,
    handleUpdateQuestion, handleBatchApprove, handleGenerateSuccess, loadReviewQuestions, loadBankQuestions,
  };
}
