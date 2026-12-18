import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Eye,
  Loader2,
  RotateCcw,
  Search,
  StopCircle,
  XCircle,
} from 'lucide-react';
import { formatWorkerDateTime, WorkerStatusBadge } from '../textbook/WorkerStatusBadge';

export interface WorkerRecentJobItem {
  id: string;
  documentId: string;
  documentName: string;
  documentTotalPages?: number;
  documentChaptersCount?: number;
  workerStatus?: string;
  status: 'pending' | 'claimed' | 'completed' | 'failed' | 'cancelled' | string;
  workerId?: string | null;
  totalSlots: number;
  progress: number;
  stage?: string | null;
  stageLabel?: string | null;
  attempts: number;
  maxAttempts?: number;
  errorMessage?: string | null;
  canRetry?: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
  completedAt?: string | null;
}

type JobFilterMode = 'all' | 'active' | 'completed' | 'failed';

export interface AdminWorkerJobsTableProps {
  jobs: WorkerRecentJobItem[];
  busyJobId: string | null;
  onPreviewDocument: (job: WorkerRecentJobItem) => void;
  onCancelJob: (job: WorkerRecentJobItem) => void;
  onRetryJob: (job: WorkerRecentJobItem) => void;
}

function getJobStatusStyle(status: string): { label: string; cls: string; icon: React.ReactNode } {
  switch (status) {
    case 'pending':
      return {
        label: 'Đang chờ',
        cls: 'bg-amber-50 text-amber-800 border-amber-200',
        icon: <Clock className="w-3 h-3 shrink-0" />,
      };
    case 'claimed':
      return {
        label: 'Đang chạy',
        cls: 'bg-blue-50 text-blue-700 border-blue-200',
        icon: <Loader2 className="w-3 h-3 animate-spin shrink-0" />,
      };
    case 'completed':
      return {
        label: 'Hoàn tất',
        cls: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        icon: <CheckCircle2 className="w-3 h-3 shrink-0" />,
      };
    case 'failed':
      return {
        label: 'Thất bại',
        cls: 'bg-rose-50 text-rose-700 border-rose-200',
        icon: <AlertTriangle className="w-3 h-3 shrink-0" />,
      };
    case 'cancelled':
      return {
        label: 'Đã hủy',
        cls: 'bg-slate-100 text-slate-600 border-slate-300',
        icon: <XCircle className="w-3 h-3 shrink-0" />,
      };
    default:
      return {
        label: status,
        cls: 'bg-slate-100 text-slate-700 border-slate-200',
        icon: <Clock className="w-3 h-3 shrink-0" />,
      };
  }
}

export const AdminWorkerJobsTable: React.FC<AdminWorkerJobsTableProps> = ({
  jobs,
  busyJobId,
  onPreviewDocument,
  onCancelJob,
  onRetryJob,
}) => {
  const [filterMode, setFilterMode] = useState<JobFilterMode>('all');
  const [searchQuery, setSearchQuery] = useState('');

  const counts = useMemo(() => {
    let active = 0;
    let completed = 0;
    let failed = 0;
    for (const j of jobs) {
      if (j.status === 'pending' || j.status === 'claimed') active += 1;
      else if (j.status === 'completed') completed += 1;
      else if (j.status === 'failed' || j.status === 'cancelled') failed += 1;
    }
    return { all: jobs.length, active, completed, failed };
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return jobs.filter((j) => {
      if (filterMode === 'active' && j.status !== 'pending' && j.status !== 'claimed') return false;
      if (filterMode === 'completed' && j.status !== 'completed') return false;
      if (filterMode === 'failed' && j.status !== 'failed' && j.status !== 'cancelled') return false;
      if (q) {
        const hay = `${j.documentName} ${j.id} ${j.workerId || ''} ${j.stageLabel || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [jobs, filterMode, searchQuery]);

  return (
    <div className="pt-3 border-t border-slate-100 space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
        <div>
          <h4 className="text-xs font-extrabold text-slate-900">
            Hàng đợi &amp; Lịch sử nâng cấp giáo trình ({filteredJobs.length})
          </h4>
          <p className="text-[11px] text-slate-500">
            Theo dõi trực tiếp từng cuốn đang chờ, đang OCR/LaTeX trên máy trạm và bấm biểu tượng mắt để kiểm tra nội dung mới cập nhật.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <div className="relative">
            <Search className="w-3 h-3 text-slate-400 absolute left-2.5 top-2" />
            <input
              type="text"
              data-testid="admin-worker-jobs-search-input"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm tên sách, mã job..."
              className="pl-7 pr-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 text-[11px] text-slate-700 outline-none focus:border-[#008689] w-44"
            />
          </div>
          <button
            type="button"
            data-testid="admin-worker-jobs-filter-all-btn"
            onClick={() => setFilterMode('all')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-colors ${
              filterMode === 'all'
                ? 'bg-[#008689] text-white border-[#008689]'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            Tất cả ({counts.all})
          </button>
          <button
            type="button"
            data-testid="admin-worker-jobs-filter-active-btn"
            onClick={() => setFilterMode('active')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-colors ${
              filterMode === 'active'
                ? 'bg-blue-600 text-white border-blue-600'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            Chờ &amp; Chạy ({counts.active})
          </button>
          <button
            type="button"
            data-testid="admin-worker-jobs-filter-completed-btn"
            onClick={() => setFilterMode('completed')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-colors ${
              filterMode === 'completed'
                ? 'bg-emerald-600 text-white border-emerald-600'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            Hoàn tất ({counts.completed})
          </button>
          <button
            type="button"
            data-testid="admin-worker-jobs-filter-failed-btn"
            onClick={() => setFilterMode('failed')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-colors ${
              filterMode === 'failed'
                ? 'bg-rose-600 text-white border-rose-600'
                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
            }`}
          >
            Lỗi / Hủy ({counts.failed})
          </button>
        </div>
      </div>

      {filteredJobs.length === 0 ? (
        <div className="p-4 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400">
          Không có tác vụ Worker nào khớp bộ lọc hiện tại.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full text-left border-collapse text-xs">
            <thead className="bg-slate-50 text-slate-600 text-[10.5px] uppercase tracking-wider border-b border-slate-200">
              <tr>
                <th className="py-2.5 px-3.5 font-bold">Giáo trình</th>
                <th className="py-2.5 px-3 font-bold">Trạng thái &amp; Tiến độ</th>
                <th className="py-2.5 px-3 font-bold">Máy trạm &amp; Cập nhật</th>
                <th className="py-2.5 px-3.5 font-bold text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {filteredJobs.map((job) => {
                const badge = getJobStatusStyle(job.status);
                const pct = job.status === 'completed' ? 100 : Math.max(0, Math.min(100, job.progress || 0));
                const isBusy = busyJobId === job.id;
                const isActive = job.status === 'pending' || job.status === 'claimed';

                return (
                  <tr
                    key={job.id}
                    data-doc-id={job.documentId}
                    data-job-id={job.id}
                    className="hover:bg-slate-50/70 transition-colors"
                  >
                    <td className="py-2.5 px-3.5 max-w-[280px]">
                      <div className="space-y-1">
                        <p className="font-bold text-slate-900 truncate" title={job.documentName}>
                          {job.documentName}
                        </p>
                        <div className="flex flex-wrap items-center gap-1.5 text-[10.5px] text-slate-500">
                          <span className="font-mono text-slate-400">{job.id}</span>
                          <span>•</span>
                          <span>{job.totalSlots} ảnh/trang</span>
                          {typeof job.documentTotalPages === 'number' && job.documentTotalPages > 0 && (
                            <>
                              <span>•</span>
                              <span>
                                {job.documentTotalPages} trang / {job.documentChaptersCount ?? 0} chương
                              </span>
                            </>
                          )}
                        </div>
                        {job.workerStatus && job.workerStatus !== 'none' && (
                          <div>
                            <WorkerStatusBadge
                              workerStatus={job.workerStatus}
                              workerProgress={job.progress}
                              workerCompletedAt={job.completedAt || undefined}
                              compact
                            />
                          </div>
                        )}
                      </div>
                    </td>

                    <td className="py-2.5 px-3 min-w-[210px]">
                      <div className="space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-bold ${badge.cls}`}
                          >
                            {badge.icon}
                            <span>{badge.label}</span>
                          </span>
                          <span className="font-mono text-[11px] font-bold text-slate-700">{pct}%</span>
                        </div>
                        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className={`h-1.5 rounded-full transition-all duration-300 ${
                              job.status === 'completed'
                                ? 'bg-emerald-500'
                                : job.status === 'failed'
                                  ? 'bg-rose-500'
                                  : job.status === 'cancelled'
                                    ? 'bg-slate-400'
                                    : 'bg-blue-500'
                            }`}
                            style={{ width: `${Math.max(4, pct)}%` }}
                          />
                        </div>
                        <p className="text-[10.5px] text-slate-600 truncate max-w-[240px]" title={job.errorMessage || job.stageLabel || ''}>
                          {job.errorMessage ? (
                            <span className="text-rose-600 font-medium">{job.errorMessage}</span>
                          ) : (
                            job.stageLabel || job.stage || 'Đang xử lý'
                          )}
                        </p>
                      </div>
                    </td>

                    <td className="py-2.5 px-3 text-[11px] text-slate-600 whitespace-nowrap">
                      <div className="space-y-0.5">
                        <p className="font-mono text-[10.5px] text-slate-700 truncate max-w-[190px]" title={job.workerId || ''}>
                          {job.workerId ? job.workerId : 'Chưa gán máy'}
                        </p>
                        <p className="text-[10.5px] text-slate-500">
                          Lần thử: {job.attempts}/{job.maxAttempts ?? 3}
                        </p>
                        <p className="text-[10px] text-slate-400 font-mono">
                          {formatWorkerDateTime(job.completedAt || job.updatedAt || job.createdAt)}
                        </p>
                      </div>
                    </td>

                    <td className="py-2.5 px-3.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center justify-end gap-1">
                        <button
                          type="button"
                          data-testid={`admin-worker-job-preview-btn-${job.id}`}
                          data-doc-id={job.documentId}
                          onClick={() => onPreviewDocument(job)}
                          className="px-2 py-1 rounded-lg border border-slate-200 bg-white hover:bg-teal-50 hover:border-[#008689]/40 text-slate-700 hover:text-[#008689] text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer"
                          title="Mở xem nội dung giáo trình, công thức KaTeX và hình ảnh mới cập nhật"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          <span>Xem nội dung</span>
                        </button>
                        {job.canRetry && (
                          <button
                            type="button"
                            data-testid={`admin-worker-job-retry-btn-${job.id}`}
                            data-doc-id={job.documentId}
                            disabled={isBusy}
                            onClick={() => onRetryJob(job)}
                            className="px-2 py-1 rounded-lg border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                            title="Đưa tác vụ này trở lại hàng đợi Worker"
                          >
                            <RotateCcw className={`w-3 h-3 ${isBusy ? 'animate-spin' : ''}`} />
                            <span>Chạy lại</span>
                          </button>
                        )}
                        {isActive && (
                          <button
                            type="button"
                            data-testid={`admin-worker-job-cancel-btn-${job.id}`}
                            data-doc-id={job.documentId}
                            disabled={isBusy}
                            onClick={() => onCancelJob(job)}
                            className="px-2 py-1 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                            title="Hủy tác vụ Worker này"
                          >
                            <StopCircle className="w-3 h-3" />
                            <span>Hủy</span>
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
