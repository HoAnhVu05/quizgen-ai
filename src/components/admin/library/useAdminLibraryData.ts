import { useState, useEffect, useCallback, useRef } from 'react';
import { TextbookFile } from '../../../types';
import apiClient, { resolveApiUrl } from '../../../services/apiClient';
import { ChunkReaderItem } from '../../textbook/InspectChunksModal';
import { parseDocumentChunksPayload } from '../../textbook/WorkerStatusBadge';
import { normalizeVietnameseLegacyFont } from '../../../utils/vietnameseFontUtils';

export interface BatchProgressItem {
  id: string;
  name: string;
  status: 'pending' | 'running' | 'success' | 'error' | 'cancelled' | 'skipped';
  progress: number;
  stage: string;
  chunksCount?: number;
  error?: string;
}

export interface BatchReprocessStatus {
  status: 'idle' | 'running' | 'completed' | 'cancelled' | 'interrupted';
  mode?: 'font' | 'rag' | 'unified';
  scope?: 'corrupted' | 'all';
  running: boolean;
  scanned: number;
  total: number;
  processed: number;
  repairedCount: number;
  failedCount: number;
  overallPercent: number;
  currentDocId: string | null;
  currentDocName: string | null;
  currentDocProgress: number;
  currentDocStage: string;
  items?: BatchProgressItem[];
}

export function useAdminLibraryData(
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void
) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [documents, setDocuments] = useState<TextbookFile[]>([]);
  const [loading, setLoading] = useState(false);

  const [batchStatus, setBatchStatus] = useState<BatchReprocessStatus | null>(null);
  const [isStartingBatch, setIsStartingBatch] = useState(false);
  const [isCancellingBatch, setIsCancellingBatch] = useState(false);
  const [showBatchBanner, setShowBatchBanner] = useState(false);
  const wasRunningRef = useRef(false);

  const [previewDoc, setPreviewDoc] = useState<TextbookFile | null>(null);
  const previewDocRef = useRef<TextbookFile | null>(null);
  previewDocRef.current = previewDoc;
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [inspectingChunkItems, setInspectingChunkItems] = useState<ChunkReaderItem[]>([]);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);
  const [reprocessingDocId, setReprocessingDocId] = useState<string | null>(null);
  const [reprocessProgress, setReprocessProgress] = useState<number>(0);
  const isMountedRef = useRef(true);
  const singlePollTokenRef = useRef(0);
  const [originalPreviewFile, setOriginalPreviewFile] = useState<{
    url: string;
    name: string;
    size?: string;
    type: string;
  } | null>(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      singlePollTokenRef.current += 1;
    };
  }, []);

  useEffect(() => {
    const validIds = new Set(
      documents.filter((d) => d.status !== 'quarantined' && d.status !== 'rejected_final').map((d) => d.id)
    );
    setSelectedIds((prev) => {
      const next = prev.filter((id) => validIds.has(id));
      return next.length === prev.length ? prev : next;
    });
  }, [documents]);

  useEffect(() => {
    setPreviewDoc((curr) => {
      if (!curr) return null;
      const latest = documents.find((d) => d.id === curr.id);
      if (!latest) return curr;
      if (
        latest.status === curr.status &&
        latest.progress === curr.progress &&
        latest.totalPages === curr.totalPages &&
        latest.chaptersCount === curr.chaptersCount &&
        latest.errorMessage === curr.errorMessage &&
        latest.workerStatus === curr.workerStatus &&
        latest.workerProgress === curr.workerProgress
      ) {
        return curr;
      }
      return {
        ...curr,
        status: latest.status,
        progress: latest.progress,
        totalPages: latest.totalPages,
        chaptersCount: latest.chaptersCount,
        errorMessage: latest.errorMessage,
        workerStatus: latest.workerStatus,
        workerProgress: latest.workerProgress,
        workerCompletedAt: latest.workerCompletedAt,
      };
    });
  }, [documents]);

  const handleViewOriginalDocument = (doc: TextbookFile) => {
    if (!doc?.id) return;
    const docName = normalizeVietnameseLegacyFont(doc.name || 'Tai_lieu_giao_trinh.pdf');
    const lower = docName.toLowerCase();
    const isWord = lower.endsWith('.docx') || lower.endsWith('.doc');
    const isPdf = lower.endsWith('.pdf');
    const docUrl = resolveApiUrl(`/api/v1/documents/${doc.id}/download?inline=true`);
    setOriginalPreviewFile({
      url: docUrl,
      name: docName,
      size: doc.size || (doc.totalPages ? `${doc.totalPages} trang` : undefined),
      type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
    });
  };

  const handleOpenPreview = useCallback(async (doc: TextbookFile) => {
    setPreviewDoc(doc);
    setIsFetchingChunks(true);
    setInspectingChunkItems([]);
    try {
      const res = await apiClient.get<any>(`/documents/${doc.id}/chunks?limit=200`);
      const parsed = parseDocumentChunksPayload(res);
      setInspectingChunkItems(parsed.items);
      setInspectingChunks(parsed.items.map((it) => it.text));
      if (Object.keys(parsed.patchedMeta).length > 0) {
        setPreviewDoc((prev) => (prev && prev.id === doc.id ? { ...prev, ...parsed.patchedMeta } : prev));
      }
    } catch {
      setInspectingChunkItems([]);
      setInspectingChunks([]);
      onShowToast?.('warning', 'Chưa tải được trích đoạn RAG', 'Chưa có trích đoạn văn bản cho tài liệu này hoặc hệ thống đang xử lý.');
    } finally {
      setIsFetchingChunks(false);
    }
  }, [onShowToast]);

  const fetchAllDocs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<TextbookFile[]>('/documents?scope=all');
      setDocuments(Array.isArray(res) ? res : []);
    } catch (e) {
      console.error('[AdminLibraryTab] Lỗi tải tài liệu:', e);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchBatchStatus = useCallback(async (): Promise<BatchReprocessStatus | null> => {
    try {
      const data = await apiClient.get<BatchReprocessStatus>('/documents/reprocess-corrupted/status');
      if (data && data.status) {
        setBatchStatus(data);
        if (data.running) {
          setShowBatchBanner(true);
          wasRunningRef.current = true;
        } else if (wasRunningRef.current && data.status !== 'idle') {
          wasRunningRef.current = false;
          setShowBatchBanner(true);
          void fetchAllDocs();
          if (previewDocRef.current) void handleOpenPreview(previewDocRef.current);
          if (data.status === 'cancelled') {
            onShowToast?.('warning', 'Đã dừng Xử lý lại & Đồng bộ RAG', `Đã hoàn tất ${data.repairedCount}/${data.total} giáo trình trước khi dừng.`);
          } else if (data.status === 'interrupted') {
            onShowToast?.('warning', 'Tiến trình bị gián đoạn khi máy chủ khởi động lại', 'Hệ thống đã tự động mở khóa — bấm Xử lý lại & Đồng bộ RAG để chạy lại.');
          } else {
            onShowToast?.(
              data.failedCount > 0 && data.repairedCount === 0 ? 'error' : data.repairedCount > 0 ? 'success' : 'info',
              'Hoàn tất Xử lý lại & Đồng bộ RAG',
              `Đã rà soát ${data.scanned} giáo trình: thành công ${data.repairedCount}/${data.total}, lỗi ${data.failedCount}.`
            );
          }
        } else if (data.status === 'interrupted') {
          setShowBatchBanner(true);
        }
        return data;
      }
    } catch {
      // Im lặng nếu endpoint đang khởi tạo
    }
    return null;
  }, [fetchAllDocs, handleOpenPreview, onShowToast]);

  useEffect(() => {
    void fetchAllDocs();
    void fetchBatchStatus();
  }, [fetchAllDocs, fetchBatchStatus]);

  useEffect(() => {
    if (!batchStatus?.running) return;
    const timer = window.setInterval(() => void fetchBatchStatus(), 1500);
    return () => window.clearInterval(timer);
  }, [batchStatus?.running, fetchBatchStatus]);

  const activeDocIdsKey = documents
    .filter((d) => d.status === 'screening' || d.status === 'uploading' || d.status === 'extracting' || d.status === 'embedding')
    .map((d) => d.id)
    .sort((a, b) => a.localeCompare(b))
    .join(',');

  useEffect(() => {
    if (!activeDocIdsKey) return;
    const activeIds = activeDocIdsKey.split(',').filter(Boolean);
    const stopSet = new Set(['ready', 'error', 'cancelled', 'quarantined', 'rejected_final', 'awaiting_ocr_confirm']);
    const timer = window.setInterval(() => {
      void (async () => {
        let anyDone = false;
        for (const docId of activeIds) {
          try {
            const prog = await apiClient.get<any>(`/documents/${docId}/progress`);
            const nextStatus = prog?.status;
            const nextProgress = Number(prog?.progress ?? 0);
            if (nextStatus && stopSet.has(nextStatus)) {
              anyDone = true;
              if (nextStatus === 'ready' && previewDocRef.current?.id === docId) {
                void handleOpenPreview({
                  ...previewDocRef.current,
                  status: 'ready',
                  progress: 100,
                  totalPages: Number(prog?.totalPages ?? previewDocRef.current.totalPages ?? 0),
                  chaptersCount: Number(prog?.chaptersCount ?? previewDocRef.current.chaptersCount ?? 0),
                });
              }
            }
            if (previewDocRef.current?.id === docId && Number.isFinite(nextProgress)) setReprocessProgress(nextProgress);
            setDocuments((prev) =>
              prev.map((item) =>
                item.id === docId
                  ? {
                      ...item,
                      status: nextStatus || item.status,
                      progress: Number.isFinite(nextProgress) ? nextProgress : item.progress,
                      totalPages: Number(prog?.totalPages ?? item.totalPages ?? 0),
                      chaptersCount: Number(prog?.chaptersCount ?? item.chaptersCount ?? 0),
                      errorMessage: prog?.errorMessage || prog?.error_message || item.errorMessage,
                    }
                  : item
              )
            );
          } catch {
            // Bỏ qua lỗi poll tạm thời
          }
        }
        if (anyDone) void fetchAllDocs();
      })();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeDocIdsKey, fetchAllDocs, handleOpenPreview]);

  const handleCancelBatchReprocess = async () => {
    if (isCancellingBatch || !batchStatus?.running) return;
    setIsCancellingBatch(true);
    try {
      const res = await apiClient.post<BatchReprocessStatus>('/documents/reprocess-corrupted/cancel', {});
      setBatchStatus(res);
      wasRunningRef.current = false;
      void fetchAllDocs();
      onShowToast?.('warning', 'Đã dừng Xử lý lại & Đồng bộ RAG', 'Tác vụ hàng loạt đã được dừng an toàn. Bạn có thể chạy lại bất cứ lúc nào.');
    } catch (err: any) {
      onShowToast?.('error', 'Không thể dừng tác vụ', err?.message || 'Vui lòng thử lại.');
    } finally {
      setIsCancellingBatch(false);
    }
  };

  const handleStartBatchReprocess = async () => {
    if (isStartingBatch || batchStatus?.running) return;
    setIsStartingBatch(true);
    setShowBatchBanner(true);
    try {
      const started = await apiClient.post<BatchReprocessStatus>('/documents/admin/batch-reprocess', {
        mode: 'unified',
        doc_ids: selectedIds.length > 0 ? selectedIds : undefined,
      });
      setBatchStatus(started);
      if (started?.running) {
        wasRunningRef.current = true;
      } else if (started?.status === 'completed') {
        wasRunningRef.current = false;
        onShowToast?.('info', 'Không có giáo trình nào cần xử lý lại', `Đã rà soát ${started.scanned} tài liệu trong kho, toàn bộ đều đạt chuẩn tiếng Việt & đã lập chỉ mục RAG.`);
      }
    } catch (err: any) {
      setShowBatchBanner(false);
      onShowToast?.('error', 'Không thể khởi chạy tác vụ', err?.message || 'Vui lòng thử lại sau.');
    } finally {
      setIsStartingBatch(false);
    }
  };

  const handleReprocessSingleDoc = async (doc: TextbookFile) => {
    if (doc.status === 'quarantined' || doc.status === 'rejected_final') return;
    const pollToken = ++singlePollTokenRef.current;
    const isPriority = Boolean(batchStatus?.running);
    setReprocessingDocId(doc.id);
    setReprocessProgress(15);
    try {
      const query = `mode=unified&force_reparse=true&background=true${isPriority ? '&priority=true' : ''}`;
      const reprocessRes = await apiClient.post<any>(`/documents/${doc.id}/reprocess?${query}`, {});
      if (!isMountedRef.current || singlePollTokenRef.current !== pollToken) return;
      if (reprocessRes?.status === 'skipped') {
        onShowToast?.('info', 'Đã bỏ qua xử lý lại', reprocessRes?.message || `"${doc.name}" đang được xử lý hoặc chưa cần chạy lại.`);
        void fetchAllDocs();
        return;
      }
      setDocuments((prev) => prev.map((d) => (d.id === doc.id ? { ...d, status: 'extracting', progress: 15, errorMessage: undefined } : d)));
      onShowToast?.(
        'info',
        isPriority ? 'Ưu tiên Xử lý lại & Đồng bộ RAG ngay' : 'Đang Xử lý lại & Đồng bộ RAG',
        `Server đang sửa text/font & lập chỉ mục RAG cho "${doc.name}" (ảnh/công thức scan sẽ tự động chuyển Worker GPU/CPU).`
      );
      const stopStatuses = new Set(['ready', 'error', 'cancelled', 'quarantined', 'rejected_final', 'awaiting_ocr_confirm']);
      for (let i = 0; i < 400; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        if (!isMountedRef.current || singlePollTokenRef.current !== pollToken) return;
        try {
          const prog = await apiClient.get<any>(`/documents/${doc.id}/progress`);
          if (!isMountedRef.current || singlePollTokenRef.current !== pollToken) return;
          const st = String(prog?.status || '');
          const pct = Number(prog?.progress ?? 0);
          if (Number.isFinite(pct) && pct > 0) setReprocessProgress(pct);
          if (stopStatuses.has(st)) {
            if (st === 'ready') {
              onShowToast?.('success', 'Hoàn tất Xử lý lại & Đồng bộ RAG', `Đã cập nhật xong "${doc.name}".`);
              if (previewDocRef.current?.id === doc.id) {
                await handleOpenPreview({
                  ...doc, status: 'ready', progress: 100,
                  totalPages: Number(prog?.totalPages ?? doc.totalPages ?? 0),
                  chaptersCount: Number(prog?.chaptersCount ?? doc.chaptersCount ?? 0),
                });
              }
            } else if (st === 'cancelled') {
              onShowToast?.('warning', 'Đã hủy xử lý', `Tác vụ xử lý lại "${doc.name}" đã bị hủy.`);
            } else if (st === 'quarantined' || st === 'rejected_final') {
              onShowToast?.('warning', 'Tài liệu bị đưa vào cách ly', `"${doc.name}" đang ở trạng thái kiểm duyệt.`);
            } else if (st === 'awaiting_ocr_confirm') {
              onShowToast?.('info', 'Chờ xác nhận OCR', `"${doc.name}" đang chờ xác nhận trang scan.`);
            } else {
              onShowToast?.('error', 'Lỗi xử lý lại RAG', prog?.errorMessage || 'Không thể xử lý tài liệu.');
            }
            void fetchAllDocs();
            return;
          }
        } catch {
          // Tiếp tục chờ nếu mạng tạm chập chờn
        }
      }
      if (isMountedRef.current && singlePollTokenRef.current === pollToken) void fetchAllDocs();
    } catch (err: any) {
      if (isMountedRef.current) onShowToast?.('error', 'Không thể xử lý lại giáo trình', err?.message || 'Vui lòng thử lại sau.');
    } finally {
      if (isMountedRef.current && singlePollTokenRef.current === pollToken) {
        setReprocessingDocId(null);
        setReprocessProgress(0);
      }
    }
  };

  return {
    selectedIds, setSelectedIds, documents, setDocuments, loading,
    batchStatus, isStartingBatch, isCancellingBatch, showBatchBanner, setShowBatchBanner,
    previewDoc, setPreviewDoc, inspectingChunks, inspectingChunkItems, isFetchingChunks,
    reprocessingDocId, reprocessProgress, originalPreviewFile, setOriginalPreviewFile,
    handleViewOriginalDocument, handleOpenPreview, fetchAllDocs,
    handleCancelBatchReprocess, handleStartBatchReprocess, handleReprocessSingleDoc,
  };
}
