import React from 'react';
import { ArrowRight, BookOpen, Calendar, Clock, FileText, GraduationCap, Sparkles, User, X } from 'lucide-react';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { formatOpenCountdown } from '../../utils/countdownUtils';

export interface IncomingAssignmentPopupData {
  assignmentId: string;
  groupId: string;
  groupName: string;
  subject?: string;
  lecturerName: string;
  lecturerEmail?: string;
  title: string;
  mode: string;
  questionCount: number;
  durationMinutes: number;
  openAt?: string | null;
  closeAt?: string | null;
  windowStatus?: string;
}

interface StudentAssignmentPopupModalProps {
  data: IncomingAssignmentPopupData | null;
  nowMs: number;
  onClose: () => void;
  onGoToGroup: (groupId: string) => void;
}

export const StudentAssignmentPopupModal: React.FC<StudentAssignmentPopupModalProps> = ({
  data,
  nowMs,
  onClose,
  onGoToGroup,
}) => {
  if (!data) return null;

  const isMock = data.mode === 'mock_exam';
  const openMs = data.openAt ? new Date(data.openAt).getTime() : 0;
  const isUpcoming = Boolean(openMs && openMs > nowMs);

  return (
    <div
      data-testid="student-assignment-popup-modal"
      className="fixed inset-0 z-[9980] bg-slate-950/60 backdrop-blur-sm flex items-end sm:items-center justify-center p-2.5 sm:p-4 animate-fade-in"
    >
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90dvh] flex flex-col overflow-hidden">
        <div
          className={`px-4 py-3.5 sm:px-5 sm:py-4 text-white flex items-center justify-between gap-3 shrink-0 ${
            isMock
              ? 'bg-gradient-to-r from-indigo-700 to-slate-900'
              : 'bg-gradient-to-r from-[#008689] to-teal-700'
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] font-bold uppercase tracking-wider text-white/80">
                {isMock ? 'Thông báo bài thi thử mới' : 'Thông báo bài ôn tập mới'}
              </div>
              <h3 className="text-sm font-extrabold truncate">{data.title}</h3>
            </div>
          </div>
          <button
            type="button"
            data-testid="student-assignment-popup-close-btn"
            onClick={onClose}
            title="Đóng thông báo"
            className="w-8 h-8 rounded-xl bg-white/15 hover:bg-white/25 text-white inline-flex items-center justify-center cursor-pointer shrink-0 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 sm:p-5 space-y-3.5 sm:space-y-4 overflow-y-auto flex-1">
          <div
            className={`px-3 py-2.5 sm:px-3.5 rounded-xl border flex flex-wrap items-center justify-between gap-2 text-xs font-bold ${
              isUpcoming
                ? 'bg-amber-50 border-amber-200 text-amber-900'
                : 'bg-emerald-50 border-emerald-200 text-emerald-800'
            }`}
          >
            <span className="flex items-center gap-1.5">
              <Clock className="w-4 h-4 shrink-0" />
              <span>{isUpcoming ? 'Đề đang đếm ngược giờ mở' : 'Đề đã mở — có thể vào làm ngay'}</span>
            </span>
            {isUpcoming && data.openAt && (
              <span className="font-mono text-amber-800 shrink-0">{formatOpenCountdown(data.openAt, nowMs).countdownText}</span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-0.5">
              <div className="text-[10px] font-bold uppercase text-slate-400 flex items-center gap-1">
                <BookOpen className="w-3 h-3 text-[#008689]" />
                <span>Nhóm học tập</span>
              </div>
              <div className="font-bold text-slate-900 truncate">{data.groupName}</div>
              {data.subject && <div className="text-[11px] text-slate-500 truncate">{data.subject}</div>}
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-0.5">
              <div className="text-[10px] font-bold uppercase text-slate-400 flex items-center gap-1">
                <User className="w-3 h-3 text-indigo-600" />
                <span>Giảng viên giao bài</span>
              </div>
              <div className="font-bold text-slate-900 truncate">{data.lecturerName}</div>
              {data.lecturerEmail && (
                <div className="text-[11px] text-slate-500 font-mono truncate">{data.lecturerEmail}</div>
              )}
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-0.5">
              <div className="text-[10px] font-bold uppercase text-slate-400 flex items-center gap-1">
                <FileText className="w-3 h-3 text-amber-600" />
                <span>Quy mô &amp; Hình thức</span>
              </div>
              <div className="font-bold text-slate-900">
                {data.questionCount} câu · {data.durationMinutes} phút
              </div>
              <div className="text-[11px] text-slate-500">
                {isMock ? 'Thi thử có giám sát' : 'Ôn tập tự do'}
              </div>
            </div>

            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 space-y-0.5">
              <div className="text-[10px] font-bold uppercase text-slate-400 flex items-center gap-1">
                <Calendar className="w-3 h-3 text-emerald-600" />
                <span>Thời gian mở / đóng</span>
              </div>
              <div className="font-bold text-slate-900">
                {data.openAt ? formatVietnameseDateTime(data.openAt) : 'Mở làm ngay'}
              </div>
              <div className="text-[11px] text-slate-500">
                {data.closeAt ? `Đóng: ${formatVietnameseDateTime(data.closeAt)}` : 'Không giới hạn giờ đóng'}
              </div>
            </div>
          </div>
        </div>

        <div className="px-4 py-3 sm:px-5 sm:py-4 border-t border-slate-100 bg-white shrink-0">
          <button
            type="button"
            data-testid="student-assignment-popup-goto-group-btn"
            onClick={() => onGoToGroup(data.groupId)}
            className="w-full py-2.5 px-4 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-extrabold inline-flex items-center justify-center gap-2 shadow-sm cursor-pointer transition-colors"
          >
            <GraduationCap className="w-4 h-4 shrink-0" />
            <span className="truncate">Đi tới nhóm {data.groupName}</span>
            <ArrowRight className="w-4 h-4 shrink-0" />
          </button>
        </div>
      </div>
    </div>
  );
};
