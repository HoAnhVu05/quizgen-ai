import { useCallback, useState, useRef } from 'react';
import { TextbookFile, ScreenId, UserSubscriptionInfo, UserProfile } from '../../types';
import { useTextbookListFetch } from './useTextbookListFetch';
import { useTextbookUploadQueue } from './useTextbookUploadQueue';
import { useTextbookModerationActions } from './useTextbookModerationActions';
import { useTextbookSharingAndChunks } from './useTextbookSharingAndChunks';

export {
  computeBatchUploadProgress,
  mergeMonotonicDocList,
  buildSimilarDuplicateMessage,
} from './textbookDocHelpers';
export type { UploadGuardStatus } from './textbookDocHelpers';

interface UseTextbookDocumentsProps {
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  subscriptionInfo?: UserSubscriptionInfo | null;
  currentUser?: UserProfile | null;
  onOpenPricingModal?: () => void;
  onSwitchTab?: (tab: 'my' | 'library' | 'qgroup') => void;
}

export function useTextbookDocuments({
  onNavigate,
  onShowToast,
  subscriptionInfo,
  currentUser,
  onOpenPricingModal,
  onSwitchTab,
}: UseTextbookDocumentsProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [librarySearchQuery, setLibrarySearchQuery] = useState('');
  const [lineageModalBook, setLineageModalBook] = useState<TextbookFile | null>(null);
  const [lineageRefreshTick, setLineageRefreshTick] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const userStorageKey = currentUser?.id ? `quizgen_uploaded_documents_${currentUser.id}` : 'quizgen_uploaded_documents';

  // Shared refs bridging list fetch, moderation, and sharing hooks without circular deps
  const pendingPollCountRef = useRef<number>(0);
  const seenOcrConfirmIdsRef = useRef<Set<string>>(new Set());
  const seenSimilarConfirmIdsRef = useRef<Set<string>>(new Set());
  const setTextbooksBridgeRef = useRef<React.Dispatch<React.SetStateAction<TextbookFile[]>>>(() => {});
  const fetchDocsBridgeRef = useRef<(silent?: boolean) => Promise<void>>(async () => {});
  const patchBookBridgeRef = useRef<(docId: string, patch: Partial<TextbookFile>) => void>(() => {});
  const openSimilarBridgeRef = useRef<
    (
      pendingDocId: string,
      pendingName: string,
      simMeta: NonNullable<TextbookFile['similarMeta']>,
      fallbackBook: TextbookFile
    ) => void
  >(() => {});
  const setOcrConfirmBridgeRef = useRef<React.Dispatch<React.SetStateAction<TextbookFile | null>>>(() => {});

  const fetchDocumentsBridge = useCallback((silent?: boolean) => fetchDocsBridgeRef.current(silent), []);
  const setTextbooksBridge = useCallback((u: React.SetStateAction<TextbookFile[]>) => setTextbooksBridgeRef.current(u), []);
  const patchBookBridge = useCallback((id: string, p: Partial<TextbookFile>) => patchBookBridgeRef.current(id, p), []);
  const openSimilarConfirmModalBridge = useCallback(
    (
      pendingDocId: string,
      pendingName: string,
      simMeta: NonNullable<TextbookFile['similarMeta']>,
      fallbackBook: TextbookFile
    ) => openSimilarBridgeRef.current(pendingDocId, pendingName, simMeta, fallbackBook),
    []
  );
  const setOcrConfirmBookBridge = useCallback((v: React.SetStateAction<TextbookFile | null>) => setOcrConfirmBridgeRef.current(v), []);

  const sharing = useTextbookSharingAndChunks({
    currentUser,
    onNavigate,
    onShowToast,
    fetchDocuments: fetchDocumentsBridge,
    setTextbooks: setTextbooksBridge,
    patchBookAcrossLists: patchBookBridge,
    setLineageRefreshTick,
    pendingPollCountRef,
  });

  const listState = useTextbookListFetch({
    currentUser,
    userStorageKey,
    onShowToast,
    onSwitchTab,
    setInspectingBook: sharing.setInspectingBook,
    setPreviewDocumentFile: sharing.setPreviewDocumentFile,
    handleViewOriginalDocument: sharing.handleViewOriginalDocument,
    openSimilarConfirmModal: openSimilarConfirmModalBridge,
    setOcrConfirmBook: setOcrConfirmBookBridge,
    pendingPollCountRef,
    seenOcrConfirmIdsRef,
    seenSimilarConfirmIdsRef,
  });

  setTextbooksBridgeRef.current = listState.setTextbooks;
  fetchDocsBridgeRef.current = listState.fetchDocuments;
  patchBookBridgeRef.current = listState.patchBookAcrossLists;

  const moderation = useTextbookModerationActions({
    currentUser,
    userStorageKey,
    textbooks: listState.textbooks,
    setTextbooks: listState.setTextbooks,
    textbooksRef: listState.textbooksRef,
    libraryTextbooksRef: listState.libraryTextbooksRef,
    setInspectingBook: sharing.setInspectingBook,
    setLineageModalBook,
    setLineageRefreshTick,
    fetchDocuments: listState.fetchDocuments,
    fetchUploadGuardStatus: listState.fetchUploadGuardStatus,
    handleUseBook: sharing.handleUseBook,
    pendingPollCountRef,
    seenParseWarnIdsRef: listState.seenParseWarnIdsRef,
    seenOcrConfirmIdsRef,
    seenSimilarConfirmIdsRef,
    onShowToast,
  });

  openSimilarBridgeRef.current = moderation.openSimilarConfirmModal;
  setOcrConfirmBridgeRef.current = moderation.setOcrConfirmBook;

  const upload = useTextbookUploadQueue({
    textbooks: listState.textbooks,
    subscriptionInfo,
    currentUser,
    onShowToast,
    onOpenPricingModal,
    fetchDocuments: listState.fetchDocuments,
    fetchUploadGuardStatus: listState.fetchUploadGuardStatus,
    pendingPollCountRef: listState.pendingPollCountRef,
    setDuplicateModalData: moderation.setDuplicateModalData,
  });

  return {
    textbooks: listState.textbooks,
    setTextbooks: listState.setTextbooks,
    patchBookAcrossLists: listState.patchBookAcrossLists,
    libraryTextbooks: listState.libraryTextbooks,
    searchQuery,
    setSearchQuery,
    librarySearchQuery,
    setLibrarySearchQuery,
    inspectingBook: sharing.inspectingBook,
    setInspectingBook: sharing.setInspectingBook,
    inspectingChunks: sharing.inspectingChunks,
    inspectingChunkItems: sharing.inspectingChunkItems,
    isFetchingChunks: sharing.isFetchingChunks,
    isReprocessingFont: sharing.isReprocessingFont,
    reprocessProgress: sharing.reprocessProgress,
    previewDocumentFile: sharing.previewDocumentFile,
    setPreviewDocumentFile: sharing.setPreviewDocumentFile,
    isLoadingDocuments: listState.isLoadingDocuments,
    isUploading: upload.isUploading,
    uploadProgressState: upload.uploadProgressState,
    isShareEmailModalOpen: sharing.isShareEmailModalOpen,
    setIsShareEmailModalOpen: sharing.setIsShareEmailModalOpen,
    selectedBookForEmail: sharing.selectedBookForEmail,
    setSelectedBookForEmail: sharing.setSelectedBookForEmail,
    targetColleagueEmail: sharing.targetColleagueEmail,
    setTargetColleagueEmail: sharing.setTargetColleagueEmail,
    shareEmailMessage: sharing.shareEmailMessage,
    setShareEmailMessage: sharing.setShareEmailMessage,
    duplicateModalData: moderation.duplicateModalData,
    setDuplicateModalData: moderation.setDuplicateModalData,
    isResolvingSimilar: moderation.isResolvingSimilar,
    openSimilarConfirmModal: moderation.openSimilarConfirmModal,
    handleResolveSimilar: moderation.handleResolveSimilar,
    deleteModalState: moderation.deleteModalState,
    setDeleteModalState: moderation.setDeleteModalState,
    isDeletingBook: moderation.isDeletingBook,
    fileInputRef,
    isEnterprise: upload.isEnterprise,
    isPro: upload.isPro,
    planName: upload.planName,
    maxUploadMb: upload.maxUploadMb,
    maxDocsLimit: upload.maxDocsLimit,
    activeDocsCount: upload.activeDocsCount,
    scanLanguage: upload.scanLanguage,
    setScanLanguage: upload.setScanLanguage,
    uploadGuardStatus: listState.uploadGuardStatus,
    lineageModalBook,
    setLineageModalBook,
    lineageRefreshTick,
    setLineageRefreshTick,
    ocrConfirmBook: moderation.ocrConfirmBook,
    setOcrConfirmBook: moderation.setOcrConfirmBook,
    isSubmittingOcrConfirm: moderation.isSubmittingOcrConfirm,
    retryingDocId: moderation.retryingDocId,
    fetchDocuments: listState.fetchDocuments,
    fetchUploadGuardStatus: listState.fetchUploadGuardStatus,
    handleUploadFiles: upload.handleUploadFiles,
    handleAbortUpload: upload.handleAbortUpload,
    handleConfirmOcr: moderation.handleConfirmOcr,
    handleCancelProcessing: moderation.handleCancelProcessing,
    handleRetryScan: moderation.handleRetryScan,
    handleSubmitAppeal: moderation.handleSubmitAppeal,
    handleToggleShare: sharing.handleToggleShare,
    handleUseBook: sharing.handleUseBook,
    handleDelete: moderation.handleDelete,
    handleInspectChunks: sharing.handleInspectChunks,
    handleReprocessFont: sharing.handleReprocessFont,
    handleViewOriginalDocument: sharing.handleViewOriginalDocument,
    handleSendDirectEmailShare: sharing.handleSendDirectEmailShare,
  };
}
