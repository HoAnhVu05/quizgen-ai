import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  BookOpen,
  Download,
  Edit3,
  Eye,
  FileText,
  Filter,
  Globe,
  Lock,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
  ArrowLeft,
  Wrench,
  Loader2,
  ShieldCheck,
  CheckCircle2,
  Cpu,
  AlertCircle,
  Clock,
  Sliders,
  Square,
} from 'lucide-react';
import { TextbookFile } from '../../types';
import apiClient, { resolveApiUrl } from '../../services/apiClient';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { InspectChunksModal, ChunkReaderItem } from '../textbook/InspectChunksModal';
import { parseDocumentChunksPayload, WorkerStatusBadge } from '../textbook/WorkerStatusBadge';
import { DocumentPreviewModal } from '../DocumentPreviewModal';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  countOcrFilterBuckets,
  isEligibleForBatchReprocess,
  matchesOcrPipelineFilter,
  OcrPipelineFilter,
} from '../../utils/adminLibraryFilters';
import { normalizeValidUniversity } from '../textbook/universityUtils';
import { DonutChartCard, LollipopChartCard } from './AdminMiniCharts';
import { AdminModerationPanel } from './AdminModerationPanel';
import { AdminQuarantineTab } from './AdminQuarantineTab';
import { AdminUploadPolicyPanel } from './AdminUploadPolicyPanel';
import { AdminPaginationBar } from './AdminPaginationBar';

interface BatchProgressItem {
  id: string;
  name: string;
  status: 'pending' | 'running' | 'success' | 'error' | 'cancelled' | 'skipped';
  progress: number;
  stage: string;
  chunksCount?: number;
  error?: string;
}

interface BatchReprocessStatus {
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

export interface AdminLibraryTabProps {
  isLoading?: boolean;
  actorEmail?: string;
  subViewOverride?: 'library' | 'moderation' | 'quarantine' | 'policy';
  onSubViewChange?: (view: 'library' | 'moderation' | 'quarantine' | 'policy') => void;
  hideViewTabs?: boolean;
  onBackToExams?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onQuarantinePendingCountChange?: (count: number) => void;
  onOpenPaymentsPlans?: () => void;
}

export const AdminLibraryTab: React.FC<AdminLibraryTabProps> = ({
  actorEmail,
  subViewOverride,
  onSubViewChange,
  hideViewTabs = false,
  onBackToExams,
  onShowToast,
  onQuarantinePendingCountChange,
  onOpenPaymentsPlans,
}) => {
  const [internalSubView, setInternalSubView] = useState<'library' | 'moderation' | 'quarantine' | 'policy'>(subViewOverride || 'library');
  const subView = subViewOverride || internalSubView;
  const setSubView = (next: 'library' | 'moderation' | 'quarantine' | 'policy') => {
    setInternalSubView(next);
    onSubViewChange?.(next);
  };
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [documents, setDocuments] = useState<TextbookFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'shared' | 'private'>('all');
  const [majorFilter, setMajorFilter] = useState<string>('all');
  const [universityFilter, setUniversityFilter] = useState<string>('all');
  const [facultyFilter, setFacultyFilter] = useState<string>('all');
  const [ocrFilter, setOcrFilter] = useState<OcrPipelineFilter>('all');
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => {
    setCurrentPage(1);
  }, [search, scopeFilter, majorFilter, universityFilter, facultyFilter, ocrFilter]);

  // Batch Font Healing + RAG Re-index progress state
  const [batchStatus, setBatchStatus] = useState<BatchReprocessStatus | null>(null);
  const [isStartingBatch, setIsStartingBatch] = useState(false);
  const [isCancellingBatch, setIsCancellingBatch] = useState(false);
  const [showBatchBanner, setShowBatchBanner] = useState(false);
  const wasRunningRef = useRef(false);

  // Preview & Chunks state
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
      documents
        .filter((d) => d.status !== 'quarantined' && d.status !== 'rejected_final')
        .map((d) => d.id)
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

  const handleOpenPreview = async (doc: TextbookFile) => {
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
      onShowToast?.(
        'warning',
        'Chưa tải được trích đoạn RAG',
        'Chưa có trích đoạn văn bản cho tài liệu này hoặc hệ thống đang xử lý.'
      );
    } finally {
      setIsFetchingChunks(false);
    }
  };

  // Edit Metadata state
  const [editingDoc, setEditingDoc] = useState<TextbookFile | null>(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState<TextbookFile | null>(null);
  const [editName, setEditName] = useState('');
  const [editAuthor, setEditAuthor] = useState('');
  const [editSubject, setEditSubject] = useState('');
  const [editMajor, setEditMajor] = useState('');
  const [editFaculty, setEditFaculty] = useState('');
  const [editUniversity, setEditUniversity] = useState('');
  const [editIsShared, setEditIsShared] = useState(false);
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);

  // Delete state
  const [deletingId, setDeletingId] = useState<string | null>(null);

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
          if (previewDocRef.current) {
            void handleOpenPreview(previewDocRef.current);
          }
          if (data.status === 'cancelled') {
            onShowToast?.(
              'warning',
              'Đã dừng Xử lý lại & Đồng bộ RAG',
              `Đã hoàn tất ${data.repairedCount}/${data.total} giáo trình trước khi dừng.`
            );
          } else if (data.status === 'interrupted') {
            onShowToast?.(
              'warning',
              'Tiến trình bị gián đoạn khi máy chủ khởi động lại',
              'Hệ thống đã tự động mở khóa — bấm Xử lý lại & Đồng bộ RAG để chạy lại.'
            );
          } else {
            onShowToast?.(
              data.failedCount > 0 && data.repairedCount === 0
                ? 'error'
                : data.repairedCount > 0
                ? 'success'
                : 'info',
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
  }, [fetchAllDocs, onShowToast]);

  useEffect(() => {
    void fetchAllDocs();
    void fetchBatchStatus();
  }, [fetchAllDocs, fetchBatchStatus]);

  useEffect(() => {
    if (!batchStatus?.running) return;
    const timer = window.setInterval(() => {
      void fetchBatchStatus();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [batchStatus?.running, fetchBatchStatus]);

  const activeDocIdsKey = documents
    .filter(
      (d) =>
        d.status === 'screening' ||
        d.status === 'uploading' ||
        d.status === 'extracting' ||
        d.status === 'embedding'
    )
    .map((d) => d.id)
    .sort((a, b) => a.localeCompare(b))
    .join(',');

  useEffect(() => {
    if (!activeDocIdsKey) return;
    const activeIds = activeDocIdsKey.split(',').filter(Boolean);
    const terminalOrPausedStatuses = new Set([
      'ready',
      'error',
      'cancelled',
      'quarantined',
      'rejected_final',
      'awaiting_ocr_confirm',
    ]);
    const timer = window.setInterval(() => {
      void (async () => {
        let anyDone = false;
        for (const docId of activeIds) {
          try {
            const prog = await apiClient.get<any>(`/documents/${docId}/progress`);
            const nextStatus = prog?.status;
            const nextProgress = Number(prog?.progress ?? 0);
            if (nextStatus && terminalOrPausedStatuses.has(nextStatus)) {
              anyDone = true;
              if (nextStatus === 'ready' && previewDocRef.current?.id === docId) {
                const updatedTarget: TextbookFile = {
                  ...previewDocRef.current,
                  status: 'ready',
                  progress: 100,
                  totalPages: Number(prog?.totalPages ?? previewDocRef.current.totalPages ?? 0),
                  chaptersCount: Number(prog?.chaptersCount ?? previewDocRef.current.chaptersCount ?? 0),
                };
                void handleOpenPreview(updatedTarget);
              }
            }
            if (previewDocRef.current?.id === docId && Number.isFinite(nextProgress)) {
              setReprocessProgress(nextProgress);
            }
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
        if (anyDone) {
          void fetchAllDocs();
        }
      })();
    }, 1500);
    return () => window.clearInterval(timer);
  }, [activeDocIdsKey, fetchAllDocs]);

  const handleCancelBatchReprocess = async () => {
    if (isCancellingBatch || !batchStatus?.running) return;
    setIsCancellingBatch(true);
    try {
      const res = await apiClient.post<BatchReprocessStatus>('/documents/reprocess-corrupted/cancel', {});
      setBatchStatus(res);
      wasRunningRef.current = false;
      void fetchAllDocs();
      onShowToast?.(
        'warning',
        'Đã dừng Xử lý lại & Đồng bộ RAG',
        'Tác vụ hàng loạt đã được dừng an toàn. Bạn có thể chạy lại bất cứ lúc nào.'
      );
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
      const payload = {
        mode: 'unified',
        doc_ids: selectedIds.length > 0 ? selectedIds : undefined,
      };
      const started = await apiClient.post<BatchReprocessStatus>('/documents/admin/batch-reprocess', payload);
      setBatchStatus(started);
      if (started?.running) {
        wasRunningRef.current = true;
      } else if (started?.status === 'completed') {
        wasRunningRef.current = false;
        onShowToast?.(
          'info',
          'Không có giáo trình nào cần xử lý lại',
          `Đã rà soát ${started.scanned} tài liệu trong kho, toàn bộ đều đạt chuẩn tiếng Việt & đã lập chỉ mục RAG.`
        );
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
        onShowToast?.(
          'info',
          'Đã bỏ qua xử lý lại',
          reprocessRes?.message || `"${doc.name}" đang được xử lý hoặc chưa cần chạy lại.`
        );
        void fetchAllDocs();
        return;
      }
      setDocuments((prev) =>
        prev.map((d) =>
          d.id === doc.id ? { ...d, status: 'extracting', progress: 15, errorMessage: undefined } : d
        )
      );
      onShowToast?.(
        'info',
        isPriority ? 'Ưu tiên Xử lý lại & Đồng bộ RAG ngay' : 'Đang Xử lý lại & Đồng bộ RAG',
        `Server đang sửa text/font & lập chỉ mục RAG cho "${doc.name}" (ảnh/công thức scan sẽ tự động chuyển Worker GPU/CPU).`
      );
      const stopStatuses = new Set([
        'ready',
        'error',
        'cancelled',
        'quarantined',
        'rejected_final',
        'awaiting_ocr_confirm',
      ]);
      for (let i = 0; i < 400; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        if (!isMountedRef.current || singlePollTokenRef.current !== pollToken) return;
        try {
          const prog = await apiClient.get<any>(`/documents/${doc.id}/progress`);
          if (!isMountedRef.current || singlePollTokenRef.current !== pollToken) return;
          const st = String(prog?.status || '');
          const pct = Number(prog?.progress ?? 0);
          if (Number.isFinite(pct) && pct > 0) {
            setReprocessProgress(pct);
          }
          if (stopStatuses.has(st)) {
            if (st === 'ready') {
              onShowToast?.('success', 'Hoàn tất Xử lý lại & Đồng bộ RAG', `Đã cập nhật xong "${doc.name}".`);
              const refreshedDoc: TextbookFile = {
                ...doc,
                status: 'ready',
                progress: 100,
                totalPages: Number(prog?.totalPages ?? doc.totalPages ?? 0),
                chaptersCount: Number(prog?.chaptersCount ?? doc.chaptersCount ?? 0),
              };
              if (previewDocRef.current?.id === doc.id) {
                await handleOpenPreview(refreshedDoc);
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
      if (isMountedRef.current && singlePollTokenRef.current === pollToken) {
        void fetchAllDocs();
      }
    } catch (err: any) {
      if (isMountedRef.current) {
        onShowToast?.('error', 'Không thể xử lý lại giáo trình', err?.message || 'Vui lòng thử lại sau.');
      }
    } finally {
      if (isMountedRef.current && singlePollTokenRef.current === pollToken) {
        setReprocessingDocId(null);
        setReprocessProgress(0);
      }
    }
  };

  const handleOpenEdit = (doc: TextbookFile) => {
    setEditingDoc(doc);
    setEditName(doc.name);
    setEditAuthor(doc.authorName || 'Giảng viên UTH');
    setEditSubject(doc.subject || '');
    setEditMajor(doc.major || '');
    setEditFaculty(doc.faculty || '');
    setEditUniversity(doc.university || '');
    setEditIsShared(Boolean(doc.isShared));
  };

  const handleAnalyzeMetadata = async (doc: TextbookFile) => {
    setAnalyzingId(doc.id);
    try {
      const res = await apiClient.post<any>(`/documents/${doc.id}/analyze-metadata`, {});
      const updated = res?.document;
      if (updated) {
        setDocuments((prev) =>
          prev.map((d) =>
            d.id === doc.id
              ? {
                  ...d,
                  authorName: updated.authorName || d.authorName,
                  subject: updated.subject || '',
                  major: updated.major || '',
                  faculty: updated.faculty || '',
                  university: updated.university || '',
                  academicLevel: updated.academicLevel || '',
                }
              : d
          )
        );
      }
      onShowToast?.('success', 'AI đã phân loại giáo trình', `Đã gắn nhãn Ngành/Khoa/Trường cho "${doc.name}".`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi AI phân loại', err?.message || 'Không thể phân tích giáo trình.');
    } finally {
      setAnalyzingId(null);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDoc) return;
    setIsSavingEdit(true);
    try {
      await apiClient.patch(`/documents/${editingDoc.id}`, {
        name: editName.trim(),
        author_name: editAuthor.trim(),
        subject: editSubject.trim(),
        major: editMajor.trim(),
        faculty: editFaculty.trim(),
        university: editUniversity.trim(),
        is_shared: editIsShared,
        sharing_scope: editIsShared ? 'department' : 'private',
      });
      setDocuments((prev) =>
        prev.map((d) =>
          d.id === editingDoc.id
            ? {
                ...d,
                name: editName.trim(),
                authorName: editAuthor.trim(),
                subject: editSubject.trim(),
                major: editMajor.trim(),
                faculty: editFaculty.trim(),
                university: editUniversity.trim(),
                isShared: editIsShared,
                sharingScope: editIsShared ? 'department' : 'private',
              }
            : d
        )
      );
      setEditingDoc(null);
      onShowToast?.('success', 'Đã cập nhật giáo trình', `Đã lưu thay đổi cho "${editName.trim()}".`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật giáo trình', err?.message || 'Không thể lưu thông tin.');
    } finally {
      setIsSavingEdit(false);
    }
  };

  const handleDelete = async (doc: TextbookFile) => {
    setDeletingId(doc.id);
    try {
      await apiClient.delete(`/documents/${doc.id}`);
      setSelectedIds((prev) => prev.filter((id) => id !== doc.id));
      setConfirmDeleteDoc(null);
      await fetchAllDocs();
      onShowToast?.('success', 'Đã xóa giáo trình', `Đã xóa "${doc.name}" cùng dữ liệu RAG liên quan.`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi khi xóa tài liệu', err?.message || 'Máy chủ không thể xóa giáo trình này.');
    } finally {
      setDeletingId(null);
    }
  };

  const distinctMajors = Array.from(
    new Set(documents.map((d) => (d.major || '').trim()).filter(Boolean))
  ).sort((a, b) => a.localeCompare(b));
  const distinctFaculties = Array.from(
    new Set(documents.map((d) => (d.faculty || '').trim()).filter(Boolean))
  ).sort((a, b) => a.localeCompare(b));
  const distinctUniversities = Array.from(
    new Set(documents.map((d) => normalizeValidUniversity(d.university)).filter(Boolean))
  ).sort((a, b) => a.localeCompare(b));
  const otherUniversityCount = documents.filter((d) => !normalizeValidUniversity(d.university)).length;

  const filteredDocs = documents.filter((d) => {
    const q = search.trim().toLowerCase();
    const validUni = normalizeValidUniversity(d.university);
    const matchSearch =
      !q ||
      (d.name || '').toLowerCase().includes(q) ||
      (d.authorName || '').toLowerCase().includes(q) ||
      (d.userId || '').toLowerCase().includes(q) ||
      (d.subject || '').toLowerCase().includes(q) ||
      (d.major || '').toLowerCase().includes(q) ||
      (d.faculty || '').toLowerCase().includes(q) ||
      validUni.toLowerCase().includes(q) ||
      (d.academicLevel || '').toLowerCase().includes(q);

    const matchScope =
      scopeFilter === 'all'
        ? true
        : scopeFilter === 'shared'
        ? Boolean(d.isShared)
        : !Boolean(d.isShared);

    const matchMajor = majorFilter === 'all' || (d.major || '').trim() === majorFilter;
    const matchFaculty = facultyFilter === 'all' || (d.faculty || '').trim() === facultyFilter;
    const matchUniversity =
      universityFilter === 'all' ||
      (universityFilter === '__other__' ? !validUni : validUni === universityFilter);
    const matchOcrStatus = matchesOcrPipelineFilter(d, ocrFilter);

    return matchSearch && matchScope && matchMajor && matchFaculty && matchUniversity && matchOcrStatus;
  });

  const ocrBuckets = countOcrFilterBuckets(documents);
  const totalShared = documents.filter((d) => d.isShared).length;
  const totalPrivate = documents.length - totalShared;
  const totalPagedCount = Math.max(1, Math.ceil(filteredDocs.length / pageSize));
  const safePage = Math.min(currentPage, totalPagedCount);
  const pagedDocs = filteredDocs.slice((safePage - 1) * pageSize, safePage * pageSize);
  const selectablePagedIds = pagedDocs
    .filter(isEligibleForBatchReprocess)
    .map((d) => d.id);
  const allPagedSelected =
    selectablePagedIds.length > 0 && selectablePagedIds.every((id) => selectedIds.includes(id));

  const selectableFilteredIds = filteredDocs
    .filter(isEligibleForBatchReprocess)
    .map((d) => d.id);
  const allFilteredSelected =
    selectableFilteredIds.length > 0 && selectableFilteredIds.every((id) => selectedIds.includes(id));

  const toggleIdGroup = (targetIds: string[], allSelected: boolean) => {
    if (allSelected) {
      const targetSet = new Set(targetIds);
      setSelectedIds((prev) => prev.filter((id) => !targetSet.has(id)));
      return;
    }
    setSelectedIds((prev) => Array.from(new Set([...prev, ...targetIds])));
  };

  const toggleSelectAllOnPage = () => toggleIdGroup(selectablePagedIds, allPagedSelected);
  const toggleSelectAllFiltered = () => toggleIdGroup(selectableFilteredIds, allFilteredSelected);

  const toggleSelectRow = (docId: string) => {
    setSelectedIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  return (
    <div className="space-y-5">
      {/* Minimalist Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <BookOpen className="w-4.5 h-4.5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Thư viện giáo trình &amp; RAG
              </h3>
              <span className="text-xs font-semibold text-slate-400">
                • {documents.length} tài liệu
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Quản lý tài liệu học thuật, phạm vi chia sẻ và dữ liệu vector hóa RAG
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
          {!hideViewTabs && (
            <div className="inline-flex bg-slate-100/90 p-0.5 rounded-xl border border-slate-200/70">
              <button
                type="button"
                data-testid="admin-library-view-list-btn"
                onClick={() => setSubView('library')}
                className={`px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  subView === 'library' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                Kho giáo trình &amp; RAG
              </button>
              <button
                type="button"
                data-testid="admin-library-view-moderation-btn"
                onClick={() => setSubView('moderation')}
                className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  subView === 'moderation' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>Duyệt chia sẻ chung</span>
              </button>
              <button
                type="button"
                data-testid="admin-library-view-quarantine-btn"
                onClick={() => setSubView('quarantine')}
                className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  subView === 'quarantine' ? 'bg-white text-rose-700 shadow-2xs' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <AlertCircle className="w-3.5 h-3.5" />
                <span>Kiểm duyệt Rác &amp; Khiếu nại</span>
              </button>
              <button
                type="button"
                data-testid="admin-library-view-policy-btn"
                onClick={() => setSubView('policy')}
                className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  subView === 'policy' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Sliders className="w-3.5 h-3.5" />
                <span>Chính sách Upload &amp; Bảo vệ</span>
              </button>
            </div>
          )}

          <div className="inline-flex items-center gap-1.5 bg-amber-50/70 p-1 rounded-xl border border-amber-200/90">
            <button
              type="button"
              data-testid="admin-library-unified-reprocess-btn"
              disabled={isStartingBatch || Boolean(batchStatus?.running)}
              onClick={() => void handleStartBatchReprocess()}
              title="Server sửa text/font & lập chỉ mục RAG; tài liệu scan hoặc ảnh/công thức phức tạp tự động xếp hàng sang Worker GPU/CPU"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition-colors shadow-2xs cursor-pointer disabled:opacity-60"
            >
              {isStartingBatch || batchStatus?.running ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Wrench className="w-3.5 h-3.5" />
              )}
              <span>
                {batchStatus?.running
                  ? `Đang xử lý (${batchStatus.overallPercent}%)`
                  : selectedIds.length > 0
                  ? `Xử lý lại & Đồng bộ RAG (${selectedIds.length} đã chọn)`
                  : 'Xử lý lại & Đồng bộ RAG (Tất cả)'}
              </span>
            </button>
            {selectedIds.length > 0 && !batchStatus?.running && (
              <button
                type="button"
                data-testid="admin-library-clear-selection-btn"
                onClick={() => setSelectedIds([])}
                title="Bỏ chọn tất cả giáo trình đang đánh dấu"
                className="px-2 py-1 rounded-lg bg-white hover:bg-slate-100 border border-amber-200 text-[11px] font-bold text-slate-600 cursor-pointer"
              >
                Bỏ chọn
              </button>
            )}
          </div>

          {!hideViewTabs && onBackToExams && (
            <button
              type="button"
              data-testid="admin-library-back-exams-btn"
              onClick={onBackToExams}
              title="Quay lại quản lý đề thi"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs rounded-xl border border-slate-200/90 transition-colors shadow-2xs cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Về Đề thi</span>
            </button>
          )}
          <button
            type="button"
            data-testid="admin-library-refresh-btn"
            onClick={() => void fetchAllDocs()}
            disabled={loading}
            title="Làm mới danh sách giáo trình"
            className="w-9 h-9 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-500 hover:text-[#008689] inline-flex items-center justify-center transition-colors shadow-2xs cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-[#008689]' : ''}`} />
          </button>
        </div>
      </div>

      {/* Batch Font Healing + RAG Re-index Live Progress Bar */}
      {showBatchBanner && batchStatus && batchStatus.status !== 'idle' && (
        <div
          className={`rounded-2xl border p-4 shadow-2xs transition-all ${
            batchStatus.running
              ? 'bg-amber-50/70 border-amber-200 text-amber-950'
              : batchStatus.status === 'interrupted' || (batchStatus.failedCount > 0 && batchStatus.repairedCount === 0)
              ? 'bg-rose-50/80 border-rose-200 text-rose-950'
              : batchStatus.status === 'cancelled'
              ? 'bg-slate-50/90 border-slate-200 text-slate-900'
              : 'bg-emerald-50/70 border-emerald-200 text-emerald-950'
          }`}
        >
          <div className="flex items-start justify-between gap-3 mb-2.5">
            <div className="flex items-start gap-2.5">
              {batchStatus.running ? (
                <Loader2 className="w-4 h-4 text-amber-600 animate-spin shrink-0 mt-0.5" />
              ) : batchStatus.status === 'interrupted' || (batchStatus.failedCount > 0 && batchStatus.repairedCount === 0) ? (
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              ) : batchStatus.status === 'cancelled' ? (
                <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              ) : (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              )}
              <div>
                <p className="text-xs font-extrabold">
                  {batchStatus.running
                    ? `Đang Xử lý lại & Đồng bộ RAG (${batchStatus.processed}/${batchStatus.total} giáo trình)`
                    : batchStatus.status === 'interrupted'
                    ? 'Tiến trình bị gián đoạn khi máy chủ khởi động lại — bấm Xử lý lại & Đồng bộ RAG để chạy lại'
                    : batchStatus.status === 'cancelled'
                    ? `Đã dừng Xử lý lại & Đồng bộ RAG (${batchStatus.repairedCount}/${batchStatus.total} giáo trình)`
                    : batchStatus.total === 0
                    ? `Hoàn tất rà soát ${batchStatus.scanned} giáo trình: toàn bộ đều đạt chuẩn`
                    : `Hoàn tất Xử lý lại & Đồng bộ RAG: ${batchStatus.repairedCount}/${batchStatus.total} giáo trình`}
                </p>
                <p className="text-[11px] opacity-85 mt-0.5">
                  {batchStatus.running && batchStatus.currentDocName ? (
                    <>
                      Đang xử lý: <strong>{batchStatus.currentDocName}</strong> ({batchStatus.currentDocProgress}%
                      {batchStatus.currentDocStage ? ` • ${batchStatus.currentDocStage}` : ''})
                    </>
                  ) : (
                    <>
                      Đã kiểm tra {batchStatus.scanned} cuốn trong CSDL • Thành công: {batchStatus.repairedCount} • Lỗi:{' '}
                      {batchStatus.failedCount}
                    </>
                  )}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {batchStatus.running && (
                <button
                  type="button"
                  data-testid="admin-library-batch-cancel-btn"
                  disabled={isCancellingBatch}
                  onClick={() => void handleCancelBatchReprocess()}
                  title="Dừng ngay tiến trình đang chạy và mở khóa hàng đợi"
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-bold transition-colors shadow-2xs cursor-pointer disabled:opacity-60"
                >
                  <Square className="w-3 h-3 fill-current" />
                  <span>{isCancellingBatch ? 'Đang dừng...' : 'Dừng xử lý'}</span>
                </button>
              )}
              <span className="text-xs font-extrabold tabular-nums px-2 py-0.5 rounded-lg bg-white/80 border border-black/10">
                {batchStatus.overallPercent}%
              </span>
              {!batchStatus.running && (
                <button
                  type="button"
                  data-testid="admin-library-batch-close-btn"
                  onClick={() => setShowBatchBanner(false)}
                  title="Đóng thông báo tiến trình"
                  className="p-1 rounded-lg hover:bg-black/5 text-slate-500 cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="w-full h-2.5 rounded-full bg-white/90 border border-black/5 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-300 ${
                batchStatus.running
                  ? 'bg-gradient-to-r from-amber-500 to-orange-500'
                  : batchStatus.status === 'interrupted'
                  ? 'bg-gradient-to-r from-rose-500 to-amber-500'
                  : batchStatus.status === 'cancelled'
                  ? 'bg-gradient-to-r from-slate-400 to-slate-500'
                  : 'bg-gradient-to-r from-emerald-500 to-teal-600'
              }`}
              style={{ width: `${Math.max(4, Math.min(100, batchStatus.overallPercent || 0))}%` }}
            />
          </div>

          {/* Tiến trình con chi tiết cho từng giáo trình trong hàng đợi */}
          {Array.isArray(batchStatus.items) && batchStatus.items.length > 0 && (
            <div className="mt-3 pt-3 border-t border-black/10">
              <div className="flex items-center justify-between text-[10.5px] font-bold mb-2 opacity-80">
                <span>Tiến trình từng giáo trình ({batchStatus.items.length} file)</span>
                <span>
                  Xong {batchStatus.repairedCount} • Lỗi {batchStatus.failedCount} • Chờ{' '}
                  {Math.max(0, batchStatus.items.filter((it) => it.status === 'pending').length)}
                </span>
              </div>
              <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
                {batchStatus.items.map((it) => {
                  const pct = it.status === 'success' ? 100 : it.status === 'running' ? Math.max(6, it.progress || 0) : 0;
                  return (
                    <div
                      key={it.id}
                      className="rounded-xl bg-white/85 border border-black/5 px-3 py-2 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px]">
                        <div className="flex items-center gap-1.5 min-w-0">
                          {it.status === 'running' ? (
                            <Loader2 className="w-3.5 h-3.5 text-amber-600 animate-spin shrink-0" />
                          ) : it.status === 'success' ? (
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                          ) : it.status === 'error' ? (
                            <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                          ) : it.status === 'cancelled' ? (
                            <X className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                          ) : it.status === 'skipped' ? (
                            <CheckCircle2 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                          ) : (
                            <Clock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                          )}
                          <span className="font-bold text-slate-800 truncate" title={it.name}>
                            {it.name}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="text-[10px] text-slate-500 truncate max-w-[180px]" title={it.stage}>
                            {it.stage}
                          </span>
                          <span className="font-mono font-bold text-[10.5px] text-slate-800 tabular-nums w-11 text-right">
                            {it.status === 'pending'
                              ? 'Chờ'
                              : it.status === 'error'
                              ? 'Lỗi'
                              : it.status === 'cancelled'
                              ? 'Đã dừng'
                              : it.status === 'skipped'
                              ? 'Bỏ qua'
                              : `${pct}%`}
                          </span>
                        </div>
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-300 ${
                            it.status === 'success'
                              ? 'bg-emerald-500'
                              : it.status === 'error'
                              ? 'bg-rose-500'
                              : it.status === 'cancelled' || it.status === 'skipped'
                              ? 'bg-slate-400'
                              : it.status === 'running'
                              ? 'bg-amber-500'
                              : 'bg-slate-300'
                          }`}
                          style={{ width: `${it.status === 'error' ? 100 : pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

      {subView === 'moderation' ? (
        <AdminModerationPanel actorEmail={actorEmail} onShowToast={onShowToast} />
      ) : subView === 'quarantine' ? (
        <AdminQuarantineTab
          onShowToast={onShowToast}
          onPendingCountChange={onQuarantinePendingCountChange}
          onApprovedReingest={() => void fetchAllDocs()}
        />
      ) : subView === 'policy' ? (
        <AdminUploadPolicyPanel
          actorEmail={actorEmail}
          onShowToast={onShowToast}
          onOpenPaymentsPlans={onOpenPaymentsPlans}
        />
      ) : (
        <>

      {/* Diverse Real-Data Library Charts (Donut Scope/Status + Lollipop Pages) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-stretch">
        <DonutChartCard
          title="Phân Bổ Phạm Vi Lưu Trữ Giáo Trình"
          subtitle="Số liệu thực tế từ documents.db"
          centerLabel="Giáo trình"
          data={[
            { label: 'Kho Dùng Chung (Public)', value: totalShared, color: '#10b981' },
            { label: 'Kho Riêng Tư (Private)', value: totalPrivate, color: '#008689' },
          ]}
        />
        <LollipopChartCard
          title="Quy Mô Trang Giáo Trình"
          subtitle="Tổng số trang đã phân tích của từng tài liệu"
          data={documents.slice(0, 6).map((d, i) => ({
            id: d.id,
            label: d.name,
            value: d.totalPages || 0,
            color: ['#008689', '#6366f1', '#f59e0b', '#10b981', '#ec4899', '#0ea5e9'][i % 6],
          }))}
          valueFormatter={(v) => `${v} trang`}
        />
      </div>

      {/* Unified Minimalist Documents Card */}
      <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-2xs">
        <div className="px-4 py-3 border-b border-slate-100 flex flex-col gap-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="relative w-full sm:w-80">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                data-testid="admin-library-search-input"
                placeholder="Tìm tên giáo trình, tác giả, ngành, khoa, trường..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full bg-slate-50/80 border border-slate-200/80 rounded-xl pl-9 pr-7 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-colors"
              />
              {search && (
                <button
                  type="button"
                  data-testid="admin-library-search-clear-btn"
                  onClick={() => setSearch('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl self-start sm:self-auto">
              {[
                { id: 'all', label: `Tất cả (${documents.length})` },
                { id: 'shared', label: `Dùng chung (${totalShared})` },
                { id: 'private', label: `Riêng tư (${totalPrivate})` },
              ].map((sc) => (
                <button
                  key={sc.id}
                  type="button"
                  data-testid={`admin-library-scope-${sc.id}-btn`}
                  onClick={() => setScopeFilter(sc.id as any)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap ${
                    scopeFilter === sc.id
                      ? 'bg-white text-slate-900 shadow-2xs'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {sc.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500">
              <Filter className="w-3 h-3 text-[#008689]" /> Lọc AI:
            </span>
            <select
              data-testid="admin-library-major-filter"
              value={majorFilter}
              onChange={(e) => setMajorFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Tất cả Ngành ({distinctMajors.length})</option>
              {distinctMajors.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <select
              data-testid="admin-library-faculty-filter"
              value={facultyFilter}
              onChange={(e) => setFacultyFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Tất cả Khoa ({distinctFaculties.length})</option>
              {distinctFaculties.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
            <select
              data-testid="admin-library-university-filter"
              value={universityFilter}
              onChange={(e) => setUniversityFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Tất cả Trường ({distinctUniversities.length})</option>
              {distinctUniversities.map((u) => (
                <option key={u} value={u}>{u}</option>
              ))}
              {otherUniversityCount > 0 && (
                <option value="__other__">Khác ({otherUniversityCount})</option>
              )}
            </select>
            <select
              data-testid="admin-library-ocr-filter"
              value={ocrFilter}
              onChange={(e) => setOcrFilter(e.target.value as OcrPipelineFilter)}
              className="px-2.5 py-1.5 rounded-xl bg-teal-50/70 border border-teal-200/80 text-[11px] font-semibold text-[#006d70] outline-none focus:border-[#008689]"
              title="Lọc nhanh các giáo trình chưa nâng cấp OCR/LaTeX hoặc đang lỗi RAG để chạy lại hàng loạt"
            >
              <option value="all">Tất cả OCR &amp; RAG ({ocrBuckets.all})</option>
              <option value="not_upgraded">Chưa nâng cấp OCR/LaTeX ({ocrBuckets.not_upgraded})</option>
              <option value="upgraded">Đã nâng cấp OCR/LaTeX ({ocrBuckets.upgraded})</option>
              <option value="worker_active">Đang chờ / chạy Worker ({ocrBuckets.worker_active})</option>
              <option value="rag_error">Lỗi xử lý RAG / Worker ({ocrBuckets.rag_error})</option>
            </select>
            {(majorFilter !== 'all' || facultyFilter !== 'all' || universityFilter !== 'all' || ocrFilter !== 'all') && (
              <button
                type="button"
                data-testid="admin-library-clear-filters-btn"
                onClick={() => {
                  setMajorFilter('all');
                  setFacultyFilter('all');
                  setUniversityFilter('all');
                  setOcrFilter('all');
                }}
                className="px-2 py-1 rounded-lg text-[11px] font-semibold text-rose-600 hover:bg-rose-50 cursor-pointer"
              >
                Xóa lọc
              </button>
            )}
          </div>
        </div>

        <div className="px-4 py-2 bg-slate-50/70 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
          <span>
            Luồng hợp nhất: Server tự động sửa text/font &amp; lập chỉ mục RAG; các phần ảnh/công thức scan phức tạp tự động xếp hàng sang Worker GPU/CPU.
          </span>
          <div className="flex flex-wrap items-center gap-2">
            {selectableFilteredIds.length > 0 && (
              <button
                type="button"
                data-testid="admin-library-select-filtered-btn"
                onClick={toggleSelectAllFiltered}
                title="Chọn hoặc bỏ chọn toàn bộ giáo trình hợp lệ đang hiển thị theo bộ lọc hiện tại"
                className={`px-2.5 py-1 rounded-lg border text-[11px] font-bold transition-colors cursor-pointer ${
                  allFilteredSelected
                    ? 'bg-teal-50 border-teal-300 text-[#008689] hover:bg-teal-100'
                    : 'bg-white border-slate-200 text-slate-700 hover:border-[#008689]/50 hover:text-[#008689]'
                }`}
              >
                {allFilteredSelected
                  ? `Bỏ chọn đang lọc (${selectableFilteredIds.length})`
                  : `Chọn tất cả đang lọc (${selectableFilteredIds.length})`}
              </button>
            )}
            {selectedIds.length > 0 && (
              <span className="font-bold text-[#008689]">
                Đang chọn {selectedIds.length} giáo trình
              </span>
            )}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-700">
            <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
              <tr>
                <th className="py-3 pl-4 pr-2 w-9">
                  <input
                    type="checkbox"
                    data-testid="admin-library-select-all-checkbox"
                    checked={allPagedSelected}
                    disabled={selectablePagedIds.length === 0}
                    onChange={toggleSelectAllOnPage}
                    title="Chọn hoặc bỏ chọn tất cả giáo trình hợp lệ trên trang này"
                    className="w-3.5 h-3.5 rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
                  />
                </th>
                <th className="py-3 px-4">Giáo trình</th>
                <th className="py-3 px-4">Tác giả</th>
                <th className="py-3 px-4">Quy mô</th>
                <th className="py-3 px-4">Phạm vi &amp; RAG</th>
                <th className="py-3 px-4">Ngày tải lên</th>
                <th className="py-3 pl-4 pr-5 text-right whitespace-nowrap">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100/90">
              {pagedDocs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400 text-xs">
                    <FileText className="w-7 h-7 mx-auto text-slate-300 mb-2" />
                    Không tìm thấy giáo trình nào phù hợp.
                  </td>
                </tr>
              ) : (
                pagedDocs.map((doc) => {
                  const isQuarantinedOrBlocked =
                    doc.status === 'quarantined' || doc.status === 'rejected_final';
                  return (
                  <tr key={doc.id} data-doc-id={doc.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 pl-4 pr-2 align-middle">
                      <input
                        type="checkbox"
                        data-testid={`admin-library-row-select-checkbox-${doc.id}`}
                        checked={selectedIds.includes(doc.id)}
                        disabled={isQuarantinedOrBlocked}
                        onChange={() => toggleSelectRow(doc.id)}
                        title={
                          isQuarantinedOrBlocked
                            ? 'Tài liệu đang cách ly hoặc bị từ chối vĩnh viễn'
                            : `Chọn "${doc.name}" để xử lý lại hàng loạt`
                        }
                        className="w-3.5 h-3.5 rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer disabled:opacity-40"
                      />
                    </td>
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-lg bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
                          <BookOpen className="w-4 h-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="font-semibold text-slate-900 truncate max-w-xs" title={doc.name}>
                            {doc.name}
                          </div>
                          <div className="flex flex-wrap items-center gap-1 mt-1">
                            <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 text-[10px] font-bold font-mono">
                              v{doc.versionNumber || 1}
                              {(doc.versionCount || 1) > 1 ? ` · ${doc.versionCount} bản` : ''}
                            </span>
                            {doc.major && (
                              <span className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] border border-teal-200/80 text-[10px] font-semibold">
                                {doc.major}
                              </span>
                            )}
                            {doc.faculty && (
                              <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200/80 text-[10px] font-semibold">
                                {doc.faculty}
                              </span>
                            )}
                            {normalizeValidUniversity(doc.university) && (
                              <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200/80 text-[10px] font-semibold truncate max-w-[200px]" title={normalizeValidUniversity(doc.university)}>
                                {normalizeValidUniversity(doc.university)}
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-400 font-mono truncate mt-0.5">{doc.id}</div>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{doc.authorName || 'Chưa cập nhật'}</div>
                      <div className="text-[10px] text-slate-400 font-mono">{doc.userId || '—'}</div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{doc.totalPages || 0} trang</div>
                      <div className="text-[11px] text-slate-400">{doc.size || 'N/A'}</div>
                    </td>

                    <td className="py-3 px-4 min-w-[165px]">
                      {(() => {
                        const batchQueueItem = batchStatus?.items?.find((it) => it.id === doc.id);
                        const isBatchTarget = Boolean(
                          batchStatus?.running &&
                            (batchStatus.currentDocId === doc.id || batchQueueItem?.status === 'running')
                        );
                        const isQueuedInBatch = Boolean(batchStatus?.running && batchQueueItem?.status === 'pending');
                        const activeProgress = isBatchTarget
                          ? Math.max(5, batchQueueItem?.progress ?? batchStatus?.currentDocProgress ?? 15)
                          : Math.max(5, doc.progress || 15);
                        const isExtracting = doc.status === 'extracting' || doc.status === 'uploading';
                        const isEmbedding = doc.status === 'embedding';

                        if (isQueuedInBatch) {
                          return (
                            <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-slate-100 text-slate-600 text-[10px] font-semibold">
                              <Clock className="w-3 h-3 shrink-0" />
                              <span>Đang xếp hàng RAG...</span>
                            </div>
                          );
                        }

                        if (isBatchTarget || isExtracting || isEmbedding) {
                          return (
                            <div className="space-y-1">
                              <div className="flex items-center justify-between text-[10px]">
                                <span
                                  className={`font-bold flex items-center gap-1 ${
                                    isEmbedding ? 'text-[#008689]' : 'text-amber-700'
                                  }`}
                                >
                                  {isEmbedding ? (
                                    <Cpu className="w-3 h-3 animate-spin" />
                                  ) : (
                                    <Clock className="w-3 h-3 animate-spin" />
                                  )}
                                  {isEmbedding ? 'Đang vector RAG...' : 'Đang bóc tách/OCR...'}
                                </span>
                                <span className="font-mono font-bold text-slate-800">{activeProgress}%</span>
                              </div>
                              <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                                <div
                                  className={`h-1.5 rounded-full transition-all duration-300 ${
                                    isEmbedding ? 'bg-gradient-to-r from-teal-500 to-cyan-500' : 'bg-amber-500'
                                  }`}
                                  style={{ width: `${Math.min(100, activeProgress)}%` }}
                                />
                              </div>
                            </div>
                          );
                        }

                        if (doc.status === 'screening') {
                          return (
                            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold text-sky-700">
                              <Loader2 className="w-3.5 h-3.5 animate-spin text-sky-600 shrink-0" />
                              <span>Đang tiền kiểm an toàn...</span>
                            </div>
                          );
                        }

                        if (doc.status === 'awaiting_ocr_confirm') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700">
                              <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                              <span>Chờ xác nhận OCR</span>
                            </div>
                          );
                        }

                        if (doc.status === 'cancelled') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-slate-600">
                              <X className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                              <span>Đã hủy xử lý</span>
                            </div>
                          );
                        }

                        if (doc.status === 'quarantined') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700">
                              <AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                              <span>Đang cách ly kiểm duyệt</span>
                            </div>
                          );
                        }

                        if (doc.status === 'appealing') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-indigo-700">
                              <Clock className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                              <span>Đang khiếu nại</span>
                            </div>
                          );
                        }

                        if (doc.status === 'rejected_final') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700">
                              <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                              <span>Từ chối vĩnh viễn</span>
                            </div>
                          );
                        }

                        if (doc.status === 'error') {
                          return (
                            <div
                              className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700"
                              title={doc.errorMessage || 'Quá trình bóc tách / RAG gặp sự cố'}
                            >
                              <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                              <span>Lỗi xử lý RAG</span>
                            </div>
                          );
                        }

                        if (doc.status === 'awaiting_lineage_confirm') {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700">
                              <AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                              <span>Chờ xác nhận trùng lặp</span>
                            </div>
                          );
                        }

                        if ((doc.totalPages || 0) === 0) {
                          return (
                            <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700">
                              <AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                              <span>0 trang • Chưa có RAG</span>
                            </div>
                          );
                        }

                        return (
                          <div className="space-y-1">
                            <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
                              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                              RAG sẵn sàng
                            </div>
                            <div>
                              <WorkerStatusBadge
                                workerStatus={doc.workerStatus}
                                workerProgress={doc.workerProgress}
                                workerCompletedAt={doc.workerCompletedAt}
                                compact
                              />
                            </div>
                          </div>
                        );
                      })()}
                      <div className="mt-0.5">
                        {doc.isShared ? (
                          <span className="inline-flex items-center gap-1 text-[10px] text-teal-700 font-medium">
                            <Globe className="w-3 h-3 text-[#008689]" />
                            Dùng chung
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] text-slate-400 font-medium">
                            <Lock className="w-3 h-3" />
                            Riêng tư
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-4 text-slate-500 font-mono text-[11px] whitespace-nowrap">
                      {formatVietnameseDateTime(doc.uploadedAt)}
                    </td>

                    {/* 100% Icon-Only Actions */}
                    <td className="py-3 pl-4 pr-5 text-right">
                      <div className="inline-flex items-center justify-end gap-0.5">
                        <button
                          type="button"
                          data-testid={`admin-library-preview-${doc.id}-btn`}
                          onClick={() => void handleOpenPreview(doc)}
                          title="Đọc văn bản & kiểm tra Chunks RAG"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        <button
                          type="button"
                          data-testid={`admin-library-original-${doc.id}-btn`}
                          onClick={() => handleViewOriginalDocument(doc)}
                          title="Xem trực tiếp giáo trình gốc (PDF / Word)"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-cyan-700 hover:bg-cyan-50 transition-colors cursor-pointer"
                        >
                          <FileText className="w-3.5 h-3.5" />
                        </button>

                        <button
                          type="button"
                          data-testid={`admin-library-analyze-${doc.id}-btn`}
                          onClick={() => void handleAnalyzeMetadata(doc)}
                          disabled={analyzingId === doc.id}
                          title="AI đọc giáo trình để đánh dấu Ngành, Khoa, Trường, Tác giả"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-amber-600 hover:bg-amber-50 transition-colors disabled:opacity-40 cursor-pointer"
                        >
                          <Sparkles className={`w-3.5 h-3.5 ${analyzingId === doc.id ? 'animate-spin text-amber-600' : ''}`} />
                        </button>

                        {!isQuarantinedOrBlocked && (
                          <button
                            type="button"
                            data-testid={`admin-library-row-unified-reprocess-btn-${doc.id}`}
                            onClick={() => void handleReprocessSingleDoc(doc)}
                            disabled={
                              reprocessingDocId === doc.id ||
                              doc.status === 'extracting' ||
                              doc.status === 'embedding' ||
                              doc.status === 'screening'
                            }
                            title={
                              batchStatus?.running
                                ? 'Xử lý lại & RAG ngay cho cuốn này (ưu tiên chạy trước hàng loạt)'
                                : 'Xử lý lại text/font & Đồng bộ lại RAG (ảnh/công thức scan sẽ tự xếp hàng Worker)'
                            }
                            className="px-2 h-8 rounded-lg inline-flex items-center gap-1 text-[11px] font-semibold text-amber-700 hover:bg-amber-50 border border-amber-200/70 transition-colors disabled:opacity-40 cursor-pointer whitespace-nowrap"
                          >
                            <Wrench
                              className={`w-3.5 h-3.5 shrink-0 ${
                                reprocessingDocId === doc.id ||
                                doc.status === 'extracting' ||
                                doc.status === 'embedding'
                                  ? 'animate-spin text-amber-600'
                                  : ''
                              }`}
                            />
                            <span>Xử lý lại &amp; RAG</span>
                          </button>
                        )}

                        <button
                          type="button"
                          data-testid={`admin-library-edit-${doc.id}-btn`}
                          onClick={() => handleOpenEdit(doc)}
                          title="Chỉnh sửa tên giáo trình, tác giả, ngành, khoa, trường"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>

                        <a
                          data-testid={`admin-library-download-${doc.id}-link`}
                          href={resolveApiUrl(`/api/v1/documents/${doc.id}/download`)}
                          download
                          title="Tải tệp gốc về máy"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 transition-colors"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </a>

                        <button
                          type="button"
                          data-testid={`admin-library-delete-${doc.id}-btn`}
                          onClick={() => setConfirmDeleteDoc(doc)}
                          disabled={deletingId === doc.id}
                          title="Xóa vĩnh viễn khỏi CSDL & RAG ChromaDB"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
        <AdminPaginationBar
          totalItems={filteredDocs.length}
          currentPage={Math.min(currentPage, Math.max(1, Math.ceil(filteredDocs.length / pageSize)))}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
          itemLabel="giáo trình"
          testIdPrefix="admin-library"
        />
      </div>

      {/* Edit Metadata Modal */}
      {editingDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden">
            <div className="bg-slate-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Edit3 className="w-5 h-5 text-[#008689]" />
                <h4 className="text-sm font-bold text-slate-900">Chỉnh Sửa Thông Tin Giáo Trình</h4>
              </div>
              <button
                type="button"
                data-testid="admin-library-edit-close-btn"
                onClick={() => setEditingDoc(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={(e) => void handleSaveEdit(e)} className="p-6 space-y-4">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Tên Giáo Trình</label>
                <input
                  type="text"
                  data-testid="admin-library-edit-name-input"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  required
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Tác Giả / Giảng Viên</label>
                <input
                  type="text"
                  data-testid="admin-library-edit-author-input"
                  value={editAuthor}
                  onChange={(e) => setEditAuthor(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">Ngành học</label>
                  <input
                    type="text"
                    data-testid="admin-library-edit-major-input"
                    value={editMajor}
                    onChange={(e) => setEditMajor(e.target.value)}
                    placeholder="VD: Công nghệ thông tin"
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">Khoa / Bộ môn</label>
                  <input
                    type="text"
                    data-testid="admin-library-edit-faculty-input"
                    value={editFaculty}
                    onChange={(e) => setEditFaculty(e.target.value)}
                    placeholder="VD: Khoa Công nghệ Thông tin"
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">Trường / Học viện / NXB</label>
                  <input
                    type="text"
                    data-testid="admin-library-edit-university-input"
                    value={editUniversity}
                    onChange={(e) => setEditUniversity(e.target.value)}
                    placeholder="VD: ĐH Giao thông Vận tải TP.HCM"
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-slate-700 block mb-1">Môn học / Chuyên đề</label>
                  <input
                    type="text"
                    data-testid="admin-library-edit-subject-input"
                    value={editSubject}
                    onChange={(e) => setEditSubject(e.target.value)}
                    placeholder="VD: Hệ điều hành"
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                  />
                </div>
              </div>

              <div className="pt-2">
                <label className="flex items-center gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid="admin-library-edit-shared-checkbox"
                    checked={editIsShared}
                    onChange={(e) => setEditIsShared(e.target.checked)}
                    className="w-4 h-4 rounded text-[#008689] focus:ring-[#008689] border-slate-300"
                  />
                  <div>
                    <span className="text-xs font-bold text-slate-800">Chia sẻ vào Ngân hàng Thư viện Dùng chung</span>
                    <p className="text-[11px] text-slate-500">Mọi giảng viên trong khoa đều có thể khai thác để sinh đề AI</p>
                  </div>
                </label>
              </div>

              <div className="pt-4 flex items-center justify-end gap-3 border-t border-slate-100">
                <button
                  type="button"
                  data-testid="admin-library-edit-cancel-btn"
                  onClick={() => setEditingDoc(null)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  data-testid="admin-library-edit-submit-btn"
                  disabled={isSavingEdit}
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-xs transition-all cursor-pointer disabled:opacity-50"
                >
                  {isSavingEdit ? 'Đang lưu...' : 'Lưu Thay Đổi'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Confirm Delete Document Modal */}
      {confirmDeleteDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
            <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
              <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                <Trash2 className="w-4 h-4 text-rose-600" />
                <span>Xác nhận xóa giáo trình</span>
              </div>
              <button
                type="button"
                data-testid="admin-library-delete-close-btn"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-lg"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-6 space-y-2 text-xs text-slate-600">
              <p>
                Bạn có chắc chắn muốn xóa{' '}
                {(confirmDeleteDoc.versionCount || 1) > 1
                  ? `phiên bản v${confirmDeleteDoc.versionNumber || 1} của giáo trình `
                  : 'hoàn toàn giáo trình '}
                <strong className="text-slate-900">"{confirmDeleteDoc.name}"</strong>?
              </p>
              {(confirmDeleteDoc.versionCount || 1) > 1 && (
                <p className="text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                  Đời sách này có {confirmDeleteDoc.versionCount} phiên bản. Thao tác này chỉ xóa riêng bản đang chọn; các bản anh em còn lại sẽ được giữ nguyên (tự đôn bản khỏe mạnh làm mặc định nếu cần).
                </p>
              )}
              <p className="text-rose-600">
                Thao tác này sẽ dọn sạch tệp vật lý, siêu dữ liệu và toàn bộ vector ChromaDB trong RAG và không thể hoàn tác.
              </p>
            </div>
            <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
              <button
                type="button"
                data-testid="admin-library-delete-cancel-btn"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
              >
                Hủy
              </button>
              <button
                type="button"
                data-testid="admin-library-delete-submit-btn"
                onClick={() => void handleDelete(confirmDeleteDoc)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-xs disabled:opacity-50"
              >
                {deletingId === confirmDeleteDoc.id ? 'Đang xóa...' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Inspect Chunks & RAG Modal */}
      {previewDoc && (
        <InspectChunksModal
          inspectingBook={previewDoc}
          onClose={() => setPreviewDoc(null)}
          isFetchingChunks={isFetchingChunks}
          inspectingChunks={inspectingChunks}
          inspectingChunkItems={inspectingChunkItems}
          onViewOriginal={handleViewOriginalDocument}
          isAdmin
          onReprocessFont={handleReprocessSingleDoc}
          isReprocessingFont={
            reprocessingDocId === previewDoc.id ||
            previewDoc.status === 'extracting' ||
            previewDoc.status === 'embedding'
          }
          reprocessProgress={reprocessProgress}
          onRefresh={() => void handleOpenPreview(previewDoc)}
        />
      )}

      {/* Original Textbook Inline Viewer Modal */}
      {originalPreviewFile && (
        <DocumentPreviewModal
          isOpen={Boolean(originalPreviewFile)}
          fileUrl={originalPreviewFile.url}
          fileName={originalPreviewFile.name}
          fileSize={originalPreviewFile.size}
          fileType={originalPreviewFile.type}
          onClose={() => setOriginalPreviewFile(null)}
          onDownload={() => {
            if (originalPreviewFile) {
              void downloadFileSafely(
                originalPreviewFile.name,
                originalPreviewFile.url,
                onShowToast
              );
            }
          }}
        />
      )}
        </>
      )}
    </div>
  );
};
