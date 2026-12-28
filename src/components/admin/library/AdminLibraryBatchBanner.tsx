import React from 'react';
import { Loader2, AlertCircle, CheckCircle2, Square, X, Clock } from 'lucide-react';
import type { BatchReprocessStatus } from './useAdminLibraryData';

interface AdminLibraryBatchBannerProps {
  batchStatus: BatchReprocessStatus;
  isCancellingBatch: boolean;
  onCancel: () => void;
  onClose: () => void;
}

export const AdminLibraryBatchBanner: React.FC<AdminLibraryBatchBannerProps> = ({
  batchStatus,
  isCancellingBatch,
  onCancel,
  onClose,
}) => (
  <div
    className={`rounded-2xl border p-4 shadow-sm transition-all ${
      batchStatus.running
        ? 'bg-amber-50/70 border-amber-200 text-amber-950'
        : batchStatus.status === 'interrupted' || (batchStatus.failedCount > 0 && batchStatus.repairedCount === 0)
        ? 'bg-rose-50/80 border-rose-200 text-rose-950'
        : batchStatus.status === 'cancelled'
        ? 'bg-slate-50/90 border-slate-200 text-slate-900'
        : 'bg-emerald-50/70 border-emerald-200 text-emerald-950'
    }`}
  >
    <div className="flex items-start justify-between gap-3 mb-2.5">
      <div className="flex items-start gap-2.5">
        {batchStatus.running ? (
          <Loader2 className="w-4 h-4 text-amber-600 animate-spin shrink-0 mt-0.5" />
        ) : batchStatus.status === 'interrupted' || (batchStatus.failedCount > 0 && batchStatus.repairedCount === 0) ? (
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
        ) : batchStatus.status === 'cancelled' ? (
          <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        ) : (
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
        )}
        <div>
          <p className="text-xs font-extrabold">
            {batchStatus.running
              ? `Đang Xử lý lại & Đồng bộ RAG (${batchStatus.processed}/${batchStatus.total} giáo trình)`
              : batchStatus.status === 'interrupted'
              ? 'Tiến trình bị gián đoạn khi máy chủ khởi động lại — bấm Xử lý lại & Đồng bộ RAG để chạy lại'
              : batchStatus.status === 'cancelled'
              ? `Đã dừng Xử lý lại & Đồng bộ RAG (${batchStatus.repairedCount}/${batchStatus.total} giáo trình)`
              : batchStatus.total === 0
              ? `Hoàn tất rà soát ${batchStatus.scanned} giáo trình: toàn bộ đều đạt chuẩn`
              : `Hoàn tất Xử lý lại & Đồng bộ RAG: ${batchStatus.repairedCount}/${batchStatus.total} giáo trình`}
          </p>
          <p className="text-[11px] opacity-85 mt-0.5">
            {batchStatus.running && batchStatus.currentDocName ? (
              <>
                Đang xử lý: <strong>{batchStatus.currentDocName}</strong> ({batchStatus.currentDocProgress}%
                {batchStatus.currentDocStage ? ` • ${batchStatus.currentDocStage}` : ''})
              </>
            ) : (
              <>
                Đã kiểm tra {batchStatus.scanned} cuốn trong CSDL • Thành công: {batchStatus.repairedCount} • Lỗi:{' '}
                {batchStatus.failedCount}
              </>
            )}
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2 shrink-0">
        {batchStatus.running && (
          <button
            type="button"
            data-testid="admin-library-batch-cancel-btn"
            disabled={isCancellingBatch}
            onClick={onCancel}
            title="Dừng ngay tiến trình đang chạy và mở khóa hàng đợi"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-bold transition-colors shadow-sm cursor-pointer disabled:opacity-60"
          >
            <Square className="w-3 h-3 fill-current" />
            <span>{isCancellingBatch ? 'Đang dừng...' : 'Dừng xử lý'}</span>
          </button>
        )}
        <span className="text-xs font-extrabold tabular-nums px-2 py-0.5 rounded-lg bg-white/80 border border-black/10">
          {batchStatus.overallPercent}%
        </span>
        {!batchStatus.running && (
          <button
            type="button"
            data-testid="admin-library-batch-close-btn"
            onClick={onClose}
            title="Đóng thông báo tiến trình"
            className="p-1 rounded-lg hover:bg-black/5 text-slate-500 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    </div>

    <div className="w-full h-2.5 rounded-full bg-white/90 border border-black/5 overflow-hidden">
      <div
        className={`h-full rounded-full transition-all duration-300 ${
          batchStatus.running
            ? 'bg-gradient-to-r from-amber-500 to-orange-500'
            : batchStatus.status === 'interrupted'
            ? 'bg-gradient-to-r from-rose-500 to-amber-500'
            : batchStatus.status === 'cancelled'
            ? 'bg-gradient-to-r from-slate-400 to-slate-500'
            : 'bg-gradient-to-r from-emerald-500 to-teal-600'
        }`}
        style={{ width: `${Math.max(4, Math.min(100, batchStatus.overallPercent || 0))}%` }}
      />
    </div>

    {Array.isArray(batchStatus.items) && batchStatus.items.length > 0 && (
      <div className="mt-3 pt-3 border-t border-black/10">
        <div className="flex items-center justify-between text-[10.5px] font-bold mb-2 opacity-80">
          <span>Tiến trình từng giáo trình ({batchStatus.items.length} file)</span>
          <span>
            Xong {batchStatus.repairedCount} • Lỗi {batchStatus.failedCount} • Chờ{' '}
            {Math.max(0, batchStatus.items.filter((it) => it.status === 'pending').length)}
          </span>
        </div>
        <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
          {batchStatus.items.map((it) => {
            const pct = it.status === 'success' ? 100 : it.status === 'running' ? Math.max(6, it.progress || 0) : 0;
            return (
              <div key={it.id} className="rounded-xl bg-white/85 border border-black/5 px-3 py-2 space-y-1">
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <div className="flex items-center gap-1.5 min-w-0">
                    {it.status === 'running' ? (
                      <Loader2 className="w-3.5 h-3.5 text-amber-600 animate-spin shrink-0" />
                    ) : it.status === 'success' ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    ) : it.status === 'error' ? (
                      <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                    ) : it.status === 'cancelled' ? (
                      <X className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                    ) : it.status === 'skipped' ? (
                      <CheckCircle2 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    ) : (
                      <Clock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    )}
                    <span className="font-bold text-slate-800 truncate" title={it.name}>
                      {it.name}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[10px] text-slate-500 truncate max-w-[180px]" title={it.stage}>
                      {it.stage}
                    </span>
                    <span className="font-mono font-bold text-[10.5px] text-slate-800 tabular-nums w-11 text-right">
                      {it.status === 'pending'
                        ? 'Chờ'
                        : it.status === 'error'
                        ? 'Lỗi'
                        : it.status === 'cancelled'
                        ? 'Đã dừng'
                        : it.status === 'skipped'
                        ? 'Bỏ qua'
                        : `${pct}%`}
                    </span>
                  </div>
                </div>
                <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      it.status === 'success'
                        ? 'bg-emerald-500'
                        : it.status === 'error'
                        ? 'bg-rose-500'
                        : it.status === 'cancelled' || it.status === 'skipped'
                        ? 'bg-slate-400'
                        : it.status === 'running'
                        ? 'bg-amber-500'
                        : 'bg-slate-300'
                    }`}
                    style={{ width: `${it.status === 'error' ? 100 : pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>
    )}
  </div>
);
