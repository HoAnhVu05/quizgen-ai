import { useState, useEffect, useCallback, useRef } from 'react';
import { TextbookFile, ScreenId, UserSubscriptionInfo, UserProfile } from '../../types';
import apiClient, { isMockAuthAllowedClient } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { uploadFileSmart } from './chunkedUploadClient';
import { parseDocumentChunksPayload } from './WorkerStatusBadge';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  resolveUploadTierPolicy,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../utils/systemConfig';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

const ACTIVE_DOC_STATUSES = new Set(['uploading', 'screening', 'extracting', 'embedding']);

export function computeBatchUploadProgress(
  fileIndex: number,
  totalFiles: number,
  filePercent: number,
  prevMaxPercent: number
): number {
  const safeTotal = Math.max(1, totalFiles);
  const clampedFile = Math.max(0, Math.min(100, filePercent));
  const raw =
    safeTotal > 1
      ? Math.min(100, Math.round(((fileIndex + clampedFile / 100) / safeTotal) * 100))
      : Math.round(clampedFile);
  return Math.max(prevMaxPercent, raw);
}

export function mergeMonotonicDocList(prevList: TextbookFile[], nextList: TextbookFile[]): TextbookFile[] {
  if (!prevList.length) return nextList;
  const prevMap = new Map<string, TextbookFile>();
  for (const item of prevList) prevMap.set(item.id, item);
  return nextList.map((next) => {
    const prev = prevMap.get(next.id);
    if (!prev) return next;
    let merged: TextbookFile = next;
    if (ACTIVE_DOC_STATUSES.has(prev.status) && ACTIVE_DOC_STATUSES.has(next.status)) {
      const nextProg = Math.max(Number(prev.progress || 0), Number(next.progress || 0));
      if (nextProg !== next.progress) merged = { ...merged, progress: nextProg };
    }
    if (
      prev.pendingVersion &&
      next.pendingVersion &&
      prev.pendingVersion.id === next.pendingVersion.id &&
      ACTIVE_DOC_STATUSES.has(prev.pendingVersion.status) &&
      ACTIVE_DOC_STATUSES.has(next.pendingVersion.status)
    ) {
      const nextPendProg = Math.max(
        Number(prev.pendingVersion.progress || 0),
        Number(next.pendingVersion.progress || 0)
      );
      if (nextPendProg !== next.pendingVersion.progress) {
        merged = { ...merged, pendingVersion: { ...next.pendingVersion, progress: nextPendProg } };
      }
    }
    return merged;
  });
}

function clearAiGenDocsCache(userId?: string): void {
  try {
    const uid = userId || 'guest';
    sessionStorage.removeItem(`quizgen_aigen_docs_cache_${uid}`);
    sessionStorage.removeItem(`quizgen_aigen_chapters_cache_${uid}`);
  } catch {
    // ignore storage quota / privacy mode errors
  }
}

const formatUploadedAt = (input?: string): string => {
  if (!input) return 'N/A';
  const date = new Date(input);
  if (Number.isNaN(date.getTime())) return input;
  return date.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

const normalizeTextbook = (item: any): TextbookFile => ({
  id: String(item.id ?? ''),
  name: normalizeVietnameseLegacyFont(String(item.name ?? 'Unknown')),
  size: String(item.size ?? 'N/A'),
  totalPages: Number(item.totalPages ?? 0),
  chaptersCount: Number(item.chaptersCount ?? 0),
  status: (item.status ?? 'error') as TextbookFile['status'],
  progress: Number(item.progress ?? 0),
  errorMessage: item.errorMessage || item.error_message || undefined,
  scanLanguage: item.scanLanguage || item.scan_language || 'auto',
  moderationStatus: item.moderationStatus || item.moderation_status || undefined,
  moderationCategory: item.moderationCategory || item.moderation_category || undefined,
  moderationReason: item.moderationReason || item.moderation_reason || undefined,
  appealStatus: item.appealStatus || item.appeal_status || undefined,
  appealReason: item.appealReason || item.appeal_reason || undefined,
  adminReviewNote: item.adminReviewNote || item.admin_review_note || undefined,
  uploadedAt: formatUploadedAt(item.uploadedAt),
  userId: item.userId,
  authorName: item.authorName || 'Giảng viên',
  subject: item.subject || '',
  major: item.major || '',
  faculty: item.faculty || '',
  university: item.university || '',
  academicLevel: item.academicLevel || item.academic_level || '',
  isShared: Boolean(item.isShared),
  sharingScope: item.sharingScope || 'private',
  isApproved: Boolean(item.isApproved),
  approvedBy: item.approvedBy || undefined,
  approvedAt: item.approvedAt || undefined,
  usageCount: typeof item.usageCount === 'number' ? item.usageCount : undefined,
  ocrMeta: item.ocrMeta || item.ocr_meta || undefined,
  similarMeta: item.similarMeta || item.similar_meta || null,
  versionCount:
    typeof (item.versionCount ?? item.version_count) === 'number'
      ? Number(item.versionCount ?? item.version_count)
      : 1,
  latestVersionNumber:
    typeof (item.latestVersionNumber ?? item.latest_version_number) === 'number'
      ? Number(item.latestVersionNumber ?? item.latest_version_number)
      : Number(item.versionNumber ?? item.version_number ?? 1),
  pendingVersion: item.pendingVersion || item.pending_version || null,
  lineageId: item.lineageId || item.lineage_id || undefined,
  versionNumber:
    typeof (item.versionNumber ?? item.version_number) === 'number'
      ? Number(item.versionNumber ?? item.version_number)
      : undefined,
  isActiveVersion:
    typeof (item.isActiveVersion ?? item.is_active_version) === 'boolean'
      ? Boolean(item.isActiveVersion ?? item.is_active_version)
      : undefined,
  versionNote: item.versionNote || item.version_note || undefined,
  workerStatus: item.workerStatus || item.worker_status || 'none',
  workerProgress: typeof (item.workerProgress ?? item.worker_progress) === 'number'
    ? Number(item.workerProgress ?? item.worker_progress)
    : undefined,
  workerStage: item.workerStage || item.worker_stage || undefined,
  workerCompletedAt: item.workerCompletedAt || item.worker_completed_at || undefined,
});

const parseErrorMessage = async (res: Response): Promise<string> => {
  try {
    const payload = await res.json();
    if (typeof payload?.detail === 'string') return payload.detail;
    if (typeof payload?.message === 'string') return payload.message;
  } catch {}
  return `Yêu cầu thất bại (${res.status})`;
};

interface UseTextbookDocumentsProps {
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  subscriptionInfo?: UserSubscriptionInfo | null;
  currentUser?: UserProfile | null;
  onOpenPricingModal?: () => void;
  onSwitchTab?: (tab: 'my' | 'library' | 'qgroup') => void;
}

export interface UploadGuardStatus {
  strikePoints24h: number;
  unresolvedViolations24h: number;
  warningLevel: 'none' | 'warning' | 'cooldown';
  isCooldownActive: boolean;
  cooldownRemainingSeconds: number;
  cooldownUntil?: string | null;
  exemptFromRateLimit: boolean;
}

export function buildSimilarDuplicateMessage(
  simMeta: NonNullable<TextbookFile['similarMeta']>
): string {
  const containment = Number(simMeta.containmentPct ?? simMeta.similarityPct ?? 0);
  const jaccard = Number(simMeta.jaccardPct ?? simMeta.similarityPct ?? 0);
  if (containment >= 70 && jaccard < 95) {
    return `Tệp mới chứa khoảng ${Math.round(containment)}% nội dung của "${simMeta.matchedDocName}" (v${simMeta.matchedVersionNumber}) kèm phần bổ sung/chỉnh sửa (độ giống tổng thể ~${Math.round(jaccard)}%). Thầy/Cô muốn ghép làm phiên bản mới v${simMeta.nextVersionNumber}, lưu thành sách độc lập, hay hủy dùng bản cũ?`;
  }
  if (jaccard >= 95) {
    return `Tệp mới gần như giống hệt (~${Math.round(jaccard)}%) giáo trình "${simMeta.matchedDocName}" (v${simMeta.matchedVersionNumber}). Thầy/Cô muốn ghép làm phiên bản mới v${simMeta.nextVersionNumber}, lưu thành sách độc lập, hay hủy dùng bản cũ?`;
  }
  return `Hệ thống phát hiện nội dung tương đồng khoảng ${Math.round(simMeta.similarityPct)}% với giáo trình "${simMeta.matchedDocName}" (v${simMeta.matchedVersionNumber}). Thầy/Cô muốn ghép làm phiên bản mới v${simMeta.nextVersionNumber}, lưu thành sách độc lập, hay hủy dùng bản cũ?`;
}

export function useTextbookDocuments({
  onNavigate,
  onShowToast,
  subscriptionInfo,
  currentUser,
  onOpenPricingModal,
  onSwitchTab,
}: UseTextbookDocumentsProps) {
  const [textbooks, setTextbooks] = useState<TextbookFile[]>([]);
  const [libraryTextbooks, setLibraryTextbooks] = useState<TextbookFile[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [librarySearchQuery, setLibrarySearchQuery] = useState('');
  const [inspectingBook, setInspectingBook] = useState<TextbookFile | null>(null);
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [inspectingChunkItems, setInspectingChunkItems] = useState<
    Array<{
      chunkId?: string;
      pageNumber: number;
      chapter: string;
      text: string;
      images?: Array<{ id?: string; url?: string; caption?: string }>;
    }>
  >([]);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);
  const [isReprocessingFont, setIsReprocessingFont] = useState(false);
  const [reprocessProgress, setReprocessProgress] = useState<number>(0);
  const [previewDocumentFile, setPreviewDocumentFile] = useState<{
    url: string;
    name: string;
    size?: string;
    type?: string;
    initialPage?: number;
  } | null>(null);
  const [isLoadingDocuments, setIsLoadingDocuments] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgressState, setUploadProgressState] = useState<{
    fileName: string;
    fileSize: string;
    progress: number;
    stage: string;
  } | null>(null);

  const [isShareEmailModalOpen, setIsShareEmailModalOpen] = useState(false);
  const [selectedBookForEmail, setSelectedBookForEmail] = useState<TextbookFile | null>(null);
  const [targetColleagueEmail, setTargetColleagueEmail] = useState('');
  const [shareEmailMessage, setShareEmailMessage] = useState('');
  const [duplicateModalData, setDuplicateModalData] = useState<{
    isOpen: boolean;
    type: 'exact' | 'similar_name' | 'similar_content';
    message: string;
    existingDocument: TextbookFile;
    newFileName?: string;
    pendingDocumentId?: string;
    similarMeta?: TextbookFile['similarMeta'];
  } | null>(null);
  const [isResolvingSimilar, setIsResolvingSimilar] = useState(false);
  const [deleteModalState, setDeleteModalState] = useState<{
    book: TextbookFile;
    fixedVersionOnly?: boolean;
  } | null>(null);
  const [isDeletingBook, setIsDeletingBook] = useState(false);
  const seenSimilarConfirmIdsRef = useRef<Set<string>>(new Set());

  const fileInputRef = useRef<HTMLInputElement>(null);
  const onSwitchTabRef = useRef(onSwitchTab);
  const onShowToastRef = useRef(onShowToast);
  onSwitchTabRef.current = onSwitchTab;
  onShowToastRef.current = onShowToast;
  const textbooksRef = useRef<TextbookFile[]>(textbooks);
  textbooksRef.current = textbooks;
  const libraryTextbooksRef = useRef<TextbookFile[]>(libraryTextbooks);
  libraryTextbooksRef.current = libraryTextbooks;
  const pendingPollCountRef = useRef<number>(0);
  const planCodeUpper = String(subscriptionInfo?.plan_code || 'FREE').trim().toUpperCase();
  const isFreePlan = subscriptionInfo ? Boolean(subscriptionInfo.is_free) || planCodeUpper === 'FREE' : true;
  const isEnterprise = planCodeUpper === 'ENTERPRISE';
  const isPro = !isFreePlan || isEnterprise;
  const planName =
    subscriptionInfo?.plan_name?.trim() ||
    (isEnterprise
      ? 'Gói Khoa & Bộ Môn'
      : isPro
      ? planCodeUpper.startsWith('PRO')
        ? 'Gói PRO'
        : `Gói ${planCodeUpper}`
      : 'Gói Miễn Phí');
  const [sysMaxUploadMb, setSysMaxUploadMb] = useState<number>(() => getCachedSystemConfig().max_upload_mb);
  const [uploadPolicy, setUploadPolicy] = useState<UploadPolicyConfig>(
    () => getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY
  );
  const [scanLanguage, setScanLanguage] = useState<string>('auto');
  const [uploadGuardStatus, setUploadGuardStatus] = useState<UploadGuardStatus | null>(null);
  const [lineageModalBook, setLineageModalBook] = useState<TextbookFile | null>(null);
  const [lineageRefreshTick, setLineageRefreshTick] = useState(0);
  const [ocrConfirmBook, setOcrConfirmBook] = useState<TextbookFile | null>(null);
  const [isSubmittingOcrConfirm, setIsSubmittingOcrConfirm] = useState(false);
  const [retryingDocId, setRetryingDocId] = useState<string | null>(null);
  const seenOcrConfirmIdsRef = useRef<Set<string>>(new Set());
  const seenParseWarnIdsRef = useRef<Set<string>>(new Set());
  const activeXhrRef = useRef<{ abort: () => void } | null>(null);
  const uploadAbortedRef = useRef(false);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const fetchUploadGuardStatus = useCallback(async () => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/upload-guard-status`);
      if (res.ok) {
        const data = await res.json();
        setUploadGuardStatus(data);
      }
    } catch {}
  }, []);

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => {
      if (!active) return;
      if (cfg.max_upload_mb) setSysMaxUploadMb(cfg.max_upload_mb);
      if (cfg.upload_policy) setUploadPolicy(cfg.upload_policy);
    });
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail?.max_upload_mb) setSysMaxUploadMb(detail.max_upload_mb);
      if (detail?.upload_policy) setUploadPolicy(detail.upload_policy);
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    };
  }, []);

  const isExemptRole = currentUser?.role === 'admin' || currentUser?.role === 'head_of_department';
  const activeTierPolicy = resolveUploadTierPolicy(
    uploadPolicy,
    planCodeUpper,
    subscriptionInfo?.quotas,
    isExemptRole
  );
  const maxUploadMb = activeTierPolicy.max_mb || (isEnterprise ? 80 : isPro ? (sysMaxUploadMb || 50) : 15);
  const maxDocsLimit = isExemptRole ? 999999 : (activeTierPolicy.max_docs || (isPro ? 999999 : 3));
  const activeDocsCount = textbooks.filter(
    (t) => !['error', 'cancelled', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'quarantined', 'rejected_final'].includes(t.status)
  ).length;
  const userStorageKey = currentUser?.id ? `quizgen_uploaded_documents_${currentUser.id}` : 'quizgen_uploaded_documents';
  const fetchDocumentsPromiseRef = useRef<Promise<void> | null>(null);

  const fetchDocuments = useCallback((silent = false) => {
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
          try { localStorage.setItem(userStorageKey, JSON.stringify(loadedMy.slice(0, 20))); } catch {}
        }

        const resShared = await apiClient.fetch(`${API_BASE}/documents/documents?scope=shared`);
        if (resShared.ok) {
          const payloadShared = await resShared.json();
          loadedShared = Array.isArray(payloadShared) ? payloadShared.map(normalizeTextbook) : [];
          setLibraryTextbooks((prev) => mergeMonotonicDocList(prev, loadedShared));
        }

        // Xử lý deep-link ?openDoc=<id> từ Email chia sẻ giáo trình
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
  }, [currentUser?.id, currentUser?.email, userStorageKey]);

  useEffect(() => {
    void fetchDocuments(false);
    void fetchUploadGuardStatus();
  }, [fetchDocuments, fetchUploadGuardStatus]);

  const patchBookAcrossLists = useCallback((docId: string, patch: Partial<TextbookFile>) => {
    setTextbooks((prev) => prev.map((b) => (b.id === docId ? { ...b, ...patch } : b)));
    setLibraryTextbooks((prev) => prev.map((b) => (b.id === docId ? { ...b, ...patch } : b)));
    setInspectingBook((prev) => (prev && prev.id === docId ? { ...prev, ...patch } : prev));
  }, []);

  const isDocActiveOrQueued = (b: TextbookFile) =>
    b.status === 'screening' ||
    b.status === 'uploading' ||
    b.status === 'extracting' ||
    b.status === 'embedding' ||
    b.workerStatus === 'queued' ||
    b.workerStatus === 'processing' ||
    Boolean(
      b.pendingVersion &&
        ['screening', 'uploading', 'extracting', 'embedding'].includes(b.pendingVersion.status)
    );

  const openSimilarConfirmModal = useCallback(
    (pendingDocId: string, pendingName: string, simMeta: NonNullable<TextbookFile['similarMeta']>, fallbackBook: TextbookFile) => {
      const matched =
        textbooksRef.current.find((x) => x.id === simMeta.matchedDocId) ||
        libraryTextbooksRef.current.find((x) => x.id === simMeta.matchedDocId) ||
        {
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
    []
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
  }, [textbooks, openSimilarConfirmModal]);

  useEffect(() => {
    if (!hasPendingDocs) {
      pendingPollCountRef.current = 0;
      return;
    }
    let cancelled = false;
    let timerId: ReturnType<typeof setTimeout> | null = null;

    const getPollDelayMs = (tick: number): number => {
      if (tick <= 45) return 4000;
      if (tick <= 120) return 8000;
      return 12000;
    };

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
      const activePending = Array.from(mergedMap.values());
      let anyFinished = false;
      for (const book of activePending) {
        if (cancelled) return;
        const pv = book.pendingVersion;
        const isPollingPendingVersion = Boolean(
          pv && pv.id && ACTIVE_DOC_STATUSES.has(pv.status)
        );
        const pollDocId = isPollingPendingVersion && pv ? pv.id : book.id;
        try {
          const progRes = await apiClient.fetch(`${API_BASE}/documents/documents/${pollDocId}/progress`);
          if (progRes.ok) {
            const progData = await progRes.json();
            if (isPollingPendingVersion && pv) {
              const nextPvStatus = (progData?.status || pv.status) as TextbookFile['status'];
              const rawPvProg = typeof progData?.progress === 'number' ? progData.progress : pv.progress;
              const nextPvProg =
                ACTIVE_DOC_STATUSES.has(pv.status) && ACTIVE_DOC_STATUSES.has(nextPvStatus)
                  ? Math.max(Number(pv.progress || 0), Number(rawPvProg || 0))
                  : Number(rawPvProg || 0);
              const pvFinished =
                nextPvStatus === 'ready' ||
                nextPvStatus === 'error' ||
                nextPvStatus === 'cancelled' ||
                nextPvStatus === 'awaiting_ocr_confirm' ||
                nextPvStatus === 'awaiting_lineage_confirm' ||
                nextPvStatus === 'quarantined' ||
                nextPvStatus === 'rejected_final';
              if (pvFinished) anyFinished = true;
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
            const nextWorkerStage = progData?.workerStage || progData?.worker_stage || book.workerStage;
            const nextWorkerCompletedAt =
              progData?.workerCompletedAt || progData?.worker_completed_at || book.workerCompletedAt;
            const nextOcrMeta = progData?.ocrMeta || progData?.ocr_meta || book.ocrMeta;
            const nextModReason =
              progData?.moderationReason ||
              progData?.moderation_reason ||
              (nextStatus === 'quarantined' || nextStatus === 'rejected_final'
                ? progData?.errorMessage || progData?.error_message || book.moderationReason
                : book.moderationReason);
            const nextModCategory =
              progData?.moderationCategory || progData?.moderation_category || book.moderationCategory;
            const rawNextProg = typeof progData?.progress === 'number' ? progData.progress : book.progress;
            const nextProg =
              ACTIVE_DOC_STATUSES.has(book.status) && ACTIVE_DOC_STATUSES.has(nextStatus)
                ? Math.max(Number(book.progress || 0), Number(rawNextProg || 0))
                : Number(rawNextProg ?? book.progress);
            const workerJustFinished =
              (book.workerStatus === 'queued' || book.workerStatus === 'processing') &&
              (nextWorkerStatus === 'completed' ||
                nextWorkerStatus === 'failed' ||
                nextWorkerStatus === 'revoked' ||
                nextWorkerStatus === 'cancelled');
            if (
              workerJustFinished ||
              ((book.status !== 'ready' && nextStatus === 'ready') ||
                nextStatus === 'error' ||
                nextStatus === 'cancelled' ||
                nextStatus === 'awaiting_ocr_confirm' ||
                nextStatus === 'awaiting_lineage_confirm' ||
                nextStatus === 'quarantined' ||
                nextStatus === 'rejected_final')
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
                workerStage: nextWorkerStage,
                workerCompletedAt: nextWorkerCompletedAt,
              };
              patchBookAcrossLists(book.id, patchedBook);
              if (nextStatus === 'awaiting_ocr_confirm' && !seenOcrConfirmIdsRef.current.has(book.id)) {
                seenOcrConfirmIdsRef.current.add(book.id);
                setOcrConfirmBook(patchedBook);
              }
              if (
                nextStatus === 'awaiting_lineage_confirm' &&
                (progData.similarMeta || patchedBook.similarMeta) &&
                !seenSimilarConfirmIdsRef.current.has(book.id)
              ) {
                seenSimilarConfirmIdsRef.current.add(book.id);
                openSimilarConfirmModal(book.id, patchedBook.name, progData.similarMeta || patchedBook.similarMeta, patchedBook);
              }
              if (
                nextStatus === 'ready' &&
                !seenParseWarnIdsRef.current.has(book.id) &&
                (patchedBook.ocrMeta?.parseWarnings?.length || (patchedBook.ocrMeta?.unsupportedMathTypeCount || 0) > 0)
              ) {
                seenParseWarnIdsRef.current.add(book.id);
                const warnMsg =
                  patchedBook.ocrMeta?.parseWarnings?.[0] ||
                  `Tệp "${patchedBook.name}" có ${patchedBook.ocrMeta?.unsupportedMathTypeCount} công thức MathType cũ (.wmf/.emf) không thể tự dịch sang chữ.`;
                onShowToast('warning', 'Lưu ý công thức khi đọc Word', warnMsg);
              }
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
  }, [hasPendingDocs, fetchDocuments, fetchUploadGuardStatus, patchBookAcrossLists]);

  const handleUploadFiles = async (
    files: File[],
    opts?: { parentDocumentId?: string; versionNote?: string }
  ) => {
    if (!files || files.length === 0) return;
    const validFiles: File[] = [];
    for (const f of files) {
      const ext = f.name.split('.').pop()?.toLowerCase();
      if (ext === 'doc') {
        onShowToast(
          'warning',
          'Định dạng Word cũ (.doc) chưa hỗ trợ trực tiếp',
          `Vui lòng mở "${f.name}" bằng Word và chọn Save As sang .docx rồi tải lên lại.`
        );
        continue;
      }
      if (!['pdf', 'docx', 'txt'].includes(ext || '')) {
        onShowToast('error', 'Định dạng không hỗ trợ', `Tệp "${f.name}" không hợp lệ. Chỉ cho phép PDF (.pdf), Word (.docx) và TXT.`);
        continue;
      }
      if (f.size > maxUploadMb * 1024 * 1024) {
        onShowToast('error', 'Tệp quá lớn', `Tệp "${f.name}" vượt quá dung lượng tối đa (${maxUploadMb}MB).`);
        continue;
      }
      validFiles.push(f);
    }
    if (validFiles.length === 0) return;

    if (!opts?.parentDocumentId && maxDocsLimit < 999999) {
      const remainingQuota = Math.max(0, maxDocsLimit - activeDocsCount);
      if (remainingQuota <= 0) {
        onShowToast('warning', 'Đã Đạt Hạn Mức Gói Hiện Tại', `Tài khoản chỉ cho phép lưu trữ tối đa ${maxDocsLimit} giáo trình. Vui lòng nâng cấp lên PRO!`);
        onOpenPricingModal?.();
        return;
      }
      if (validFiles.length > remainingQuota) {
        onShowToast('warning', 'Giới hạn số lượng nạp', `Gói hiện tại chỉ còn nạp thêm được ${remainingQuota} tài liệu.`);
        validFiles.splice(remainingQuota);
      }
    }

    setIsUploading(true);
    pendingPollCountRef.current = 0;
    const totalFiles = validFiles.length;
    let successCount = 0;
    const token = apiClient.getAccessToken() || localStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_token');
    if (!isMockAuthAllowedClient() && token && token.startsWith('mock-jwt-')) {
      apiClient.notifyAuthRevoked('Phiên đăng nhập cũ (mock token) bị vô hiệu hóa ở môi trường Production. Vui lòng đăng nhập lại.');
      setIsUploading(false);
      return;
    }
    const headers: Record<string, string> = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    if (currentUser?.id) headers['X-User-Id'] = currentUser.id;

    try {
      let batchMaxPct = 0;
      for (let idx = 0; idx < totalFiles; idx++) {
        const file = validFiles[idx];
        const totalMB = (file.size / (1024 * 1024)).toFixed(1);
        const startPct = computeBatchUploadProgress(idx, totalFiles, 0, batchMaxPct);
        batchMaxPct = startPct;
        setUploadProgressState({
          fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
          fileSize: `${totalMB} MB`,
          progress: startPct,
          stage: totalFiles > 1 ? `Đang chuẩn bị tệp ${idx + 1}/${totalFiles}...` : `Chuẩn bị tải lên... 0/${totalMB} MB`,
        });

        uploadAbortedRef.current = false;
        const resData = await uploadFileSmart({
          apiBase: API_BASE,
          file,
          headers,
          scanLanguage: scanLanguage || 'auto',
          parentDocumentId: opts?.parentDocumentId,
          versionNote: opts?.versionNote,
          onRegisterAbort: (abortFn) => {
            activeXhrRef.current = { abort: abortFn };
          },
          onProgress: ({ loadedBytes, percent, speedMBs, phase, parallelStreams }) => {
            const loadedMB = (loadedBytes / (1024 * 1024)).toFixed(1);
            const overallPercent = computeBatchUploadProgress(idx, totalFiles, percent, batchMaxPct);
            batchMaxPct = overallPercent;
            const streamPrefix = parallelStreams > 1 ? `[Song song ${parallelStreams} luồng] ` : '';
            setUploadProgressState({
              fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
              fileSize: `${totalMB} MB`,
              progress: overallPercent,
              stage:
                phase === 'uploading' && percent < 100
                  ? `${streamPrefix}Đang truyền tệp: ${loadedMB}/${totalMB} MB (${speedMBs} MB/s)`
                  : `Đã truyền xong 100%! Đang ghép & kiểm tra tệp...`,
            });
          },
        }).catch((err: any) => {
          const msg = String(err?.message || '');
          if (!isMockAuthAllowedClient() && msg.toLowerCase().includes('mock token')) {
            apiClient.notifyAuthRevoked(msg);
          }
          throw err;
        });

        activeXhrRef.current = null;
        let isDupUpload = false;
        try {
          const doc = resData?.document || resData;
          if (doc?.id && doc?.status === 'ready') {
            localStorage.setItem('quizgen_selected_book_id', doc.id);
            localStorage.setItem('quizgen_selected_book_name', doc.name || file.name);
          }
          if (resData?.isDuplicate && doc?.id) {
            isDupUpload = true;
            setDuplicateModalData({
              isOpen: true,
              type: resData.duplicateType || 'exact',
              message: resData.message || 'Tài liệu này đã tồn tại trong thư viện.',
              existingDocument: doc,
              newFileName: file.name,
            });
          }
        } catch {}
        if (!isDupUpload) {
          clearAiGenDocsCache(currentUser?.id);
          const donePct = computeBatchUploadProgress(idx, totalFiles, 100, batchMaxPct);
          batchMaxPct = donePct;
          setUploadProgressState({
            fileName: totalFiles > 1 ? `[${idx + 1}/${totalFiles}] ${file.name}` : file.name,
            fileSize: `${totalMB} MB`,
            progress: donePct,
            stage: idx === totalFiles - 1
              ? 'Máy chủ đã tiếp nhận xong (100%)!'
              : `Hoàn tất tệp ${idx + 1}/${totalFiles} (${donePct}%)!`,
          });
          pendingPollCountRef.current = 0;
          successCount++;
        }
        await fetchDocuments(true);
      }

      if (successCount > 0) {
        onShowToast('success', 'Nạp Giáo Trình Thành Công', `Đã tải lên thành công ${successCount}/${totalFiles} giáo trình.`);
      }
    } catch (err: any) {
      if (err?.message === 'UPLOAD_ABORTED_BY_USER' || uploadAbortedRef.current) {
        onShowToast('info', 'Đã hủy tải tệp lên', 'Tiến trình truyền tệp đã được ngắt theo yêu cầu của bạn.');
      } else {
        onShowToast('error', 'Nạp Giáo Trình Thất Bại', err.message || 'Lỗi không xác định.');
      }
    } finally {
      activeXhrRef.current = null;
      setIsUploading(false);
      setTimeout(() => setUploadProgressState(null), 1600);
      await fetchDocuments(true);
      await fetchUploadGuardStatus();
    }
  };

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
            ? {
                ...b,
                status: 'appealing',
                moderationStatus: 'appealing',
                appealStatus: 'pending',
                appealReason: reason,
              }
            : b
        )
      );
      onShowToast(
        'success',
        'Đã gửi khiếu nại',
        payload?.message || 'Yêu cầu kiểm tra lại đã được chuyển tới Quản trị viên.'
      );
      return true;
    } catch (err: any) {
      onShowToast('error', 'Không thể gửi khiếu nại', err?.message || 'Vui lòng thử lại sau.');
      return false;
    }
  };

  const handleToggleShare = async (book: TextbookFile, applyScope: 'lineage' | 'version' = 'lineage') => {
    try {
      const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
      const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
      const targetState = applyScope === 'lineage' && readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt
        ? true
        : !book.isShared;
      const cmdRes = await runCommand('doc.manage', {
        action: 'toggle_share',
        documentId: book.id,
        documentName: book.name,
        isShared: targetState,
        sharingScope: targetState ? 'department' : 'private',
        applyScope,
        authorName: currentUser?.fullName || 'Giảng viên',
        userId: currentUser?.id,
        userEmail: currentUser?.email,
        userRole: currentUser?.role,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể thay đổi quyền chia sẻ.');
      const resData = cmdRes.data;
      onShowToast('success', targetState ? 'Đã Chia Sẻ Lên Thư Viện' : 'Đã Chuyển Về Riêng Tư', resData?.message || 'Cập nhật thành công.');
      await fetchDocuments(true);
      setLineageRefreshTick((t) => t + 1);
    } catch (err: any) {
      onShowToast('error', 'Lỗi chia sẻ', err.message || 'Không thể thay đổi quyền chia sẻ.');
    }
  };

  const handleUseBook = (book: TextbookFile) => {
    try {
      localStorage.setItem('quizgen_selected_book_id', book.id);
      localStorage.setItem('quizgen_selected_book_name', book.name);
    } catch {}
    onShowToast('success', 'Đã Chọn Giáo Trình', `Đã chọn "${book.name}". Đang chuyển đến Bước 2 sinh đề AI...`);
    onNavigate('generate');
  };

  const handleDelete = async (id: string, name: string, scope: 'version' | 'lineage' = 'version') => {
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
      seenOcrConfirmIdsRef.current.delete(id);
      seenParseWarnIdsRef.current.delete(id);
      seenSimilarConfirmIdsRef.current.delete(id);
      setInspectingBook((prev) => (prev?.id === id ? null : prev));
      setOcrConfirmBook((prev) => (prev?.id === id ? null : prev));
      if (scope === 'lineage') {
        setLineageModalBook(null);
      } else {
        setLineageRefreshTick((t) => t + 1);
        setLineageModalBook((prev) => {
          if (!prev) return null;
          if (prev.id !== id) return prev;
          const lin = prev.lineageId || prev.id;
          const sibling = textbooks.find((b) => b.id !== id && (b.lineageId === lin || b.id === lin));
          return sibling || null;
        });
      }
      setDeleteModalState(null);
      try {
        clearAiGenDocsCache(currentUser?.id);
        const savedLocal: TextbookFile[] = JSON.parse(localStorage.getItem(userStorageKey) || '[]').filter((d: any) => d && d.id !== id);
        localStorage.setItem(userStorageKey, JSON.stringify(savedLocal));
        if (localStorage.getItem('quizgen_selected_book_id') === id) {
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
      if (!cmdRes.ok) {
        throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể xử lý xác nhận trùng lặp.');
      }
      seenSimilarConfirmIdsRef.current.delete(docId);
      const existingId = cmdRes.data?.existingDocId;
      setDuplicateModalData(null);
      if (action === 'discard_use_existing' && existingId) {
        const found =
          textbooksRef.current.find((b) => b.id === existingId) ||
          libraryTextbooksRef.current.find((b) => b.id === existingId);
        onShowToast('info', 'Đã hủy tệp trùng lặp', 'Đã chuyển sang sử dụng giáo trình đã có sẵn.');
        await fetchDocuments(true);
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

  const handleInspectChunks = async (book: TextbookFile) => {
    setInspectingBook(book);
    setIsFetchingChunks(true);
    setInspectingChunks([]);
    setInspectingChunkItems([]);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${book.id}/chunks?limit=200`);
      if (!res.ok) {
        const errMsg = await parseErrorMessage(res);
        onShowToast('warning', 'Không thể mở bản đọc tài liệu', errMsg);
        return;
      }
      const payload = await res.json();
      const parsed = parseDocumentChunksPayload(payload);
      const previews = parsed.items.map((it) => `[Trang ${it.pageNumber}] ${it.chapter}: ${it.text}`);
      setInspectingChunkItems(parsed.items);
      setInspectingChunks(previews);
      if (Object.keys(parsed.patchedMeta).length > 0) {
        patchBookAcrossLists(book.id, parsed.patchedMeta);
      }
    } catch {
      setInspectingChunkItems([]);
      setInspectingChunks([]);
    } finally {
      setIsFetchingChunks(false);
    }
  };

  const handleReprocessFont = async (book: TextbookFile) => {
    if (!book?.id || isReprocessingFont) return;
    setIsReprocessingFont(true);
    setReprocessProgress(15);
    pendingPollCountRef.current = 0;
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'reprocess',
        documentId: book.id,
        documentName: book.name,
        mode: 'unified',
        forceReparse: true,
        background: true,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể phục hồi font giáo trình.');
      let stats: any = cmdRes.data || {};
      if (stats?.status === 'started') {
        setReprocessProgress(Number(stats?.progress || 15));
        setTextbooks((prev) =>
          prev.map((item) =>
            item.id === book.id
              ? { ...item, status: 'extracting', progress: Number(stats?.progress || 15), errorMessage: undefined }
              : item
          )
        );
        const deadline = Date.now() + 15 * 60 * 1000;
        while (isMountedRef.current && Date.now() < deadline) {
          await new Promise((resolve) => setTimeout(resolve, 2000));
          if (!isMountedRef.current) return;
          const progRes = await apiClient.fetch(`${API_BASE}/documents/documents/${book.id}/progress`);
          if (!progRes.ok) continue;
          const progData = await progRes.json().catch(() => ({}));
          const progStatus = String(progData?.status || '').toLowerCase();
          const progPct = Number(progData?.progress ?? 0);
          if (Number.isFinite(progPct) && progPct > 0) {
            setReprocessProgress(Math.min(99, progPct));
          }
          if (progStatus === 'ready') {
            setReprocessProgress(100);
            stats = { ...stats, ...progData };
            break;
          }
          if (
            progStatus === 'error' ||
            progStatus === 'cancelled' ||
            progStatus === 'quarantined' ||
            progStatus === 'rejected_final'
          ) {
            throw new Error(progData?.errorMessage || progData?.error_message || 'Quá trình phục hồi font giáo trình gặp sự cố.');
          }
        }
      }
      if (!isMountedRef.current) return;
      await Promise.all([handleInspectChunks(book), fetchDocuments(true)]);
      const isDeep =
        stats?.mode === 'full_file_reparse_and_ocr' ||
        stats?.mode === 'deep_unified_reprocess' ||
        stats?.mode === 'vision_ai_reprocess' ||
        stats?.mode === 'unified';
      onShowToast(
        'success',
        'Đã phục hồi & quét lại giáo trình',
        `Xử lý lại ${stats?.chaptersCount || book.chaptersCount || 0} chương (${isDeep ? 'OCR & bóc tách file gốc' : 'chuẩn hóa dữ liệu chữ'}) và cập nhật RAG.`
      );
    } catch (err: any) {
      if (isMountedRef.current) {
        onShowToast('error', 'Không thể phục hồi font giáo trình', err?.message || 'Vui lòng thử lại.');
      }
    } finally {
      if (isMountedRef.current) {
        setIsReprocessingFont(false);
        setReprocessProgress(0);
      }
    }
  };

  const handleViewOriginalDocument = (book: TextbookFile, initialPage?: number) => {
    if (!book?.id) return;
    const docName = normalizeVietnameseLegacyFont(book.name || 'Tai_lieu_giao_trinh.pdf');
    const lower = docName.toLowerCase();
    const isWord = lower.endsWith('.docx') || lower.endsWith('.doc');
    const isPdf = lower.endsWith('.pdf');
    const docUrl = `${API_BASE}/documents/documents/${book.id}/download?inline=true`;
    const safeInitialPage =
      typeof initialPage === 'number' && Number.isFinite(initialPage) && initialPage > 0
        ? Math.floor(initialPage)
        : undefined;
    setPreviewDocumentFile({
      url: docUrl,
      name: docName,
      size: book.size || (book.totalPages ? `${book.totalPages} trang` : undefined),
      type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
      initialPage: safeInitialPage,
    });
  };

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
      if (detail.updatedDoc && detail.updatedDoc.id) {
        const raw = detail.updatedDoc;
        const docId = String(raw.id);
        const patchBook = (existing: TextbookFile): TextbookFile =>
          normalizeTextbook({ ...existing, ...raw });
        setTextbooks((prev) => prev.map((b) => (b.id === docId ? patchBook(b) : b)));
        setLibraryTextbooks((prev) => {
          const exists = prev.some((b) => b.id === docId);
          if (exists) {
            if (raw.isShared === false) {
              return prev.filter((b) => b.id !== docId);
            }
            return prev.map((b) => (b.id === docId ? patchBook(b) : b));
          }
          if (raw.isShared === true && raw.name) {
            return [normalizeTextbook(raw), ...prev];
          }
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
          (d) =>
            (docId && d.id === docId) ||
            (docName && String(d.name || '').toLowerCase().includes(docName))
        );

      let matched = findMatch();
      if (!matched && fetchDocumentsPromiseRef.current) {
        await fetchDocumentsPromiseRef.current.catch(() => {});
        matched = findMatch();
      }
      if (!matched && docId) {
        try {
          const detailRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(docId)}`);
          if (detailRes.ok) {
            matched = normalizeTextbook(await detailRes.json());
          }
        } catch {}
      }
      if (matched) {
        handleViewOriginalDocument(matched, validPage);
      }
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
  }, [fetchDocuments]);

  const handleSendDirectEmailShare = async (
    e: React.FormEvent,
    opts?: { attachFile?: boolean; recipientEmails?: string[]; targetBook?: TextbookFile }
  ) => {
    e.preventDefault();
    const effBook = opts?.targetBook || selectedBookForEmail;
    const parsedEmails = (opts?.recipientEmails && opts.recipientEmails.length > 0
      ? opts.recipientEmails
      : targetColleagueEmail.split(/[,;\s]+/)
    )
      .map((s) => s.trim())
      .filter(Boolean);
    const uniqueEmails = Array.from(new Set(parsedEmails.map((s) => s.toLowerCase())));
    if (uniqueEmails.length === 0 || !effBook) return;
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'share_email',
        documentId: effBook.id,
        documentName: effBook.name,
        recipientEmail: uniqueEmails[0],
        recipientEmails: uniqueEmails,
        message: shareEmailMessage.trim(),
        attachFile: Boolean(opts?.attachFile),
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể gửi email qua SMTP.');
      const payload = cmdRes.data;
      const sentList: string[] = Array.isArray(payload?.sent) ? payload.sent : uniqueEmails;
      const failedList: any[] = Array.isArray(payload?.failed) ? payload.failed : [];
      const verTag = effBook.versionNumber ? ` (v${effBook.versionNumber})` : '';
      const summaryMsg =
        sentList.length === 1
          ? `Đã gửi "${effBook.name}"${verTag} đến ${sentList[0]}. ${payload?.note || ''}`.trim()
          : `Đã gửi "${effBook.name}"${verTag} tới ${sentList.length}/${uniqueEmails.length} email.${failedList.length > 0 ? ` (${failedList.length} email lỗi)` : ''}`;
      onShowToast('success', 'Đã gửi email thành công', summaryMsg);
      setIsShareEmailModalOpen(false);
      setTargetColleagueEmail('');
      setShareEmailMessage('');
      setSelectedBookForEmail(null);
    } catch (err: any) {
      onShowToast('error', 'Gửi email thất bại', err?.message || 'Không thể gửi email qua SMTP.');
    }
  };

  const handleAbortUpload = useCallback(() => {
    if (activeXhrRef.current) {
      uploadAbortedRef.current = true;
      activeXhrRef.current.abort();
    }
  }, []);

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
      if (!cmdRes.ok) {
        throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể cập nhật trạng thái OCR.');
      }
      const data = cmdRes.data;
      seenOcrConfirmIdsRef.current.delete(docId);
      if (action === 'proceed') {
        pendingPollCountRef.current = 0;
      }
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
      if (!cmdRes.ok) {
        throw new Error(cmdRes.data?.detail || cmdRes.error || 'Vui lòng thử lại sau giây lát.');
      }
      const data = cmdRes.data;
      setTextbooks((prev) =>
        prev.map((item) =>
          item.id === book.id
            ? {
                ...item,
                status: 'cancelled',
                progress: 0,
                errorMessage: 'Đã dừng quét theo yêu cầu của bạn.',
              }
            : item
        )
      );
      onShowToast('info', 'Đã dừng xử lý tài liệu', data?.message || `Đã dừng quét "${book.name}".`);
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
      if (!cmdRes.ok) {
        throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể chạy quét lại tài liệu này.');
      }
      const data = cmdRes.data;
      setTextbooks((prev) =>
        prev.map((item) =>
          item.id === book.id
            ? {
                ...item,
                status: 'screening',
                progress: 10,
                errorMessage: undefined,
              }
            : item
        )
      );
      onShowToast('success', 'Đã khởi động quét lại', data?.message || `Đang quét lại giáo trình "${book.name}".`);
      await fetchDocuments(true);
    } catch (err: any) {
      onShowToast('error', 'Không thể quét lại', err?.message || 'Tệp gốc không còn trên máy chủ, vui lòng tải lên lại.');
    } finally {
      setRetryingDocId(null);
    }
  };

  return {
    textbooks, setTextbooks, libraryTextbooks, searchQuery, setSearchQuery,
    librarySearchQuery, setLibrarySearchQuery, inspectingBook, setInspectingBook,
    inspectingChunks, inspectingChunkItems, isFetchingChunks, isReprocessingFont, reprocessProgress, previewDocumentFile, setPreviewDocumentFile,
    isLoadingDocuments, isUploading, uploadProgressState,
    isShareEmailModalOpen, setIsShareEmailModalOpen, selectedBookForEmail, setSelectedBookForEmail,
    targetColleagueEmail, setTargetColleagueEmail, shareEmailMessage, setShareEmailMessage,
    duplicateModalData, setDuplicateModalData, isResolvingSimilar, openSimilarConfirmModal, handleResolveSimilar,
    deleteModalState, setDeleteModalState, isDeletingBook,
    fileInputRef, isEnterprise, isPro, planName,
    maxUploadMb, maxDocsLimit, activeDocsCount, scanLanguage, setScanLanguage, uploadGuardStatus,
    lineageModalBook, setLineageModalBook, lineageRefreshTick, setLineageRefreshTick,
    ocrConfirmBook, setOcrConfirmBook, isSubmittingOcrConfirm, retryingDocId,
    fetchDocuments, fetchUploadGuardStatus, handleUploadFiles, handleAbortUpload, handleConfirmOcr, handleCancelProcessing, handleRetryScan,
    handleSubmitAppeal, handleToggleShare,
    handleUseBook, handleDelete, handleInspectChunks, handleReprocessFont, handleViewOriginalDocument, handleSendDirectEmailShare
  };
}
