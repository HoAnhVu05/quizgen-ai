import { useState, useCallback } from 'react';
import { TextbookFile, UserProfile } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';
import { buildSimilarDuplicateMessage, clearAiGenDocsCache, DuplicateModalData } from './textbookDocHelpers';

interface UseTextbookModerationActionsParams {
  currentUser?: UserProfile | null;
  userStorageKey: string;
  textbooks: TextbookFile[];
  setTextbooks: React.Dispatch<React.SetStateAction<TextbookFile[]>>;
  textbooksRef: React.MutableRefObject<TextbookFile[]>;
  libraryTextbooksRef: React.MutableRefObject<TextbookFile[]>;
  setInspectingBook: React.Dispatch<React.SetStateAction<TextbookFile | null>>;
  setLineageModalBook: React.Dispatch<React.SetStateAction<TextbookFile | null>>;
  setLineageRefreshTick: React.Dispatch<React.SetStateAction<number>>;
  fetchDocuments: (silent?: boolean) => Promise<void>;
  fetchUploadGuardStatus: () => Promise<void>;
  handleUseBook: (book: TextbookFile) => void;
  pendingPollCountRef: React.MutableRefObject<number>;
  seenParseWarnIdsRef: React.MutableRefObject<Set<string>>;
  seenOcrConfirmIdsRef: React.MutableRefObject<Set<string>>;
  seenSimilarConfirmIdsRef: React.MutableRefObject<Set<string>>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useTextbookModerationActions({
  currentUser,
  userStorageKey,
  textbooks,
  setTextbooks,
  textbooksRef,
  libraryTextbooksRef,
  setInspectingBook,
  setLineageModalBook,
  setLineageRefreshTick,
  fetchDocuments,
  fetchUploadGuardStatus,
  handleUseBook,
  pendingPollCountRef,
  seenParseWarnIdsRef,
  seenOcrConfirmIdsRef,
  seenSimilarConfirmIdsRef,
  onShowToast,
}: UseTextbookModerationActionsParams) {
  const [duplicateModalData, setDuplicateModalData] = useState<DuplicateModalData | null>(null);
  const [isResolvingSimilar, setIsResolvingSimilar] = useState(false);
  const [deleteModalState, setDeleteModalState] = useState<{ book: TextbookFile; fixedVersionOnly?: boolean } | null>(null);
  const [isDeletingBook, setIsDeletingBook] = useState(false);
  const [ocrConfirmBook, setOcrConfirmBook] = useState<TextbookFile | null>(null);
  const [isSubmittingOcrConfirm, setIsSubmittingOcrConfirm] = useState(false);
  const [retryingDocId, setRetryingDocId] = useState<string | null>(null);

  const openSimilarConfirmModal = useCallback(
    (
      pendingDocId: string,
      pendingName: string,
      simMeta: NonNullable<TextbookFile['similarMeta']>,
      fallbackBook: TextbookFile
    ) => {
      const matched =
        textbooksRef.current.find((x) => x.id === simMeta.matchedDocId) ||
        libraryTextbooksRef.current.find((x) => x.id === simMeta.matchedDocId) || {
          ...fallbackBook,
          id: simMeta.matchedDocId,
          name: simMeta.matchedDocName,
          totalPages: simMeta.matchedPageCount,
          versionNumber: simMeta.matchedVersionNumber,
          lineageId: simMeta.matchedLineageId,
          status: 'ready' as const,
        };
      setDuplicateModalData({
        isOpen: true,
        type: 'similar_content',
        message: buildSimilarDuplicateMessage(simMeta),
        existingDocument: matched,
        newFileName: pendingName,
        pendingDocumentId: pendingDocId,
        similarMeta: simMeta,
      });
    },
    [textbooksRef, libraryTextbooksRef]
  );

  const handleSubmitAppeal = async (docId: string, reason: string): Promise<boolean> => {
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'appeal',
        documentId: docId,
        reason,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể gửi khiếu nại.');
      const payload = cmdRes.data;
      setTextbooks((prev) =>
        prev.map((b) =>
          b.id === docId
            ? { ...b, status: 'appealing', moderationStatus: 'appealing', appealStatus: 'pending', appealReason: reason }
            : b
        )
      );
      onShowToast('success', 'Đã gửi khiếu nại', payload?.message || 'Yêu cầu kiểm tra lại đã được chuyển tới Quản trị viên.');
      return true;
    } catch (err: any) {
      onShowToast('error', 'Không thể gửi khiếu nại', err?.message || 'Vui lòng thử lại sau.');
      return false;
    }
  };

  const handleDelete = async (id: string, name: string, scope: 'version' | 'lineage' = 'version') => {
    const targetBook = textbooksRef.current.find((b) => b.id === id);
    const targetLineageId = targetBook?.lineageId || targetBook?.id || id;
    const deletedIds = new Set<string>([id]);
    if (scope === 'lineage') {
      textbooksRef.current.forEach((b) => {
        if (b.lineageId === targetLineageId || b.id === targetLineageId) {
          deletedIds.add(b.id);
        }
      });
    }
    setIsDeletingBook(true);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'delete',
        documentId: id,
        documentName: name,
        deleteScope: scope,
        userId: currentUser?.id,
        userEmail: currentUser?.email,
        userRole: currentUser?.role,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Xóa tài liệu thất bại.');
      deletedIds.forEach((delId) => {
        seenOcrConfirmIdsRef.current.delete(delId);
        seenParseWarnIdsRef.current.delete(delId);
        seenSimilarConfirmIdsRef.current.delete(delId);
      });
      setInspectingBook((prev) => (prev && deletedIds.has(prev.id) ? null : prev));
      setOcrConfirmBook((prev) => (prev && deletedIds.has(prev.id) ? null : prev));
      if (scope === 'lineage') {
        setLineageModalBook(null);
      } else {
        setLineageRefreshTick((t) => t + 1);
        setLineageModalBook((prev) => {
          if (!prev) return null;
          if (prev.id !== id) return prev;
          const lin = prev.lineageId || prev.id;
          return textbooksRef.current.find((b) => b.id !== id && (b.lineageId === lin || b.id === lin)) || null;
        });
      }
      setDeleteModalState(null);
      try {
        clearAiGenDocsCache(currentUser?.id);
        const rawLocal: TextbookFile[] = JSON.parse(localStorage.getItem(userStorageKey) || '[]');
        const removedIds = new Set<string>(deletedIds);
        const savedLocal = rawLocal.filter((d: any) => {
          if (!d) return false;
          const matchesLineage =
            scope === 'lineage' && (d.lineageId === targetLineageId || d.id === targetLineageId);
          if (deletedIds.has(d.id) || matchesLineage) {
            removedIds.add(d.id);
            return false;
          }
          return true;
        });
        localStorage.setItem(userStorageKey, JSON.stringify(savedLocal));
        const selectedBookId = localStorage.getItem('quizgen_selected_book_id');
        if (selectedBookId && removedIds.has(selectedBookId)) {
          localStorage.removeItem('quizgen_selected_book_id');
          localStorage.removeItem('quizgen_selected_book_name');
        }
      } catch {}
      await fetchDocuments(true);
      await fetchUploadGuardStatus();
      onShowToast(
        'warning',
        scope === 'lineage' ? 'Đã xóa toàn bộ Đời sách' : 'Đã xóa phiên bản tài liệu',
        cmdRes.data?.message || `Đã loại bỏ ${name} khỏi kho cá nhân.`
      );
    } catch (error: any) {
      onShowToast('error', 'Không thể xóa tài liệu', error?.message || 'Xóa tài liệu thất bại.');
      await fetchDocuments(true);
    } finally {
      setIsDeletingBook(false);
    }
  };

  const handleResolveSimilar = async (
    docId: string,
    action: 'attach_lineage' | 'keep_independent' | 'discard_use_existing',
    versionNote?: string
  ) => {
    setIsResolvingSimilar(true);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'resolve_similar',
        documentId: docId,
        resolveAction: action,
        versionNote,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể xử lý xác nhận trùng lặp.');
      seenSimilarConfirmIdsRef.current.delete(docId);
      const existingId = cmdRes.data?.existingDocId;
      setDuplicateModalData(null);
      if (action === 'discard_use_existing' && existingId) {
        onShowToast('info', 'Đã hủy tệp trùng lặp', 'Đã chuyển sang sử dụng giáo trình đã có sẵn.');
        await fetchDocuments(true);
        const found =
          textbooksRef.current.find((b) => b.id === existingId) ||
          libraryTextbooksRef.current.find((b) => b.id === existingId);
        if (found) handleUseBook(found);
      } else {
        pendingPollCountRef.current = 0;
        onShowToast(
          'info',
          action === 'attach_lineage' ? 'Đang thêm phiên bản vào Đời sách' : 'Đang lưu thành giáo trình độc lập',
          cmdRes.data?.message || 'Hệ thống đang tiếp tục bóc tách tài liệu.'
        );
        await fetchDocuments(true);
      }
      await fetchUploadGuardStatus();
    } catch (err: any) {
      onShowToast('error', 'Xử lý trùng lặp thất bại', err?.message || 'Vui lòng thử lại sau giây lát.');
    } finally {
      setIsResolvingSimilar(false);
    }
  };

  const handleConfirmOcr = async (docId: string, action: 'proceed' | 'cancel') => {
    setIsSubmittingOcrConfirm(true);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'confirm_ocr',
        documentId: docId,
        ocrAction: action,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể cập nhật trạng thái OCR.');
      const data = cmdRes.data;
      seenOcrConfirmIdsRef.current.delete(docId);
      if (action === 'proceed') pendingPollCountRef.current = 0;
      setOcrConfirmBook(null);
      onShowToast(
        action === 'proceed' ? 'info' : 'warning',
        action === 'proceed' ? 'Đã đưa vào hàng đợi OCR' : 'Đã hủy quét OCR',
        data?.message || (action === 'proceed' ? 'Tài liệu đang được quét OCR.' : 'Tài liệu đã được hủy bỏ.')
      );
      await fetchDocuments(true);
      await fetchUploadGuardStatus();
    } catch (err: any) {
      onShowToast('error', 'Xác nhận OCR thất bại', err?.message || 'Không thể cập nhật trạng thái OCR.');
    } finally {
      setIsSubmittingOcrConfirm(false);
    }
  };

  const handleCancelProcessing = async (book: TextbookFile) => {
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'cancel',
        documentId: book.id,
        documentName: book.name,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Vui lòng thử lại sau giây lát.');
      setTextbooks((prev) =>
        prev.map((item) =>
          item.id === book.id ? { ...item, status: 'cancelled', progress: 0, errorMessage: 'Đã dừng quét theo yêu cầu của bạn.' } : item
        )
      );
      onShowToast('info', 'Đã dừng xử lý tài liệu', cmdRes.data?.message || `Đã dừng quét "${book.name}".`);
      await fetchDocuments(true);
      await fetchUploadGuardStatus();
    } catch (err: any) {
      onShowToast('error', 'Không thể dừng tác vụ', err?.message || 'Vui lòng thử lại sau giây lát.');
    }
  };

  const handleRetryScan = async (book: TextbookFile) => {
    setRetryingDocId(book.id);
    seenOcrConfirmIdsRef.current.delete(book.id);
    pendingPollCountRef.current = 0;
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'retry_scan',
        documentId: book.id,
        documentName: book.name,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể chạy quét lại tài liệu này.');
      setTextbooks((prev) =>
        prev.map((item) => (item.id === book.id ? { ...item, status: 'screening', progress: 10, errorMessage: undefined } : item))
      );
      onShowToast('success', 'Đã khởi động quét lại', cmdRes.data?.message || `Đang quét lại giáo trình "${book.name}".`);
      await fetchDocuments(true);
    } catch (err: any) {
      onShowToast('error', 'Không thể quét lại', err?.message || 'Tệp gốc không còn trên máy chủ, vui lòng tải lên lại.');
    } finally {
      setRetryingDocId(null);
    }
  };

  return {
    duplicateModalData,
    setDuplicateModalData,
    isResolvingSimilar,
    openSimilarConfirmModal,
    handleResolveSimilar,
    deleteModalState,
    setDeleteModalState,
    isDeletingBook,
    ocrConfirmBook,
    setOcrConfirmBook,
    isSubmittingOcrConfirm,
    retryingDocId,
    seenOcrConfirmIdsRef,
    seenSimilarConfirmIdsRef,
    handleSubmitAppeal,
    handleDelete,
    handleConfirmOcr,
    handleCancelProcessing,
    handleRetryScan,
  };
}
