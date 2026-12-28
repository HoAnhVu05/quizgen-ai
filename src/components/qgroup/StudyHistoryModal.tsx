import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowLeft, History, Plus, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { StudyHistoryQuickAssignPanel } from './StudyHistoryQuickAssignPanel';
import { StudyHistoryReviewPanel, type ManualGradeDraft } from './history/StudyHistoryReviewPanel';
import { StudyHistoryAnalyticsPanel } from './history/StudyHistoryAnalyticsPanel';
import { StudyHistoryAssignmentsList } from './history/StudyHistoryAssignmentsList';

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
  const [analyticsData, setAnalyticsData] = useState<any | null>(null);
  const [reviewData, setReviewData] = useState<any | null>(null);
  const [reviewStudentName, setReviewStudentName] = useState<string>('');
  const [reviewFilter, setReviewFilter] = useState<'all' | 'wrong' | 'correct' | 'essay' | 'pending'>('all');
  const [reviewQuestionIndex, setReviewQuestionIndex] = useState<'all' | number>('all');
  const [manualGrades, setManualGrades] = useState<Record<string, ManualGradeDraft>>({});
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
        `${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}?student_email=${encodeURIComponent(currentUser.email || '')}`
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
      const initGrades: Record<string, ManualGradeDraft> = {};
      (rev?.items || []).forEach((it: any) => {
        const isManual =
          String(it?.questionType || '').toUpperCase() === 'ESSAY' ||
          Boolean(it?.manualPending) ||
          !Array.isArray(it?.options) ||
          it.options.length === 0;
        if (isManual) {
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
      if (initialAttemptId) void handleOpenAttemptReview(initialAttemptId, currentUser.fullName);
      else if (initialAssignmentId && !isStudent) void handleOpenAnalytics(initialAssignmentId);
    }
  }, [isOpen, loadAssignments, initialAssignmentId, initialAttemptId, isStudent, currentUser.fullName, handleOpenAnalytics, handleOpenAttemptReview]);

  const handleSaveManualGrades = async () => {
    if (!reviewData?.attemptId) return;
    const gradesPayload: Record<string, { score: number; maxScore: number; comment: string }> = {};
    Object.entries(manualGrades).forEach(([qid, g]) => {
      if (g.score.trim() !== '' && !Number.isNaN(Number(g.score))) {
        gradesPayload[qid] = { score: Number(g.score), maxScore: g.maxScore || 10, comment: g.comment || '' };
      }
    });
    if (Object.keys(gradesPayload).length === 0) {
      onShowToast?.('warning', 'Chưa nhập điểm', 'Vui lòng nhập điểm cho ít nhất 1 câu tự luận trước khi lưu.');
      return;
    }
    setSavingManualGrades(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(reviewData.attemptId)}/grade-manual`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ grades: gradesPayload }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || 'Không thể lưu điểm chấm tự luận.');
      setReviewData((prev: any) =>
        prev ? { ...prev, score: data.score, correctCount: data.correctCount, pendingManualGrading: data.pendingManualGrading, items: data.items || prev.items } : prev
      );
      if (analyticsData?.assignment?.id) void handleOpenAnalytics(analyticsData.assignment.id);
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
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}`, { method: 'DELETE' });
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

  const filteredAssignments = useMemo(
    () => (modeFilter === 'all' ? assignments : assignments.filter((a) => a.mode === modeFilter)),
    [assignments, modeFilter]
  );

  if (!isOpen) return null;

  return (
    <div data-testid="study-history-modal" onClick={onClose} className="fixed inset-0 z-[130] bg-slate-950/55 backdrop-blur-sm flex items-center justify-center p-4">
      <div onClick={(e) => e.stopPropagation()} className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-3.5 py-3 sm:px-5 sm:py-4 border-b border-slate-100 bg-slate-50 flex items-center justify-between gap-2.5 sm:gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            {(reviewData || analyticsData || isQuickAssignOpen) && (
              <button
                type="button"
                data-testid="study-history-back-btn"
                onClick={() => {
                  if (isQuickAssignOpen) setIsQuickAssignOpen(false);
                  else if (reviewData) setReviewData(null);
                  else setAnalyticsData(null);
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
            <StudyHistoryReviewPanel
              reviewData={reviewData}
              isStudent={isStudent}
              reviewFilter={reviewFilter}
              setReviewFilter={setReviewFilter}
              reviewQuestionIndex={reviewQuestionIndex}
              setReviewQuestionIndex={setReviewQuestionIndex}
              manualGrades={manualGrades}
              setManualGrades={setManualGrades}
              savingManualGrades={savingManualGrades}
              onSaveManualGrades={() => void handleSaveManualGrades()}
            />
          ) : analyticsData && !isStudent ? (
            <StudyHistoryAnalyticsPanel
              analyticsData={analyticsData}
              groupName={groupName}
              onOpenAttemptReview={(attemptId, studentName) => void handleOpenAttemptReview(attemptId, studentName)}
            />
          ) : (
            <StudyHistoryAssignmentsList
              assignments={assignments}
              filteredAssignments={filteredAssignments}
              loading={loading}
              modeFilter={modeFilter}
              setModeFilter={setModeFilter}
              isStudent={isStudent}
              currentUserFullName={currentUser.fullName}
              nowMs={nowMs}
              confirmDeleteAssignmentId={confirmDeleteAssignmentId}
              setConfirmDeleteAssignmentId={setConfirmDeleteAssignmentId}
              deletingAssignmentId={deletingAssignmentId}
              onCloseModal={onClose}
              onOpenAttemptReview={(attemptId, studentName) => void handleOpenAttemptReview(attemptId, studentName)}
              onStartAssignment={onStartAssignment}
              onOpenMonitor={onOpenMonitor}
              onOpenAnalytics={(id) => void handleOpenAnalytics(id)}
              onToggleCloseAssignment={(id, isClosed) => void handleToggleCloseAssignment(id, isClosed)}
              onDeleteAssignment={(id) => void handleDeleteAssignment(id)}
            />
          )}
        </div>
      </div>
    </div>
  );
};
