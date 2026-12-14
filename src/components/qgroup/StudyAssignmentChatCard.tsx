import React, { useEffect, useState } from 'react';
import { BarChart3, BookOpen, CalendarClock, Clock, History, Monitor, Play } from 'lucide-react';
import { formatOpenCountdown } from '../../utils/countdownUtils';

export interface StudyAssignmentCardData {
  assignmentId: string;
  groupId: string;
  title: string;
  mode: 'practice' | 'mock_exam';
  questionCount: number;
  durationMinutes: number;
  openAt?: string | null;
  closeAt?: string | null;
}

interface StudyAssignmentChatCardProps {
  assignment: StudyAssignmentCardData;
  isStudent: boolean;
  onStartAssignment?: (assignmentId: string) => void;
  onOpenMonitor?: (assignmentId: string, title: string, tab?: 'submissions' | 'seb_warnings' | 'overview') => void;
  onOpenHistory?: () => void;
}

export const StudyAssignmentChatCard: React.FC<StudyAssignmentChatCardProps> = ({
  assignment,
  isStudent,
  onStartAssignment,
  onOpenMonitor,
  onOpenHistory,
}) => {
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  useEffect(() => {
    if (!assignment.openAt) return;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [assignment.openAt]);

  const countdown = formatOpenCountdown(assignment.openAt, nowMs);
  const isClosed = Boolean(assignment.closeAt && new Date(assignment.closeAt).getTime() <= nowMs);
  const isUpcoming = !isClosed && countdown.isUpcoming;
  const isOpen = !isClosed && !isUpcoming;

  return (
    <div className="mt-1.5 w-full max-w-md rounded-2xl border border-teal-200/90 bg-gradient-to-br from-white to-teal-50/45 p-3.5 shadow-2xs hover:shadow-md hover:border-teal-300 transition-all space-y-2.5 text-left">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <BookOpen className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold ${
                  assignment.mode === 'mock_exam'
                    ? 'bg-indigo-100 text-indigo-700'
                    : 'bg-teal-100 text-[#008689]'
                }`}
              >
                {assignment.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
              </span>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold inline-flex items-center gap-1 ${
                  isOpen
                    ? 'bg-emerald-100 text-emerald-700'
                    : isUpcoming
                    ? 'bg-amber-100 text-amber-800'
                    : 'bg-slate-200 text-slate-600'
                }`}
              >
                {isOpen && <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />}
                <span>{isOpen ? 'Đang mở' : isUpcoming ? 'Sắp mở' : 'Đã đóng'}</span>
              </span>
            </div>
            <h4 className="text-xs font-extrabold text-slate-900 mt-1 break-words">{assignment.title}</h4>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {assignment.questionCount} câu · {assignment.durationMinutes} phút
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {isStudent ? (
            <>
              {isOpen && onStartAssignment && (
                <button
                  type="button"
                  data-testid="qgroup-chat-start-assignment-btn"
                  onClick={() => onStartAssignment(assignment.assignmentId)}
                  title="Bắt đầu làm bài (Chế độ khóa thi SEB)"
                  className="w-8 h-8 rounded-lg bg-[#008689] hover:bg-[#007375] text-white inline-flex items-center justify-center cursor-pointer shadow-2xs"
                >
                  <Play className="w-4 h-4" />
                </button>
              )}
              {onOpenHistory && (
                <button
                  type="button"
                  data-testid="qgroup-chat-open-history-btn"
                  onClick={onOpenHistory}
                  title="Xem lịch sử & kết quả làm bài"
                  className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 inline-flex items-center justify-center cursor-pointer"
                >
                  <History className="w-4 h-4" />
                </button>
              )}
            </>
          ) : (
            <>
              {onOpenMonitor && (
                <>
                  <button
                    type="button"
                    data-testid="qgroup-chat-monitor-assignment-btn"
                    onClick={() => onOpenMonitor(assignment.assignmentId, assignment.title, 'submissions')}
                    title="Theo dõi lượt nộp bài & cảnh báo SEB"
                    className="w-8 h-8 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-700 inline-flex items-center justify-center cursor-pointer"
                  >
                    <Monitor className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    data-testid="qgroup-chat-analytics-assignment-btn"
                    onClick={() => onOpenMonitor(assignment.assignmentId, assignment.title, 'overview')}
                    title="Tổng quan & Thống kê chi tiết bài kiểm tra"
                    className="w-8 h-8 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
                  >
                    <BarChart3 className="w-4 h-4" />
                  </button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {isUpcoming && assignment.openAt && (
        <div className="px-2.5 py-2 rounded-xl bg-amber-50 border border-amber-200/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-amber-900">
          <span className="inline-flex items-center gap-1 font-semibold">
            <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
            <span>Mở lúc {new Date(assignment.openAt).toLocaleString('vi-VN')}</span>
          </span>
          <span className="font-mono font-black text-amber-800 bg-white px-2 py-0.5 rounded-lg border border-amber-200">
            {countdown.countdownText}
          </span>
        </div>
      )}

      {!isUpcoming && assignment.openAt && (
        <div className="text-[10px] text-slate-400 flex items-center gap-1">
          <CalendarClock className="w-3 h-3" />
          <span>Đã mở: {new Date(assignment.openAt).toLocaleString('vi-VN')}</span>
        </div>
      )}
    </div>
  );
};
