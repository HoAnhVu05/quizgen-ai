import React from 'react';
import {
  BarChart3,
  CalendarClock,
  Clock,
  Eye,
  Loader2,
  Lock,
  Monitor,
  Play,
  Trash2,
  Unlock,
} from 'lucide-react';
import { formatOpenCountdown } from '../../../utils/countdownUtils';

interface StudyHistoryAssignmentsListProps {
  assignments: any[];
  filteredAssignments: any[];
  loading: boolean;
  modeFilter: 'all' | 'practice' | 'mock_exam';
  setModeFilter: (v: 'all' | 'practice' | 'mock_exam') => void;
  isStudent: boolean;
  currentUserFullName?: string;
  nowMs: number;
  confirmDeleteAssignmentId: string | null;
  setConfirmDeleteAssignmentId: (id: string | null) => void;
  deletingAssignmentId: string | null;
  onCloseModal: () => void;
  onOpenAttemptReview: (attemptId: string, studentName?: string) => void;
  onStartAssignment?: (assignmentId: string) => void;
  onOpenMonitor?: (assignmentId: string, title: string, tab?: 'submissions' | 'seb_warnings' | 'overview') => void;
  onOpenAnalytics: (assignmentId: string) => void;
  onToggleCloseAssignment: (assignmentId: string, isClosed: boolean) => void;
  onDeleteAssignment: (assignmentId: string) => void;
}

export const StudyHistoryAssignmentsList: React.FC<StudyHistoryAssignmentsListProps> = ({
  assignments,
  filteredAssignments,
  loading,
  modeFilter,
  setModeFilter,
  isStudent,
  currentUserFullName,
  nowMs,
  confirmDeleteAssignmentId,
  setConfirmDeleteAssignmentId,
  deletingAssignmentId,
  onCloseModal,
  onOpenAttemptReview,
  onStartAssignment,
  onOpenMonitor,
  onOpenAnalytics,
  onToggleCloseAssignment,
  onDeleteAssignment,
}) => {
  return (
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
            <div key={a.id} className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2.5">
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
                          onClick={() => onOpenAttemptReview(latest.id, currentUserFullName)}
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
                            onCloseModal();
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
                            onCloseModal();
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
                        onClick={() => onOpenAnalytics(a.id)}
                        title="Tổng quan & Thống kê chi tiết bài kiểm tra"
                        className="w-8 h-8 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
                      >
                        <BarChart3 className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        data-testid="study-history-toggle-close-btn"
                        onClick={() => onToggleCloseAssignment(a.id, a.windowStatus === 'closed')}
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
                            onClick={() => onDeleteAssignment(a.id)}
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
  );
};
