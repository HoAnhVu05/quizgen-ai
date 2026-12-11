import React, { useCallback, useEffect, useState } from 'react';
import { Monitor, RefreshCw, ShieldAlert, X } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';

interface LiveStudentRow {
  attemptId: string;
  studentName: string;
  studentEmail: string;
  status: string;
  currentQuestionIndex: number;
  answeredCount: number;
  totalQuestions: number;
  outCount: number;
  hasWarning: boolean;
  lastOutAt?: string | null;
  score?: number | null;
  updatedAt?: string | null;
}

interface AssignmentLiveMonitorModalProps {
  assignmentId: string | null;
  assignmentTitle?: string;
  onClose: () => void;
}

export const AssignmentLiveMonitorModal: React.FC<AssignmentLiveMonitorModalProps> = ({
  assignmentId,
  assignmentTitle,
  onClose,
}) => {
  const [students, setStudents] = useState<LiveStudentRow[]>([]);
  const [summary, setSummary] = useState({ total: 0, activeCount: 0, submittedCount: 0, warningCount: 0 });
  const [loading, setLoading] = useState(false);

  const fetchLive = useCallback(async () => {
    if (!assignmentId) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/live-monitor`
      );
      if (res.ok) {
        const data = await res.json();
        setStudents(data?.students || []);
        if (data?.summary) setSummary(data.summary);
      }
    } finally {
      setLoading(false);
    }
  }, [assignmentId]);

  useEffect(() => {
    if (!assignmentId) return;
    void fetchLive();
    const timer = window.setInterval(() => {
      void fetchLive();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [assignmentId, fetchLive]);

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
                Giám sát làm bài trực tiếp: {assignmentTitle || assignmentId}
              </h3>
              <p className="text-[11px] text-slate-500">
                Tự động cập nhật mỗi 3 giây · Theo dõi câu đang làm &amp; cảnh báo thoát trang (SEB)
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              data-testid="lecturer-monitor-refresh-btn"
              onClick={() => void fetchLive()}
              title="Làm mới dữ liệu giám sát"
              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 inline-flex items-center justify-center cursor-pointer"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              type="button"
              data-testid="lecturer-monitor-close-btn"
              onClick={onClose}
              title="Đóng cửa sổ giám sát"
              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-rose-50 text-slate-500 hover:text-rose-600 inline-flex items-center justify-center cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="p-4 sm:p-5 overflow-y-auto space-y-4">
          <div className="grid grid-cols-3 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-teal-50 border border-teal-200">
              <div className="text-teal-700 font-bold text-[11px]">Đang làm bài</div>
              <div className="text-xl font-black text-[#008689]">{summary.activeCount}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-slate-600 font-bold text-[11px]">Đã nộp bài</div>
              <div className="text-xl font-black text-slate-900">{summary.submittedCount}</div>
            </div>
            <div
              className={`p-3 rounded-xl border ${
                summary.warningCount > 0
                  ? 'bg-rose-50 border-rose-300 text-rose-800'
                  : 'bg-emerald-50 border-emerald-200 text-emerald-800'
              }`}
            >
              <div className="font-bold text-[11px]">Cảnh báo Out web</div>
              <div className="text-xl font-black">{summary.warningCount}</div>
            </div>
          </div>

          {students.length === 0 ? (
            <div className="p-8 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400">
              Chưa có học sinh / sinh viên nào bắt đầu làm bài này.
            </div>
          ) : (
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                    <th className="py-2.5 px-3">Học sinh / Sinh viên</th>
                    <th className="py-2.5 px-3">Trạng thái</th>
                    <th className="py-2.5 px-3">Đang làm tới</th>
                    <th className="py-2.5 px-3">Đã trả lời</th>
                    <th className="py-2.5 px-3 text-right">Out web</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {students.map((st) => (
                    <tr key={st.attemptId} className={st.hasWarning ? 'bg-rose-50/40' : ''}>
                      <td className="py-2.5 px-3">
                        <div className="font-bold text-slate-900">{st.studentName}</div>
                        <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                      </td>
                      <td className="py-2.5 px-3">
                        {st.status === 'in_progress' ? (
                          <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-bold">
                            Đang thi
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-bold">
                            Đã nộp ({st.score ?? 0}đ)
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono font-bold text-slate-800">
                        Câu {st.currentQuestionIndex}/{st.totalQuestions}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-600">
                        {st.answeredCount}/{st.totalQuestions}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        {st.outCount > 0 ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-black animate-pulse">
                            <ShieldAlert className="w-3 h-3" />
                            <span>{st.outCount} lần</span>
                          </span>
                        ) : (
                          <span className="text-[11px] font-semibold text-emerald-600">0</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
