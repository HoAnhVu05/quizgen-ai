import React, { useEffect, useRef } from 'react';
import {
  ArrowRight,
  Eye,
  FileScan,
  FileText,
  GitBranch,
  Mail,
  MoreHorizontal,
  RotateCcw,
  ShieldAlert,
  StopCircle,
  Trash2,
} from 'lucide-react';
import { TextbookFile } from '../../types';

const NON_APPEALABLE_ERROR_PATTERNS = [
  'cross_format_duplicate',
  'ocr_page_limit_exceeded',
  'zip_bomb',
  'trùng lặp',
  'vượt quá giới hạn',
  'không còn lưu trữ',
  'không tìm thấy tệp gốc',
  'tệp gốc đã bị xóa',
  'mật khẩu bảo vệ',
  'mã hóa mật khẩu',
];

export const isAppealableBook = (book: TextbookFile): boolean => {
  if (book.appealStatus === 'denied') return false;
  if (book.status === 'quarantined') return true;
  if (book.status !== 'error') return false;
  const combined = `${book.moderationCategory || ''} ${book.moderationReason || ''} ${book.errorMessage || ''}`.toLowerCase();
  return !NON_APPEALABLE_ERROR_PATTERNS.some((pattern) => combined.includes(pattern));
};

export interface TextbookRowActionsMenuProps {
  book: TextbookFile;
  isOpen: boolean;
  onToggleOpen: (bookId: string | null) => void;
  retryingDocId?: string | null;
  onUseBook: (book: TextbookFile) => void;
  onViewOriginalDocument: (book: TextbookFile) => void;
  onInspectChunks: (book: TextbookFile) => void | Promise<void>;
  onOpenShareEmail: (book: TextbookFile) => void;
  onOpenLineage?: (book: TextbookFile) => void;
  onOpenOcrConfirm?: (book: TextbookFile) => void;
  onCancelProcessing?: (book: TextbookFile) => void | Promise<void>;
  onRetryScan?: (book: TextbookFile) => void | Promise<void>;
  onOpenAppeal?: (book: TextbookFile) => void;
  onRequestDelete?: (book: TextbookFile, fixedVersionOnly?: boolean) => void;
  onDeleteFallback: (id: string, name: string) => void | Promise<void>;
  onOpenSimilarConfirm?: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
}

export const TextbookRowActionsMenu: React.FC<TextbookRowActionsMenuProps> = ({
  book,
  isOpen,
  onToggleOpen,
  retryingDocId,
  onUseBook,
  onViewOriginalDocument,
  onInspectChunks,
  onOpenShareEmail,
  onOpenLineage,
  onOpenOcrConfirm,
  onCancelProcessing,
  onRetryScan,
  onOpenAppeal,
  onRequestDelete,
  onDeleteFallback,
  onOpenSimilarConfirm,
}) => {
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        onToggleOpen(null);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onToggleOpen(null);
    };
    document.addEventListener('mousedown', onDocClick);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onDocClick);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [isOpen, onToggleOpen]);

  const hasSimilar =
    ((book.status === 'awaiting_lineage_confirm' && book.similarMeta) ||
      (book.pendingVersion?.status === 'awaiting_lineage_confirm' && book.pendingVersion.similarMeta)) &&
    Boolean(onOpenSimilarConfirm);

  const renderPrimaryAction = () => {
    if (hasSimilar && onOpenSimilarConfirm) {
      const isSelf = book.status === 'awaiting_lineage_confirm' && Boolean(book.similarMeta);
      const simDocId = isSelf ? book.id : book.pendingVersion!.id;
      const simName = isSelf ? book.name : book.pendingVersion!.name;
      const simMeta = (isSelf ? book.similarMeta : book.pendingVersion!.similarMeta)!;
      return (
        <button
          type="button"
          data-testid={`textbook-my-resolve-similar-btn-${simDocId}`}
          data-doc-id={simDocId}
          onClick={() => onOpenSimilarConfirm(simDocId, simName, simMeta, book)}
          className="h-9 px-3 text-xs font-bold bg-[#008689] hover:bg-[#006d70] text-white rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 shadow-sm whitespace-nowrap"
          title="Xác nhận trùng lặp nội dung / ghép Đời sách"
        >
          <GitBranch className="w-3.5 h-3.5" />
          <span>Ghép đời sách</span>
        </button>
      );
    }

    if (book.status === 'awaiting_ocr_confirm' && onOpenOcrConfirm) {
      return (
        <button
          type="button"
          data-testid={`textbook-my-ocr-confirm-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => onOpenOcrConfirm(book)}
          className="h-9 px-3 text-xs font-bold bg-[#008689] hover:bg-[#006d70] text-white rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 shadow-sm whitespace-nowrap"
          title="Xem cảnh báo giới hạn OCR, ước lượng thời gian và xác nhận quét"
        >
          <FileScan className="w-3.5 h-3.5" />
          <span>Xác nhận OCR</span>
        </button>
      );
    }

    if (['screening', 'uploading', 'extracting', 'embedding'].includes(book.status) && onCancelProcessing) {
      return (
        <button
          type="button"
          data-testid={`textbook-my-cancel-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => void onCancelProcessing(book)}
          className="h-9 px-3 text-xs font-bold bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 whitespace-nowrap"
          title="Dừng ngay tiến trình kiểm duyệt hoặc quét OCR đang chạy"
        >
          <StopCircle className="w-3.5 h-3.5" />
          <span>Dừng quét</span>
        </button>
      );
    }

    if ((book.status === 'cancelled' || book.status === 'error') && onRetryScan) {
      return (
        <button
          type="button"
          data-testid={`textbook-my-retry-btn-${book.id}`}
          data-doc-id={book.id}
          disabled={retryingDocId === book.id}
          onClick={() => void onRetryScan(book)}
          className="h-9 px-3 text-xs font-bold bg-[#008689] hover:bg-[#006d70] text-white rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-50 whitespace-nowrap"
          title="Chạy quét lại tài liệu này từ tệp gốc đã lưu trên máy chủ"
        >
          <RotateCcw className={`w-3.5 h-3.5 ${retryingDocId === book.id ? 'animate-spin' : ''}`} />
          <span>{retryingDocId === book.id ? 'Đang chạy...' : 'Quét lại'}</span>
        </button>
      );
    }

    if (isAppealableBook(book) && onOpenAppeal) {
      return (
        <button
          type="button"
          data-testid={`textbook-my-appeal-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => onOpenAppeal(book)}
          className="h-9 px-3 text-xs font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 whitespace-nowrap"
          title="Khiếu nại nếu hệ thống lọc nhầm"
        >
          <ShieldAlert className="w-3.5 h-3.5" />
          <span>Khiếu nại</span>
        </button>
      );
    }

    if (book.status === 'ready') {
      return (
        <button
          type="button"
          data-testid={`textbook-my-use-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => onUseBook(book)}
          className="h-9 px-3 text-xs font-bold bg-[#008689] hover:bg-[#006d70] text-white rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1.5 shadow-sm whitespace-nowrap"
          title="Sử dụng giáo trình này để sinh đề thi Bloom"
        >
          <span>Sinh đề</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      );
    }

    return null;
  };

  return (
    <div ref={wrapRef} className="relative inline-flex items-center justify-end gap-1.5">
      {renderPrimaryAction()}

      {book.status === 'ready' && (
        <button
          type="button"
          data-testid={`textbook-my-view-original-btn-${book.id}`}
          data-doc-id={book.id}
          onClick={() => onViewOriginalDocument(book)}
          className="h-9 px-2.5 text-xs font-semibold text-slate-700 bg-white hover:text-[#008689] hover:bg-teal-50 border border-slate-200 rounded-xl transition-colors cursor-pointer inline-flex items-center gap-1 whitespace-nowrap"
          title="Xem file giáo trình gốc (PDF/Word)"
        >
          <FileText className="w-3.5 h-3.5" />
          <span>File gốc</span>
        </button>
      )}

      <button
        type="button"
        data-testid={`textbook-row-more-menu-btn-${book.id}`}
        data-doc-id={book.id}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => onToggleOpen(isOpen ? null : book.id)}
        className={`h-9 w-9 rounded-xl border inline-flex items-center justify-center transition-colors cursor-pointer shrink-0 ${
          isOpen
            ? 'bg-teal-50 border-[#008689] text-[#008689]'
            : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50 hover:text-slate-900'
        }`}
        title="Thao tác khác"
        aria-label="Thao tác khác"
      >
        <MoreHorizontal className="w-4 h-4" />
      </button>

      {isOpen && (
        <div
          data-testid="textbook-row-actions-menu"
          role="menu"
          className="fixed md:absolute right-4 md:right-0 top-auto md:top-10 z-popover w-56 rounded-xl bg-white border border-slate-200 shadow-xl py-1.5 text-left animate-in fade-in duration-100"
        >
          {book.status === 'ready' && (
            <>
              <button
                type="button"
                role="menuitem"
                data-testid={`textbook-my-inspect-btn-${book.id}`}
                data-doc-id={book.id}
                onClick={() => {
                  onToggleOpen(null);
                  void onInspectChunks(book);
                }}
                className="w-full h-9 px-3 text-xs font-medium text-slate-700 hover:bg-teal-50 hover:text-[#008689] flex items-center gap-2.5 cursor-pointer"
              >
                <Eye className="w-4 h-4 shrink-0" />
                <span>Xem trích đoạn RAG</span>
              </button>
              <button
                type="button"
                role="menuitem"
                data-testid={`textbook-my-share-email-btn-${book.id}`}
                data-doc-id={book.id}
                onClick={() => {
                  onToggleOpen(null);
                  onOpenShareEmail(book);
                }}
                className="w-full h-9 px-3 text-xs font-medium text-slate-700 hover:bg-teal-50 hover:text-[#008689] flex items-center gap-2.5 cursor-pointer"
              >
                <Mail className="w-4 h-4 shrink-0" />
                <span>Chia sẻ qua Email / Q-Group</span>
              </button>
            </>
          )}
          {onOpenLineage && (
            <button
              type="button"
              role="menuitem"
              data-testid={`textbook-row-menu-lineage-btn-${book.id}`}
              data-doc-id={book.id}
              onClick={() => {
                onToggleOpen(null);
                onOpenLineage(book);
              }}
              className="w-full h-9 px-3 text-xs font-medium text-slate-700 hover:bg-teal-50 hover:text-[#008689] flex items-center gap-2.5 cursor-pointer"
            >
              <GitBranch className="w-4 h-4 shrink-0" />
              <span>Quản lý Đời sách</span>
            </button>
          )}
          <div className="my-1 border-t border-slate-100" />
          <button
            type="button"
            role="menuitem"
            data-testid={`textbook-my-delete-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => {
              onToggleOpen(null);
              if (onRequestDelete) onRequestDelete(book, false);
              else void onDeleteFallback(book.id, book.name);
            }}
            className="w-full h-9 px-3 text-xs font-semibold text-rose-600 hover:bg-rose-50 flex items-center gap-2.5 cursor-pointer"
          >
            <Trash2 className="w-4 h-4 shrink-0" />
            <span>Xóa tài liệu</span>
          </button>
        </div>
      )}
    </div>
  );
};
