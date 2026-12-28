import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Clock,
  Cpu,
  Eye,
  FileText,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  X,
  Zap,
} from 'lucide-react';
import { AdminPaginationBar } from './AdminPaginationBar';
import { AdminPipelineLogModal } from './infra/AdminPipelineLogModal';

export interface AdminPipelineTabProps {
  pipelineTasks: any[];
  pipelineSummary: any;
  isLoadingPipelines: boolean;
  fetchLivePipelines: (silent?: boolean) => Promise<void>;
  handleRetryPipeline: (task: any) => Promise<void>;
  handleCancelPipeline: (task: any) => Promise<void>;
  isRetryingTaskId: string | null;
  isCancelingTaskId: string | null;
  onOpenLibrary?: () => void;
}

export const AdminPipelineTab: React.FC<AdminPipelineTabProps> = ({
  pipelineTasks,
  pipelineSummary,
  isLoadingPipelines,
  fetchLivePipelines,
  handleRetryPipeline,
  handleCancelPipeline,
  isRetryingTaskId,
  isCancelingTaskId,
  onOpenLibrary,
}) => {
  const [pipelineSearchQuery, setPipelineSearchQuery] = useState('');
  const [pipelineFilterType, setPipelineFilterType] = useState<'all' | 'document' | 'exam'>('all');
  const [pipelineFilterStatus, setPipelineFilterStatus] = useState<'all' | 'running' | 'ready' | 'error' | 'stalled'>('all');
  const [selectedTaskForLog, setSelectedTaskForLog] = useState<any | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => {
    setCurrentPage(1);
  }, [pipelineSearchQuery, pipelineFilterType, pipelineFilterStatus]);

  const filteredTasks = pipelineTasks.filter((t) => {
    const q = pipelineSearchQuery.toLowerCase();
    const matchSearch =
      t.title.toLowerCase().includes(q) ||
      t.userName.toLowerCase().includes(q) ||
      t.userEmail.toLowerCase().includes(q) ||
      t.id.toLowerCase().includes(q);
    const matchType = pipelineFilterType === 'all' || t.type === pipelineFilterType;
    const matchStatus =
      pipelineFilterStatus === 'all' ||
      (pipelineFilterStatus === 'running' && ['extracting', 'embedding', 'uploading', 'generating'].includes(t.status)) ||
      (pipelineFilterStatus === 'ready' && t.status === 'ready') ||
      (pipelineFilterStatus === 'error' && t.status === 'error') ||
      (pipelineFilterStatus === 'stalled' && t.isStalled);
    return matchSearch && matchType && matchStatus;
  });

  const safePage = Math.min(currentPage, Math.max(1, Math.ceil(filteredTasks.length / pageSize)));
  const pageTasks = filteredTasks.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <div className="space-y-4">
      {/* Header 1 dòng gọn (đã xóa banner gradient khổng lồ) */}
      <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#008689]" />
            <span>Hàng đợi tác vụ nền</span>
          </h3>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span>Trực tiếp (5s) • E5 Đa ngữ INT8</span>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onOpenLibrary && (
            <button
              type="button"
              data-testid="admin-pipeline-open-library-btn"
              onClick={onOpenLibrary}
              className="px-3 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <FileText className="w-3.5 h-3.5 text-[#008689]" />
              <span>Kho Giáo trình &amp; RAG</span>
            </button>
          )}
          <button
            type="button"
            data-testid="admin-pipeline-refresh-btn"
            onClick={() => void fetchLivePipelines(false)}
            disabled={isLoadingPipelines}
            className="px-3.5 py-1.5 bg-[#008689] hover:bg-[#006f72] text-white rounded-xl text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 shadow-sm"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingPipelines ? 'animate-spin' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>
      </div>

      {/* 4 KPI sạch */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold text-slate-500 uppercase">Đang xử lý</span>
            <Activity className="w-4 h-4 text-cyan-600" />
          </div>
          <div className="text-2xl font-black text-slate-900 tabular-nums">{pipelineSummary?.activePipelines ?? 0}</div>
          <div className="text-[10.5px] text-slate-500 mt-0.5">OCR, bóc tách &amp; lập chỉ mục RAG</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold text-slate-500 uppercase">Tốc độ bóc tách</span>
            <Zap className="w-4 h-4 text-amber-600" />
          </div>
          <div className="text-xl font-black text-amber-600">{pipelineSummary?.avgParsingVelocity || 'Chưa có mẫu'}</div>
          <div className="text-[10.5px] text-slate-500 mt-0.5">PyMuPDF C-Engine đa luồng</div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold text-slate-500 uppercase">Tốc độ nhúng vector</span>
            <Cpu className="w-4 h-4 text-purple-600" />
          </div>
          <div className="text-xl font-black text-purple-600">{pipelineSummary?.avgEmbeddingVelocity || 'Chưa có mẫu'}</div>
          <div className="text-[10.5px] text-slate-500 mt-0.5 truncate" title={pipelineSummary?.hardwareAcceleration || 'E5 Đa ngữ INT8 · ONNX'}>
            {pipelineSummary?.hardwareAcceleration || 'E5 Đa ngữ INT8 · ONNX'}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-bold text-slate-500 uppercase">Cảnh báo / Lỗi</span>
            <AlertTriangle className="w-4 h-4 text-rose-600" />
          </div>
          <div className="text-2xl font-black text-rose-600 tabular-nums">{pipelineSummary?.stalledOrErrors ?? 0}</div>
          <div className="text-[10.5px] text-slate-500 mt-0.5">Chậm (&gt; 75s) hoặc gián đoạn</div>
        </div>
      </div>

      {/* Bộ lọc */}
      <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
          <input
            type="text"
            data-testid="admin-pipeline-search-input"
            value={pipelineSearchQuery}
            onChange={(e) => setPipelineSearchQuery(e.target.value)}
            placeholder="Tìm theo giảng viên, email hoặc tên tài liệu..."
            className="w-full pl-9 pr-8 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] text-slate-800 placeholder-slate-400"
          />
          {pipelineSearchQuery && (
            <button
              type="button"
              data-testid="admin-pipeline-search-clear-btn"
              onClick={() => setPipelineSearchQuery('')}
              title="Xóa từ khóa tìm kiếm"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 w-5 h-5 rounded-full inline-flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select data-testid="admin-pipeline-type-select" value={pipelineFilterType} onChange={(e) => setPipelineFilterType(e.target.value as any)} className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl text-slate-700 font-semibold focus:outline-none focus:border-[#008689] cursor-pointer">
            <option value="all">Tất cả loại tác vụ</option>
            <option value="document">Nạp giáo trình</option>
            <option value="exam">Sinh đề thi AI</option>
          </select>
          <select data-testid="admin-pipeline-status-select" value={pipelineFilterStatus} onChange={(e) => setPipelineFilterStatus(e.target.value as any)} className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl text-slate-700 font-semibold focus:outline-none focus:border-[#008689] cursor-pointer">
            <option value="all">Tất cả trạng thái</option>
            <option value="running">Đang xử lý</option>
            <option value="ready">Hoàn tất</option>
            <option value="stalled">Chậm (&gt; 75s)</option>
            <option value="error">Lỗi</option>
          </select>
        </div>
      </div>

      {/* Bảng tác vụ */}
      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-100 flex items-center justify-between">
          <h4 className="font-bold text-slate-900 text-xs">Danh sách tác vụ ({filteredTasks.length})</h4>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[10.5px] uppercase tracking-wider">
                <th className="py-2.5 px-4">Giảng viên</th>
                <th className="py-2.5 px-4">Tác vụ</th>
                <th className="py-2.5 px-4">Tiến độ</th>
                <th className="py-2.5 px-3">Thời gian</th>
                <th className="py-2.5 px-4">Chẩn đoán</th>
                <th className="py-2.5 px-4 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {pageTasks.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-slate-400">
                    Không có tác vụ nào phù hợp với bộ lọc hiện tại.
                  </td>
                </tr>
              ) : (
                pageTasks.map((t) => {
                  const isRunning = ['extracting', 'embedding', 'uploading', 'generating'].includes(t.status);
                  const isErr = t.status === 'error';
                  const isReady = t.status === 'ready';
                  return (
                    <tr key={t.id} className="hover:bg-slate-50/80 transition-colors">
                      <td className="py-3 px-4">
                        <div className="font-bold text-slate-900 truncate max-w-[160px]">{t.userName}</div>
                        <div className="text-[10px] text-slate-400 truncate max-w-[160px]">{t.userEmail}</div>
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex items-start gap-2">
                          {t.type === 'document' ? <FileText className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" /> : <Sparkles className="w-4 h-4 text-purple-600 shrink-0 mt-0.5" />}
                          <div className="min-w-0">
                            <div className="font-bold text-slate-900 truncate max-w-xs" title={t.title}>{t.title}</div>
                            <div className="text-[10px] text-slate-500 font-mono">{t.totalPages ? `${t.totalPages} trang` : ''} {t.chaptersCount ? `· ${t.chaptersCount} chương` : ''} ({t.fileSize})</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-4 min-w-[180px]">
                        <div className="flex items-center justify-between text-[10.5px] mb-1">
                          <span className="font-bold text-slate-800">{t.progress}%</span>
                          <span className={isErr ? 'text-rose-600 font-semibold' : isReady ? 'text-emerald-600 font-semibold' : 'text-cyan-700 font-semibold'}>
                            {isReady ? 'Hoàn tất' : isErr ? 'Lỗi' : 'Đang chạy'}
                          </span>
                        </div>
                        <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
                          <div className={`h-full rounded-full ${isErr ? 'bg-rose-500' : isReady ? 'bg-emerald-500' : 'bg-[#008689] animate-pulse'}`} style={{ width: `${Math.min(100, Math.max(5, t.progress))}%` }} />
                        </div>
                        <div className="text-[10px] text-slate-500 truncate mt-0.5" title={t.stage}>{t.stage}</div>
                      </td>
                      <td className="py-3 px-3 font-mono text-[11px] whitespace-nowrap">
                        <span className={`inline-flex items-center gap-1 font-bold ${t.isStalled ? 'text-rose-600' : isReady ? 'text-emerald-700' : 'text-slate-700'}`}>
                          <Clock className="w-3.5 h-3.5 text-slate-400" />
                          {typeof t.elapsedSeconds === 'number' ? `${t.elapsedSeconds}s` : isReady ? 'Xong' : isErr ? 'Lỗi' : '—'}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <div className="text-[11px] text-slate-700 max-w-xs truncate" title={t.diagnosticNote}>{t.diagnosticNote}</div>
                        {t.errorMessage && <div className="text-[10px] text-rose-600 font-mono truncate max-w-xs" title={t.errorMessage}>{t.errorMessage}</div>}
                      </td>
                      <td className="py-3 px-4 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <button type="button" data-testid={`admin-pipeline-inspect-${t.id}-btn`} onClick={() => setSelectedTaskForLog(t)} className="p-1.5 text-slate-500 hover:text-slate-800 hover:bg-slate-100 rounded-lg cursor-pointer" title="Xem nhật ký chi tiết">
                            <Eye className="w-4 h-4" />
                          </button>
                          {t.type === 'document' && (
                            <>
                              <button type="button" data-testid={`admin-pipeline-retry-${t.id}-btn`} onClick={() => void handleRetryPipeline(t)} disabled={isRetryingTaskId === t.id} className="p-1.5 text-[#008689] hover:bg-teal-50 rounded-lg cursor-pointer disabled:opacity-50" title="Chạy lại pipeline">
                                <RotateCcw className={`w-4 h-4 ${isRetryingTaskId === t.id ? 'animate-spin' : ''}`} />
                              </button>
                              {isRunning && (
                                <button type="button" data-testid={`admin-pipeline-cancel-${t.id}-btn`} onClick={() => void handleCancelPipeline(t)} disabled={isCancelingTaskId === t.id} className="p-1.5 text-rose-500 hover:bg-rose-50 rounded-lg cursor-pointer disabled:opacity-50" title="Hủy tác vụ">
                                  <X className="w-4 h-4" />
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        <AdminPaginationBar
          totalItems={filteredTasks.length}
          currentPage={safePage}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
          itemLabel="tác vụ"
          testIdPrefix="admin-pipeline"
        />
      </div>

      <AdminPipelineLogModal
        task={selectedTaskForLog}
        onClose={() => setSelectedTaskForLog(null)}
        onRetry={(t) => void handleRetryPipeline(t)}
      />
    </div>
  );
};

export default AdminPipelineTab;
