import React from 'react';
import {
  ArrowRight,
  Download,
  Eye,
  FileScan,
  FileText,
  GitBranch,
  Globe,
  Lock,
  Mail,
  RotateCcw,
  Star,
  StopCircle,
  Trash2,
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
 * Một hàng <tr> trong bảng 5 cột của BookLineageModal — đồng bộ 1-1 với MyTextbooksTab
 * nhưng thao tác riêng cho từng phiên bản (không dùng menu ••• ẩn).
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

  return (
    <tr
      data-testid={`textbook-lineage-node-${ver.id}`}
      data-doc-id={ver.id}
      className={`transition-colors ${
        ver.isActiveVersion ? 'bg-teal-50/35 hover:bg-teal-50/60' : 'hover:bg-slate-50/80'
      }`}
    >
      {/* Cột 1: Tài liệu */}
      <td className="py-3 px-4">
        <div className="flex items-start gap-2.5 min-w-[200px]">
          <FileText className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
          <div className="min-w-0 space-y-0.5">
            <div className="font-semibold text-slate-900 flex items-center gap-1.5 flex-wrap">
              <span className="truncate max-w-[220px]" title={ver.name}>
                {ver.name}
              </span>
              <span className="px-1.5 py-0.5 rounded-md text-[10px] font-extrabold bg-slate-900 text-white font-mono">
                v{ver.versionNumber}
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
                    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-semibold bg-slate-100 hover:bg-teal-50 text-slate-600 hover:text-[#008689] border border-slate-200 hover:border-teal-200 transition-colors cursor-pointer disabled:opacity-50"
                    title="Đặt phiên bản này làm bản đại diện mặc định của Đời sách"
                  >
                    <span>Đặt mặc định</span>
                  </button>
                )
              )}
            </div>
            <div className="text-[10px] text-slate-400 font-mono">
              {ver.size} • Tải lên: {ver.uploadedAt}
            </div>
            {ver.versionNote && (
              <p className="text-[10px] text-slate-500 leading-snug line-clamp-1" title={ver.versionNote}>
                Ghi chú: {ver.versionNote}
              </p>
            )}
          </div>
        </div>
      </td>

      {/* Cột 2: Quy mô */}
      <td className="py-3 px-3 text-slate-600 font-mono text-[11px] whitespace-nowrap">
        {ver.totalPages} trang · {ver.chaptersCount} chương
      </td>

      {/* Cột 3: Quyền riêng tư (tác động riêng phiên bản này) */}
      <td className="py-3 px-3 whitespace-nowrap">
        {!isReady ? (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[10px] font-semibold bg-slate-100 text-slate-500 border border-slate-200">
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
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-all cursor-pointer disabled:opacity-50 ${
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
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-semibold border ${
              isPublic
                ? 'bg-blue-50 text-blue-700 border-blue-200'
                : 'bg-slate-100 text-slate-500 border-slate-200'
            }`}
          >
            {isPublic ? <Globe className="w-3 h-3 text-blue-600" /> : <Lock className="w-3 h-3 text-slate-500" />}
            <span>{isPublic ? 'Đã chia sẻ Thư viện' : 'Riêng tư'}</span>
          </span>
        )}
      </td>

      {/* Cột 4: Trạng thái & Tiến độ (dùng chung TextbookStatusCell) */}
      <td className="py-3 px-3 min-w-[175px]">
        <TextbookStatusCell item={ver} />
      </td>

      {/* Cột 5: Thao tác trực tiếp, không giấu menu ••• */}
      <td className="py-3 px-4 text-right whitespace-nowrap">
        <div className="inline-flex items-center justify-end gap-0.5">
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
                  className="p-1.5 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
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
                  className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer inline-flex items-center"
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
                className="px-2 py-1 text-[11px] font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                title="Xem file giáo trình gốc (PDF/Word) của phiên bản này"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>File gốc</span>
              </button>
              <button
                type="button"
                data-testid={`textbook-lineage-download-btn-${ver.id}`}
                data-doc-id={ver.id}
                onClick={() => onDownload(ver)}
                className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                title="Tải xuống phiên bản này"
                aria-label="Tải xuống phiên bản này"
              >
                <Download className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                data-testid={`textbook-lineage-use-btn-${ver.id}`}
                data-doc-id={ver.id}
                onClick={() => onUse(ver)}
                className="px-2 py-1 text-[11px] font-bold text-[#008689] hover:bg-[#e0f7fa] rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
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
              className="p-1.5 text-slate-300 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
              title="Xóa riêng phiên bản này"
              aria-label="Xóa riêng phiên bản này"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </td>
    </tr>
  );
};
