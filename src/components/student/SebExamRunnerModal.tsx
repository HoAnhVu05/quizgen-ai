import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Flag,
  Lock,
  Maximize2,
  Send,
  ShieldAlert,
  X,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import MathRenderer from '../MathRenderer';

export interface SebAttemptPayload {
  id: string;
  assignmentId: string;
  title: string;
  mode: string;
  durationMinutes: number;
  answers?: Record<string, string>;
  questions: Array<{
    id: string;
    content: string;
    options: Array<string | { id?: string; label?: string; text?: string }>;
    type?: string;
    difficulty?: string;
  }>;
}

interface SebExamRunnerModalProps {
  attempt: SebAttemptPayload;
  onSubmitted: (attemptId: string, score: number) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const SebExamRunnerModal: React.FC<SebExamRunnerModalProps> = ({
  attempt,
  onSubmitted,
  onShowToast,
}) => {
  const [answersMap, setAnswersMap] = useState<Record<string, string>>(attempt.answers || {});
  const [flaggedIds, setFlaggedIds] = useState<string[]>([]);
  const [currentIdx, setCurrentIdx] = useState<number>(0);
  const [secondsLeft, setSecondsLeft] = useState<number>(Math.max(60, (attempt.durationMinutes || 45) * 60));
  const [outCount, setOutCount] = useState<number>(0);
  const [violationLocked, setViolationLocked] = useState<boolean>(false);
  const [lastViolationReason, setLastViolationReason] = useState<string>('');
  const [navFilter, setNavFilter] = useState<'all' | 'unanswered' | 'flagged'>('all');
  const [showConfirmSubmit, setShowConfirmSubmit] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);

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

  const requestSebFullscreen = useCallback(() => {
    try {
      if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
        void document.documentElement.requestFullscreen().catch(() => {});
      }
    } catch {}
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
            data?.detail || 'Quản trị viên đã khóa bài thi của bạn do vi phạm quy chế SEB.'
          );
          onSubmittedRef.current(attempt.id, 0);
        }
      } catch {}
    },
    [attempt.id]
  );

  // Enter fullscreen & block copy/shortcuts/tab-switch like Safe Exam Browser
  useEffect(() => {
    mountTimeRef.current = Date.now();
    requestSebFullscreen();

    const triggerViolation = (type: string, detail: string) => {
      if (isFinishedRef.current) return;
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
        triggerViolation('fullscreen_exit', 'Thoát chế độ toàn màn hình khóa thi (SEB)');
      }
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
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

    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('blur', onWindowBlur);
    document.addEventListener('fullscreenchange', onFullscreenChange);
    window.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('beforeunload', onBeforeUnload);

    const heartbeat = window.setInterval(() => {
      void syncProgressToServer();
    }, 5000);

    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('blur', onWindowBlur);
      document.removeEventListener('fullscreenchange', onFullscreenChange);
      window.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('beforeunload', onBeforeUnload);
      window.clearInterval(heartbeat);
      try {
        if (document.fullscreenElement && document.exitFullscreen) {
          void document.exitFullscreen().catch(() => {});
        }
      } catch {}
    };
  }, [requestSebFullscreen, syncProgressToServer]);

  const handleSubmit = useCallback(
    async (autoSubmitted = false) => {
      if (submitting || isFinishedRef.current) return;
      setSubmitting(true);
      isFinishedRef.current = true;
      try {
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
        onShowToast?.('error', 'Lỗi kết nối', 'Không thể gửi bài lên máy chủ.');
      } finally {
        setSubmitting(false);
        setShowConfirmSubmit(false);
      }
    },
    [attempt.id, onShowToast, onSubmitted, submitting]
  );

  // Countdown timer
  useEffect(() => {
    if (secondsLeft <= 0) return;
    const t = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          void handleSubmit(true);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(t);
  }, [secondsLeft, handleSubmit]);

  const handleSelectAnswer = (qId: string, opt: string) => {
    setAnswersMap((prev) => {
      const next = { ...prev, [qId]: opt };
      answersRef.current = next;
      return next;
    });
    void syncProgressToServer();
  };

  const handleToggleFlag = (qId: string) => {
    setFlaggedIds((prev) => {
      const next = prev.includes(qId) ? prev.filter((id) => id !== qId) : [...prev, qId];
      flaggedRef.current = next;
      return next;
    });
    void syncProgressToServer();
  };

  const handleJumpQuestion = (idx: number) => {
    if (idx < 0 || idx >= questions.length) return;
    setCurrentIdx(idx);
    currentIdxRef.current = idx;
    void syncProgressToServer();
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

  return (
    <div
      data-testid="seb-exam-runner-overlay"
      onContextMenu={(e) => e.preventDefault()}
      onCopy={(e) => e.preventDefault()}
      onCut={(e) => e.preventDefault()}
      onPaste={(e) => e.preventDefault()}
      className="fixed inset-0 z-[280] bg-[#f1f5f9] flex flex-col select-none overflow-hidden"
    >
      {/* Top Locked Exam Header */}
      <header className="bg-gradient-to-r from-slate-900 via-slate-900 to-[#0b383b] text-white shrink-0 shadow-md">
        <div className="h-14 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#008689] shadow-inner flex items-center justify-center shrink-0">
              <Lock className="w-4 h-4 text-white" />
            </div>
            <div className="min-w-0">
              <h2 className="text-xs sm:text-sm font-extrabold truncate">{attempt.title}</h2>
              <p className="text-[10px] text-slate-300 truncate">
                SEB Exam Lock · Câu {currentIdx + 1}/{questions.length} · Đã làm {questions.length - unansweredCount}/
                {questions.length}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {outCount > 0 && (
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

            <button
              type="button"
              data-testid="seb-fullscreen-btn"
              onClick={requestSebFullscreen}
              title="Vào lại chế độ toàn màn hình khóa thi (SEB)"
              className="w-9 h-9 rounded-xl bg-slate-800/90 hover:bg-slate-700 text-slate-200 inline-flex items-center justify-center cursor-pointer transition-colors"
            >
              <Maximize2 className="w-4 h-4" />
            </button>

            <button
              type="button"
              data-testid="seb-open-submit-btn"
              onClick={() => setShowConfirmSubmit(true)}
              title="Nộp bài thi"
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
        {/* Left: Question Navigator Matrix (Chưa làm tự bôi đỏ, gắn cờ màu vàng, đã làm màu xanh) */}
        <aside className="lg:w-76 bg-white/95 border-b lg:border-b-0 lg:border-r border-slate-200 p-3.5 sm:p-5 flex flex-col gap-3 shrink-0 overflow-y-auto max-h-44 lg:max-h-none">
          <div className="flex items-center justify-between gap-2">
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

          <div className="grid grid-cols-6 sm:grid-cols-10 lg:grid-cols-5 gap-2">
            {visibleIndices.map((idx) => {
              const q = questions[idx];
              const isAnswered = Boolean(answersMap[q.id]);
              const isFlagged = flaggedIds.includes(q.id);
              const isCurrent = idx === currentIdx;

              const cellClass = isFlagged
                ? 'bg-amber-100 border-amber-400 text-amber-900'
                : isAnswered
                ? 'bg-emerald-500 border-emerald-600 text-white shadow-2xs'
                : 'bg-rose-50 border-rose-300 text-rose-700';

              return (
                <button
                  key={q.id}
                  type="button"
                  data-testid="seb-nav-question-btn"
                  onClick={() => handleJumpQuestion(idx)}
                  title={`Câu ${idx + 1}${isFlagged ? ' (Đã gắn cờ)' : isAnswered ? ' (Đã làm)' : ' (Chưa làm)'}`}
                  className={`relative h-9 rounded-xl border text-xs font-extrabold flex items-center justify-center cursor-pointer transition-all ${cellClass} ${
                    isCurrent ? 'ring-2 ring-[#008689] ring-offset-2 scale-105' : 'hover:opacity-90'
                  }`}
                >
                  <span>{idx + 1}</span>
                  {isFlagged && (
                    <Flag className="w-3 h-3 text-amber-700 fill-amber-500 absolute -top-1.5 -right-1.5 drop-shadow-xs" />
                  )}
                </button>
              );
            })}
          </div>
        </aside>

        {/* Right: Single Question Focus Card */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-8 flex flex-col items-center bg-gradient-to-br from-slate-100 via-slate-50 to-teal-50/40">
          {currentQuestion ? (
            <div className="w-full max-w-3xl bg-white border border-slate-200/90 rounded-3xl shadow-lg shadow-slate-200/50 p-5 sm:p-8 space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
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
                      ? 'bg-amber-100 border-amber-400 text-amber-800 shadow-2xs'
                      : 'bg-slate-50 border-slate-200 text-slate-600 hover:bg-amber-50 hover:border-amber-300 hover:text-amber-700'
                  }`}
                >
                  <Flag className={`w-4 h-4 ${flaggedIds.includes(currentQuestion.id) ? 'fill-amber-500 text-amber-600' : ''}`} />
                  <span>{flaggedIds.includes(currentQuestion.id) ? 'Đã gắn cờ' : 'Gắn cờ'}</span>
                </button>
              </div>

              <div className="text-sm sm:text-base font-bold text-slate-900 leading-relaxed whitespace-pre-wrap">
                <MathRenderer content={currentQuestion.content} />
              </div>

              <div className="space-y-3">
                {(currentQuestion.options || []).map((opt, oIdx) => {
                  const optText =
                    typeof opt === 'string'
                      ? opt
                      : String(opt?.text ?? opt?.label ?? opt?.id ?? '');
                  const optLabel =
                    typeof opt === 'object' && opt?.label
                      ? String(opt.label)
                      : String.fromCharCode(65 + oIdx);
                  const chosen = answersMap[currentQuestion.id] === optText;
                  return (
                    <button
                      key={oIdx}
                      type="button"
                      data-testid="seb-option-btn"
                      onClick={() => handleSelectAnswer(currentQuestion.id, optText)}
                      className={`w-full p-4 rounded-2xl border text-left text-xs sm:text-sm transition-all cursor-pointer flex items-center gap-3.5 ${
                        chosen
                          ? 'border-[#008689] bg-teal-50/90 font-bold text-teal-950 shadow-sm ring-1 ring-[#008689]/30'
                          : 'border-slate-200 bg-slate-50/60 hover:bg-white hover:border-slate-300 hover:shadow-2xs text-slate-800'
                      }`}
                    >
                      <span
                        className={`w-7 h-7 rounded-xl border text-xs font-black flex items-center justify-center shrink-0 transition-colors ${
                          chosen
                            ? 'bg-[#008689] border-[#008689] text-white'
                            : 'bg-white border-slate-300 text-slate-600'
                        }`}
                      >
                        {optLabel}
                      </span>
                      <span className="flex-1 leading-relaxed">
                        <MathRenderer content={optText} inline />
                      </span>
                      {chosen && <CheckCircle2 className="w-4 h-4 text-[#008689] shrink-0" />}
                    </button>
                  );
                })}
              </div>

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

                <button
                  type="button"
                  data-testid="seb-next-question-btn"
                  disabled={currentIdx >= questions.length - 1}
                  onClick={() => handleJumpQuestion(currentIdx + 1)}
                  title="Câu tiếp theo"
                  className="px-3.5 h-10 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center gap-1.5 text-xs font-bold cursor-pointer disabled:opacity-40 transition-colors shadow-2xs"
                >
                  <span>Câu tiếp</span>
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          ) : null}
        </main>
      </div>

      {/* SEB Violation Lock Overlay (Khi phát hiện out tab / mất focus / thoát fullscreen) */}
      {violationLocked && (
        <div
          data-testid="seb-violation-lock-modal"
          className="fixed inset-0 z-[270] bg-rose-950/90 backdrop-blur-md flex items-center justify-center p-4"
        >
          <div className="bg-white rounded-2xl border-2 border-rose-500 shadow-2xl max-w-md w-full p-6 text-center space-y-4">
            <div className="w-14 h-14 rounded-2xl bg-rose-100 text-rose-600 flex items-center justify-center mx-auto">
              <ShieldAlert className="w-8 h-8" />
            </div>
            <h3 className="text-base font-black text-rose-700">CẢNH BÁO VI PHẠM KHÓA THI (SEB)</h3>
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
                className="w-12 h-12 rounded-2xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center shadow-md cursor-pointer"
              >
                <Maximize2 className="w-5 h-5" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Submit Confirmation Modal */}
      {showConfirmSubmit && (
        <div
          data-testid="seb-confirm-submit-modal"
          className="fixed inset-0 z-[265] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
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
                className="w-9 h-9 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 inline-flex items-center justify-center cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
              <button
                type="button"
                data-testid="seb-confirm-submit-btn"
                disabled={submitting}
                onClick={() => void handleSubmit(false)}
                title="Xác nhận nộp bài"
                className="w-9 h-9 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center cursor-pointer disabled:opacity-50"
              >
                <CheckCircle2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
