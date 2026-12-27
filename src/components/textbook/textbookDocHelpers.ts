import { TextbookFile } from '../../types';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export const ACTIVE_DOC_STATUSES = new Set(['uploading', 'screening', 'extracting', 'embedding']);

export interface UploadGuardStatus {
  strikePoints24h: number;
  unresolvedViolations24h: number;
  warningLevel: 'none' | 'warning' | 'cooldown';
  isCooldownActive: boolean;
  cooldownRemainingSeconds: number;
  cooldownUntil?: string | null;
  exemptFromRateLimit: boolean;
}

export interface DuplicateModalData {
  isOpen: boolean;
  type: 'exact' | 'similar_name' | 'similar_content';
  message: string;
  existingDocument: TextbookFile;
  newFileName?: string;
  pendingDocumentId?: string;
  similarMeta?: TextbookFile['similarMeta'];
}

export interface UploadProgressState {
  fileName: string;
  fileSize: string;
  progress: number;
  stage: string;
}

export interface PreviewDocumentState {
  url: string;
  name: string;
  size?: string;
  type?: string;
  initialPage?: number;
  allowDownload?: boolean;
}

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

export function clearAiGenDocsCache(userId?: string): void {
  try {
    const uid = userId || 'guest';
    sessionStorage.removeItem(`quizgen_aigen_docs_cache_${uid}`);
    sessionStorage.removeItem(`quizgen_aigen_chapters_cache_${uid}`);
  } catch {
    // ignore storage quota / privacy mode errors
  }
}

export function formatUploadedAt(input?: string): string {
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
}

export function normalizeTextbook(item: any): TextbookFile {
  return {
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
    userId: item.userId || item.user_id,
    isOwner: typeof (item.isOwner ?? item.is_owner) === 'boolean' ? Boolean(item.isOwner ?? item.is_owner) : undefined,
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
    workerProgress:
      typeof (item.workerProgress ?? item.worker_progress) === 'number'
        ? Number(item.workerProgress ?? item.worker_progress)
        : undefined,
    workerStage: item.workerStage || item.worker_stage || undefined,
    workerCompletedAt: item.workerCompletedAt || item.worker_completed_at || undefined,
  };
}

export async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const payload = await res.json();
    if (typeof payload?.detail === 'string') return payload.detail;
    if (typeof payload?.message === 'string') return payload.message;
  } catch {}
  return `Yêu cầu thất bại (${res.status})`;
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

export function isDocActiveOrQueued(b: TextbookFile): boolean {
  return (
    b.status === 'screening' ||
    b.status === 'uploading' ||
    b.status === 'extracting' ||
    b.status === 'embedding' ||
    b.workerStatus === 'queued' ||
    b.workerStatus === 'processing' ||
    Boolean(
      b.pendingVersion &&
        ['screening', 'uploading', 'extracting', 'embedding'].includes(b.pendingVersion.status)
    )
  );
}
