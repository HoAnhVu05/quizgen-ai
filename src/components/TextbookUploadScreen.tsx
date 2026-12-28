import React, { useCallback, useState, useEffect } from 'react';
import {
  TextbookUploadScreenProps,
  TextbookHeader,
  MyTextbooksTab,
  LibraryTextbooksTab,
  ShareEmailModal,
  InspectChunksModal,
  TextbookReportModal,
  BookLineageModal,
  SmartDeduplicationModal,
  TextbookOcrConfirmModal,
  useTextbookDocuments,
} from './textbook';
import { DeleteTextbookModal } from './textbook/DeleteTextbookModal';
import { DocumentPreviewModal } from './DocumentPreviewModal';
import { TextbookFile } from '../types';
import { downloadFileSafely } from '../utils/fileDownloadHelper';
import { useQuantaStateObserver } from '../hooks/useQuantaAction';

export type {
  QGroupMessage,
  QGroupPendingRequest,
  QGroup,
  QGroupInvitation,
} from './textbook/types';

export const TextbookUploadScreen: React.FC<TextbookUploadScreenProps> = ({
  onNavigate,
  onShowToast,
  subscriptionInfo,
  currentUser,
  initialTab,
  onOpenPricingModal,
}) => {
  const [activeTab, setActiveTab] = useState<'my' | 'library'>(() => {
    if (initialTab === 'library' || initialTab === 'my') return initialTab;
    try {
      const saved = localStorage.getItem('quizgen_textbook_tab');
      if (saved === 'library' || saved === 'my') {
        return saved;
      }
    } catch {}
    return 'my';
  });

  useEffect(() => {
    if (initialTab === 'library' || initialTab === 'my') {
      setActiveTab(initialTab);
    }
  }, [initialTab]);

  const [reportingBook, setReportingBook] = useState<TextbookFile | null>(null);

  const handleTabChange = useCallback((tab: 'my' | 'library' | 'qgroup') => {
    if (tab === 'qgroup') {
      onNavigate('qgroup');
      return;
    }
    setActiveTab(tab);
    try {
      localStorage.setItem('quizgen_textbook_tab', tab);
    } catch {}
  }, [onNavigate]);

  useEffect(() => {
    const onSwitchTab = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (detail?.screen === 'upload' && (detail?.tab === 'my' || detail?.tab === 'library' || detail?.tab === 'qgroup')) {
        handleTabChange(detail.tab);
      }
    };
    window.addEventListener('quanta:switch-screen-tab', onSwitchTab);
    return () => window.removeEventListener('quanta:switch-screen-tab', onSwitchTab);
  }, [handleTabChange]);

  const docState = useTextbookDocuments({
    onNavigate,
    onShowToast,
    subscriptionInfo,
    currentUser,
    onOpenPricingModal,
    onSwitchTab: handleTabChange,
  });

  const foldVi = (val?: string | null) =>
    String(val || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .replace(/Đ/g, 'D')
      .toLowerCase();

  const matchesBookQuery = (b: typeof docState.textbooks[number], q: string) => {
    const clean = foldVi(q).trim();
    if (!clean) return true;
    return (
      foldVi(b.name).includes(clean) ||
      foldVi(b.authorName).includes(clean) ||
      foldVi(b.subject).includes(clean) ||
      foldVi(b.major).includes(clean) ||
      foldVi(b.faculty).includes(clean) ||
      foldVi(b.university).includes(clean) ||
      foldVi(b.academicLevel).includes(clean)
    );
  };

  const filteredMyBooks = docState.textbooks.filter((b) =>
    matchesBookQuery(b, docState.searchQuery)
  );

  const filteredLibraryBooks = docState.libraryTextbooks.filter((b) =>
    matchesBookQuery(b, docState.librarySearchQuery)
  );

  useQuantaStateObserver(
    'step1_upload',
    () => ({
      activeTab,
      myBooksCount: docState.textbooks.length,
      libraryBooksCount: docState.libraryTextbooks.length,
      previewDocument: docState.previewDocumentFile
        ? { name: docState.previewDocumentFile.name, type: docState.previewDocumentFile.type }
        : null,
      selectedBook: docState.selectedBookForEmail
        ? { id: docState.selectedBookForEmail.id, name: docState.selectedBookForEmail.name }
        : null,
      searchQuery: activeTab === 'library' ? docState.librarySearchQuery : docState.searchQuery,
    }),
    [
      activeTab,
      docState.textbooks.length,
      docState.libraryTextbooks.length,
      docState.previewDocumentFile,
      docState.selectedBookForEmail,
      docState.librarySearchQuery,
      docState.searchQuery,
    ]
  );

  return (
    <div data-testid="textbook-main-screen" className="flex-1 p-3.5 sm:p-6 md:p-8 overflow-y-auto space-y-4 sm:space-y-6 bg-[#f7f9fb] text-slate-800">
      <TextbookHeader
        isEnterprise={docState.isEnterprise}
        isPro={docState.isPro}
        maxUploadMb={docState.maxUploadMb}
        maxDocsLimit={docState.maxDocsLimit}
        planName={subscriptionInfo?.plan_name || docState.planName}
        isLoadingDocuments={docState.isLoadingDocuments}
        onRefresh={() => void docState.fetchDocuments(false)}
        activeTab={activeTab}
        onTabChange={handleTabChange}
        onNavigate={onNavigate}
        myBooksCount={docState.textbooks.length}
        libraryBooksCount={docState.libraryTextbooks.length}
      />

      {activeTab === 'my' && (
        <MyTextbooksTab
          uploadProgressState={docState.uploadProgressState}
          isPro={docState.isPro}
          activeDocsCount={docState.activeDocsCount}
          maxUploadMb={docState.maxUploadMb}
          onShowToast={onShowToast}
          onOpenPricingModal={onOpenPricingModal}
          textbooks={docState.textbooks}
          filteredMyBooks={filteredMyBooks}
          searchQuery={docState.searchQuery}
          setSearchQuery={docState.setSearchQuery}
          isLoadingDocuments={docState.isLoadingDocuments}
          handleUploadFiles={docState.handleUploadFiles}
          handleToggleShare={docState.handleToggleShare}
          setSelectedBookForEmail={docState.setSelectedBookForEmail}
          setIsShareEmailModalOpen={docState.setIsShareEmailModalOpen}
          handleInspectChunks={docState.handleInspectChunks}
          handleViewOriginalDocument={docState.handleViewOriginalDocument}
          handleUseBook={docState.handleUseBook}
          handleDelete={docState.handleDelete}
          fileInputRef={docState.fileInputRef}
          scanLanguage={docState.scanLanguage}
          setScanLanguage={docState.setScanLanguage}
          uploadGuardStatus={docState.uploadGuardStatus}
          onSubmitAppeal={docState.handleSubmitAppeal}
          maxDocsLimit={docState.maxDocsLimit}
          onOpenLineage={(book) => docState.setLineageModalBook(book)}
          onAbortUpload={docState.handleAbortUpload}
          onOpenOcrConfirm={(book) => docState.setOcrConfirmBook(book)}
          onCancelProcessing={docState.handleCancelProcessing}
          onRetryScan={docState.handleRetryScan}
          retryingDocId={docState.retryingDocId}
          onRequestDelete={(book, fixedVersionOnly) => docState.setDeleteModalState({ book, fixedVersionOnly })}
          onOpenSimilarConfirm={docState.openSimilarConfirmModal}
        />
      )}

      {activeTab === 'library' && (
        <LibraryTextbooksTab
          librarySearchQuery={docState.librarySearchQuery}
          setLibrarySearchQuery={docState.setLibrarySearchQuery}
          filteredLibraryBooks={filteredLibraryBooks}
          isLoading={docState.isLoadingDocuments}
          handleInspectChunks={docState.handleInspectChunks}
          handleViewOriginalDocument={docState.handleViewOriginalDocument}
          onShareBook={(book) => {
            docState.setSelectedBookForEmail(book);
            docState.setIsShareEmailModalOpen(true);
          }}
          onReportBook={(book) => setReportingBook(book)}
          handleUseBook={docState.handleUseBook}
          currentUser={currentUser}
          onStatusChange={(updated) => {
            docState.setTextbooks((prev) =>
              prev.map((b) => (b.id === updated.id ? { ...b, ...updated } : b))
            );
          }}
          onShowToast={onShowToast}
          onOpenLineage={(book) => docState.setLineageModalBook(book)}
        />
      )}

      <BookLineageModal
        book={docState.lineageModalBook}
        refreshTick={docState.lineageRefreshTick}
        onClose={() => docState.setLineageModalBook(null)}
        onUseBook={(doc) => docState.handleUseBook(doc)}
        onViewOriginalDocument={(doc) => docState.handleViewOriginalDocument(doc)}
        onInspectChunks={(verBook) => void docState.handleInspectChunks(verBook)}
        onUploadNewVersion={(files, opts) => docState.handleUploadFiles(files, opts)}
        onRefreshDocuments={() => docState.fetchDocuments(true)}
        onRequestDeleteVersion={(verBook) => docState.setDeleteModalState({ book: verBook, fixedVersionOnly: true })}
        onShareVersion={(verBook) => {
          docState.setSelectedBookForEmail(verBook);
          docState.setIsShareEmailModalOpen(true);
        }}
        onConfirmOcrVersion={(verBook) => docState.setOcrConfirmBook(verBook)}
        onResolveSimilarVersion={(verBook) => {
          if (verBook.similarMeta) {
            docState.openSimilarConfirmModal(verBook.id, verBook.name, verBook.similarMeta, verBook);
          } else {
            void docState.fetchDocuments(true);
          }
        }}
        onShowToast={onShowToast}
      />

      <ShareEmailModal
        isOpen={docState.isShareEmailModalOpen}
        selectedBook={docState.selectedBookForEmail}
        onClose={() => docState.setIsShareEmailModalOpen(false)}
        targetColleagueEmail={docState.targetColleagueEmail}
        setTargetColleagueEmail={docState.setTargetColleagueEmail}
        shareEmailMessage={docState.shareEmailMessage}
        setShareEmailMessage={docState.setShareEmailMessage}
        onSubmit={docState.handleSendDirectEmailShare}
        currentUser={currentUser}
        onShowToast={onShowToast}
      />

      <InspectChunksModal
        inspectingBook={docState.inspectingBook}
        onClose={() => docState.setInspectingBook(null)}
        isFetchingChunks={docState.isFetchingChunks}
        inspectingChunks={docState.inspectingChunks}
        inspectingChunkItems={docState.inspectingChunkItems}
        onViewOriginal={docState.handleViewOriginalDocument}
        isAdmin={currentUser?.role?.toLowerCase() === 'admin'}
        onReprocessFont={currentUser?.role?.toLowerCase() === 'admin' ? docState.handleReprocessFont : undefined}
        isReprocessingFont={docState.isReprocessingFont}
        reprocessProgress={docState.reprocessProgress}
        onRefresh={
          docState.inspectingBook
            ? () => docState.handleInspectChunks(docState.inspectingBook!)
            : undefined
        }
      />

      <TextbookReportModal
        book={reportingBook}
        onClose={() => setReportingBook(null)}
        onShowToast={onShowToast}
      />

      {docState.previewDocumentFile && (
        <DocumentPreviewModal
          isOpen={Boolean(docState.previewDocumentFile)}
          fileUrl={docState.previewDocumentFile.url}
          fileName={docState.previewDocumentFile.name}
          fileSize={docState.previewDocumentFile.size}
          fileType={docState.previewDocumentFile.type}
          initialPage={docState.previewDocumentFile.initialPage}
          allowDownload={docState.previewDocumentFile.allowDownload ?? true}
          onClose={() => docState.setPreviewDocumentFile(null)}
          onDownload={() => {
            if (docState.previewDocumentFile) {
              void downloadFileSafely(
                docState.previewDocumentFile.name,
                docState.previewDocumentFile.url,
                onShowToast
              );
            }
          }}
        />
      )}

      <SmartDeduplicationModal
        isOpen={Boolean(docState.duplicateModalData?.isOpen)}
        duplicateInfo={docState.duplicateModalData}
        isResolving={docState.isResolvingSimilar}
        onClose={() => docState.setDuplicateModalData(null)}
        onSelectExisting={(doc) => docState.handleUseBook(doc)}
        onResolveSimilar={docState.handleResolveSimilar}
      />

      <DeleteTextbookModal
        isOpen={Boolean(docState.deleteModalState)}
        book={docState.deleteModalState?.book || null}
        fixedVersionOnly={docState.deleteModalState?.fixedVersionOnly}
        isDeleting={docState.isDeletingBook}
        onClose={() => docState.setDeleteModalState(null)}
        onConfirmDelete={docState.handleDelete}
      />

      <TextbookOcrConfirmModal
        book={docState.ocrConfirmBook}
        isSubmitting={docState.isSubmittingOcrConfirm}
        onClose={() => docState.setOcrConfirmBook(null)}
        onDecision={docState.handleConfirmOcr}
      />
    </div>
  );
};

export default TextbookUploadScreen;
