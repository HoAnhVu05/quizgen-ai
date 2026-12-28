import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  Eye,
  FileText,
  GitBranch,
  Globe,
  Lock,
  Mail,
  RotateCcw,
  ShieldAlert,
  Square,
  Trash2,
} from 'lucide-react';
import { TextbookFile } from '../../types';
import { TextbookStatusCell } from './TextbookStatusCell';

const LOCKED_SHARE_STATUSES = [
  'uploading',
  'screening',
  'awaiting_ocr_confirm',
  'awaiting_lineage_confirm',
  'error',
  'cancelled',
  'quarantined',
  'appealing',
  'rejected_final',
];

const isAppealableBook = (book: TextbookFile) =>
  ['quarantined', 'rejected_final'].includes(book.status) ||
  (book.status === 'error' && /vi phạm|quy chuẩn|không phù hợp|nội dung nhạy cảm|bị từ chối/i.test(String(book.errorMessage || '')));

export interface TextbookTableRowProps {
  book: TextbookFile;
  retryingDocId?: string | null;
  onToggleShare: (book: TextbookFile) => void | Promise<void>;
  onOpenLineage?: (book: TextbookFile) => void;
  onUseBook: (book: TextbookFile) => void;
  onViewOriginalDocument: (book: TextbookFile) => void;
  onInspectChunks: (book: TextbookFile) => void | Promise<void>;
  onOpenShareEmail: (book: TextbookFile) => void;
  onOpenOcrConfirm?: (book: TextbookFile) => void;
  onCancelProcessing?: (book: TextbookFile) => void | Promise<void>;
  onRetryScan?: (book: TextbookFile) => void | Promise<void>;
  onOpenAppeal?: (book: TextbookFile) => void;
  onInspectViolation?: (doc: { id: string; name?: string }) => void;
  onRequestDelete?: (book: TextbookFile, fixedVersionOnly?: boolean) => void;
  onDeleteFallback: (id: string, name: string) => void | Promise<void>;
  onOpenSimilarConfirm?: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
}

export const TextbookTableRow: React.FC<TextbookTableRowProps> = ({
  book,
  retryingDocId,
  onToggleShare,
  onOpenLineage,
  onUseBook,
  onViewOriginalDocument,
  onInspectChunks,
  onOpenShareEmail,
  onOpenOcrConfirm,
  onCancelProcessing,
  onRetryScan,
  onOpenAppeal,
  onInspectViolation,
  onRequestDelete,
  onDeleteFallback,
  onOpenSimilarConfirm,
}) => {
  const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
  const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
  const isPartial = readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt;
  const isAllShared = sharedCnt > 0 && sharedCnt >= readyCnt;
  const isProcessing = ['uploading', 'screening', 'extracting', 'embedding'].includes(book.status);
  const similarTarget =
    book.status === 'awaiting_lineage_confirm' && book.similarMeta
      ? { id: book.id, name: book.name, meta: book.similarMeta }
      : book.pendingVersion?.status === 'awaiting_lineage_confirm' && book.pendingVersion.similarMeta
      ? { id: book.pendingVersion.id, name: book.pendingVersion.name, meta: book.pendingVersion.similarMeta }
      : null;

  return (
    <tr data-doc-id={book.id} data-testid={`textbook-my-row-${book.id}`} className="hover:bg-slate-50/80 transition-colors">
      <td className="py-3.5 px-5">
        <div className="flex items-center space-x-3">
          <FileText className="w-4 h-4 text-[#008689] shrink-0" />
          <div>
            <div className="font-semibold text-slate-900 flex items-center gap-1.5 flex-wrap">
              <span>{book.name}</span>
              {!['awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'cancelled', 'quarantined', 'appealing', 'rejected_final'].includes(book.status) && onOpenLineage && (
                <button
                  type="button"
                  data-testid={`textbook-my-lineage-btn-${book.id}`}
                  data-doc-id={book.id}
                  onClick={() => onOpenLineage(book)}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200 hover:bg-teal-100 cursor-pointer"
                  title="Xem & quản lý Đời sách (các phiên bản v1, v2...)"
                >
                  <GitBranch className="w-2.5 h-2.5" />
                  <span>v{book.versionNumber || 1}{(book.versionCount || 1) > 1 ? ` · ${book.versionCount} phiên bản` : ''}</span>
                </button>
              )}
            </div>
            <div className="text-[10px] text-slate-400 font-mono">{book.size} • Tải lên: {book.uploadedAt}</div>
            {book.pendingVersion && (
              <button
                type="button"
                data-testid={`textbook-my-pending-chip-${book.id}-btn`}
                onClick={() => onOpenLineage?.(book)}
                className="mt-1 inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-amber-50 hover:bg-amber-100 border border-amber-200 text-[10px] font-semibold text-amber-800 cursor-pointer"
              >
                <Clock className="w-3 h-3 shrink-0" />
                <span>
                  Bản v{book.pendingVersion.versionNumber}:{' '}
                  {book.pendingVersion.status === 'awaiting_lineage_confirm'
                    ? 'Chờ xác nhận trùng lặp'
                    : book.pendingVersion.status === 'awaiting_ocr_confirm'
                    ? 'Chờ xác nhận OCR'
                    : book.pendingVersion.status === 'error'
                    ? 'Lỗi xử lý'
                    : `Đang xử lý (${book.pendingVersion.progress || 0}%)`}
                </span>
              </button>
            )}
          </div>
        </div>
      </td>
      <td className="py-3.5 px-4 text-slate-600 font-mono text-[11px] whitespace-nowrap">{book.totalPages} trang · {book.chaptersCount} chương</td>
      <td className="py-3.5 px-4">
        {LOCKED_SHARE_STATUSES.includes(book.status) ? (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[10px] font-semibold bg-slate-100 text-slate-500 border border-slate-200">
            <Lock className="w-3 h-3" />
            <span>Riêng tư (Chờ kiểm duyệt)</span>
          </span>
        ) : (
          <button
            type="button"
            data-testid={`textbook-my-toggle-share-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => void onToggleShare(book)}
            title={isAllShared ? 'Nhấn để chuyển về Riêng tư' : isPartial ? 'Một số phiên bản đã chia sẻ Thư viện' : 'Nhấn để chia sẻ lên Thư viện dùng chung'}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-all cursor-pointer whitespace-nowrap ${
              isAllShared
                ? 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                : isPartial
                ? 'bg-teal-50 text-[#008689] border-teal-200 hover:bg-teal-100'
                : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
            }`}
          >
            {isAllShared ? <Globe className="w-3 h-3 text-blue-600" /> : isPartial ? <Globe className="w-3 h-3 text-[#008689]" /> : <Lock className="w-3 h-3" />}
            <span>{isAllShared ? 'Đã chia sẻ Thư viện' : isPartial ? `Thư viện (${sharedCnt}/${readyCnt} bản)` : 'Riêng tư'}</span>
          </button>
        )}
      </td>
      <td className="py-3.5 px-5 min-w-[170px]"><TextbookStatusCell item={book} onInspectViolation={onInspectViolation} /></td>
      <td className="py-3.5 px-5 text-right space-x-1 whitespace-nowrap">
        {similarTarget && onOpenSimilarConfirm && (
          <button
            type="button"
            data-testid={`textbook-my-resolve-similar-btn-${similarTarget.id}`}
            data-doc-id={similarTarget.id}
            onClick={() => onOpenSimilarConfirm(similarTarget.id, similarTarget.name, similarTarget.meta, book)}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold bg-amber-500 hover:bg-amber-600 text-white rounded-lg cursor-pointer shadow-sm"
          >
            <AlertTriangle className="w-3 h-3" />
            <span>Xác nhận trùng lặp / Đời sách</span>
          </button>
        )}
        {book.status === 'awaiting_ocr_confirm' && onOpenOcrConfirm && (
          <button
            type="button"
            data-testid={`textbook-my-ocr-confirm-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => onOpenOcrConfirm(book)}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg cursor-pointer"
          >
            <AlertTriangle className="w-3 h-3" />
            <span>Xác nhận OCR</span>
          </button>
        )}
        {isProcessing && onCancelProcessing && (
          <button
            type="button"
            data-testid={`textbook-my-cancel-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => void onCancelProcessing(book)}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg cursor-pointer"
          >
            <Square className="w-3 h-3" />
            <span>Dừng quét</span>
          </button>
        )}
        {(book.status === 'cancelled' || book.status === 'error') && onRetryScan && (
          <button
            type="button"
            data-testid={`textbook-my-retry-btn-${book.id}`}
            data-doc-id={book.id}
            disabled={retryingDocId === book.id}
            onClick={() => void onRetryScan(book)}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 rounded-lg cursor-pointer disabled:opacity-50"
          >
            <RotateCcw className="w-3 h-3" />
            <span>{retryingDocId === book.id ? 'Đang khởi động...' : 'Quét lại'}</span>
          </button>
        )}
        {isAppealableBook(book) && onOpenAppeal && (
          <button
            type="button"
            data-testid={`textbook-my-appeal-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => onOpenAppeal(book)}
            className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg cursor-pointer"
          >
            <ShieldAlert className="w-3 h-3" />
            <span>Khiếu nại</span>
          </button>
        )}
        {book.status === 'ready' && (
          <>
            <button
              type="button"
              data-testid={`textbook-my-share-email-btn-${book.id}`}
              data-doc-id={book.id}
              onClick={() => onOpenShareEmail(book)}
              title="Chia sẻ qua Email / Q-Group"
              aria-label="Chia sẻ qua Email"
              className="p-1.5 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg inline-flex items-center cursor-pointer"
            >
              <Mail className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              data-testid={`textbook-my-inspect-btn-${book.id}`}
              data-doc-id={book.id}
              onClick={() => void onInspectChunks(book)}
              title="Xem trích đoạn RAG"
              aria-label="Xem trích đoạn RAG"
              className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg inline-flex items-center cursor-pointer"
            >
              <Eye className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              data-testid={`textbook-my-view-original-btn-${book.id}`}
              data-doc-id={book.id}
              onClick={() => onViewOriginalDocument(book)}
              className="px-2 py-1 text-xs font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 rounded-lg inline-flex items-center gap-1 cursor-pointer"
            >
              <FileText className="w-3.5 h-3.5" />
              <span>File gốc</span>
            </button>
            <button
              type="button"
              data-testid={`textbook-my-use-btn-${book.id}`}
              data-doc-id={book.id}
              onClick={() => onUseBook(book)}
              className="px-2.5 py-1 text-xs font-bold text-[#008689] hover:bg-[#e0f7fa] rounded-lg inline-flex items-center gap-1 cursor-pointer"
            >
              <span>Sinh Đề</span>
              <ArrowRight className="w-3 h-3" />
            </button>
          </>
        )}
        <button
          type="button"
          data-testid={`textbook-my-delete-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => (onRequestDelete ? onRequestDelete(book) : void onDeleteFallback(book.id, book.name))}
          title="Xóa giáo trình"
          aria-label="Xóa giáo trình"
          className="p-1.5 text-slate-300 hover:text-rose-600 hover:bg-rose-50 rounded-lg inline-flex items-center cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
        </button>
      </td>
    </tr>
  );
};
