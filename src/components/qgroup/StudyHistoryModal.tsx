import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  BarChart3,
  CalendarClock,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileText,
  History,
  Loader2,
  Lock,
  Monitor,
  Play,
  Plus,
  Trash2,
  Unlock,
  X,
  XCircle,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { formatOpenCountdown } from '../../utils/countdownUtils';
import { exportScoresToPdf, exportScoresToWord } from '../../utils/scoreExportUtils';
import { StudyHistoryQuickAssignPanel } from './StudyHistoryQuickAssignPanel';
import MathRenderer from '../MathRenderer';

interface StudyHistoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  groupId: string;
  groupName: string;
  currentUser: UserProfile;
  isStudent: boolean;
  initialAssignmentId?: string | null;
  initialAttemptId?: string | null;
  onStartAssignment?: (assignmentId: string) => void;
  onOpenMonitor?: (assignmentId: string, title: string, tab?: 'submissions' | 'seb_warnings' | 'overview') => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyHistoryModal: React.FC<StudyHistoryModalProps> = ({
  isOpen,
  onClose,
  groupId,
  groupName,
  currentUser,
  isStudent,
  initialAssignmentId,
  initialAttemptId,
  onStartAssignment,
  onOpenMonitor,
  onShowToast,
}) => {
  const [assignments, setAssignments] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [modeFilter, setModeFilter] = useState<'all' | 'practice' | 'mock_exam'>('all');

  // Lecturer: class analytics view for a selected assignment
  const [analyticsData, setAnalyticsData] = useState<any | null>(null);
  // Both Lecturer (viewing a student's attempt) & Student (viewing own attempt)
  const [reviewData, setReviewData] = useState<any | null>(null);
  const [reviewStudentName, setReviewStudentName] = useState<string>('');
  const [reviewFilter, setReviewFilter] = useState<'all' | 'wrong' | 'correct' | 'essay' | 'pending'>('all');
  const [reviewQuestionIndex, setReviewQuestionIndex] = useState<'all' | number>('all');
  const [manualGrades, setManualGrades] = useState<Record<string, { score: string; maxScore: number; comment: string }>>({});
  const [savingManualGrades, setSavingManualGrades] = useState(false);
  const [isQuickAssignOpen, setIsQuickAssignOpen] = useState(false);
  const [confirmDeleteAssignmentId, setConfirmDeleteAssignmentId] = useState<string | null>(null);
  const [deletingAssignmentId, setDeletingAssignmentId] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    if (!isOpen) return;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isOpen]);

  const loadAssignments = useCallback(async () => {
    if (!isOpen || !groupId) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(
          currentUser.email || ''
        )}`
      );
      if (res.ok) {
        const data = await res.json();
        setAssignments(data?.assignments || []);
      }
    } catch {
      onShowToast?.('error', 'Lỗi tải dữ liệu', 'Không thể tải lịch sử ôn tập & thi thử của lớp.');
    } finally {
      setLoading(false);
    }
  }, [isOpen, groupId, currentUser.email, onShowToast]);

  const handleOpenAnalytics = useCallback(async (assignmentId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/analytics`);
    if (res.ok) {
      setAnalyticsData(await res.json());
      setReviewData(null);
    } else {
      onShowToast?.('error', 'Lỗi', 'Không thể tải bảng điểm lớp.');
    }
  }, [onShowToast]);

  const handleOpenAttemptReview = useCallback(async (attemptId: string, studentName?: string) => {
    const res = await apiClient.fetch(
      `${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/review?viewer_role=${isStudent ? 'student' : 'lecturer'}`
    );
    if (res.ok) {
      const data = await res.json();
      const rev = data?.review || data;
      setReviewData(rev);
      setReviewStudentName(studentName || '');
      setReviewFilter('all');
      setReviewQuestionIndex('all');
      const isEssayOrManualItem = (it: any) =>
        String(it?.questionType || '').toUpperCase() === 'ESSAY' ||
        Boolean(it?.manualPending) ||
        !Array.isArray(it?.options) ||
        it.options.length === 0;
      const initGrades: Record<string, { score: string; maxScore: number; comment: string }> = {};
      (rev?.items || []).forEach((it: any) => {
        if (isEssayOrManualItem(it)) {
          initGrades[String(it.questionId)] = {
            score: it.manualScore != null ? String(it.manualScore) : '',
            maxScore: Number(it.manualMaxScore || it.points || 10),
            comment: String(it.manualComment || ''),
          };
        }
      });
      setManualGrades(initGrades);
    } else {
      onShowToast?.('warning', 'Không thể xem', 'Không tìm thấy chi tiết bài làm.');
    }
  }, [isStudent, onShowToast]);

  useEffect(() => {
    if (isOpen) {
      setAnalyticsData(null);
      setReviewData(null);
      setIsQuickAssignOpen(false);
      void loadAssignments();
      if (initialAttemptId) {
        void handleOpenAttemptReview(initialAttemptId, currentUser.fullName);
      } else if (initialAssignmentId && !isStudent) {
        void handleOpenAnalytics(initialAssignmentId);
      }
    }
  }, [isOpen, loadAssignments, initialAssignmentId, initialAttemptId, isStudent, currentUser.fullName, handleOpenAnalytics, handleOpenAttemptReview]);

  const handleSaveManualGrades = async () => {
    if (!reviewData?.attemptId) return;
    const gradesPayload: Record<string, { score: number; maxScore: number; comment: string }> = {};
    Object.entries(manualGrades).forEach(([qid, g]) => {
      if (g.score.trim() !== '' && !Number.isNaN(Number(g.score))) {
        gradesPayload[qid] = {
          score: Number(g.score),
          maxScore: g.maxScore || 10,
          comment: g.comment || '',
        };
      }
    });
    if (Object.keys(gradesPayload).length === 0) {
      onShowToast?.('warning', 'Chưa nhập điểm', 'Vui lòng nhập điểm cho ít nhất 1 câu tự luận trước khi lưu.');
      return;
    }
    setSavingManualGrades(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/attempts/${encodeURIComponent(reviewData.attemptId)}/grade-manual`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ grades: gradesPayload }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data?.detail || 'Không thể lưu điểm chấm tự luận.');
      }
      setReviewData((prev: any) =>
        prev
          ? {
              ...prev,
              score: data.score,
              correctCount: data.correctCount,
              pendingManualGrading: data.pendingManualGrading,
              items: data.items || prev.items,
            }
          : prev
      );
      if (analyticsData?.assignment?.id) {
        void handleOpenAnalytics(analyticsData.assignment.id);
      }
      void loadAssignments();
      onShowToast?.('success', 'Đã cập nhật điểm', `Tổng điểm bài làm mới: ${data.score} điểm.`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi lưu điểm', err?.message || 'Không thể cập nhật điểm.');
    } finally {
      setSavingManualGrades(false);
    }
  };

  const handleToggleCloseAssignment = async (assignmentId: string, isClosed: boolean) => {
    const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/toggle-close`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: isClosed ? 'reopen' : 'close' }),
    });
    if (res.ok) {
      onShowToast?.('success', isClosed ? 'Đã mở lại đề' : 'Đã đóng đề', isClosed ? 'Sinh viên có thể tiếp tục làm bài.' : 'Đề đã được khóa không nhận thêm bài làm.');
      window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { groupId, select: false } }));
      await loadAssignments();
    } else {
      onShowToast?.('error', 'Lỗi', 'Không thể thay đổi trạng thái đóng/mở đề.');
    }
  };

  const handleDeleteAssignment = async (assignmentId: string) => {
    setDeletingAssignmentId(assignmentId);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setConfirmDeleteAssignmentId(null);
        onShowToast?.('success', 'Đã xóa bài giao', 'Bài ôn tập / thi thử đã được gỡ khỏi lớp.');
        window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { groupId, select: false } }));
        await loadAssignments();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể xóa bài', err?.detail || 'Lỗi khi xóa bài giao.');
      }
    } finally {
      setDeletingAssignmentId(null);
    }
  };

  const filteredAssignments = useMemo(() => {
    if (modeFilter === 'all') return assignments;
    return assignments.filter((a) => a.mode === modeFilter);
  }, [assignments, modeFilter]);

  if (!isOpen) return null;

  return (
    <div
      data-testid="study-history-modal"
      onClick={onClose}
      className="fixed inset-0 z-[130] bg-slate-950/55 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden"
      >
        <div className="px-3.5 py-3 sm:px-5 sm:py-4 border-b border-slate-100 bg-slate-50 flex items-center justify-between gap-2.5 sm:gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {(reviewData || analyticsData || isQuickAssignOpen) && (
              <button
                type="button"
                data-testid="study-history-back-btn"
                onClick={() => {
                  if (isQuickAssignOpen) {
                    setIsQuickAssignOpen(false);
                  } else if (reviewData) {
                    setReviewData(null);
                  } else {
                    setAnalyticsData(null);
                  }
                }}
                title="Quay lại"
                className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 inline-flex items-center justify-center cursor-pointer"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
            )}
            <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
              <History className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-extrabold text-slate-900 truncate">
                {isQuickAssignOpen
                  ? `Tạo & Giao đề ngay vào lớp — ${groupName}`
                  : reviewData
                  ? `Chi tiết bài làm${reviewStudentName ? `: ${reviewStudentName}` : ''} — ${reviewData.title || ''}`
                  : analyticsData
                  ? `Bảng điểm lớp: ${analyticsData.assignment?.title || ''}`
                  : `Lịch sử Ôn tập & Thi thử — ${groupName}`}
              </h3>
              <p className="text-[11px] text-slate-500">
                {isQuickAssignOpen
                  ? 'AI tự sinh đề từ giáo trình/chủ đề hoặc chọn nhanh từ Kho đề để giao vào ô chat'
                  : isStudent
                  ? 'Xem lại bài làm, điểm số và chi tiết câu đúng/sai của bạn'
                  : 'Xem toàn bộ điểm lớp, giám sát thi và chi tiết bài làm từng sinh viên'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {!isStudent && !reviewData && !analyticsData && !isQuickAssignOpen && (
              <button
                type="button"
                data-testid="study-history-add-exam-btn"
                onClick={() => setIsQuickAssignOpen(true)}
                title="Tạo hoặc sinh đề AI mới ngay trong kênh chat"
                className="w-8 h-8 rounded-lg bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center cursor-pointer shadow-sm transition-colors"
              >
                <Plus className="w-4 h-4" />
              </button>
            )}
            <button
              type="button"
              data-testid="study-history-close-btn"
              onClick={onClose}
              title="Đóng"
              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-rose-50 text-slate-500 hover:text-rose-600 inline-flex items-center justify-center cursor-pointer shrink-0"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="p-3.5 sm:p-5 overflow-y-auto space-y-3.5 sm:space-y-4 text-xs">
          {isQuickAssignOpen && !isStudent ? (
            <StudyHistoryQuickAssignPanel
              groupId={groupId}
              groupName={groupName}
              currentUser={currentUser}
              onCancel={() => setIsQuickAssignOpen(false)}
              onSuccess={() => {
                setIsQuickAssignOpen(false);
                void loadAssignments();
              }}
              onShowToast={onShowToast}
            />
          ) : reviewData ? (
            /* Chi tiết từng câu đúng/sai của bài làm */
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-teal-50/60 border border-teal-200">
                <div>
                  <div className="font-extrabold text-slate-900 text-sm">{reviewData.title}</div>
                  <div className="text-slate-600 mt-0.5">
                    {isStudent && reviewData.canViewScore === false
                      ? 'Điểm số đang được Giảng viên khóa'
                      : `Đúng ${reviewData.correctCount}/${reviewData.totalQuestions} câu`}
                  </div>
                </div>
                {!(isStudent && reviewData.canViewScore === false) && (
                  <div className="px-4 py-1.5 rounded-xl bg-white border border-teal-200 text-center">
                    <div className="text-[10px] font-bold text-teal-700 uppercase">Điểm</div>
                    <div className="text-xl font-black text-[#008689]">{reviewData.score}</div>
                  </div>
                )}
              </div>

              {isStudent && reviewData.canViewScore === false ? (
                <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                  Điểm số và đáp án chi tiết của bài kiểm tra này đang được Giảng viên khóa.
                </div>
              ) : !reviewData.canViewSolutions && isStudent ? (
                <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                  Giảng viên đang ẩn đáp án chi tiết (chỉ hiển thị điểm hoặc mở sau khi đóng đề).
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {[
                        { id: 'all', label: `Tất cả (${reviewData.items?.length || 0})` },
                        {
                          id: 'wrong',
                          label: `Câu sai (${(reviewData.items || []).filter((i: any) => !i.isCorrect).length})`,
                        },
                        {
                          id: 'correct',
                          label: `Câu đúng (${(reviewData.items || []).filter((i: any) => i.isCorrect).length})`,
                        },
                        ...(!isStudent &&
                        (reviewData.items || []).some(
                          (i: any) =>
                            String(i.questionType || '').toUpperCase() === 'ESSAY' ||
                            i.manualPending ||
                            !Array.isArray(i.options) ||
                            i.options.length === 0
                        )
                          ? [
                              {
                                id: 'essay',
                                label: `Tự luận (${
                                  (reviewData.items || []).filter(
                                    (i: any) =>
                                      String(i.questionType || '').toUpperCase() === 'ESSAY' ||
                                      i.manualPending ||
                                      !Array.isArray(i.options) ||
                                      i.options.length === 0
                                  ).length
                                })`,
                              },
                              {
                                id: 'pending',
                                label: `Chờ chấm (${(reviewData.items || []).filter((i: any) => i.manualPending).length})`,
                              },
                            ]
                          : []),
                      ].map((f) => (
                        <button
                          key={f.id}
                          type="button"
                          data-testid={`study-history-review-filter-${f.id}-btn`}
                          onClick={() => setReviewFilter(f.id as any)}
                          className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                            reviewFilter === f.id ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {f.label}
                        </button>
                      ))}
                    </div>

                    <select
                      data-testid="study-history-review-question-select"
                      value={reviewQuestionIndex === 'all' ? 'all' : String(reviewQuestionIndex)}
                      onChange={(e) => setReviewQuestionIndex(e.target.value === 'all' ? 'all' : Number(e.target.value))}
                      className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 outline-none focus:border-[#008689] cursor-pointer"
                    >
                      <option value="all">Lọc theo câu: Tất cả ({reviewData.items?.length || 0} câu)</option>
                      {(reviewData.items || []).map((it: any, qIdx: number) => (
                        <option key={it.questionId || qIdx} value={String(qIdx)}>
                          Câu {qIdx + 1}{it.questionType === 'ESSAY' ? ' (Tự luận)' : ''}{it.manualPending ? ' · Chờ chấm' : ''}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-2.5">
                    {(reviewData.items || [])
                      .map((it: any, origIdx: number) => ({ ...it, _origIdx: origIdx }))
                      .filter((it: any) => {
                        if (reviewQuestionIndex !== 'all' && it._origIdx !== reviewQuestionIndex) return false;
                        if (reviewFilter === 'wrong') return !it.isCorrect;
                        if (reviewFilter === 'correct') return Boolean(it.isCorrect);
                        if (reviewFilter === 'essay')
                          return (
                            String(it.questionType || '').toUpperCase() === 'ESSAY' ||
                            Boolean(it.manualPending) ||
                            !Array.isArray(it.options) ||
                            it.options.length === 0
                          );
                        if (reviewFilter === 'pending') return Boolean(it.manualPending);
                        return true;
                      })
                      .map((it: any, idx: number) => {
                        const qid = String(it.questionId || idx);
                        const mg = manualGrades[qid];
                        const canManualGrade =
                          !isStudent &&
                          (String(it.questionType || '').toUpperCase() === 'ESSAY' ||
                            Boolean(it.manualPending) ||
                            !Array.isArray(it.options) ||
                            it.options.length === 0);
                        return (
                        <div
                          key={qid}
                          className={`p-3.5 rounded-xl border space-y-1.5 ${
                            it.manualPending
                              ? 'bg-amber-50/50 border-amber-200'
                              : it.isCorrect
                              ? 'bg-emerald-50/40 border-emerald-200'
                              : 'bg-rose-50/50 border-rose-200'
                          }`}
                        >
                          <div className="flex items-start gap-2 font-bold text-slate-900">
                            {it.isCorrect ? (
                              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                            ) : (
                              <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                            )}
                            <span>
                              Câu {it._origIdx + 1}: {it.content}
                            </span>
                          </div>
                          <div className="pl-6 space-y-1.5 text-[11px]">
                            <div>
                              <span className="text-slate-500">Đã chọn / Bài làm: </span>
                              <strong className={it.isCorrect ? 'text-emerald-700' : 'text-slate-800 whitespace-pre-wrap'}>
                                {it.chosenAnswer || it.studentAnswer || '(Bỏ trống)'}
                              </strong>
                            </div>
                            {!it.isCorrect && (
                              <div>
                                <span className="text-slate-500">Đáp án đúng / Mẫu: </span>
                                <strong className="text-emerald-700">{it.correctAnswer}</strong>
                              </div>
                            )}
                            {it.aiFeedback && (
                              <div className="p-2 rounded-lg bg-teal-50 border border-teal-200 text-teal-900">
                                <span className="font-bold">
                                  {it.manualScore != null ? 'Kết quả chấm' : 'AI chấm theo tiêu chí'}
                                  {typeof it.aiEarnedRatio === 'number' && !it.manualPending ? ` (${Math.round(it.aiEarnedRatio * 100)}%)` : ''}:
                                </span>{' '}
                                {it.aiFeedback}
                              </div>
                            )}
                            {it.explanation && <div className="text-slate-600">Giải thích: <MathRenderer content={it.explanation} inline /></div>}

                            {canManualGrade && mg && (
                              <div className="mt-2 p-3 rounded-xl bg-white border border-teal-200 space-y-2">
                                {Array.isArray(it.essayRubric) && it.essayRubric.length > 0 && (
                                  <div className="text-[11px] text-slate-600 bg-slate-50 p-2 rounded-lg border border-slate-200">
                                    <div className="font-bold text-slate-700 mb-1">Tiêu chí chấm điểm:</div>
                                    <ul className="list-disc pl-4 space-y-0.5">
                                      {it.essayRubric.map((r: any, rIdx: number) => (
                                        <li key={rIdx}>
                                          <MathRenderer content={r.step} inline /> ({r.score} đ)
                                        </li>
                                      ))}
                                    </ul>
                                  </div>
                                )}
                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-center">
                                  <div>
                                    <label className="block text-[10px] font-bold text-slate-600 mb-0.5">
                                      Điểm chấm (thang {mg.maxScore})
                                    </label>
                                    <input
                                      type="number"
                                      step="0.25"
                                      min={0}
                                      max={mg.maxScore}
                                      data-testid="study-history-manual-score-input"
                                      value={mg.score}
                                      onChange={(e) =>
                                        setManualGrades((prev) => ({
                                          ...prev,
                                          [qid]: { ...mg, score: e.target.value },
                                        }))
                                      }
                                      placeholder={`0 - ${mg.maxScore}`}
                                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-bold text-slate-900 outline-none focus:border-[#008689]"
                                    />
                                  </div>
                                  <div className="sm:col-span-2">
                                    <label className="block text-[10px] font-bold text-slate-600 mb-0.5">
                                      Nhận xét của Giảng viên (tùy chọn)
                                    </label>
                                    <input
                                      type="text"
                                      data-testid="study-history-manual-comment-input"
                                      value={mg.comment}
                                      onChange={(e) =>
                                        setManualGrades((prev) => ({
                                          ...prev,
                                          [qid]: { ...mg, comment: e.target.value },
                                        }))
                                      }
                                      placeholder="Ghi chú góp ý cho sinh viên..."
                                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
                                    />
                                  </div>
                                </div>
                              </div>
                            )}
                          </div>
                        </div>
                        );
                      })}
                  </div>

                  {!isStudent && Object.keys(manualGrades).length > 0 && (
                    <div className="pt-2 flex justify-end border-t border-slate-100">
                      <button
                        type="button"
                        data-testid="study-history-save-manual-grade-btn"
                        disabled={savingManualGrades}
                        onClick={() => void handleSaveManualGrades()}
                        className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
                      >
                        {savingManualGrades && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                        <span>Lưu điểm & Cập nhật bảng điểm</span>
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          ) : analyticsData && !isStudent ? (
            /* Giảng viên: Bảng điểm toàn lớp + nút xem bài làm từng người */
            (() => {
              const submissionList = analyticsData.submissions || analyticsData.studentScores || [];
              const totalSub =
                analyticsData.summary?.totalAttempts ?? analyticsData.submissionCount ?? submissionList.length;
              const avgScr = analyticsData.summary?.avgScore ?? analyticsData.averageScore ?? 0;
              return (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="font-extrabold text-slate-900 text-sm">
                  {analyticsData.assignment?.title || 'Bảng điểm lớp'}
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="study-history-export-word-btn"
                    onClick={() =>
                      exportScoresToWord({
                        title: analyticsData.assignment?.title || 'Bảng điểm lớp',
                        groupName,
                        totalSubmitted: totalSub,
                        avgScore: avgScr,
                        maxScore: analyticsData.summary?.maxScore,
                        minScore: analyticsData.summary?.minScore,
                        rows: submissionList,
                      })
                    }
                    title="Xuất bảng điểm sang file Word"
                    className="w-8 h-8 rounded-lg border border-blue-200 bg-blue-50 hover:bg-blue-100 text-blue-700 inline-flex items-center justify-center cursor-pointer"
                  >
                    <FileText className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    data-testid="study-history-export-pdf-btn"
                    onClick={() =>
                      exportScoresToPdf({
                        title: analyticsData.assignment?.title || 'Bảng điểm lớp',
                        groupName,
                        totalSubmitted: totalSub,
                        avgScore: avgScr,
                        maxScore: analyticsData.summary?.maxScore,
                        minScore: analyticsData.summary?.minScore,
                        rows: submissionList,
                      })
                    }
                    title="Xuất bảng điểm sang file PDF"
                    className="w-8 h-8 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
                  >
                    <Download className="w-4 h-4" />
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="p-3 rounded-xl bg-teal-50 border border-teal-200">
                  <div className="text-[11px] font-bold text-teal-700">Lượt đã nộp</div>
                  <div className="text-xl font-black text-[#008689]">{totalSub}</div>
                </div>
                <div className="p-3 rounded-xl bg-indigo-50 border border-indigo-200">
                  <div className="text-[11px] font-bold text-indigo-700">Điểm trung bình</div>
                  <div className="text-xl font-black text-indigo-700">{avgScr}</div>
                </div>
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200">
                  <div className="text-[11px] font-bold text-rose-700">Câu hay sai</div>
                  <div className="text-xl font-black text-rose-700">
                    {(analyticsData.topWrongQuestions || []).length}
                  </div>
                </div>
              </div>

              <div className="border border-slate-200 rounded-xl overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                      <th className="py-2.5 px-3">Học sinh / Sinh viên</th>
                      <th className="py-2.5 px-3">Số câu đúng</th>
                      <th className="py-2.5 px-3">Điểm</th>
                      <th className="py-2.5 px-3 text-right">Bài làm</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {submissionList.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="py-6 text-center text-slate-400">
                          Chưa có sinh viên nào nộp bài.
                        </td>
                      </tr>
                    ) : (
                      submissionList.map((st: any) => (
                        <tr key={st.attemptId} className="hover:bg-slate-50">
                          <td className="py-2.5 px-3">
                            <div className="font-bold text-slate-900">{st.studentName || st.studentEmail}</div>
                            <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                          </td>
                          <td className="py-2.5 px-3 font-mono text-slate-700">
                            {st.correctCount}/{st.totalQuestions}
                          </td>
                          <td className="py-2.5 px-3 font-black text-[#008689]">{st.score} đ</td>
                          <td className="py-2.5 px-3 text-right">
                            <button
                              type="button"
                              data-testid="study-history-view-student-attempt-btn"
                              onClick={() => void handleOpenAttemptReview(st.attemptId, st.studentName)}
                              title="Xem chi tiết bài làm của sinh viên này"
                              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-teal-50 text-slate-600 hover:text-[#008689] inline-flex items-center justify-center cursor-pointer"
                            >
                              <Eye className="w-4 h-4" />
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
              );
            })()
          ) : (
            /* Danh sách bài Ôn tập & Thi thử */
            <div className="space-y-3">
              <div className="flex items-center gap-1.5">
                {[
                  { id: 'all', label: `Tất cả (${assignments.length})` },
                  { id: 'practice', label: 'Ôn tập' },
                  { id: 'mock_exam', label: 'Thi thử' },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    data-testid={`study-history-filter-${tab.id}-btn`}
                    onClick={() => setModeFilter(tab.id as any)}
                    className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                      modeFilter === tab.id ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>

              {loading ? (
                <div className="py-10 text-center text-slate-400">
                  <Loader2 className="w-5 h-5 animate-spin inline mr-1.5" />
                  Đang tải lịch sử...
                </div>
              ) : filteredAssignments.length === 0 ? (
                <div className="p-8 rounded-xl border border-dashed border-slate-200 text-center text-slate-400">
                  Chưa có bài ôn tập hoặc thi thử nào trong lớp này.
                </div>
              ) : (
                filteredAssignments.map((a) => {
                  const myAttempts = a.myAttempts || [];
                  const latest = myAttempts[0];
                  const countdown = formatOpenCountdown(a.openAt, nowMs);
                  const effectiveStatus =
                    a.windowStatus === 'closed' ? 'closed' : countdown.isUpcoming ? 'upcoming' : 'open';
                  return (
                    <div
                      key={a.id}
                      className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2.5"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-extrabold text-slate-900">{a.title}</span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                a.mode === 'mock_exam' ? 'bg-indigo-100 text-indigo-700' : 'bg-teal-100 text-[#008689]'
                              }`}
                            >
                              {a.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                effectiveStatus === 'open'
                                  ? 'bg-emerald-100 text-emerald-700'
                                  : effectiveStatus === 'upcoming'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-slate-100 text-slate-600'
                              }`}
                            >
                              {effectiveStatus === 'open' ? 'Đang mở' : effectiveStatus === 'upcoming' ? 'Sắp mở' : 'Đã đóng'}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 flex flex-wrap items-center gap-2.5">
                            <span>{a.questionCount} câu · {a.durationMinutes} phút</span>
                            {a.openAt && (
                              <span className="inline-flex items-center gap-1">
                                <CalendarClock className="w-3 h-3" />
                                Mở: {new Date(a.openAt).toLocaleString('vi-VN')}
                              </span>
                            )}
                            {isStudent && latest
                              ? latest.pendingManualGrading
                                ? ' · Chờ GV chấm tự luận'
                                : latest.canViewScore === false || latest.score === null || latest.score === undefined
                                ? ' · Điểm đang khóa'
                                : ` · Điểm của bạn: ${latest.score} đ`
                              : ''}
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          {isStudent ? (
                            <>
                              {latest && latest.status !== 'in_progress' && (
                                <button
                                  type="button"
                                  data-testid="study-history-my-review-btn"
                                  onClick={() => void handleOpenAttemptReview(latest.id, currentUser.fullName)}
                                  title="Xem bài làm và câu đúng/sai của bạn"
                                  className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-teal-50 text-slate-600 hover:text-[#008689] inline-flex items-center justify-center cursor-pointer"
                                >
                                  <Eye className="w-4 h-4" />
                                </button>
                              )}
                              {effectiveStatus === 'open' && onStartAssignment && (
                                <button
                                  type="button"
                                  data-testid="study-history-start-btn"
                                  onClick={() => {
                                    onClose();
                                    onStartAssignment(a.id);
                                  }}
                                  title="Làm bài ngay"
                                  className="w-8 h-8 rounded-lg bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center cursor-pointer"
                                >
                                  <Play className="w-4 h-4" />
                                </button>
                              )}
                            </>
                          ) : (
                            <>
                              {onOpenMonitor && (
                                <button
                                  type="button"
                                  data-testid="study-history-monitor-btn"
                                  onClick={() => {
                                    onClose();
                                    onOpenMonitor(a.id, a.title, 'submissions');
                                  }}
                                  title="Theo dõi lượt nộp bài, chấm bài & cảnh báo giám sát"
                                  className="w-8 h-8 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-700 inline-flex items-center justify-center cursor-pointer"
                                >
                                  <Monitor className="w-4 h-4" />
                                </button>
                              )}
                              <button
                                type="button"
                                data-testid="study-history-class-scores-btn"
                                onClick={() => {
                                  void handleOpenAnalytics(a.id);
                                }}
                                title="Tổng quan & Thống kê chi tiết bài kiểm tra"
                                className="w-8 h-8 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
                              >
                                <BarChart3 className="w-4 h-4" />
                              </button>
                              <button
                                type="button"
                                data-testid="study-history-toggle-close-btn"
                                onClick={() => void handleToggleCloseAssignment(a.id, a.windowStatus === 'closed')}
                                title={a.windowStatus === 'closed' ? 'Mở lại đề thi' : 'Đóng đề ngay (khóa không cho làm bài)'}
                                className={`w-8 h-8 rounded-lg inline-flex items-center justify-center cursor-pointer ${
                                  a.windowStatus === 'closed'
                                    ? 'bg-emerald-50 hover:bg-emerald-100 text-emerald-700'
                                    : 'bg-rose-50 hover:bg-rose-100 text-rose-600'
                                }`}
                              >
                                {a.windowStatus === 'closed' ? <Unlock className="w-4 h-4" /> : <Lock className="w-4 h-4" />}
                              </button>
                              {confirmDeleteAssignmentId === a.id ? (
                                <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-2 py-1">
                                  <button
                                    type="button"
                                    data-testid={`study-history-delete-confirm-btn-${a.id}`}
                                    disabled={deletingAssignmentId === a.id}
                                    onClick={() => void handleDeleteAssignment(a.id)}
                                    className="text-[11px] font-bold text-rose-700 hover:underline cursor-pointer disabled:opacity-50"
                                  >
                                    {deletingAssignmentId === a.id ? 'Đang xóa...' : 'Xác nhận xóa'}
                                  </button>
                                  <button
                                    type="button"
                                    data-testid={`study-history-delete-cancel-btn-${a.id}`}
                                    onClick={() => setConfirmDeleteAssignmentId(null)}
                                    className="text-[11px] font-semibold text-slate-500 hover:text-slate-700 ml-1 cursor-pointer"
                                  >
                                    Hủy
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  data-testid={`study-history-delete-btn-${a.id}`}
                                  onClick={() => setConfirmDeleteAssignmentId(a.id)}
                                  title="Xóa bài giao này khỏi lớp"
                                  className="w-8 h-8 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 inline-flex items-center justify-center cursor-pointer"
                                >
                                  <Trash2 className="w-4 h-4" />
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </div>

                      {effectiveStatus === 'upcoming' && a.openAt && (
                        <div className="px-3 py-2 rounded-xl bg-amber-50 border border-amber-200/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-amber-900">
                          <div className="flex items-center gap-1.5 font-semibold">
                            <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                            <span>Đề sắp mở làm bài kiểm tra</span>
                          </div>
                          <span className="font-mono font-black text-amber-800 bg-white px-2.5 py-0.5 rounded-lg border border-amber-200">
                            Đếm ngược: {countdown.countdownText}
                          </span>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
