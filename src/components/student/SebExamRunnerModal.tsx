import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Flag,
  Lock,
  LogOut,
  Maximize2,
  Menu,
  Send,
  ShieldAlert,
  X,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { SebQuestionBody, SebQuestionItem } from './SebQuestionBody';

export interface SebAttemptPayload {
  id: string;
  assignmentId: string;
  title: string;
  mode: string;
  durationMinutes: number;
  startedAt?: string;
  serverNow?: string;
  deadlineAt?: string | null;
  remainingSeconds?: number;
  outCount?: number;
  flaggedIds?: string[];
  currentQuestionIndex?: number;
  answers?: Record<string, string>;
  questions: SebQuestionItem[];
}

interface SebExamRunnerModalProps {
  attempt: SebAttemptPayload;
  onSubmitted: (attemptId: string, score: number) => void;
  onExited?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const SebExamRunnerModal: React.FC<SebExamRunnerModalProps> = ({
  attempt,
  onSubmitted,
  onExited,
  onShowToast,
}) => {
  const draftKey = `seb_draft_${attempt.id}`;
  const initialDraft = useMemo(() => {
    try {
      const raw = localStorage.getItem(draftKey);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }, [draftKey]);

  const computeInitialRemaining = () => {
    if (typeof attempt.remainingSeconds === 'number' && Number.isFinite(attempt.remainingSeconds)) {
      return Math.max(0, Math.floor(attempt.remainingSeconds));
    }
    if (attempt.deadlineAt && attempt.serverNow) {
      const diff = Date.parse(attempt.deadlineAt) - Date.parse(attempt.serverNow);
      if (Number.isFinite(diff)) return Math.max(0, Math.floor(diff / 1000));
    }
    if (attempt.deadlineAt) {
      const diff = Date.parse(attempt.deadlineAt) - Date.now();
      if (Number.isFinite(diff)) return Math.max(0, Math.floor(diff / 1000));
    }
    return Math.max(60, (attempt.durationMinutes || 45) * 60);
  };

  const [answersMap, setAnswersMap] = useState<Record<string, string>>(() => ({
    ...(attempt.answers || {}),
    ...(initialDraft?.answers && typeof initialDraft.answers === 'object' ? initialDraft.answers : {}),
  }));
  const [flaggedIds, setFlaggedIds] = useState<string[]>(() =>
    Array.isArray(attempt.flaggedIds) && attempt.flaggedIds.length > 0
      ? attempt.flaggedIds
      : Array.isArray(initialDraft?.flaggedIds)
      ? initialDraft.flaggedIds
      : []
  );
  const [currentIdx, setCurrentIdx] = useState<number>(() => {
    const serverIdx = typeof attempt.currentQuestionIndex === 'number' ? attempt.currentQuestionIndex - 1 : 0;
    const rawIdx = serverIdx > 0 ? serverIdx : Number(initialDraft?.currentIdx || 0);
    return Math.max(0, Math.min(Math.max(0, (attempt.questions?.length || 1) - 1), rawIdx));
  });
  const [secondsLeft, setSecondsLeft] = useState<number>(computeInitialRemaining);
  const [outCount, setOutCount] = useState<number>(() => Math.max(0, Number(attempt.outCount || 0)));
  const saveTimerRef = useRef<number | null>(null);
  const deadlineMsRef = useRef<number>(Date.now() + computeInitialRemaining() * 1000);
  const pendingOfflineSubmitRef = useRef<boolean>(false);
  const [violationLocked, setViolationLocked] = useState<boolean>(false);
  const [lastViolationReason, setLastViolationReason] = useState<string>('');
  const [navFilter, setNavFilter] = useState<'all' | 'unanswered' | 'flagged'>('all');
  const [showConfirmSubmit, setShowConfirmSubmit] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [showMobileNav, setShowMobileNav] = useState<boolean>(false);

  const isFinishedRef = useRef(false);
  const lastViolationTsRef = useRef(0);
  const mountTimeRef = useRef(Date.now());
  const wasFullscreenRef = useRef(false);
  const answersRef = useRef(answersMap);
  const flaggedRef = useRef(flaggedIds);
  const currentIdxRef = useRef(currentIdx);
  const outCountRef = useRef(outCount);
  const onSubmittedRef = useRef(onSubmitted);
  const onShowToastRef = useRef(onShowToast);

  answersRef.current = answersMap;
  flaggedRef.current = flaggedIds;
  currentIdxRef.current = currentIdx;
  outCountRef.current = outCount;
  onSubmittedRef.current = onSubmitted;
  onShowToastRef.current = onShowToast;

  const questions = attempt.questions || [];
  const currentQuestion = questions[currentIdx];
  const isPracticeMode = (attempt.mode || 'practice').toLowerCase() === 'practice';

  const requestSebFullscreen = useCallback(() => {
    void Promise.resolve()
      .then(() => {
        if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
          return document.documentElement.requestFullscreen();
        }
        return undefined;
      })
      .catch(() => {});
  }, []);

  const syncProgressToServer = useCallback(
    async (violationEvent?: { type: string; detail: string }) => {
      if (isFinishedRef.current) return;
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attempt.id)}/save`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            answers: answersRef.current,
            current_question_index: currentIdxRef.current + 1,
            flagged_ids: flaggedRef.current,
            out_count: outCountRef.current,
            violation_event: violationEvent
              ? { ...violationEvent, questionIndex: currentIdxRef.current + 1 }
              : undefined,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (typeof data?.outCount === 'number' && data.outCount > outCountRef.current) {
          setOutCount(data.outCount);
          outCountRef.current = data.outCount;
        }
        if (typeof data?.remainingSeconds === 'number' && Number.isFinite(data.remainingSeconds)) {
          deadlineMsRef.current = Date.now() + Math.max(0, data.remainingSeconds) * 1000;
        }
        if (data?.locked || data?.status === 'locked_by_admin') {
          isFinishedRef.current = true;
          try {
            if (document.fullscreenElement && document.exitFullscreen) {
              await document.exitFullscreen().catch(() => {});
            }
          } catch {}
          onShowToastRef.current?.(
            'error',
            'Bài thi đã bị khóa',
            data?.detail || 'Quản trị viên đã khóa bài thi của bạn do vi phạm quy chế phòng thi.'
          );
          onSubmittedRef.current(attempt.id, 0);
        }
      } catch {}
    },
    [attempt.id]
  );

  // Enter fullscreen & block copy/shortcuts/tab-switch ONLY in exam/mock_exam mode (practice mode is unlocked)
  useEffect(() => {
    mountTimeRef.current = Date.now();
    if (!isPracticeMode) {
      requestSebFullscreen();
    }

    const triggerViolation = (type: string, detail: string) => {
      if (isPracticeMode || isFinishedRef.current) return;
      const now = Date.now();
      if (now - mountTimeRef.current < 1500) return;
      if (now - lastViolationTsRef.current < 1500) return;
      lastViolationTsRef.current = now;

      setOutCount((prev) => {
        const next = prev + 1;
        outCountRef.current = next;
        return next;
      });
      setLastViolationReason(detail);
      setViolationLocked(true);
      void syncProgressToServer({ type, detail });
    };

    const onVisibilityChange = () => {
      if (document.hidden) {
        triggerViolation('tab_switch', 'Chuyển tab hoặc thu nhỏ trình duyệt khi đang làm bài');
      }
    };

    const onWindowBlur = () => {
      triggerViolation('window_blur', 'Rời khỏi cửa sổ làm bài thi (mất focus)');
    };

    const onFullscreenChange = () => {
      if (document.fullscreenElement) {
        wasFullscreenRef.current = true;
      } else if (wasFullscreenRef.current && !isFinishedRef.current) {
        triggerViolation('fullscreen_exit', 'Thoát chế độ toàn màn hình làm bài');
      }
    };

    const onKeyDown = (e: KeyboardEvent) => {
      if (isPracticeMode) return;
      const key = e.key.toLowerCase();
      const target = e.target as HTMLElement | null;
      const isEditable = Boolean(
        target && (target.tagName === 'TEXTAREA' || target.tagName === 'INPUT' || target.isContentEditable)
      );
      if (isEditable && (e.ctrlKey || e.metaKey) && ['a', 'c', 'v', 'x'].includes(key)) {
        return;
      }
      if (
        e.key === 'F12' ||
        ((e.ctrlKey || e.metaKey) && ['c', 'v', 'x', 'u', 's', 'p', 'a'].includes(key)) ||
        (e.ctrlKey && e.shiftKey && ['i', 'j', 'c'].includes(key))
      ) {
        e.preventDefault();
        e.stopPropagation();
      }
    };

    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!isFinishedRef.current) {
        e.preventDefault();
        e.returnValue = '';
      }
    };

    if (!isPracticeMode) {
      document.addEventListener('visibilitychange', onVisibilityChange);
      window.addEventListener('blur', onWindowBlur);
      document.addEventListener('fullscreenchange', onFullscreenChange);
      window.addEventListener('keydown', onKeyDown, true);
    }
    window.addEventListener('beforeunload', onBeforeUnload);

    const heartbeat = window.setInterval(() => {
      void syncProgressToServer();
    }, 5000);

    return () => {
      if (!isPracticeMode) {
        document.removeEventListener('visibilitychange', onVisibilityChange);
        window.removeEventListener('blur', onWindowBlur);
        document.removeEventListener('fullscreenchange', onFullscreenChange);
        window.removeEventListener('keydown', onKeyDown, true);
      }
      window.removeEventListener('beforeunload', onBeforeUnload);
      window.clearInterval(heartbeat);
      void Promise.resolve()
        .then(() => {
          if (document.fullscreenElement && document.exitFullscreen) {
            return document.exitFullscreen();
          }
          return undefined;
        })
        .catch(() => {});
    };
  }, [isPracticeMode, requestSebFullscreen, syncProgressToServer]);

  const handleExitPractice = useCallback(async () => {
    if (!isPracticeMode || isFinishedRef.current) return;
    isFinishedRef.current = true;
    try {
      await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attempt.id)}`, {
        method: 'DELETE',
      });
    } catch {}
    try {
      if (document.fullscreenElement && document.exitFullscreen) {
        await document.exitFullscreen().catch(() => {});
      }
    } catch {}
    onShowToastRef.current?.(
      'info',
      'Đã thoát ôn luyện',
      'Lượt ôn luyện chưa nộp không được tính vào số lần làm bài.'
    );
    if (onExited) onExited();
    else onSubmittedRef.current(attempt.id, 0);
  }, [attempt.id, isPracticeMode, onExited]);

  const handleSubmit = useCallback(
    async (autoSubmitted = false) => {
      if (submitting || isFinishedRef.current) return;
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
      setSubmitting(true);
      isFinishedRef.current = true;
      try {
        await syncProgressToServer();
        const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attempt.id)}/submit`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            answers: answersRef.current,
            auto_submitted: autoSubmitted,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          pendingOfflineSubmitRef.current = false;
          try { localStorage.removeItem(draftKey); } catch {}
          try {
            if (document.fullscreenElement && document.exitFullscreen) {
              await document.exitFullscreen().catch(() => {});
            }
          } catch {}
          const canScore = data?.result?.canViewScore !== false && (data?.result?.score ?? data?.score) !== null;
          const score = data?.result?.score ?? data?.score ?? 0;
          onShowToast?.(
            'success',
            'Đã nộp bài thi',
            canScore ? `Điểm số của bạn: ${score}/10` : 'Bài thi đã được ghi nhận (điểm đang được Giảng viên khóa).'
          );
          onSubmitted(attempt.id, canScore ? score : 0);
        } else {
          isFinishedRef.current = false;
          onShowToast?.('error', 'Lỗi nộp bài', data?.detail || 'Vui lòng thử lại.');
        }
      } catch {
        isFinishedRef.current = false;
        pendingOfflineSubmitRef.current = true;
        onShowToast?.('error', 'Lỗi kết nối', 'Mất mạng khi gửi bài. Hệ thống sẽ tự động nộp lại ngay khi có mạng.');
      } finally {
        setSubmitting(false);
        setShowConfirmSubmit(false);
      }
    },
    [attempt.id, draftKey, onShowToast, onSubmitted, submitting, syncProgressToServer]
  );

  // Tự động thử nộp lại khi kết nối mạng phục hồi
  const handleSubmitRef = useRef(handleSubmit);
  handleSubmitRef.current = handleSubmit;
  useEffect(() => {
    const onOnline = () => {
      if (pendingOfflineSubmitRef.current && !isFinishedRef.current) {
        void handleSubmitRef.current(true);
      }
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, []);

  // Single stable countdown interval synced against server deadline (anti-F5 & no dependency thrashing)
  useEffect(() => {
    let autoSubmittedFired = false;
    const t = window.setInterval(() => {
      if (isFinishedRef.current) return;
      const rem = Math.max(0, Math.ceil((deadlineMsRef.current - Date.now()) / 1000));
      setSecondsLeft(rem);
      if (rem <= 0 && !autoSubmittedFired) {
        autoSubmittedFired = true;
        void handleSubmitRef.current(true);
      }
    }, 1000);
    return () => {
      window.clearInterval(t);
      if (saveTimerRef.current !== null) {
        window.clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
    };
  }, []);

  const persistLocalDraft = useCallback(
    (nextAnswers: Record<string, string>, nextFlags: string[], nextIdx: number) => {
      try {
        localStorage.setItem(
          draftKey,
          JSON.stringify({ answers: nextAnswers, flaggedIds: nextFlags, currentIdx: nextIdx, savedAt: Date.now() })
        );
      } catch {
        // Ignore storage quota error
      }
    },
    [draftKey]
  );

  const scheduleDebouncedSave = useCallback(() => {
    if (saveTimerRef.current !== null) {
      window.clearTimeout(saveTimerRef.current);
    }
    saveTimerRef.current = window.setTimeout(() => {
      saveTimerRef.current = null;
      void syncProgressToServer();
    }, 800);
  }, [syncProgressToServer]);

  const handleSelectAnswer = (qId: string, opt: string) => {
    setAnswersMap((prev) => {
      const next = { ...prev, [qId]: opt };
      answersRef.current = next;
      persistLocalDraft(next, flaggedRef.current, currentIdxRef.current);
      return next;
    });
    scheduleDebouncedSave();
  };

  const handleToggleFlag = (qId: string) => {
    setFlaggedIds((prev) => {
      const next = prev.includes(qId) ? prev.filter((id) => id !== qId) : [...prev, qId];
      flaggedRef.current = next;
      persistLocalDraft(answersRef.current, next, currentIdxRef.current);
      return next;
    });
    scheduleDebouncedSave();
  };

  const handleJumpQuestion = (idx: number) => {
    if (idx < 0 || idx >= questions.length) return;
    setCurrentIdx(idx);
    currentIdxRef.current = idx;
    persistLocalDraft(answersRef.current, flaggedRef.current, idx);
    scheduleDebouncedSave();
  };

  const unansweredCount = useMemo(
    () => questions.filter((q) => !answersMap[q.id]).length,
    [questions, answersMap]
  );

  const visibleIndices = useMemo(() => {
    if (navFilter === 'unanswered') {
      return questions.map((q, idx) => (!answersMap[q.id] ? idx : -1)).filter((idx) => idx >= 0);
    }
    if (navFilter === 'flagged') {
      return questions.map((q, idx) => (flaggedIds.includes(q.id) ? idx : -1)).filter((idx) => idx >= 0);
    }
    return questions.map((_, idx) => idx);
  }, [questions, answersMap, flaggedIds, navFilter]);

  useEffect(() => {
    const onKeyNav = (e: KeyboardEvent) => {
      if (showConfirmSubmit || violationLocked) return;
      const tag = (document.activeElement?.tagName || '').toUpperCase();
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'ArrowLeft') {
        setCurrentIdx((p) => Math.max(0, p - 1));
      } else if (e.key === 'ArrowRight') {
        setCurrentIdx((p) => Math.min(questions.length - 1, p + 1));
      } else if ((e.key === 'f' || e.key === 'F') && currentQuestion) {
        setFlaggedIds((prev) =>
          prev.includes(currentQuestion.id)
            ? prev.filter((id) => id !== currentQuestion.id)
            : [...prev, currentQuestion.id]
        );
      }
    };
    window.addEventListener('keydown', onKeyNav);
    return () => window.removeEventListener('keydown', onKeyNav);
  }, [questions.length, currentQuestion, showConfirmSubmit, violationLocked]);

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  useEffect(() => {
    document.body.dataset.sebExamActive = 'true';
    window.dispatchEvent(new CustomEvent('quizgen:seb-exam-state', { detail: { active: true } }));
    return () => {
      delete document.body.dataset.sebExamActive;
      window.dispatchEvent(new CustomEvent('quizgen:seb-exam-state', { detail: { active: false } }));
    };
  }, []);

  const modalContent = (
    <div
      data-testid="seb-exam-runner-overlay"
      onContextMenu={isPracticeMode ? undefined : (e) => e.preventDefault()}
      onCopy={isPracticeMode ? undefined : (e) => e.preventDefault()}
      onCut={isPracticeMode ? undefined : (e) => e.preventDefault()}
      onPaste={isPracticeMode ? undefined : (e) => e.preventDefault()}
      className={`fixed inset-0 h-[100dvh] z-[9990] bg-[#f1f5f9] flex flex-col overflow-hidden pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] ${isPracticeMode ? '' : 'select-none'}`}
    >
      {/* Top Exam / Practice Header */}
      <header className="bg-gradient-to-r from-slate-900 via-slate-900 to-[#0b383b] text-white shrink-0 shadow-md">
        <div className="h-14 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
            <button
              type="button"
              data-testid="exam-mobile-nav-toggle-btn"
              onClick={() => setShowMobileNav(true)}
              title="Mở bảng câu hỏi"
              className="lg:hidden w-9 h-9 rounded-xl bg-slate-800/90 hover:bg-slate-700 text-white inline-flex items-center justify-center shrink-0 cursor-pointer transition-colors"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="hidden sm:flex w-9 h-9 rounded-xl bg-[#008689] shadow-inner items-center justify-center shrink-0">
              {isPracticeMode ? <CheckCircle2 className="w-4 h-4 text-white" /> : <Lock className="w-4 h-4 text-white" />}
            </div>
            <div className="min-w-0">
              <h2 className="text-xs sm:text-sm font-extrabold truncate">{attempt.title}</h2>
              <p className="text-[10px] text-slate-300 truncate">
                {isPracticeMode ? 'Chế độ ôn tập' : 'Phòng thi giám sát'} · Câu {currentIdx + 1}/{questions.length} · Đã làm{' '}
                {questions.length - unansweredCount}/{questions.length}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {!isPracticeMode && outCount > 0 && (
              <span
                title={`Hệ thống đã ghi nhận ${outCount} lần rời màn hình thi và đã báo về Giảng viên`}
                className="px-2.5 py-1 rounded-xl bg-rose-600 text-white text-[11px] font-black flex items-center gap-1 animate-pulse"
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>{outCount}</span>
              </span>
            )}

            <div
              className={`px-3 py-1.5 rounded-xl border font-mono text-xs sm:text-sm font-black flex items-center gap-1.5 ${
                secondsLeft <= 60
                  ? 'bg-rose-500/20 border-rose-400/50 text-rose-200 animate-pulse'
                  : 'bg-amber-400/15 border-amber-400/40 text-amber-300'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              <span>{formatTimer(secondsLeft)}</span>
            </div>

            {isPracticeMode && (
              <button
                type="button"
                data-testid="practice-exit-btn"
                onClick={() => void handleExitPractice()}
                title="Thoát ôn luyện (không tính lượt làm)"
                className="px-3 h-9 rounded-xl bg-slate-800/90 hover:bg-slate-700 text-slate-100 inline-flex items-center gap-1.5 text-xs font-bold cursor-pointer transition-colors"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Thoát</span>
              </button>
            )}

            <button
              type="button"
              data-testid="seb-open-submit-btn"
              onClick={() => setShowConfirmSubmit(true)}
              title="Nộp bài"
              className="px-3 h-9 rounded-xl bg-[#008689] hover:bg-[#00a0a4] text-white inline-flex items-center gap-1.5 text-xs font-bold shadow-sm cursor-pointer transition-colors"
            >
              <Send className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Nộp bài</span>
            </button>
          </div>
        </div>
        {/* Progress bar */}
        <div className="h-1 w-full bg-slate-800">
          <div
            className="h-full bg-gradient-to-r from-[#00b4b8] to-emerald-400 transition-all duration-300"
            style={{
              width: `${questions.length > 0 ? Math.round(((questions.length - unansweredCount) / questions.length) * 100) : 0}%`,
            }}
          />
        </div>
      </header>

      {/* Main 2-Column Exam Workspace */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden">
        {/* Left: Question Navigator Matrix (Desktop luôn hiện; Mobile mở qua nút 3 gạch góc trái trên cùng) */}
        <div
          className={
            showMobileNav
              ? 'fixed inset-0 z-[9995] flex bg-slate-950/60 backdrop-blur-sm lg:static lg:inset-auto lg:z-auto lg:bg-transparent lg:backdrop-blur-none lg:flex shrink-0'
              : 'hidden lg:flex shrink-0'
          }
        >
          <aside className="w-80 max-w-[85vw] lg:w-72 lg:max-w-none h-full bg-white lg:bg-white/95 border-r border-slate-200 shadow-2xl lg:shadow-none p-4 sm:p-5 flex flex-col gap-3 overflow-y-auto">
            <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-100 lg:pb-0 lg:border-b-0">
              <span className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">
                Bảng câu hỏi ({questions.length})
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  data-testid="seb-filter-unanswered-btn"
                  onClick={() => setNavFilter((p) => (p === 'unanswered' ? 'all' : 'unanswered'))}
                  title={navFilter === 'unanswered' ? 'Hiện tất cả câu hỏi' : 'Chỉ hiện các câu chưa làm (đang bôi đỏ)'}
                  className={`px-2 py-1 rounded-lg inline-flex items-center gap-1 border text-[11px] font-bold cursor-pointer transition-colors ${
                    navFilter === 'unanswered'
                      ? 'bg-rose-600 border-rose-600 text-white'
                      : 'bg-rose-50 border-rose-200 text-rose-600 hover:bg-rose-100'
                  }`}
                >
                  <AlertTriangle className="w-3 h-3" />
                  <span>{unansweredCount}</span>
                </button>
                <button
                  type="button"
                  data-testid="seb-filter-flagged-btn"
                  onClick={() => setNavFilter((p) => (p === 'flagged' ? 'all' : 'flagged'))}
                  title={navFilter === 'flagged' ? 'Hiện tất cả câu hỏi' : 'Chỉ hiện các câu đã gắn cờ'}
                  className={`px-2 py-1 rounded-lg inline-flex items-center gap-1 border text-[11px] font-bold cursor-pointer transition-colors ${
                    navFilter === 'flagged'
                      ? 'bg-amber-500 border-amber-500 text-white'
                      : 'bg-amber-50 border-amber-200 text-amber-700 hover:bg-amber-100'
                  }`}
                >
                  <Flag className="w-3 h-3" />
                  <span>{flaggedIds.length}</span>
                </button>
                <button
                  type="button"
                  data-testid="exam-mobile-nav-close-btn"
                  onClick={() => setShowMobileNav(false)}
                  title="Đóng bảng câu hỏi"
                  className="lg:hidden w-7 h-7 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 inline-flex items-center justify-center cursor-pointer ml-0.5"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-1.5 text-[10px] font-bold">
              <div className="px-2 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-center">
                Đã làm: {questions.length - unansweredCount}
              </div>
              <div className="px-2 py-1.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-center">
                Chưa làm: {unansweredCount}
              </div>
              <div className="px-2 py-1.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-center">
                Gắn cờ: {flaggedIds.length}
              </div>
            </div>

            <div className="grid grid-cols-5 gap-2">
              {visibleIndices.map((idx) => {
                const q = questions[idx];
                const isAnswered = Boolean(answersMap[q.id]);
                const isFlagged = flaggedIds.includes(q.id);
                const isCurrent = idx === currentIdx;

                const cellClass = isFlagged
                  ? 'bg-amber-100 border-amber-400 text-amber-900'
                  : isAnswered
                  ? 'bg-emerald-500 border-emerald-600 text-white shadow-sm'
                  : 'bg-rose-50 border-rose-300 text-rose-700';

                return (
                  <button
                    key={q.id}
                    type="button"
                    data-testid="seb-nav-question-btn"
                    onClick={() => {
                      handleJumpQuestion(idx);
                      setShowMobileNav(false);
                    }}
                    title={`Câu ${idx + 1}${isFlagged ? ' (Đã gắn cờ)' : isAnswered ? ' (Đã làm)' : ' (Chưa làm)'}`}
                    className={`relative h-9 rounded-xl border text-xs font-extrabold flex items-center justify-center cursor-pointer transition-all ${cellClass} ${
                      isCurrent ? 'ring-2 ring-[#008689] ring-offset-2 scale-105' : 'hover:opacity-90'
                    }`}
                  >
                    <span>{idx + 1}</span>
                    {isFlagged && (
                      <Flag className="w-3 h-3 text-amber-700 fill-amber-500 absolute -top-1.5 -right-1.5 drop-shadow-sm" />
                    )}
                  </button>
                );
              })}
            </div>
          </aside>
          {showMobileNav && <div className="flex-1 lg:hidden" onClick={() => setShowMobileNav(false)} />}
        </div>

        {/* Right: Full-Width Borderless Exam Workspace */}
        <main className="flex-1 overflow-y-auto bg-white flex flex-col">
          {currentQuestion ? (
            <div className="w-full flex-1 px-5 sm:px-8 py-4 sm:py-6 space-y-5">
              {currentQuestion.sectionTitle && (
                <div className="text-sm sm:text-base font-extrabold text-slate-950 tracking-wide uppercase">
                  {currentQuestion.sectionTitle}
                </div>
              )}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3.5">
                <div className="flex items-center gap-2">
                  <span className="px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-black">
                    Câu {currentIdx + 1} / {questions.length}
                  </span>
                  <span
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold border ${
                      answersMap[currentQuestion.id]
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-rose-50 text-rose-700 border-rose-300'
                    }`}
                  >
                    {answersMap[currentQuestion.id] ? 'Đã chọn đáp án' : 'Chưa làm'}
                  </span>
                </div>

                <button
                  type="button"
                  data-testid="seb-flag-question-btn"
                  onClick={() => handleToggleFlag(currentQuestion.id)}
                  title={flaggedIds.includes(currentQuestion.id) ? 'Bỏ gắn cờ câu này' : 'Gắn cờ xem lại câu này'}
                  className={`px-3.5 py-1.5 rounded-xl border text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer transition-all ${
                    flaggedIds.includes(currentQuestion.id)
                      ? 'bg-amber-100 border-amber-400 text-amber-800 shadow-sm'
                      : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-amber-50 hover:border-amber-300 hover:text-amber-700'
                  }`}
                >
                  <Flag className={`w-4 h-4 ${flaggedIds.includes(currentQuestion.id) ? 'fill-amber-500 text-amber-600' : ''}`} />
                  <span>{flaggedIds.includes(currentQuestion.id) ? 'Đã gắn cờ' : 'Gắn cờ'}</span>
                </button>
              </div>

              <SebQuestionBody
                question={currentQuestion}
                rawAnswer={answersMap[currentQuestion.id] || ''}
                onChangeAnswer={handleSelectAnswer}
              />

              {/* Prev / Next Footer */}
              <div className="pt-4 border-t border-slate-100 flex items-center justify-between">
                <button
                  type="button"
                  data-testid="seb-prev-question-btn"
                  disabled={currentIdx <= 0}
                  onClick={() => handleJumpQuestion(currentIdx - 1)}
                  title="Câu trước"
                  className="px-3.5 h-10 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 inline-flex items-center gap-1.5 text-xs font-bold cursor-pointer disabled:opacity-40 transition-colors"
                >
                  <ChevronLeft className="w-4 h-4" />
                  <span>Câu trước</span>
                </button>

                <span className="text-xs font-mono font-bold text-slate-400">
                  {currentIdx + 1} / {questions.length}
                </span>

                {currentIdx >= questions.length - 1 ? (
                  <button
                    type="button"
                    data-testid="seb-footer-submit-btn"
                    onClick={() => setShowConfirmSubmit(true)}
                    title="Nộp bài"
                    className="px-4 h-10 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center gap-1.5 text-xs font-bold cursor-pointer transition-colors shadow-sm"
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span>Nộp bài</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    data-testid="seb-next-question-btn"
                    onClick={() => handleJumpQuestion(currentIdx + 1)}
                    title="Câu tiếp theo"
                    className="px-3.5 h-10 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center gap-1.5 text-xs font-bold cursor-pointer transition-colors shadow-sm"
                  >
                    <span>Câu tiếp</span>
                    <ChevronRight className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>
          ) : null}
        </main>
      </div>

      {/* Violation Lock Overlay (Chỉ áp dụng khi làm bài thi thử bị mất focus / thoát fullscreen) */}
      {!isPracticeMode && violationLocked && (
        <div
          data-testid="seb-violation-lock-modal"
          className="fixed inset-0 z-[9996] bg-rose-950/90 backdrop-blur-md flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border-2 border-rose-500 shadow-2xl max-w-md w-full p-6 text-center space-y-4">
            <div className="w-14 h-14 rounded-2xl bg-rose-100 text-rose-600 flex items-center justify-center mx-auto">
              <ShieldAlert className="w-8 h-8" />
            </div>
            <h3 className="text-base font-black text-rose-700">CẢNH BÁO VI PHẠM QUY CHẾ PHÒNG THI</h3>
            <p className="text-xs text-slate-700 leading-relaxed">
              {lastViolationReason}. Hệ thống đã ghi nhận lần thoát thứ <strong>{outCount}</strong> và gửi cảnh báo
              trực tiếp tới Giảng viên giám sát.
            </p>
            <div className="flex justify-center pt-2">
              <button
                type="button"
                data-testid="seb-resume-lock-btn"
                onClick={() => {
                  requestSebFullscreen();
                  setViolationLocked(false);
                }}
                title="Quay lại toàn màn hình để tiếp tục làm bài"
                className="px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center justify-center gap-2 shadow-md cursor-pointer"
              >
                <Maximize2 className="w-4 h-4 shrink-0" />
                <span>Quay lại làm bài</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Submit Confirmation Modal */}
      {showConfirmSubmit && (
        <div
          data-testid="seb-confirm-submit-modal"
          className="fixed inset-0 z-[9997] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-sm w-full p-5 space-y-4">
            <h3 className="text-sm font-extrabold text-slate-900">Xác nhận nộp bài thi</h3>
            <div className="space-y-1.5 text-xs text-slate-600">
              <p>
                • Đã trả lời: <strong className="text-emerald-700">{questions.length - unansweredCount}</strong> /{' '}
                {questions.length} câu
              </p>
              {unansweredCount > 0 && (
                <p className="text-rose-600 font-bold">
                  • Còn {unansweredCount} câu chưa làm (đang bôi đỏ)!
                </p>
              )}
              {flaggedIds.length > 0 && (
                <p className="text-amber-700 font-semibold">• Đang gắn cờ {flaggedIds.length} câu</p>
              )}
            </div>
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                data-testid="seb-confirm-cancel-btn"
                onClick={() => setShowConfirmSubmit(false)}
                title="Quay lại làm tiếp"
                className="px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold inline-flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <X className="w-3.5 h-3.5 shrink-0" />
                <span>Quay lại làm tiếp</span>
              </button>
              <button
                type="button"
                data-testid="seb-confirm-submit-btn"
                disabled={submitting}
                onClick={() => void handleSubmit(false)}
                title="Xác nhận nộp bài"
                className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                <span>Xác nhận nộp bài</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );

  if (typeof document !== 'undefined') {
    return createPortal(modalContent, document.body);
  }
  return modalContent;
};
