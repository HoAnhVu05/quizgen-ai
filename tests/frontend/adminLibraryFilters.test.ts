import { describe, expect, it } from 'vitest';
import {
  countOcrFilterBuckets,
  isEligibleForBatchReprocess,
  matchesOcrPipelineFilter,
} from '../../src/utils/adminLibraryFilters';

describe('adminLibraryFilters', () => {
  const sampleDocs = [
    { status: 'ready', workerStatus: 'completed' },
    { status: 'ready', workerStatus: 'none' },
    { status: 'ready', workerStatus: undefined },
    { status: 'error', workerStatus: 'none' },
    { status: 'ready', workerStatus: 'queued' },
    { status: 'ready', workerStatus: 'processing' },
    { status: 'ready', workerStatus: 'failed' },
    { status: 'quarantined', workerStatus: 'revoked' },
  ];

  it('classifies OCR upgrade & RAG states accurately without counting quarantined as not_upgraded', () => {
    expect(matchesOcrPipelineFilter(sampleDocs[0], 'upgraded')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[0], 'not_upgraded')).toBe(false);
    expect(matchesOcrPipelineFilter(sampleDocs[1], 'not_upgraded')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[2], 'not_upgraded')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[3], 'not_upgraded')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[3], 'rag_error')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[4], 'worker_active')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[5], 'not_upgraded')).toBe(false);
    expect(matchesOcrPipelineFilter(sampleDocs[6], 'not_upgraded')).toBe(true);
    expect(matchesOcrPipelineFilter(sampleDocs[6], 'rag_error')).toBe(true);
    expect(isEligibleForBatchReprocess(sampleDocs[7])).toBe(false);
    expect(matchesOcrPipelineFilter(sampleDocs[7], 'not_upgraded')).toBe(false);
    expect(matchesOcrPipelineFilter(sampleDocs[7], 'rag_error')).toBe(true);
  });

  it('computes accurate bucket counts in one pass', () => {
    const buckets = countOcrFilterBuckets(sampleDocs);
    expect(buckets).toEqual({
      all: 8,
      not_upgraded: 4,
      upgraded: 1,
      worker_active: 2,
      rag_error: 3,
    });
  });
});
