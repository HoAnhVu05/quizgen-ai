import React from 'react';
import {
  AlertCircle, AlertTriangle, CheckCircle2, Clock, Cpu, Eye, FileScan,
  MessageSquareWarning, ShieldAlert, UploadCloud, XCircle,
} from 'lucide-react';
import { OcrPreflightMeta, SimilarMatchMeta, TextbookFile } from '../../types';
import { WorkerStatusBadge } from './WorkerStatusBadge';

export interface TextbookStatusCellItem {
  id?: string;
  name?: string;
  status: TextbookFile['status'];
  progress?: number;
  stage?: string;
  statusDetail?: string;
  totalPages?: number;
  errorMessage?: string | null;
  moderationReason?: string | null;
  adminReviewNote?: string | null;
  ocrMeta?: OcrPreflightMeta | null;
  similarMeta?: SimilarMatchMeta | null;
  workerStatus?: TextbookFile['workerStatus'];
  workerProgress?: number;
  workerCompletedAt?: string | null;
}

interface TextbookStatusCellProps {
  item: TextbookStatusCellItem;
  onInspectViolation?: (doc: { id: string; name?: string }) => void;
}

/**
 * Single Source of Truth cho cột Trạng thái & Thanh tiến độ của giáo trình.
 * Dùng chung cho cả bảng MyTextbooksTab lẫn bảng Đời sách (BookLineageModal).
 */
export const TextbookStatusCell: React.FC<TextbookStatusCellProps> = ({ item, onInspectViolation }) => {
  const { status } = item;

  if (status === 'uploading' || status === 'embedding' || status === 'extracting') {
    const isUp = status === 'uploading';
    const isEmb = status === 'embedding';
    const pct = isUp ? (item.progress || 10) : isEmb ? (item.progress ?? 0) : (item.progress || 25);
    const label = item.stage || item.statusDetail || (isUp ? 'Đang tải lên máy chủ...' : isEmb ? 'Đang lập chỉ mục vector...' : 'Đang bóc tách văn bản...');
    const txtCls = isUp ? 'text-sky-700' : isEmb ? 'text-[#008689]' : 'text-amber-700';
    const barCls = isUp ? 'bg-sky-500' : isEmb ? 'bg-gradient-to-r from-teal-500 to-cyan-500' : 'bg-amber-500';
    const Icon = isUp ? UploadCloud : isEmb ? Cpu : Clock;
    const iconCls = isUp ? 'w-3 h-3 animate-pulse text-sky-600 shrink-0' : isEmb ? 'w-3 h-3 animate-spin shrink-0' : 'w-3 h-3 animate-spin text-amber-600 shrink-0';
    return (
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-2 text-[10px]">
          <span className={`${txtCls} font-bold flex items-center gap-1`}>
            <Icon className={iconCls} />
            <span>{label}</span>
          </span>
          <span className={`font-mono ${txtCls} font-bold`}>{pct}%</span>
        </div>
        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
          <div className={`${barCls} h-1.5 rounded-full transition-all duration-300`} style={{ width: `${Math.min(100, Math.max(5, pct))}%` }} />
        </div>
      </div>
    );
  }

  if (status === 'screening') {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
        <Cpu className="w-3 h-3 animate-spin" />
        <span>Đang kiểm duyệt quy chuẩn...</span>
      </span>
    );
  }

  if (status === 'awaiting_lineage_confirm') {
    return (
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300">
          <AlertTriangle className="w-3 h-3 text-amber-600" />
          <span>Trùng lặp ~{(item.similarMeta?.similarityPct || 0).toFixed(1)}%</span>
        </span>
        <p className="text-[10px] text-amber-700 leading-tight max-w-[230px]">
          Chờ xác nhận ghép Đời sách hoặc lưu độc lập.
        </p>
      </div>
    );
  }

  if (status === 'awaiting_ocr_confirm') {
    return (
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300">
          <FileScan className="w-3 h-3 text-amber-600" />
          <span>Chờ xác nhận quét OCR</span>
        </span>
        <p className="text-[11px] text-amber-700 leading-tight max-w-[230px]">
          Cần OCR {item.ocrMeta?.ocrNeededPages || item.totalPages || '?'} trang •{' '}
          {item.ocrMeta?.estimatedLabelVi || 'bấm Xác nhận OCR để xem ước lượng'}
        </p>
      </div>
    );
  }

  if (status === 'cancelled') {
    return (
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-300">
          <XCircle className="w-3 h-3 text-slate-500" />
          <span>Đã hủy quét</span>
        </span>
        {item.errorMessage && (
          <p className="text-[11px] text-slate-500 leading-tight max-w-[220px]">
            {item.errorMessage}
          </p>
        )}
      </div>
    );
  }

  if (status === 'ready') {
    return (
      <div className="space-y-1">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
            <span>Sẵn sàng sinh đề</span>
          </span>
          <WorkerStatusBadge
            workerStatus={item.workerStatus}
            workerProgress={item.workerProgress}
            workerCompletedAt={item.workerCompletedAt ?? undefined}
            compact
          />
        </div>
        {item.ocrMeta?.ocrWarning && (
          <p
            className="text-[10px] text-amber-700 leading-tight max-w-[220px]"
            title="Tài liệu đã qua nhận diện chữ OCR, hãy kiểm tra lại công thức toán học và bảng biểu khi sinh đề."
          >
            Đã OCR {item.ocrMeta.completedOcrPages ?? item.ocrMeta.ocrNeededPages ?? 0}/
            {item.ocrMeta.totalPages || item.totalPages || 0} trang
          </p>
        )}
        {((item.ocrMeta?.parseWarnings?.length ?? 0) > 0 || (item.ocrMeta?.unsupportedMathTypeCount || 0) > 0) && (
          <p
            className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-1.5 py-0.5 leading-tight max-w-[240px]"
            title={item.ocrMeta?.parseWarnings?.join(' • ') || ''}
          >
            {item.ocrMeta?.parseWarnings?.[0] ||
              `Bỏ qua ${item.ocrMeta?.unsupportedMathTypeCount} công thức MathType cũ (.wmf/.emf) không dịch được`}
          </p>
        )}
      </div>
    );
  }

  const note = item.adminReviewNote || item.moderationReason || item.errorMessage;
  return (
    <div className="space-y-1">
      {status === 'quarantined' ? (
        <span
          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300"
          title={item.moderationReason || item.errorMessage || undefined}
        >
          <ShieldAlert className="w-3 h-3 text-amber-600" />
          <span>Đã chặn (Chưa đạt chuẩn)</span>
        </span>
      ) : status === 'appealing' ? (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-purple-50 text-purple-800 border border-purple-200">
          <MessageSquareWarning className="w-3 h-3 text-purple-600" />
          <span>Đang chờ Admin duyệt</span>
        </span>
      ) : status === 'rejected_final' ? (
        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-300">
          <AlertCircle className="w-3 h-3 text-slate-500" />
          <span>Từ chối vĩnh viễn</span>
        </span>
      ) : (
        <span
          className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-rose-50 text-rose-700 border border-rose-200"
          title={item.errorMessage || 'Quá trình bóc tách tài liệu gặp sự cố'}
        >
          <AlertCircle className="w-3 h-3 text-rose-600" />
          <span>Lỗi xử lý</span>
        </span>
      )}
      {note && (
        <p
          className={`text-[10px] max-w-[230px] leading-snug line-clamp-2 ${
            status === 'appealing' ? 'text-purple-700' : 'text-rose-600'
          }`}
          title={note}
        >
          {status === 'rejected_final' && item.adminReviewNote ? `Admin: ${item.adminReviewNote}` : note}
        </p>
      )}
      {onInspectViolation &&
        item.id &&
        (status === 'quarantined' ||
          status === 'appealing' ||
          status === 'rejected_final' ||
          (status === 'error' &&
            /vi phạm|quy chuẩn|không phù hợp|nội dung nhạy cảm|bị từ chối/i.test(
              String(item.moderationReason || item.errorMessage || '')
            ))) && (
        <button
          type="button"
          data-testid={`textbook-status-inspect-violation-btn-${item.id}`}
          data-doc-id={item.id}
          onClick={() => onInspectViolation({ id: item.id!, name: item.name })}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] font-bold bg-white hover:bg-teal-50 text-slate-700 hover:text-[#008689] border border-slate-200 hover:border-teal-200 cursor-pointer"
        >
          <Eye className="w-3 h-3" />
          <span>Xem vị trí vi phạm</span>
        </button>
      )}
    </div>
  );
};
