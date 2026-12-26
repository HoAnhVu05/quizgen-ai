import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Clock, FileText, GitBranch, Globe, Lock, Search } from 'lucide-react';
import { TextbookFile } from '../../types';
import { SkeletonTable } from '../common/Skeleton';
import { normalizeValidUniversity } from './universityUtils';
import { TextbookAppealModal } from './TextbookAppealModal';
import { UploadGuardStatus, UploadProgressState } from './textbookDocHelpers';
import { TextbookStatusCell } from './TextbookStatusCell';
import { TextbookUploadBanner } from './TextbookUploadBanner';
import { TextbookRowActionsMenu } from './TextbookRowActionsMenu';
import { TextbookMobileCardList } from './TextbookMobileCardList';

export type { UploadProgressState };

export interface MyTextbooksTabProps {
  uploadProgressState: UploadProgressState | null;
  isPro: boolean;
  activeDocsCount: number;
  maxUploadMb: number;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenPricingModal?: () => void;
  textbooks: TextbookFile[];
  filteredMyBooks: TextbookFile[];
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  isLoadingDocuments: boolean;
  handleUploadFiles: (files: File[]) => void | Promise<void>;
  handleToggleShare: (book: TextbookFile) => void | Promise<void>;
  setSelectedBookForEmail: (book: TextbookFile) => void;
  setIsShareEmailModalOpen: (open: boolean) => void;
  handleInspectChunks: (book: TextbookFile) => void | Promise<void>;
  handleViewOriginalDocument: (book: TextbookFile) => void;
  handleUseBook: (book: TextbookFile) => void;
  handleDelete: (id: string, name: string) => void | Promise<void>;
  fileInputRef?: React.RefObject<HTMLInputElement>;
  scanLanguage?: string;
  setScanLanguage?: (lang: string) => void;
  uploadGuardStatus?: UploadGuardStatus | null;
  onSubmitAppeal?: (docId: string, reason: string) => Promise<boolean>;
  maxDocsLimit?: number;
  onOpenLineage?: (book: TextbookFile) => void;
  onAbortUpload?: () => void;
  onOpenOcrConfirm?: (book: TextbookFile) => void;
  onCancelProcessing?: (book: TextbookFile) => void | Promise<void>;
  onRetryScan?: (book: TextbookFile) => void | Promise<void>;
  retryingDocId?: string | null;
  onRequestDelete?: (book: TextbookFile, fixedVersionOnly?: boolean) => void;
  onOpenSimilarConfirm?: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
}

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

function useIsCompactViewport(): boolean {
  const [isCompact, setIsCompact] = useState(() =>
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(max-width: 767px)').matches
      : false
  );
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(max-width: 767px)');
    const onChange = (e: MediaQueryListEvent) => setIsCompact(e.matches);
    setIsCompact(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);
  return isCompact;
}

export const MyTextbooksTab: React.FC<MyTextbooksTabProps> = ({
  uploadProgressState,
  isPro,
  activeDocsCount,
  maxUploadMb,
  onShowToast,
  onOpenPricingModal,
  textbooks,
  filteredMyBooks,
  searchQuery,
  setSearchQuery,
  isLoadingDocuments,
  handleUploadFiles,
  handleToggleShare,
  setSelectedBookForEmail,
  setIsShareEmailModalOpen,
  handleInspectChunks,
  handleViewOriginalDocument,
  handleUseBook,
  handleDelete,
  fileInputRef,
  scanLanguage = 'auto',
  setScanLanguage,
  uploadGuardStatus,
  onSubmitAppeal,
  maxDocsLimit,
  onOpenLineage,
  onAbortUpload,
  onOpenOcrConfirm,
  onCancelProcessing,
  onRetryScan,
  retryingDocId,
  onRequestDelete,
  onOpenSimilarConfirm,
}) => {
  const effectiveMaxDocs = maxDocsLimit ?? (isPro ? 999999 : 3);
  const internalFileInputRef = useRef<HTMLInputElement>(null);
  const activeFileInputRef = fileInputRef || internalFileInputRef;
  const [majorFilter, setMajorFilter] = useState<string>('all');
  const [universityFilter, setUniversityFilter] = useState<string>('all');
  const [appealingBook, setAppealingBook] = useState<TextbookFile | null>(null);
  const [openMenuBookId, setOpenMenuBookId] = useState<string | null>(null);
  const isCompact = useIsCompactViewport();

  const distinctMajors = useMemo(
    () => Array.from(new Set(filteredMyBooks.map((b) => (b.major || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredMyBooks]
  );
  const distinctUniversities = useMemo(
    () => Array.from(new Set(filteredMyBooks.map((b) => normalizeValidUniversity(b.university)).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredMyBooks]
  );
  const otherUniversityCount = useMemo(
    () => filteredMyBooks.filter((b) => !normalizeValidUniversity(b.university)).length,
    [filteredMyBooks]
  );
  const visibleMyBooks = useMemo(
    () =>
      filteredMyBooks.filter((b) => {
        if (majorFilter !== 'all' && (b.major || '').trim() !== majorFilter) return false;
        if (universityFilter === '__other__') {
          if (normalizeValidUniversity(b.university)) return false;
        } else if (universityFilter !== 'all' && normalizeValidUniversity(b.university) !== universityFilter) {
          return false;
        }
        return true;
      }),
    [filteredMyBooks, majorFilter, universityFilter]
  );

  const openShareEmail = (book: TextbookFile) => {
    setSelectedBookForEmail(book);
    setIsShareEmailModalOpen(true);
  };

  return (
    <div className="space-y-5 animate-in fade-in duration-150">
      <TextbookUploadBanner
        uploadProgressState={uploadProgressState}
        uploadGuardStatus={uploadGuardStatus}
        activeFileInputRef={activeFileInputRef as React.RefObject<HTMLInputElement>}
        effectiveMaxDocs={effectiveMaxDocs}
        activeDocsCount={activeDocsCount}
        maxUploadMb={maxUploadMb}
        scanLanguage={scanLanguage}
        setScanLanguage={setScanLanguage}
        handleUploadFiles={handleUploadFiles}
        onAbortUpload={onAbortUpload}
        onShowToast={onShowToast}
        onOpenPricingModal={onOpenPricingModal}
      />

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
        <div className="p-4 px-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-2">
            <span>Giáo trình cá nhân ({textbooks.length})</span>
            <span className="text-xs font-medium text-slate-500 lowercase">• chỉ mình bạn có quyền truy cập</span>
          </h3>

          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            <select
              data-testid="textbook-my-major-filter"
              value={majorFilter}
              onChange={(e) => setMajorFilter(e.target.value)}
              className="h-9 px-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Ngành: Tất cả ({distinctMajors.length})</option>
              {distinctMajors.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <select
              data-testid="textbook-my-university-filter"
              value={universityFilter}
              onChange={(e) => setUniversityFilter(e.target.value)}
              className="h-9 px-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Trường: Tất cả ({distinctUniversities.length})</option>
              {distinctUniversities.map((u) => (
                <option key={u} value={u}>{u}</option>
              ))}
              {otherUniversityCount > 0 && <option value="__other__">Khác ({otherUniversityCount})</option>}
            </select>
            <div className="relative w-full sm:w-auto">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
              <input
                data-testid="textbook-my-search-input"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm tên sách, ngành, khoa, trường..."
                className="h-9 pl-9 pr-3.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] text-slate-800 placeholder-slate-500 w-full sm:w-64"
              />
            </div>
          </div>
        </div>

        {isLoadingDocuments ? (
          <div className="p-4">
            <SkeletonTable rows={4} cols={5} className="border-0" />
          </div>
        ) : visibleMyBooks.length === 0 ? (
          <div className="py-10 px-6 text-center text-xs text-slate-500">
            Chưa có giáo trình nào phù hợp trong tài khoản này. Hãy tải lên tệp PDF hoặc DOCX để bắt đầu.
          </div>
        ) : isCompact ? (
          <TextbookMobileCardList
            books={visibleMyBooks}
            openMenuBookId={openMenuBookId}
            setOpenMenuBookId={setOpenMenuBookId}
            retryingDocId={retryingDocId}
            onToggleShare={handleToggleShare}
            onOpenLineage={onOpenLineage}
            onUseBook={handleUseBook}
            onViewOriginalDocument={handleViewOriginalDocument}
            onInspectChunks={handleInspectChunks}
            onOpenShareEmail={openShareEmail}
            onOpenOcrConfirm={onOpenOcrConfirm}
            onCancelProcessing={onCancelProcessing}
            onRetryScan={onRetryScan}
            onOpenAppeal={onSubmitAppeal ? (b) => setAppealingBook(b) : undefined}
            onRequestDelete={onRequestDelete}
            onDeleteFallback={handleDelete}
            onOpenSimilarConfirm={onOpenSimilarConfirm}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold text-xs">
                  <th className="py-3 px-5">Tài liệu</th>
                  <th className="py-3 px-4">Quy mô</th>
                  <th className="py-3 px-4">Quyền riêng tư</th>
                  <th className="py-3 px-5">Trạng thái</th>
                  <th className="py-3 px-5 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {visibleMyBooks.map((book) => {
                  const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
                  const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
                  const isPartial = readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt;
                  const isAllShared = sharedCnt > 0 && sharedCnt >= readyCnt;
                  return (
                    <tr key={book.id} data-doc-id={book.id} data-testid={`textbook-my-row-${book.id}`} className="hover:bg-slate-50/80 transition-colors">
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
                            onClick={() => void handleToggleShare(book)}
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
                          isOpen={openMenuBookId === book.id}
                          onToggleOpen={setOpenMenuBookId}
                          retryingDocId={retryingDocId}
                          onUseBook={handleUseBook}
                          onViewOriginalDocument={handleViewOriginalDocument}
                          onInspectChunks={handleInspectChunks}
                          onOpenShareEmail={openShareEmail}
                          onOpenLineage={onOpenLineage}
                          onOpenOcrConfirm={onOpenOcrConfirm}
                          onCancelProcessing={onCancelProcessing}
                          onRetryScan={onRetryScan}
                          onOpenAppeal={onSubmitAppeal ? (b) => setAppealingBook(b) : undefined}
                          onRequestDelete={onRequestDelete}
                          onDeleteFallback={handleDelete}
                          onOpenSimilarConfirm={onOpenSimilarConfirm}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {onSubmitAppeal && (
        <TextbookAppealModal book={appealingBook} onClose={() => setAppealingBook(null)} onSubmit={onSubmitAppeal} />
      )}
    </div>
  );
};

export default MyTextbooksTab;
