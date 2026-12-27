import React from 'react';
import {
  ArrowRight, Download, Eye, FileScan, FileText, GitBranch,
  Globe, Lock, Mail, RotateCcw, Star, StopCircle, Trash2,
} from 'lucide-react';
import { OcrPreflightMeta, SimilarMatchMeta, TextbookFile } from '../../types';
import { TextbookStatusCell } from './TextbookStatusCell';

export interface BookVersionNode {
  id: string;
  userId?: string;
  name: string;
  size: string;
  totalPages: number;
  chaptersCount: number;
  status: TextbookFile['status'];
  progress: number;
  stage?: string;
  statusDetail?: string;
  errorMessage?: string | null;
  moderationReason?: string | null;
  adminReviewNote?: string | null;
  ocrMeta?: OcrPreflightMeta | null;
  similarMeta?: SimilarMatchMeta | null;
  workerStatus?: TextbookFile['workerStatus'];
  workerProgress?: number;
  workerCompletedAt?: string | null;
  lineageId: string;
  versionNumber: number;
  isActiveVersion: boolean;
  versionNote?: string;
  isShared?: boolean;
  sharingScope?: string;
  authorName?: string;
  isOwner?: boolean;
  uploadedAt: string;
}

const ACTIVE_PROCESSING_STATUSES = new Set(['uploading', 'screening', 'extracting', 'embedding']);

export interface BookLineageVersionCardProps {
  ver: BookVersionNode;
  canSetDefault: boolean;
  busyId: string | null;
  onPreview: (ver: BookVersionNode) => void;
  onInspectChunks?: (ver: BookVersionNode) => void;
  onDownload: (ver: BookVersionNode) => void;
  onUse: (ver: BookVersionNode) => void;
  onSetDefault: (ver: BookVersionNode) => void;
  onToggleShareVersion?: (ver: BookVersionNode) => void;
  onOpenShareModal?: (ver: BookVersionNode) => void;
  onRequestDelete?: (ver: BookVersionNode) => void;
  onCancelProcessing?: (ver: BookVersionNode) => void;
  onRetryProcessing?: (ver: BookVersionNode) => void;
  onConfirmOcr?: (ver: BookVersionNode) => void;
  onResolveSimilar?: (ver: BookVersionNode) => void;
}

/**
 * Thẻ nút 2 tầng gọn gàng trên nhánh dọc của BookLineageModal — giữ đầy đủ
 * toàn bộ nút thao tác trực tiếp (không giấu menu •••) & dùng chung TextbookStatusCell.
 */
export const BookLineageVersionCard: React.FC<BookLineageVersionCardProps> = ({
  ver,
  canSetDefault,
  busyId,
  onPreview,
  onInspectChunks,
  onDownload,
  onUse,
  onSetDefault,
  onToggleShareVersion,
  onOpenShareModal,
  onRequestDelete,
  onCancelProcessing,
  onRetryProcessing,
  onConfirmOcr,
  onResolveSimilar,
}) => {
  const isProcessing = ACTIVE_PROCESSING_STATUSES.has(String(ver.status || '').toLowerCase());
  const isReady = ver.status === 'ready';
  const isPublic = Boolean(ver.isShared) && String(ver.sharingScope || 'private').toLowerCase() !== 'private';
  const isBusy = busyId === ver.id;
  const canDownload = Boolean(ver.isOwner || canSetDefault);

  return (
    <div
      data-testid={`textbook-lineage-node-${ver.id}`}
      data-doc-id={ver.id}
      className={`relative rounded-2xl border p-3 transition-colors ${
        ver.isActiveVersion
          ? 'bg-teal-50/35 border-[#008689]/40'
          : 'bg-white border-slate-200 hover:border-slate-300'
      }`}
    >
      <span
        className={`absolute -left-[19px] top-4 w-3.5 h-3.5 rounded-full border-2 border-white shadow-sm ${
          ver.isActiveVersion ? 'bg-[#008689]' : isProcessing ? 'bg-amber-400' : 'bg-slate-300'
        }`}
      />

      {/* Hàng trên: Định danh + Quy mô (trái) & Trạng thái/Tiến độ (phải) */}
      <div className="flex flex-wrap sm:flex-nowrap items-start justify-between gap-2.5">
        <div className="min-w-0 flex-1 space-y-0.5">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="px-1.5 py-0.5 rounded-md text-[10px] font-extrabold bg-slate-900 text-white font-mono">
              v{ver.versionNumber}
            </span>
            <span className="text-xs font-bold text-slate-900 truncate max-w-[260px]" title={ver.name}>
              {ver.name}
            </span>
            {ver.isActiveVersion ? (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200">
                <Star className="w-2.5 h-2.5 fill-[#008689] text-[#008689]" />
                <span>Mặc định</span>
              </span>
            ) : (
              canSetDefault &&
              isReady && (
                <button
                  type="button"
                  data-testid={`textbook-lineage-set-default-btn-${ver.id}`}
                  data-doc-id={ver.id}
                  disabled={isBusy}
                  onClick={() => onSetDefault(ver)}
                  className="inline-flex items-center px-1.5 py-0.5 rounded-md text-[10px] font-semibold bg-slate-100 hover:bg-teal-50 text-slate-600 hover:text-[#008689] border border-slate-200 hover:border-teal-200 transition-colors cursor-pointer disabled:opacity-50"
                  title="Đặt phiên bản này làm bản đại diện mặc định của Đời sách"
                >
                  Đặt mặc định
                </button>
              )
            )}
          </div>
          <p className="text-[10px] text-slate-400 font-mono">
            {ver.totalPages} trang · {ver.chaptersCount} chương · {ver.size} · {ver.uploadedAt}
          </p>
          {ver.versionNote && (
            <p className="text-[10px] text-slate-500 leading-snug line-clamp-1" title={ver.versionNote}>
              Ghi chú: {ver.versionNote}
            </p>
          )}
        </div>
        <div className="shrink-0 max-w-[185px]">
          <TextbookStatusCell item={ver} />
        </div>
      </div>

      {/* Hàng dưới: Công tắc riêng tư từng đời (trái) & Toàn bộ nút thao tác trực tiếp (phải) */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 mt-2 border-t border-slate-100">
        <div>
          {!isReady ? (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-semibold bg-slate-100 text-slate-500 border border-slate-200">
              <Lock className="w-3 h-3" />
              <span>Riêng tư (Chờ xử lý)</span>
            </span>
          ) : canSetDefault && onToggleShareVersion ? (
            <button
              type="button"
              data-testid={`textbook-lineage-share-toggle-${ver.id}`}
              data-doc-id={ver.id}
              disabled={isBusy}
              onClick={() => onToggleShareVersion(ver)}
              title={
                isPublic
                  ? 'Bản này đang chia sẻ lên Thư viện. Bấm để chuyển riêng bản này về Riêng tư.'
                  : 'Bản này đang Riêng tư. Bấm để chia sẻ riêng bản này lên Thư viện.'
              }
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer disabled:opacity-50 ${
                isPublic
                  ? 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                  : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
              }`}
            >
              {isPublic ? (
                <>
                  <Globe className="w-3 h-3 text-blue-600" />
                  <span>Đã chia sẻ Thư viện</span>
                </>
              ) : (
                <>
                  <Lock className="w-3 h-3 text-slate-500" />
                  <span>Riêng tư</span>
                </>
              )}
            </button>
          ) : (
            <span
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-lg text-[10px] font-semibold border ${
                isPublic
                  ? 'bg-blue-50 text-blue-700 border-blue-200'
                  : 'bg-slate-100 text-slate-500 border-slate-200'
              }`}
            >
              {isPublic ? <Globe className="w-3 h-3 text-blue-600" /> : <Lock className="w-3 h-3 text-slate-500" />}
              <span>{isPublic ? 'Đã chia sẻ Thư viện' : 'Riêng tư'}</span>
            </span>
          )}
        </div>

        <div className="inline-flex items-center justify-end gap-0.5 flex-wrap">
          {isProcessing && canSetDefault && onCancelProcessing && (
            <button
              type="button"
              data-testid={`textbook-lineage-cancel-btn-${ver.id}`}
              data-doc-id={ver.id}
              disabled={isBusy}
              onClick={() => onCancelProcessing(ver)}
              className="px-2 py-1 text-[11px] font-bold bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1 disabled:opacity-50"
              title="Dừng ngay tiến trình xử lý phiên bản này"
            >
              <StopCircle className="w-3.5 h-3.5" />
              <span>Dừng quét</span>
            </button>
          )}
          {ver.status === 'awaiting_ocr_confirm' && canSetDefault && onConfirmOcr && (
            <button
              type="button"
              data-testid={`textbook-lineage-ocr-confirm-btn-${ver.id}`}
              data-doc-id={ver.id}
              onClick={() => onConfirmOcr(ver)}
              className="px-2 py-1 text-[11px] font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
              title="Xem ước lượng OCR và xác nhận quét phiên bản này"
            >
              <FileScan className="w-3.5 h-3.5" />
              <span>Xác nhận OCR</span>
            </button>
          )}
          {ver.status === 'awaiting_lineage_confirm' && canSetDefault && onResolveSimilar && (
            <button
              type="button"
              data-testid={`textbook-lineage-resolve-similar-btn-${ver.id}`}
              data-doc-id={ver.id}
              onClick={() => onResolveSimilar(ver)}
              className="px-2 py-1 text-[11px] font-bold bg-amber-500 hover:bg-amber-600 text-white rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
              title="Xác nhận trùng lặp nội dung / ghép Đời sách"
            >
              <GitBranch className="w-3.5 h-3.5" />
              <span>Xác nhận trùng lặp</span>
            </button>
          )}
          {(ver.status === 'cancelled' || ver.status === 'error') && canSetDefault && onRetryProcessing && (
            <button
              type="button"
              data-testid={`textbook-lineage-retry-btn-${ver.id}`}
              data-doc-id={ver.id}
              disabled={isBusy}
              onClick={() => onRetryProcessing(ver)}
              className="px-2 py-1 text-[11px] font-bold bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1 disabled:opacity-50"
              title="Chạy quét lại phiên bản này từ tệp gốc trên máy chủ"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Quét lại</span>
            </button>
          )}
          {isReady && (
            <>
              {onOpenShareModal && (
                <button
                  type="button"
                  data-testid={`textbook-lineage-share-modal-btn-${ver.id}`}
                  data-doc-id={ver.id}
                  onClick={() => onOpenShareModal(ver)}
                  className="p-1 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                  title="Chia sẻ đa kênh phiên bản này (Email, Q-Group, Diễn đàn)"
                  aria-label="Chia sẻ đa kênh phiên bản này"
                >
                  <Mail className="w-3.5 h-3.5" />
                </button>
              )}
              {onInspectChunks && (
                <button
                  type="button"
                  data-testid={`textbook-lineage-inspect-btn-${ver.id}`}
                  data-doc-id={ver.id}
                  onClick={() => onInspectChunks(ver)}
                  className="p-1 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                  title="Xem trích đoạn RAG đã bóc tách của phiên bản này"
                  aria-label="Xem trích đoạn RAG đã bóc tách"
                >
                  <Eye className="w-3.5 h-3.5" />
                </button>
              )}
              <button
                type="button"
                data-testid={`textbook-lineage-preview-btn-${ver.id}`}
                data-doc-id={ver.id}
                onClick={() => onPreview(ver)}
                className="px-1.5 py-1 text-[11px] font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                title="Xem file giáo trình gốc (PDF/Word) của phiên bản này"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>File gốc</span>
              </button>
              {canDownload && (
                <button
                  type="button"
                  data-testid={`textbook-lineage-download-btn-${ver.id}`}
                  data-doc-id={ver.id}
                  onClick={() => onDownload(ver)}
                  className="p-1 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                  title="Tải xuống phiên bản này"
                  aria-label="Tải xuống phiên bản này"
                >
                  <Download className="w-3.5 h-3.5" />
                </button>
              )}
              <button
                type="button"
                data-testid={`textbook-lineage-use-btn-${ver.id}`}
                data-doc-id={ver.id}
                onClick={() => onUse(ver)}
                className="px-1.5 py-1 text-[11px] font-bold text-[#008689] hover:bg-[#e0f7fa] rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                title="Dùng đúng phiên bản này sang Bước 2 sinh đề thi"
              >
                <span>Sinh Đề</span>
                <ArrowRight className="w-3 h-3" />
              </button>
            </>
          )}
          {canSetDefault && onRequestDelete && (
            <button
              type="button"
              data-testid={`textbook-lineage-delete-btn-${ver.id}`}
              data-doc-id={ver.id}
              onClick={() => onRequestDelete(ver)}
              className="p-1 text-slate-300 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
              title="Xóa riêng phiên bản này"
              aria-label="Xóa riêng phiên bản này"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
