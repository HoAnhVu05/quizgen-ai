import { TextbookFile } from '../../types';
import apiClient from '../../services/apiClient';
import { ACTIVE_DOC_STATUSES, API_BASE } from './textbookDocHelpers';

interface PollSingleDocCtx {
  book: TextbookFile;
  patchBookAcrossLists: (docId: string, patch: Partial<TextbookFile>) => void;
  openSimilarConfirmModal: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
  setOcrConfirmBook: React.Dispatch<React.SetStateAction<TextbookFile | null>>;
  seenOcrConfirmIdsRef: React.MutableRefObject<Set<string>>;
  seenSimilarConfirmIdsRef: React.MutableRefObject<Set<string>>;
  seenParseWarnIdsRef: React.MutableRefObject<Set<string>>;
  onWarn: (title: string, message: string) => void;
}

const TERMINAL_POLL_STATUSES = [
  'ready',
  'error',
  'cancelled',
  'awaiting_ocr_confirm',
  'awaiting_lineage_confirm',
  'quarantined',
  'rejected_final',
];

export async function pollSingleTextbookProgress(ctx: PollSingleDocCtx): Promise<boolean> {
  const { book } = ctx;
  const pv = book.pendingVersion;
  const isPollingPendingVersion = Boolean(pv && pv.id && ACTIVE_DOC_STATUSES.has(pv.status));
  const pollDocId = isPollingPendingVersion && pv ? pv.id : book.id;

  const progRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(pollDocId)}/progress`);
  if (!progRes.ok) return false;
  const progData = await progRes.json();

  if (isPollingPendingVersion && pv) {
    const nextPvStatus = (progData?.status || pv.status) as TextbookFile['status'];
    const rawPvProg = typeof progData?.progress === 'number' ? progData.progress : pv.progress;
    const nextPvProg =
      ACTIVE_DOC_STATUSES.has(pv.status) && ACTIVE_DOC_STATUSES.has(nextPvStatus)
        ? Math.max(Number(pv.progress || 0), Number(rawPvProg || 0))
        : Number(rawPvProg || 0);
    const incomingPvSimilar = progData?.similarMeta || progData?.similar_meta;
    const incomingPvOcr = progData?.ocrMeta || progData?.ocr_meta;
    const finished = TERMINAL_POLL_STATUSES.includes(nextPvStatus);
    if (nextPvProg !== pv.progress || nextPvStatus !== pv.status || Boolean(incomingPvSimilar) || Boolean(incomingPvOcr)) {
      const patchedPv = {
        ...pv,
        status: nextPvStatus,
        progress: nextPvProg,
        errorMessage:
          nextPvStatus === 'ready'
            ? undefined
            : progData?.errorMessage || progData?.error_message || pv.errorMessage,
        similarMeta: incomingPvSimilar || pv.similarMeta,
        ocrMeta: incomingPvOcr || pv.ocrMeta,
      };
      const patchedParent: TextbookFile = { ...book, pendingVersion: patchedPv };
      ctx.patchBookAcrossLists(book.id, patchedParent);
      if (nextPvStatus === 'awaiting_lineage_confirm' && patchedPv.similarMeta && !ctx.seenSimilarConfirmIdsRef.current.has(pv.id)) {
        ctx.seenSimilarConfirmIdsRef.current.add(pv.id);
        ctx.openSimilarConfirmModal(pv.id, pv.name, patchedPv.similarMeta, patchedParent);
      }
      if (nextPvStatus === 'awaiting_ocr_confirm' && !ctx.seenOcrConfirmIdsRef.current.has(pv.id)) {
        ctx.seenOcrConfirmIdsRef.current.add(pv.id);
        ctx.setOcrConfirmBook({ ...patchedParent, id: pv.id, name: pv.name, status: 'awaiting_ocr_confirm', ocrMeta: patchedPv.ocrMeta });
      }
    }
    return finished;
  }

  const nextStatus = (progData?.status || book.status) as TextbookFile['status'];
  const nextWorkerStatus = progData?.workerStatus || progData?.worker_status || book.workerStatus;
  const nextWorkerProgress =
    typeof (progData?.workerProgress ?? progData?.worker_progress) === 'number'
      ? Number(progData?.workerProgress ?? progData?.worker_progress)
      : book.workerProgress;
  const incomingOcrMeta = progData?.ocrMeta || progData?.ocr_meta;
  const incomingSimilarMeta = progData?.similarMeta || progData?.similar_meta;
  const nextOcrMeta = incomingOcrMeta || book.ocrMeta;
  const nextSimilarMeta = incomingSimilarMeta || book.similarMeta;
  const hasIncomingOcrOrSimilar = Boolean(incomingOcrMeta || incomingSimilarMeta);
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
  const finished =
    workerJustFinished ||
    (book.status !== 'ready' && nextStatus === 'ready') ||
    ['error', 'cancelled', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'quarantined', 'rejected_final'].includes(nextStatus);

  if (
    progData &&
    (nextProg !== book.progress ||
      nextStatus !== book.status ||
      nextWorkerStatus !== book.workerStatus ||
      nextWorkerProgress !== book.workerProgress ||
      hasIncomingOcrOrSimilar ||
      nextModReason !== book.moderationReason ||
      nextModCategory !== book.moderationCategory)
  ) {
    const patchedBook: TextbookFile = {
      ...book,
      status: nextStatus,
      progress: nextProg,
      errorMessage:
        nextStatus === 'ready'
          ? undefined
          : progData.errorMessage || progData.error_message || book.errorMessage,
      moderationReason: nextModReason,
      moderationCategory: nextModCategory,
      totalPages: progData.totalPages || book.totalPages,
      chaptersCount: progData.chaptersCount || book.chaptersCount,
      ocrMeta: nextOcrMeta,
      similarMeta: nextSimilarMeta,
      workerStatus: nextWorkerStatus,
      workerProgress: nextWorkerProgress,
      workerStage: progData?.workerStage || progData?.worker_stage || book.workerStage,
      workerCompletedAt: progData?.workerCompletedAt || progData?.worker_completed_at || book.workerCompletedAt,
    };
    ctx.patchBookAcrossLists(book.id, patchedBook);
    if (nextStatus === 'awaiting_ocr_confirm' && !ctx.seenOcrConfirmIdsRef.current.has(book.id)) {
      ctx.seenOcrConfirmIdsRef.current.add(book.id);
      ctx.setOcrConfirmBook(patchedBook);
    }
    if (
      nextStatus === 'awaiting_lineage_confirm' &&
      nextSimilarMeta &&
      !ctx.seenSimilarConfirmIdsRef.current.has(book.id)
    ) {
      ctx.seenSimilarConfirmIdsRef.current.add(book.id);
      ctx.openSimilarConfirmModal(book.id, patchedBook.name, nextSimilarMeta, patchedBook);
    }
    if (
      nextStatus === 'ready' &&
      !ctx.seenParseWarnIdsRef.current.has(book.id) &&
      (patchedBook.ocrMeta?.parseWarnings?.length || (patchedBook.ocrMeta?.unsupportedMathTypeCount || 0) > 0)
    ) {
      ctx.seenParseWarnIdsRef.current.add(book.id);
      ctx.onWarn(
        'Lưu ý công thức khi đọc Word',
        patchedBook.ocrMeta?.parseWarnings?.[0] ||
          `Tệp "${patchedBook.name}" có ${patchedBook.ocrMeta?.unsupportedMathTypeCount} công thức MathType cũ (.wmf/.emf) không thể tự dịch sang chữ.`
      );
    }
  }
  return finished;
}
