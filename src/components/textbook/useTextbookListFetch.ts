import { useState, useEffect, useCallback, useRef } from 'react';
import { TextbookFile, UserProfile } from '../../types';
import apiClient from '../../services/apiClient';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  ACTIVE_DOC_STATUSES,
  API_BASE,
  clearAiGenDocsCache,
  isDocActiveOrQueued,
  mergeMonotonicDocList,
  normalizeTextbook,
  PreviewDocumentState,
  UploadGuardStatus,
} from './textbookDocHelpers';

interface UseTextbookListFetchParams {
  currentUser?: UserProfile | null;
  userStorageKey: string;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onSwitchTab?: (tab: 'my' | 'library' | 'qgroup') => void;
  setInspectingBook: React.Dispatch<React.SetStateAction<TextbookFile | null>>;
  setPreviewDocumentFile: React.Dispatch<React.SetStateAction<PreviewDocumentState | null>>;
  handleViewOriginalDocument: (book: TextbookFile, initialPage?: number) => void;
  openSimilarConfirmModal: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
  setOcrConfirmBook: React.Dispatch<React.SetStateAction<TextbookFile | null>>;
  pendingPollCountRef: React.MutableRefObject<number>;
  seenOcrConfirmIdsRef: React.MutableRefObject<Set<string>>;
  seenSimilarConfirmIdsRef: React.MutableRefObject<Set<string>>;
}

export function useTextbookListFetch({
  currentUser,
  userStorageKey,
  onShowToast,
  onSwitchTab,
  setInspectingBook,
  setPreviewDocumentFile,
  handleViewOriginalDocument,
  openSimilarConfirmModal,
  setOcrConfirmBook,
  pendingPollCountRef,
  seenOcrConfirmIdsRef,
  seenSimilarConfirmIdsRef,
}: UseTextbookListFetchParams) {
  const [textbooks, setTextbooks] = useState<TextbookFile[]>([]);
  const [libraryTextbooks, setLibraryTextbooks] = useState<TextbookFile[]>([]);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState(false);
  const [uploadGuardStatus, setUploadGuardStatus] = useState<UploadGuardStatus | null>(null);

  const textbooksRef = useRef<TextbookFile[]>(textbooks);
  textbooksRef.current = textbooks;
  const libraryTextbooksRef = useRef<TextbookFile[]>(libraryTextbooks);
  libraryTextbooksRef.current = libraryTextbooks;
  const onSwitchTabRef = useRef(onSwitchTab);
  onSwitchTabRef.current = onSwitchTab;
  const onShowToastRef = useRef(onShowToast);
  onShowToastRef.current = onShowToast;
  const viewOriginalRef = useRef(handleViewOriginalDocument);
  viewOriginalRef.current = handleViewOriginalDocument;
  const seenParseWarnIdsRef = useRef<Set<string>>(new Set());
  const fetchDocumentsPromiseRef = useRef<Promise<void> | null>(null);

  const fetchUploadGuardStatus = useCallback(async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/upload-guard-status`);
      if (res.ok) {
        const data = await res.json();
        setUploadGuardStatus(data);
      }
    } catch {}
  }, []);

  const fetchDocuments = useCallback(
    (silent = false) => {
      if (!silent) setIsLoadingDocuments(true);
      let run: Promise<void> | null = null;
      run = (async () => {
        let loadedMy: TextbookFile[] = [];
        let loadedShared: TextbookFile[] = [];
        try {
          const resMy = await apiClient.fetch(
            `${API_BASE}/documents/documents?scope=my${currentUser?.id ? `&user_id=${currentUser.id}` : ''}${currentUser?.email ? `&email=${encodeURIComponent(currentUser.email)}` : ''}`
          );
          if (resMy.ok) {
            const payloadMy = await resMy.json();
            loadedMy = Array.isArray(payloadMy) ? payloadMy.map(normalizeTextbook) : [];
            setTextbooks((prev) => mergeMonotonicDocList(prev, loadedMy));
            try {
              localStorage.setItem(userStorageKey, JSON.stringify(loadedMy.slice(0, 20)));
            } catch {}
          }

          const resShared = await apiClient.fetch(`${API_BASE}/documents/documents?scope=shared`);
          if (resShared.ok) {
            const payloadShared = await resShared.json();
            loadedShared = Array.isArray(payloadShared) ? payloadShared.map(normalizeTextbook) : [];
            setLibraryTextbooks((prev) => mergeMonotonicDocList(prev, loadedShared));
          }

          if (!silent) {
            const pendingDocId = sessionStorage.getItem('quizgen_pending_open_doc_id');
            if (pendingDocId) {
              sessionStorage.removeItem('quizgen_pending_open_doc_id');
              let targetBook = loadedMy.find((b) => b.id === pendingDocId);
              if (targetBook) {
                onSwitchTabRef.current?.('my');
              } else {
                targetBook = loadedShared.find((b) => b.id === pendingDocId);
                if (targetBook) {
                  onSwitchTabRef.current?.('library');
                } else {
                  try {
                    const detailRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(pendingDocId)}`);
                    if (detailRes.ok) {
                      const detailJson = await detailRes.json();
                      targetBook = normalizeTextbook(detailJson);
                      onSwitchTabRef.current?.(targetBook.isShared ? 'library' : 'my');
                    }
                  } catch {}
                }
              }
              if (targetBook) {
                const docName = normalizeVietnameseLegacyFont(targetBook.name || 'Tai_lieu_giao_trinh.pdf');
                const lower = docName.toLowerCase();
                const isWord = lower.endsWith('.docx') || lower.endsWith('.doc');
                const isPdf = lower.endsWith('.pdf');
                setPreviewDocumentFile({
                  url: `${API_BASE}/documents/documents/${targetBook.id}/download?inline=true`,
                  name: docName,
                  size: targetBook.size || (targetBook.totalPages ? `${targetBook.totalPages} trang` : undefined),
                  type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
                });
                onShowToastRef.current('info', 'Đã mở giáo trình được chia sẻ', `Đang hiển thị tài liệu "${docName}".`);
              } else {
                onShowToastRef.current('warning', 'Không tìm thấy giáo trình', 'Giáo trình từ liên kết email không còn tồn tại hoặc đã bị xóa.');
              }
            }
          }
        } catch (err) {
          console.warn('[DOCUMENTS] Lỗi khi tải danh sách giáo trình từ máy chủ:', err);
        } finally {
          if (!silent) setIsLoadingDocuments(false);
          if (fetchDocumentsPromiseRef.current === run) {
            fetchDocumentsPromiseRef.current = null;
          }
        }
      })();
      fetchDocumentsPromiseRef.current = run;
      return run;
    },
    [currentUser?.id, currentUser?.email, userStorageKey, setPreviewDocumentFile]
  );

  useEffect(() => {
    void fetchDocuments(false);
    void fetchUploadGuardStatus();
  }, [fetchDocuments, fetchUploadGuardStatus]);

  const patchBookAcrossLists = useCallback(
    (docId: string, patch: Partial<TextbookFile>) => {
      setTextbooks((prev) => prev.map((b) => (b.id === docId ? { ...b, ...patch } : b)));
      setLibraryTextbooks((prev) => prev.map((b) => (b.id === docId ? { ...b, ...patch } : b)));
      setInspectingBook((prev) => (prev && prev.id === docId ? { ...prev, ...patch } : prev));
    },
    [setInspectingBook]
  );

  const hasPendingDocs = textbooks.some(isDocActiveOrQueued) || libraryTextbooks.some(isDocActiveOrQueued);

  useEffect(() => {
    const waitingBook = textbooks.find(
      (b) => b.status === 'awaiting_ocr_confirm' && !seenOcrConfirmIdsRef.current.has(b.id)
    );
    if (waitingBook) {
      seenOcrConfirmIdsRef.current.add(waitingBook.id);
      setOcrConfirmBook(waitingBook);
    }
    for (const b of textbooks) {
      if (b.status === 'awaiting_lineage_confirm' && b.similarMeta && !seenSimilarConfirmIdsRef.current.has(b.id)) {
        seenSimilarConfirmIdsRef.current.add(b.id);
        openSimilarConfirmModal(b.id, b.name, b.similarMeta, b);
        break;
      }
      if (
        b.pendingVersion?.status === 'awaiting_lineage_confirm' &&
        b.pendingVersion.similarMeta &&
        !seenSimilarConfirmIdsRef.current.has(b.pendingVersion.id)
      ) {
        seenSimilarConfirmIdsRef.current.add(b.pendingVersion.id);
        openSimilarConfirmModal(b.pendingVersion.id, b.pendingVersion.name, b.pendingVersion.similarMeta, b);
        break;
      }
    }
  }, [textbooks, openSimilarConfirmModal, setOcrConfirmBook, seenOcrConfirmIdsRef, seenSimilarConfirmIdsRef]);

  useEffect(() => {
    if (!hasPendingDocs) {
      pendingPollCountRef.current = 0;
      return;
    }
    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;
    const getPollDelayMs = (tick: number): number => (tick <= 45 ? 4000 : tick <= 120 ? 8000 : 12000);

    const runPoll = async () => {
      if (cancelled) return;
      pendingPollCountRef.current += 1;
      const mergedMap = new Map<string, TextbookFile>();
      for (const b of textbooksRef.current) {
        if (isDocActiveOrQueued(b)) mergedMap.set(b.id, b);
      }
      for (const b of libraryTextbooksRef.current) {
        if (isDocActiveOrQueued(b) && !mergedMap.has(b.id)) mergedMap.set(b.id, b);
      }
      let anyFinished = false;
      for (const book of Array.from(mergedMap.values())) {
        if (cancelled) return;
        const pv = book.pendingVersion;
        const isPollingPendingVersion = Boolean(pv && pv.id && ACTIVE_DOC_STATUSES.has(pv.status));
        const pollDocId = isPollingPendingVersion && pv ? pv.id : book.id;
        try {
          const progRes = await apiClient.fetch(`${API_BASE}/documents/documents/${pollDocId}/progress`);
          if (!progRes.ok) continue;
          const progData = await progRes.json();
          if (isPollingPendingVersion && pv) {
            const nextPvStatus = (progData?.status || pv.status) as TextbookFile['status'];
            const rawPvProg = typeof progData?.progress === 'number' ? progData.progress : pv.progress;
            const nextPvProg =
              ACTIVE_DOC_STATUSES.has(pv.status) && ACTIVE_DOC_STATUSES.has(nextPvStatus)
                ? Math.max(Number(pv.progress || 0), Number(rawPvProg || 0))
                : Number(rawPvProg || 0);
            if (['ready', 'error', 'cancelled', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'quarantined', 'rejected_final'].includes(nextPvStatus)) {
              anyFinished = true;
            }
            if (nextPvProg !== pv.progress || nextPvStatus !== pv.status || Boolean(progData?.similarMeta) || Boolean(progData?.ocrMeta)) {
              const patchedPv = {
                ...pv,
                status: nextPvStatus,
                progress: nextPvProg,
                errorMessage: progData?.errorMessage || progData?.error_message || pv.errorMessage,
                similarMeta: progData?.similarMeta || pv.similarMeta,
                ocrMeta: progData?.ocrMeta || progData?.ocr_meta || pv.ocrMeta,
              };
              const patchedParent: TextbookFile = { ...book, pendingVersion: patchedPv };
              patchBookAcrossLists(book.id, patchedParent);
              if (nextPvStatus === 'awaiting_lineage_confirm' && patchedPv.similarMeta && !seenSimilarConfirmIdsRef.current.has(pv.id)) {
                seenSimilarConfirmIdsRef.current.add(pv.id);
                openSimilarConfirmModal(pv.id, pv.name, patchedPv.similarMeta, patchedParent);
              }
              if (nextPvStatus === 'awaiting_ocr_confirm' && !seenOcrConfirmIdsRef.current.has(pv.id)) {
                seenOcrConfirmIdsRef.current.add(pv.id);
                setOcrConfirmBook({ ...patchedParent, id: pv.id, name: pv.name, status: 'awaiting_ocr_confirm', ocrMeta: patchedPv.ocrMeta });
              }
            }
            continue;
          }
          const nextStatus = (progData?.status || book.status) as TextbookFile['status'];
          const nextWorkerStatus = progData?.workerStatus || progData?.worker_status || book.workerStatus;
          const nextWorkerProgress =
            typeof (progData?.workerProgress ?? progData?.worker_progress) === 'number'
              ? Number(progData?.workerProgress ?? progData?.worker_progress)
              : book.workerProgress;
          const nextOcrMeta = progData?.ocrMeta || progData?.ocr_meta || book.ocrMeta;
          const nextModReason =
            progData?.moderationReason ||
            progData?.moderation_reason ||
            (nextStatus === 'quarantined' || nextStatus === 'rejected_final'
              ? progData?.errorMessage || progData?.error_message || book.moderationReason
              : book.moderationReason);
          const nextModCategory = progData?.moderationCategory || progData?.moderation_category || book.moderationCategory;
          const rawNextProg = typeof progData?.progress === 'number' ? progData.progress : book.progress;
          const nextProg =
            ACTIVE_DOC_STATUSES.has(book.status) && ACTIVE_DOC_STATUSES.has(nextStatus)
              ? Math.max(Number(book.progress || 0), Number(rawNextProg || 0))
              : Number(rawNextProg ?? book.progress);
          const workerJustFinished =
            (book.workerStatus === 'queued' || book.workerStatus === 'processing') &&
            ['completed', 'failed', 'revoked', 'cancelled'].includes(String(nextWorkerStatus || ''));
          if (
            workerJustFinished ||
            (book.status !== 'ready' && nextStatus === 'ready') ||
            ['error', 'cancelled', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'quarantined', 'rejected_final'].includes(nextStatus)
          ) {
            anyFinished = true;
          }
          if (
            progData &&
            (nextProg !== book.progress ||
              nextStatus !== book.status ||
              nextWorkerStatus !== book.workerStatus ||
              nextWorkerProgress !== book.workerProgress ||
              Boolean(progData.ocrMeta) ||
              nextModReason !== book.moderationReason ||
              nextModCategory !== book.moderationCategory)
          ) {
            const patchedBook: TextbookFile = {
              ...book,
              status: nextStatus,
              progress: nextProg,
              errorMessage: progData.errorMessage || progData.error_message || book.errorMessage,
              moderationReason: nextModReason,
              moderationCategory: nextModCategory,
              totalPages: progData.totalPages || book.totalPages,
              chaptersCount: progData.chaptersCount || book.chaptersCount,
              ocrMeta: nextOcrMeta,
              workerStatus: nextWorkerStatus,
              workerProgress: nextWorkerProgress,
              workerStage: progData?.workerStage || progData?.worker_stage || book.workerStage,
              workerCompletedAt: progData?.workerCompletedAt || progData?.worker_completed_at || book.workerCompletedAt,
            };
            patchBookAcrossLists(book.id, patchedBook);
            if (nextStatus === 'awaiting_ocr_confirm' && !seenOcrConfirmIdsRef.current.has(book.id)) {
              seenOcrConfirmIdsRef.current.add(book.id);
              setOcrConfirmBook(patchedBook);
            }
            if (nextStatus === 'awaiting_lineage_confirm' && (progData.similarMeta || patchedBook.similarMeta) && !seenSimilarConfirmIdsRef.current.has(book.id)) {
              seenSimilarConfirmIdsRef.current.add(book.id);
              openSimilarConfirmModal(book.id, patchedBook.name, progData.similarMeta || patchedBook.similarMeta, patchedBook);
            }
            if (nextStatus === 'ready' && !seenParseWarnIdsRef.current.has(book.id) && (patchedBook.ocrMeta?.parseWarnings?.length || (patchedBook.ocrMeta?.unsupportedMathTypeCount || 0) > 0)) {
              seenParseWarnIdsRef.current.add(book.id);
              onShowToastRef.current(
                'warning',
                'Lưu ý công thức khi đọc Word',
                patchedBook.ocrMeta?.parseWarnings?.[0] ||
                  `Tệp "${patchedBook.name}" có ${patchedBook.ocrMeta?.unsupportedMathTypeCount} công thức MathType cũ (.wmf/.emf) không thể tự dịch sang chữ.`
              );
            }
          }
        } catch {}
      }
      if (!cancelled && anyFinished) {
        void fetchDocuments(true);
        void fetchUploadGuardStatus();
      }
      if (!cancelled) {
        timerId = setTimeout(() => {
          void runPoll();
        }, getPollDelayMs(pendingPollCountRef.current));
      }
    };

    timerId = setTimeout(() => {
      void runPoll();
    }, 4000);
    return () => {
      cancelled = true;
      if (timerId) clearTimeout(timerId);
    };
  }, [hasPendingDocs, fetchDocuments, fetchUploadGuardStatus, patchBookAcrossLists, openSimilarConfirmModal, setOcrConfirmBook, seenOcrConfirmIdsRef, seenSimilarConfirmIdsRef]);

  useEffect(() => {
    const onTextbookSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail || {};
      if (detail.deletedDocId) {
        const deletedId = String(detail.deletedDocId);
        clearAiGenDocsCache(currentUser?.id);
        setTextbooks((prev) => prev.filter((b) => b.id !== deletedId));
        setLibraryTextbooks((prev) => prev.filter((b) => b.id !== deletedId));
        return;
      }
      if (detail.updatedDoc?.id) {
        const raw = detail.updatedDoc;
        const docId = String(raw.id);
        const patchBook = (existing: TextbookFile): TextbookFile => normalizeTextbook({ ...existing, ...raw });
        setTextbooks((prev) => prev.map((b) => (b.id === docId ? patchBook(b) : b)));
        setLibraryTextbooks((prev) => {
          const exists = prev.some((b) => b.id === docId);
          if (exists) {
            if (raw.isShared === false) return prev.filter((b) => b.id !== docId);
            return prev.map((b) => (b.id === docId ? patchBook(b) : b));
          }
          if (raw.isShared === true && raw.name) return [normalizeTextbook(raw), ...prev];
          return prev;
        });
        return;
      }
      void fetchDocuments(true);
    };
    const onOpenDocPreview = async (e: Event) => {
      const detail = (e as CustomEvent)?.detail || {};
      const docId = String(detail.documentId || '').trim();
      const docName = String(detail.documentName || '').trim().toLowerCase();
      const rawPage = Number(detail.pageNumber);
      const validPage = Number.isFinite(rawPage) && rawPage > 0 ? Math.floor(rawPage) : undefined;
      const findMatch = () =>
        [...textbooksRef.current, ...libraryTextbooksRef.current].find(
          (d) => (docId && d.id === docId) || (docName && String(d.name || '').toLowerCase().includes(docName))
        );
      let matched = findMatch();
      if (!matched && fetchDocumentsPromiseRef.current) {
        await fetchDocumentsPromiseRef.current.catch(() => {});
        matched = findMatch();
      }
      if (!matched && docId) {
        try {
          const detailRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}`);
          if (detailRes.ok) matched = normalizeTextbook(await detailRes.json());
        } catch {}
      }
      if (matched) viewOriginalRef.current(matched, validPage);
    };
    const onOpenDocPreviewSync = (e: Event) => {
      void onOpenDocPreview(e);
    };
    window.addEventListener('quanta:textbook-sync', onTextbookSync);
    window.addEventListener('quanta:open-doc-preview', onOpenDocPreviewSync);
    return () => {
      window.removeEventListener('quanta:textbook-sync', onTextbookSync);
      window.removeEventListener('quanta:open-doc-preview', onOpenDocPreviewSync);
    };
  }, [fetchDocuments, currentUser?.id]);

  return {
    textbooks,
    setTextbooks,
    libraryTextbooks,
    textbooksRef,
    libraryTextbooksRef,
    isLoadingDocuments,
    uploadGuardStatus,
    fetchDocuments,
    fetchUploadGuardStatus,
    patchBookAcrossLists,
    pendingPollCountRef,
    seenParseWarnIdsRef,
  };
}
