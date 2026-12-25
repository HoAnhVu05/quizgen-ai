import React from 'react';
import { AlertTriangle, Clock, Cpu, Sparkles } from 'lucide-react';
import { TextbookFile } from '../../types';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export interface ParsedChunkReaderResult {
  items: Array<{
    chunkId?: string;
    pageNumber: number;
    chapter: string;
    text: string;
    images?: Array<{ id?: string; url?: string; caption?: string }>;
  }>;
  totalChunks: number;
  patchedMeta: Partial<TextbookFile>;
}

export function formatWorkerDateTime(iso?: string | null): string {
  if (!iso) return 'Chưa có';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return String(iso);
  return dt.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function parseDocumentChunksPayload(payload: any): ParsedChunkReaderResult {
  const rawChunks = Array.isArray(payload) ? payload : (payload?.chunks ?? []);
  const items = Array.isArray(rawChunks)
    ? rawChunks.map((c: any, idx: number) => ({
        chunkId: String(c?.chunkId ?? c?.id ?? `chunk-${idx}`),
        pageNumber: Number(c?.metadata?.page_number ?? c?.pageNumber ?? idx + 1) || 1,
        chapter: normalizeVietnameseLegacyFont(String(c?.metadata?.chapter ?? c?.chapter ?? 'Không rõ chương')),
        text: normalizeVietnameseLegacyFont(String(c?.text ?? c?.textSnippet ?? '')),
        images: Array.isArray(c?.images)
          ? c.images
          : Array.isArray(c?.associated_images)
            ? c.associated_images
            : [],
      }))
    : [];

  const patchedMeta: Partial<TextbookFile> = {};
  if (payload && !Array.isArray(payload)) {
    if (payload.documentName) patchedMeta.name = normalizeVietnameseLegacyFont(String(payload.documentName));
    if (typeof payload.totalPages === 'number' && payload.totalPages > 0) patchedMeta.totalPages = payload.totalPages;
    if (typeof payload.chaptersCount === 'number' && payload.chaptersCount >= 0) patchedMeta.chaptersCount = payload.chaptersCount;
    if (payload.workerStatus) patchedMeta.workerStatus = String(payload.workerStatus);
    if (typeof payload.workerProgress === 'number') patchedMeta.workerProgress = payload.workerProgress;
    if (payload.workerStage) patchedMeta.workerStage = String(payload.workerStage);
    if (payload.workerCompletedAt) patchedMeta.workerCompletedAt = String(payload.workerCompletedAt);
  }

  return {
    items,
    totalChunks: Number(payload?.totalChunks ?? items.length) || items.length,
    patchedMeta,
  };
}

export const WorkerStatusBadge: React.FC<{
  workerStatus?: string;
  workerProgress?: number;
  workerCompletedAt?: string;
  compact?: boolean;
}> = ({ workerStatus, workerProgress, workerCompletedAt, compact = false }) => {
  const status = (workerStatus || 'none').toLowerCase();
  if (status === 'none' || !status) return null;

  if (status === 'completed') {
    const doneTime = workerCompletedAt ? ` (${formatWorkerDateTime(workerCompletedAt)})` : '';
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full font-bold bg-teal-50 text-[#008689] border border-teal-200 ${
          compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-[10.5px]'
        }`}
        title={`Tài liệu đã được GPU/OCR Worker nâng cấp bản đọc & RAG${doneTime}`}
      >
        <Sparkles className="w-3 h-3 shrink-0" />
        <span>Đã nâng cấp OCR/LaTeX</span>
      </span>
    );
  }

  if (status === 'processing') {
    const pct = typeof workerProgress === 'number' ? Math.max(5, Math.min(99, workerProgress)) : 5;
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full font-bold bg-blue-50 text-blue-700 border border-blue-200 ${
          compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-[10.5px]'
        }`}
        title="Worker đang xử lý OCR, công thức LaTeX & cắt hình minh họa"
      >
        <Cpu className="w-3 h-3 animate-spin shrink-0" />
        <span>Đang nâng cấp GPU ({pct}%)</span>
      </span>
    );
  }

  if (status === 'queued') {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full font-bold bg-indigo-50 text-indigo-700 border border-indigo-200 ${
          compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-[10.5px]'
        }`}
        title="Đang chờ máy trạm GPU/OCR Worker nhận xử lý sâu"
      >
        <Clock className="w-3 h-3 shrink-0" />
        <span>Chờ Worker OCR/LaTeX</span>
      </span>
    );
  }

  if (status === 'failed' || status === 'revoked') {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-full font-bold bg-rose-50 text-rose-700 border border-rose-200 ${
          compact ? 'px-2 py-0.5 text-[10px]' : 'px-2.5 py-0.5 text-[10.5px]'
        }`}
        title={status === 'revoked' ? 'Bị thu hồi do hậu kiểm Worker' : 'Worker xử lý sâu thất bại'}
      >
        <AlertTriangle className="w-3 h-3 shrink-0" />
        <span>{status === 'revoked' ? 'Thu hồi hậu kiểm' : 'Nâng cấp Worker lỗi'}</span>
      </span>
    );
  }

  return null;
};
