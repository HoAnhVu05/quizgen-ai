import React from 'react';
import { Clock, FileText, GitBranch, Globe, Lock } from 'lucide-react';
import { TextbookFile } from '../../types';
import { TextbookStatusCell } from './TextbookStatusCell';
import { TextbookRowActionsMenu } from './TextbookRowActionsMenu';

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

export interface TextbookTableRowProps {
  book: TextbookFile;
  isMenuOpen: boolean;
  onToggleMenu: (bookId: string | null) => void;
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
  isMenuOpen,
  onToggleMenu,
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
  onRequestDelete,
  onDeleteFallback,
  onOpenSimilarConfirm,
}) => {
  const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
  const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
  const isPartial = readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt;
  const isAllShared = sharedCnt > 0 && sharedCnt >= readyCnt;

  return (
    <tr
      data-doc-id={book.id}
      data-testid={`textbook-my-row-${book.id}`}
      className="hover:bg-slate-50/80 transition-colors"
    >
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
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-xs font-bold bg-teal-50 text-[#008689] border border-teal-200 hover:bg-teal-100 cursor-pointer"
                  title="Xem & quản lý Đời sách (các phiên bản v1, v2...)"
                >
                  <GitBranch className="w-3 h-3" />
                  <span>v{book.versionNumber || 1}{(book.versionCount || 1) > 1 ? ` · ${book.versionCount} bản` : ''}</span>
                </button>
              )}
            </div>
            <div className="text-xs text-slate-500 font-mono">{book.size} • Tải lên: {book.uploadedAt}</div>
            {book.pendingVersion && (
              <button
                type="button"
                data-testid={`textbook-my-pending-chip-${book.id}-btn`}
                onClick={() => onOpenLineage?.(book)}
                className="mt-1 inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-amber-50 hover:bg-amber-100 border border-amber-200 text-xs font-semibold text-amber-800 cursor-pointer"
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
      <td className="py-3.5 px-4 text-slate-600 font-mono text-xs whitespace-nowrap">{book.totalPages} trang · {book.chaptersCount} chương</td>
      <td className="py-3.5 px-4">
        {LOCKED_SHARE_STATUSES.includes(book.status) ? (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
            <Lock className="w-3 h-3" />
            <span>Riêng tư (Chờ duyệt)</span>
          </span>
        ) : (
          <button
            type="button"
            data-testid={`textbook-my-toggle-share-btn-${book.id}`}
            data-doc-id={book.id}
            onClick={() => void onToggleShare(book)}
            className={`h-9 inline-flex items-center gap-1.5 px-2.5 rounded-xl text-xs font-bold border transition-all cursor-pointer whitespace-nowrap ${
              isAllShared || isPartial
                ? 'bg-teal-50 text-[#008689] border-teal-200 hover:bg-teal-100'
                : 'bg-slate-100 text-slate-700 border-slate-200 hover:bg-slate-200'
            }`}
          >
            {isAllShared || isPartial ? <Globe className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
            <span>{isAllShared ? 'Đã chia sẻ Thư viện' : isPartial ? `Thư viện (${sharedCnt}/${readyCnt} bản)` : 'Riêng tư'}</span>
          </button>
        )}
      </td>
      <td className="py-3.5 px-5 min-w-[170px]"><TextbookStatusCell item={book} /></td>
      <td className="py-3.5 px-5 text-right whitespace-nowrap">
        <TextbookRowActionsMenu
          book={book}
          isOpen={isMenuOpen}
          onToggleOpen={onToggleMenu}
          retryingDocId={retryingDocId}
          onUseBook={onUseBook}
          onViewOriginalDocument={onViewOriginalDocument}
          onInspectChunks={onInspectChunks}
          onOpenShareEmail={onOpenShareEmail}
          onOpenLineage={onOpenLineage}
          onOpenOcrConfirm={onOpenOcrConfirm}
          onCancelProcessing={onCancelProcessing}
          onRetryScan={onRetryScan}
          onOpenAppeal={onOpenAppeal}
          onRequestDelete={onRequestDelete}
          onDeleteFallback={onDeleteFallback}
          onOpenSimilarConfirm={onOpenSimilarConfirm}
        />
      </td>
    </tr>
  );
};
