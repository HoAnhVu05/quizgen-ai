import React from 'react';
import { Clock, FileText, GitBranch, Globe, Lock } from 'lucide-react';
import { TextbookFile } from '../../types';
import { TextbookStatusCell } from './TextbookStatusCell';
import { TextbookRowActionsMenu } from './TextbookRowActionsMenu';

const UNSHARED_LOCK_STATUSES = [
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

export interface TextbookMobileCardListProps {
  books: TextbookFile[];
  openMenuBookId: string | null;
  setOpenMenuBookId: (id: string | null) => void;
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

export const TextbookMobileCardList: React.FC<TextbookMobileCardListProps> = ({
  books,
  openMenuBookId,
  setOpenMenuBookId,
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
}) => (
  <div className="divide-y divide-slate-100">
    {books.map((book) => {
      const isLocked = UNSHARED_LOCK_STATUSES.includes(book.status);
      const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
      const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
      const isPartial = readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt;
      const isAllShared = sharedCnt > 0 && sharedCnt >= readyCnt;
      const showLineageChip =
        !['awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'cancelled', 'quarantined', 'appealing', 'rejected_final'].includes(
          book.status
        ) && Boolean(onOpenLineage);

      return (
        <div
          key={book.id}
          data-doc-id={book.id}
          data-testid={`textbook-my-row-${book.id}`}
          className="p-4 space-y-3 bg-white"
        >
          <div className="flex items-start gap-2.5">
            <FileText className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
            <div className="min-w-0 flex-1 space-y-1">
              <div className="font-semibold text-xs text-slate-900 flex items-center gap-1.5 flex-wrap">
                <span className="break-words">{book.name}</span>
                {showLineageChip && onOpenLineage && (
                  <button
                    type="button"
                    data-testid={`textbook-my-lineage-btn-${book.id}`}
                    data-doc-id={book.id}
                    onClick={() => onOpenLineage(book)}
                    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-xs font-bold bg-teal-50 text-[#008689] border border-teal-200 cursor-pointer"
                  >
                    <GitBranch className="w-3 h-3" />
                    <span>v{book.versionNumber || 1}</span>
                  </button>
                )}
              </div>
              <p className="text-xs text-slate-500 font-mono">
                {book.totalPages} trang · {book.chaptersCount} chương · {book.size}
              </p>
              {book.pendingVersion && (
                <button
                  type="button"
                  data-testid={`textbook-my-pending-chip-${book.id}-btn`}
                  onClick={() => onOpenLineage?.(book)}
                  className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-amber-50 border border-amber-200 text-xs font-semibold text-amber-800 cursor-pointer"
                >
                  <Clock className="w-3.5 h-3.5 shrink-0" />
                  <span>
                    Bản v{book.pendingVersion.versionNumber}:{' '}
                    {book.pendingVersion.status === 'awaiting_lineage_confirm'
                      ? 'Chờ xác nhận trùng lặp'
                      : book.pendingVersion.status === 'awaiting_ocr_confirm'
                      ? 'Chờ xác nhận OCR'
                      : `Đang xử lý (${book.pendingVersion.progress || 0}%)`}
                  </span>
                </button>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2">
            <TextbookStatusCell item={book} />
            {isLocked ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
                <Lock className="w-3 h-3" />
                <span>Riêng tư</span>
              </span>
            ) : (
              <button
                type="button"
                data-testid={`textbook-my-toggle-share-btn-${book.id}`}
                data-doc-id={book.id}
                onClick={() => void onToggleShare(book)}
                className={`h-9 inline-flex items-center gap-1.5 px-2.5 rounded-xl text-xs font-bold border transition-all cursor-pointer ${
                  isAllShared || isPartial
                    ? 'bg-teal-50 text-[#008689] border-teal-200'
                    : 'bg-slate-100 text-slate-700 border-slate-200'
                }`}
              >
                {isAllShared || isPartial ? <Globe className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
                <span>
                  {isAllShared ? 'Đã chia sẻ' : isPartial ? `Thư viện (${sharedCnt}/${readyCnt})` : 'Riêng tư'}
                </span>
              </button>
            )}
          </div>

          <div className="flex items-center justify-end pt-1 border-t border-slate-100">
            <TextbookRowActionsMenu
              book={book}
              isOpen={openMenuBookId === book.id}
              onToggleOpen={setOpenMenuBookId}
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
          </div>
        </div>
      );
    })}
  </div>
);
