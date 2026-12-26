import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Search } from 'lucide-react';
import { TextbookFile } from '../../types';
import { SkeletonTable } from '../common/Skeleton';
import { normalizeValidUniversity } from './universityUtils';
import { TextbookAppealModal } from './TextbookAppealModal';
import { UploadGuardStatus, UploadProgressState } from './textbookDocHelpers';
import { TextbookUploadBanner } from './TextbookUploadBanner';
import { TextbookMobileCardList } from './TextbookMobileCardList';
import { TextbookTableRow } from './TextbookTableRow';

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
        if (universityFilter === '__other__') return !normalizeValidUniversity(b.university);
        if (universityFilter !== 'all' && normalizeValidUniversity(b.university) !== universityFilter) return false;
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
                {visibleMyBooks.map((book) => (
                  <TextbookTableRow
                    key={book.id}
                    book={book}
                    isMenuOpen={openMenuBookId === book.id}
                    onToggleMenu={setOpenMenuBookId}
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
                ))}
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
