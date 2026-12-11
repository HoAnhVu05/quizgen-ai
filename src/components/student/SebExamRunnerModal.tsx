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
  const [showOnlyUnanswered, setShowOnlyUnanswered] = useState<boolean>(false);
  const [showConfirmSubmit, setShowConfirmSubmit] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);

  const isFinishedRef = useRef(false);
  const lastViolationTsRef = useRef(0);
  const answersRef = useRef(answersMap);
  const flaggedRef = useRef(flaggedIds);
  const currentIdxRef = useRef(currentIdx);
  const outCountRef = useRef(outCount);

  answersRef.current = answersMap;
  flaggedRef.current = flaggedIds;
  currentIdxRef.current = currentIdx;
  outCountRef.current = outCount;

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
        await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attempt.id)}/save`, {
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
      } catch {}
    },
    [attempt.id]
  );

  // Enter fullscreen & block copy/shortcuts/tab-switch like Safe Exam Browser
  useEffect(() => {
    requestSebFullscreen();

    const triggerViolation = (type: string, detail: string) => {
      if (isFinishedRef.current) return;
      const now = Date.now();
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
      if (!document.fullscreenElement && !isFinishedRef.current) {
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
          const score = data?.result?.score ?? data?.score ?? 0;
          onShowToast?.('success', 'Đã nộp bài thi', `Điểm số của bạn: ${score}/10`);
          onSubmitted(attempt.id, score);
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
    if (!showOnlyUnanswered) return questions.map((_, idx) => idx);
    return questions.map((q, idx) => (!answersMap[q.id] ? idx : -1)).filter((idx) => idx >= 0);
  }, [questions, answersMap, showOnlyUnanswered]);

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  return (
    <div
      data-testid="seb-exam-runner-overlay"
      onContextMenu={(e) => e.preventDefault()}
      onCopy={(e) => e.preventDefault()}
      onCut={(e) => e.preventDefault()}
      onPaste={(e) => e.preventDefault()}
      className="fixed inset-0 z-[250] bg-[#f1f5f9] flex flex-col select-none overflow-hidden"
    >
      {/* Top Locked Exam Header */}
      <header className="h-14 bg-slate-900 text-white px-4 flex items-center justify-between gap-3 shrink-0 shadow-md">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-xl bg-[#008689] flex items-center justify-center shrink-0">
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

          <div className="px-3 py-1.5 rounded-xl bg-amber-400/15 border border-amber-400/40 text-amber-300 font-mono text-xs sm:text-sm font-black flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5" />
            <span>{formatTimer(secondsLeft)}</span>
          </div>

          <button
            type="button"
            data-testid="seb-fullscreen-btn"
            onClick={requestSebFullscreen}
            title="Vào lại chế độ toàn màn hình khóa thi (SEB)"
            className="w-9 h-9 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 inline-flex items-center justify-center cursor-pointer"
          >
            <Maximize2 className="w-4 h-4" />
          </button>

          <button
            type="button"
            data-testid="seb-open-submit-btn"
            onClick={() => setShowConfirmSubmit(true)}
            title="Nộp bài thi"
            className="w-9 h-9 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center shadow-sm cursor-pointer"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main 2-Column Exam Workspace */}
      <div className="flex-1 flex flex-col lg:flex-row overflow-hidden">
        {/* Left: Question Navigator Matrix (Chưa làm tự bôi đỏ, gắn cờ màu vàng, đã làm màu xanh) */}
        <aside className="lg:w-72 bg-white border-b lg:border-b-0 lg:border-r border-slate-200 p-4 flex flex-col gap-3 shrink-0 overflow-y-auto max-h-48 lg:max-h-none">
          <div className="flex items-center justify-between">
            <span className="text-xs font-extrabold text-slate-800 uppercase tracking-wide">
              Bảng câu hỏi ({questions.length})
            </span>
            <button
              type="button"
              data-testid="seb-filter-unanswered-btn"
              onClick={() => setShowOnlyUnanswered((p) => !p)}
              title={showOnlyUnanswered ? 'Hiện tất cả câu hỏi' : 'Chỉ hiện các câu chưa làm (đang bôi đỏ)'}
              className={`w-8 h-8 rounded-lg inline-flex items-center justify-center border cursor-pointer transition-colors ${
                showOnlyUnanswered
                  ? 'bg-rose-600 border-rose-600 text-white'
                  : 'bg-rose-50 border-rose-200 text-rose-600 hover:bg-rose-100'
              }`}
            >
              <AlertTriangle className="w-4 h-4" />
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[10px] font-bold text-slate-500">
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded bg-emerald-500" /> Đã làm
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded bg-rose-200 border border-rose-500" /> Chưa làm
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded bg-amber-300 border border-amber-500" /> Gắn cờ
            </span>
          </div>

          <div className="grid grid-cols-6 sm:grid-cols-10 lg:grid-cols-5 gap-1.5">
            {visibleIndices.map((idx) => {
              const q = questions[idx];
              const isAnswered = Boolean(answersMap[q.id]);
              const isFlagged = flaggedIds.includes(q.id);
              const isCurrent = idx === currentIdx;

              const cellClass = isFlagged
                ? 'bg-amber-100 border-amber-400 text-amber-900'
                : isAnswered
                ? 'bg-emerald-500 border-emerald-600 text-white'
                : 'bg-rose-100 border-rose-400 text-rose-700';

              return (
                <button
                  key={q.id}
                  type="button"
                  data-testid="seb-nav-question-btn"
                  onClick={() => handleJumpQuestion(idx)}
                  title={`Câu ${idx + 1}${isFlagged ? ' (Đã gắn cờ)' : isAnswered ? ' (Đã làm)' : ' (Chưa làm)'}`}
                  className={`relative h-9 rounded-lg border text-xs font-extrabold flex items-center justify-center cursor-pointer transition-all ${cellClass} ${
                    isCurrent ? 'ring-2 ring-slate-900 ring-offset-1 scale-105' : 'hover:opacity-90'
                  }`}
                >
                  <span>{idx + 1}</span>
                  {isFlagged && (
                    <Flag className="w-2.5 h-2.5 text-amber-700 fill-amber-500 absolute -top-1 -right-1" />
                  )}
                </button>
              );
            })}
          </div>
        </aside>

        {/* Right: Single Question Focus Card */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-8 flex flex-col items-center">
          {currentQuestion ? (
            <div className="w-full max-w-3xl bg-white border border-slate-200 rounded-2xl shadow-sm p-5 sm:p-7 space-y-5">
              <div className="flex items-center justify-between gap-3 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <span
                    className={`px-3 py-1 rounded-xl text-xs font-black ${
                      answersMap[currentQuestion.id]
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-rose-50 text-rose-700 border border-rose-300'
                    }`}
                  >
                    Câu {currentIdx + 1} {!answersMap[currentQuestion.id] ? '· Chưa làm' : '· Đã chọn'}
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="seb-flag-question-btn"
                    onClick={() => handleToggleFlag(currentQuestion.id)}
                    title={flaggedIds.includes(currentQuestion.id) ? 'Bỏ gắn cờ câu này' : 'Gắn cờ xem lại câu này'}
                    className={`w-9 h-9 rounded-xl border inline-flex items-center justify-center cursor-pointer transition-colors ${
                      flaggedIds.includes(currentQuestion.id)
                        ? 'bg-amber-100 border-amber-400 text-amber-700'
                        : 'bg-white border-slate-200 text-slate-500 hover:bg-amber-50 hover:text-amber-600'
                    }`}
                  >
                    <Flag className={`w-4 h-4 ${flaggedIds.includes(currentQuestion.id) ? 'fill-amber-500' : ''}`} />
                  </button>
                </div>
              </div>

              <div className="text-sm sm:text-base font-bold text-slate-900 leading-relaxed whitespace-pre-wrap">
                {currentQuestion.content}
              </div>

              <div className="space-y-2.5">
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
                      className={`w-full p-3.5 rounded-xl border text-left text-xs sm:text-sm transition-all cursor-pointer flex items-center gap-3 ${
                        chosen
                          ? 'border-[#008689] bg-teal-50 font-bold text-teal-950 shadow-2xs'
                          : 'border-slate-200 bg-slate-50/50 hover:bg-white hover:border-slate-300 text-slate-800'
                      }`}
                    >
                      <span
                        className={`w-6 h-6 rounded-full border text-[11px] font-black flex items-center justify-center shrink-0 ${
                          chosen
                            ? 'bg-[#008689] border-[#008689] text-white'
                            : 'bg-white border-slate-300 text-slate-500'
                        }`}
                      >
                        {optLabel}
                      </span>
                      <span className="flex-1">{optText}</span>
                    </button>
                  );
                })}
              </div>

              {/* Icon-Only Prev / Next Footer */}
              <div className="pt-4 border-t border-slate-100 flex items-center justify-between">
                <button
                  type="button"
                  data-testid="seb-prev-question-btn"
                  disabled={currentIdx <= 0}
                  onClick={() => handleJumpQuestion(currentIdx - 1)}
                  title="Câu trước"
                  className="w-10 h-10 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 inline-flex items-center justify-center cursor-pointer disabled:opacity-40"
                >
                  <ChevronLeft className="w-5 h-5" />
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
                  className="w-10 h-10 rounded-xl bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center cursor-pointer disabled:opacity-40"
                >
                  <ChevronRight className="w-5 h-5" />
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
