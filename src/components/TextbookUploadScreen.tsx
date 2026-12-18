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
  TextbookQGroupTab,
  QGroupOwnerModal,
  QGroupAttachModals,
  QGroupActionModals,
  useTextbookQGroup,
  useTextbookDocuments,
} from './textbook';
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
  const [activeTab, setActiveTab] = useState<'my' | 'library' | 'qgroup'>(() => {
    if (initialTab) return initialTab;
    try {
      const saved = localStorage.getItem('quizgen_textbook_tab');
      if (saved === 'library' || saved === 'qgroup' || saved === 'my') {
        return saved;
      }
    } catch {}
    return 'my';
  });

  useEffect(() => {
    if (initialTab) {
      setActiveTab(initialTab);
    }
  }, [initialTab]);

  const [reportingBook, setReportingBook] = useState<TextbookFile | null>(null);

  const handleTabChange = useCallback((tab: 'my' | 'library' | 'qgroup') => {
    setActiveTab(tab);
    try {
      localStorage.setItem('quizgen_textbook_tab', tab);
    } catch {}
  }, []);

  const docState = useTextbookDocuments({
    onNavigate,
    onShowToast,
    subscriptionInfo,
    currentUser,
    onOpenPricingModal,
    onSwitchTab: handleTabChange,
  });

  const qgroupState = useTextbookQGroup({
    currentUser,
    onShowToast,
  });

  const matchesBookQuery = (b: typeof docState.textbooks[number], q: string) => {
    const clean = q.trim().toLowerCase();
    if (!clean) return true;
    return (
      b.name.toLowerCase().includes(clean) ||
      Boolean(b.authorName && b.authorName.toLowerCase().includes(clean)) ||
      Boolean(b.subject && b.subject.toLowerCase().includes(clean)) ||
      Boolean(b.major && b.major.toLowerCase().includes(clean)) ||
      Boolean(b.faculty && b.faculty.toLowerCase().includes(clean)) ||
      Boolean(b.university && b.university.toLowerCase().includes(clean)) ||
      Boolean(b.academicLevel && b.academicLevel.toLowerCase().includes(clean))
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
        />
      )}

      {activeTab === 'library' && (
        <LibraryTextbooksTab
          librarySearchQuery={docState.librarySearchQuery}
          setLibrarySearchQuery={docState.setLibrarySearchQuery}
          filteredLibraryBooks={filteredLibraryBooks}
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

      {activeTab === 'qgroup' && (
        <TextbookQGroupTab
          qgroups={qgroupState.qgroups}
          selectedGroupId={qgroupState.selectedGroupId}
          setSelectedGroupId={qgroupState.setSelectedGroupId}
          activeGroup={qgroupState.activeGroup}
          currentUser={currentUser}
          sidebarGroupFilter={qgroupState.sidebarGroupFilter}
          setSidebarGroupFilter={qgroupState.setSidebarGroupFilter}
          groupSearchQuery={qgroupState.groupSearchQuery}
          setGroupSearchQuery={qgroupState.setGroupSearchQuery}
          groupInvitations={qgroupState.groupInvitations}
          isChatSearchOpen={qgroupState.isChatSearchOpen}
          setIsChatSearchOpen={qgroupState.setIsChatSearchOpen}
          chatSearchQuery={qgroupState.chatSearchQuery}
          setChatSearchQuery={qgroupState.setChatSearchQuery}
          isAttachMenuOpen={qgroupState.isAttachMenuOpen}
          setIsAttachMenuOpen={qgroupState.setIsAttachMenuOpen}
          chatInputText={qgroupState.chatInputText}
          setChatInputText={qgroupState.setChatInputText}
          onOpenNewDirectModal={() => qgroupState.setIsNewDirectModalOpen(true)}
          onOpenJoinGroupModal={() => qgroupState.setIsJoinGroupModalOpen(true)}
          onOpenCreateGroupModal={() => qgroupState.setIsCreateGroupModalOpen(true)}
          onOpenGroupSettings={qgroupState.handleOpenGroupSettings}
          onOpenAttachTextbook={() => qgroupState.setIsAttachTextbookModalOpen(true)}
          onOpenAttachExam={() => qgroupState.setIsAttachExamModalOpen(true)}
          onAcceptInvitation={qgroupState.handleAcceptInvitation}
          onDeclineInvitation={qgroupState.handleDeclineInvitation}
          onSendMessage={qgroupState.handleSendMessage}
          onToggleReaction={qgroupState.handleToggleReaction}
          onTogglePinMessage={qgroupState.handleTogglePinMessage}
          onDeleteMessage={qgroupState.handleDeleteMessage}
          onNavigate={onNavigate}
          onShowToast={onShowToast}
        />
      )}

      <QGroupOwnerModal
        isOpen={qgroupState.isOwnerSettingsModalOpen}
        onClose={() => qgroupState.setIsOwnerSettingsModalOpen(false)}
        activeGroup={qgroupState.activeGroup}
        currentUser={currentUser}
        ownerSettingsTab={qgroupState.ownerSettingsTab}
        setOwnerSettingsTab={qgroupState.setOwnerSettingsTab}
        editGroupName={qgroupState.editGroupName}
        setEditGroupName={qgroupState.setEditGroupName}
        editGroupDept={qgroupState.editGroupDept}
        setEditGroupDept={qgroupState.setEditGroupDept}
        editGroupDesc={qgroupState.editGroupDesc}
        setEditGroupDesc={qgroupState.setEditGroupDesc}
        newMemberEmailInput={qgroupState.newMemberEmailInput}
        setNewMemberEmailInput={qgroupState.setNewMemberEmailInput}
        onSaveGroupInfo={qgroupState.handleSaveGroupInfo}
        onAddDirectMember={qgroupState.handleAddDirectMember}
        onStartDirectMessage={qgroupState.handleStartDirectMessage}
        onTransferOwner={qgroupState.handleTransferOwner}
        onKickMember={qgroupState.handleKickMember}
        onUpdatePolicy={qgroupState.handleUpdatePolicy}
        onApproveRequest={qgroupState.handleApproveRequest}
        onRejectRequest={qgroupState.handleRejectRequest}
        onLeaveGroup={qgroupState.handleLeaveGroup}
        onDeleteGroup={qgroupState.handleDeleteGroup}
      />

      <QGroupAttachModals
        isAttachTextbookOpen={qgroupState.isAttachTextbookModalOpen}
        onCloseAttachTextbook={() => qgroupState.setIsAttachTextbookModalOpen(false)}
        textbooks={docState.textbooks}
        onShareTextbook={qgroupState.handleShareTextbookToChat}
        isAttachExamOpen={qgroupState.isAttachExamModalOpen}
        onCloseAttachExam={() => qgroupState.setIsAttachExamModalOpen(false)}
        onShareExam={qgroupState.handleShareExamToChat}
      />

      <QGroupActionModals
        qgroups={qgroupState.qgroups}
        currentUser={currentUser}
        isNewDirectOpen={qgroupState.isNewDirectModalOpen}
        onCloseNewDirect={() => qgroupState.setIsNewDirectModalOpen(false)}
        directPartnerInput={qgroupState.directPartnerInput}
        setDirectPartnerInput={qgroupState.setDirectPartnerInput}
        onStartDirectMessage={qgroupState.handleStartDirectMessage}
        isCreateGroupOpen={qgroupState.isCreateGroupModalOpen}
        onCloseCreateGroup={() => qgroupState.setIsCreateGroupModalOpen(false)}
        newGroupName={qgroupState.newGroupName}
        setNewGroupName={qgroupState.setNewGroupName}
        newGroupDept={qgroupState.newGroupDept}
        setNewGroupDept={qgroupState.setNewGroupDept}
        newGroupDesc={qgroupState.newGroupDesc}
        setNewGroupDesc={qgroupState.setNewGroupDesc}
        newGroupPolicy={qgroupState.newGroupJoinPolicy}
        setNewGroupPolicy={qgroupState.setNewGroupJoinPolicy}
        onCreateGroup={qgroupState.handleCreateQGroup}
        isJoinGroupOpen={qgroupState.isJoinGroupModalOpen}
        onCloseJoinGroup={() => qgroupState.setIsJoinGroupModalOpen(false)}
        joinCodeInput={qgroupState.joinCodeInput}
        setJoinCodeInput={qgroupState.setJoinCodeInput}
        onJoinGroup={qgroupState.handleJoinQGroup}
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
        onClose={() => docState.setDuplicateModalData(null)}
        onSelectExisting={(doc) => docState.handleUseBook(doc)}
      />

      <BookLineageModal
        book={docState.lineageModalBook}
        onClose={() => docState.setLineageModalBook(null)}
        onUseBook={(doc) => docState.handleUseBook(doc)}
        onViewOriginalDocument={(doc) => docState.handleViewOriginalDocument(doc)}
        onUploadNewVersion={(files, opts) => docState.handleUploadFiles(files, opts)}
        onRefreshDocuments={() => docState.fetchDocuments(true)}
        onShowToast={onShowToast}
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
