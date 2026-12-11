import React from 'react';
import { Monitor, X } from 'lucide-react';
import { StudyAssignmentInspectPanel, StudyInspectTab } from '../common/StudyAssignmentInspectPanel';

interface AssignmentLiveMonitorModalProps {
  assignmentId: string | null;
  assignmentTitle?: string;
  initialTab?: StudyInspectTab;
  onClose: () => void;
}

export const AssignmentLiveMonitorModal: React.FC<AssignmentLiveMonitorModalProps> = ({
  assignmentId,
  assignmentTitle,
  initialTab = 'overview',
  onClose,
}) => {
  if (!assignmentId) return null;

  return (
    <div
      data-testid="lecturer-live-monitor-modal"
      onClick={onClose}
      className="fixed inset-0 z-[130] bg-slate-950/55 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-slate-100 bg-slate-50 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
              <Monitor className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-extrabold text-slate-900 truncate">
                Tổng quan & Giám sát thi: {assignmentTitle || assignmentId}
              </h3>
              <p className="text-[11px] text-slate-500">
                Tự động cập nhật mỗi 5 giây · Tách riêng Lượt nộp bài, Cảnh báo SEB và Thống kê chi tiết
              </p>
            </div>
          </div>

          <button
            type="button"
            data-testid="lecturer-monitor-close-btn"
            onClick={onClose}
            title="Đóng cửa sổ giám sát"
            className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-rose-50 text-slate-500 hover:text-rose-600 inline-flex items-center justify-center cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="overflow-y-auto flex-1">
          <StudyAssignmentInspectPanel
            assignmentId={assignmentId}
            assignmentTitle={assignmentTitle}
            initialTab={initialTab}
          />
        </div>
      </div>
    </div>
  );
};
