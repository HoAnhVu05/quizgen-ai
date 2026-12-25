import { TextbookFile } from '../types';

export type OcrPipelineFilter =
  | 'all'
  | 'not_upgraded'
  | 'upgraded'
  | 'worker_active'
  | 'rag_error';

export type DocFilterTarget = Pick<TextbookFile, 'status' | 'workerStatus'>;

export function isEligibleForBatchReprocess(doc: Pick<TextbookFile, 'status'>): boolean {
  const st = (doc.status || '').toLowerCase();
  return st !== 'quarantined' && st !== 'rejected_final';
}

export function matchesOcrPipelineFilter(
  doc: DocFilterTarget,
  filter: OcrPipelineFilter
): boolean {
  if (filter === 'all') return true;
  const st = (doc.status || '').toLowerCase();
  const worker = (doc.workerStatus || 'none').toLowerCase();

  switch (filter) {
    case 'upgraded':
      return worker === 'completed';
    case 'worker_active':
      return worker === 'queued' || worker === 'processing';
    case 'rag_error':
      return (
        st === 'error' ||
        st === 'awaiting_ocr_confirm' ||
        worker === 'failed' ||
        worker === 'revoked'
      );
    case 'not_upgraded':
      return (
        isEligibleForBatchReprocess(doc) &&
        worker !== 'completed' &&
        worker !== 'queued' &&
        worker !== 'processing'
      );
    default:
      return true;
  }
}

export function countOcrFilterBuckets(docs: DocFilterTarget[]): Record<OcrPipelineFilter, number> {
  const counts: Record<OcrPipelineFilter, number> = {
    all: docs.length,
    not_upgraded: 0,
    upgraded: 0,
    worker_active: 0,
    rag_error: 0,
  };
  for (const doc of docs) {
    if (matchesOcrPipelineFilter(doc, 'not_upgraded')) counts.not_upgraded += 1;
    if (matchesOcrPipelineFilter(doc, 'upgraded')) counts.upgraded += 1;
    if (matchesOcrPipelineFilter(doc, 'worker_active')) counts.worker_active += 1;
    if (matchesOcrPipelineFilter(doc, 'rag_error')) counts.rag_error += 1;
  }
  return counts;
}
