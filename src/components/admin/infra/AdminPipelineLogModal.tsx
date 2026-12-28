import React from 'react';
import { RotateCcw, Terminal, X } from 'lucide-react';

export interface AdminPipelineLogModalProps {
  task: any | null;
  onClose: () => void;
  onRetry: (task: any) => void;
}

export const AdminPipelineLogModal: React.FC<AdminPipelineLogModalProps> = ({
  task,
  onClose,
  onRetry,
}) => {
  if (!task) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white rounded-3xl max-w-2xl w-full p-6 shadow-2xl border border-slate-200 space-y-4 max-h-[85vh] overflow-y-auto">
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <Terminal className="w-5 h-5 text-[#008689]" />
            <h4 className="font-bold text-slate-900 text-sm">
              Nhật ký chẩn đoán kỹ thuật (Task Inspector)
            </h4>
          </div>
          <button
            type="button"
            data-testid="admin-pipeline-log-close-btn"
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs bg-slate-50 p-4 rounded-xl border border-slate-200">
          <div>
            <span className="text-slate-400 font-semibold">Mã tác vụ:</span>{' '}
            <span className="font-mono font-bold text-slate-800">{task.id}</span>
          </div>
          <div>
            <span className="text-slate-400 font-semibold">Tài khoản:</span>{' '}
            <span className="font-bold text-slate-800">{task.userName} ({task.userEmail})</span>
          </div>
          <div>
            <span className="text-slate-400 font-semibold">Tên tài liệu / Tác vụ:</span>{' '}
            <span className="font-bold text-slate-800">{task.title}</span>
          </div>
          <div>
            <span className="text-slate-400 font-semibold">Quy mô:</span>{' '}
            <span className="font-mono text-slate-800">{task.totalPages || 0} trang · {task.chaptersCount || 0} chương</span>
          </div>
          <div>
            <span className="text-slate-400 font-semibold">Trạng thái:</span>{' '}
            <span className="font-bold text-[#008689] uppercase">{task.status} ({task.progress}%)</span>
          </div>
          <div>
            <span className="text-slate-400 font-semibold">Thời gian chạy:</span>{' '}
            <span className="font-bold text-slate-800">
              {typeof task.elapsedSeconds === 'number' ? `${task.elapsedSeconds}s` : 'Chưa ghi nhận'}
            </span>
          </div>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-bold text-slate-700">Chẩn đoán hệ thống:</label>
          <div className="p-3 bg-teal-50 border border-teal-200 rounded-xl text-xs text-teal-800 font-medium">
            {task.diagnosticNote}
          </div>
        </div>

        {task.errorMessage && (
          <div className="space-y-1.5">
            <label className="text-xs font-bold text-rose-700">Chi tiết ngoại lệ (Stack Trace):</label>
            <pre className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-[11px] text-rose-900 font-mono whitespace-pre-wrap overflow-x-auto max-h-48">
              {task.errorMessage}
            </pre>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-100">
          {task.type === 'document' && (
            <button
              type="button"
              data-testid="admin-pipeline-log-retry-btn"
              onClick={() => {
                onClose();
                onRetry(task);
              }}
              className="px-4 py-2 bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold rounded-xl flex items-center gap-1.5 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Chạy lại tác vụ</span>
            </button>
          )}
          <button
            type="button"
            data-testid="admin-pipeline-log-footer-close-btn"
            onClick={onClose}
            className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold rounded-xl cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
};

export default AdminPipelineLogModal;
