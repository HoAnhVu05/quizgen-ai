import React, { useEffect, useMemo, useState } from 'react';
import { BookOpen, X, RefreshCw, FileText, Wrench, AlertTriangle, Image as ImageIcon, ZoomIn, Search } from 'lucide-react';
import { TextbookFile } from '../../types';
import {
  assessVietnameseFontCorruption,
  cleanExtractedChunkPreview,
  normalizeVietnameseLegacyFont,
} from '../../utils/vietnameseFontUtils';
import MathRenderer from '../MathRenderer';
import { resolveImageUrl } from '../../services/apiClient';
import { formatWorkerDateTime, WorkerStatusBadge } from './WorkerStatusBadge';

export interface ChunkReaderImage {
  id?: string;
  url?: string;
  caption?: string;
  page?: number;
  pageNumber?: number;
}

export interface ChunkReaderItem {
  chunkId?: string;
  pageNumber: number;
  chapter: string;
  text: string;
  images?: ChunkReaderImage[];
}

export interface InspectChunksModalProps {
  inspectingBook: TextbookFile | null;
  onClose: () => void;
  isFetchingChunks: boolean;
  inspectingChunks: string[];
  inspectingChunkItems?: ChunkReaderItem[];
  onViewOriginal?: (book: TextbookFile) => void;
  isAdmin?: boolean;
  onReprocessFont?: (book: TextbookFile) => void | Promise<void>;
  isReprocessingFont?: boolean;
  reprocessProgress?: number;
  onRefresh?: () => void | Promise<void>;
}

interface InlineChunkImageEntry {
  img: ChunkReaderImage;
  origIndex: number;
  src: string;
}

const stripTrailingFigureIndexCollision = (haystack: string, needle: string): boolean => {
  if (!haystack || !needle) return false;
  const h = haystack.toLowerCase().trim();
  const n = needle.toLowerCase().trim();
  if (h === n) return true;
  let pos = 0;
  while ((pos = h.indexOf(n, pos)) !== -1) {
    const afterChar = h[pos + n.length] || '';
    // Tránh khớp nhầm "hình minh họa #5" vào "hình minh họa #50"
    if (!/\d$/.test(n) || !/\d/.test(afterChar)) {
      return true;
    }
    pos += n.length;
  }
  return false;
};

const buildFormattedBlockResult = (
  rawBlock: string,
  keyPrefix: string,
  chunkImages?: ChunkReaderImage[],
  onZoomImage?: (img: { url: string; caption?: string }) => void,
  chunkIdx: number = 0
): { nodes: React.ReactNode[]; usedImageIndices: Set<number> } => {
  const lines = rawBlock.split('\n');
  const out: React.ReactNode[] = [];
  const usedImageIndices = new Set<number>();
  const resolvedImages: InlineChunkImageEntry[] = (chunkImages || [])
    .map((img, origIndex) => ({
      img,
      origIndex,
      src: resolveImageUrl(img.url || ''),
    }))
    .filter((entry) => Boolean(entry.src));
  const figTagCount = lines.filter((l) => l.trim().startsWith('[HÌNH VẼ:')).length;
  let i = 0;

  while (i < lines.length) {
    const trimmed = lines[i].trim();
    if (!trimmed) {
      i += 1;
      continue;
    }

    // Thẻ mô tả hình vẽ từ Worker/Parser -> ghép ảnh thật inline đúng vị trí nếu có trong chunkImages
    if (trimmed.startsWith('[HÌNH VẼ:')) {
      const inner = trimmed.endsWith(']') ? trimmed.slice(1, -1) : trimmed.slice(1);
      const body = inner.replace(/^HÌNH VẼ:\s*/i, '').trim();
      const segs = body.split('|').map((s) => s.trim()).filter(Boolean);
      const captionPart = segs[0] || '';
      const extraMeta = segs.slice(1).join(' • ');

      let matched: InlineChunkImageEntry | undefined;
      if (resolvedImages.length > 0) {
        matched =
          resolvedImages.find(
            (e) =>
              !usedImageIndices.has(e.origIndex) &&
              (e.img.caption || '').trim().toLowerCase() === captionPart.toLowerCase()
          ) ||
          resolvedImages.find(
            (e) =>
              !usedImageIndices.has(e.origIndex) &&
              stripTrailingFigureIndexCollision(captionPart, (e.img.caption || '').trim())
          ) ||
          resolvedImages.find(
            (e) =>
              !usedImageIndices.has(e.origIndex) &&
              stripTrailingFigureIndexCollision((e.img.caption || '').trim(), captionPart)
          ) ||
          (figTagCount === 1
            ? resolvedImages.find((e) => !usedImageIndices.has(e.origIndex))
            : undefined);
      }

      if (matched) {
        usedImageIndices.add(matched.origIndex);
        const capText = matched.img.caption || captionPart || 'Hình minh họa';
        out.push(
          <div
            key={`${keyPrefix}-inline-fig-${i}`}
            className="my-2.5 rounded-xl border border-slate-200 bg-slate-50/90 overflow-hidden max-w-xl"
          >
            <button
              type="button"
              data-testid={`textbook-inspect-zoom-img-btn-${chunkIdx}-${matched.origIndex}`}
              onClick={() => onZoomImage?.({ url: matched!.src, caption: capText })}
              className="w-full block text-left cursor-pointer group"
              title="Bấm để phóng to hình minh họa"
            >
              <img
                src={matched.src}
                alt={capText}
                loading="lazy"
                className="w-full max-h-64 object-contain bg-white p-2"
              />
              <div className="px-3 py-2 bg-slate-50 border-t border-slate-200/80 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11.5px] font-semibold text-slate-800 truncate">{capText}</div>
                  {extraMeta && (
                    <div className="text-[10.5px] text-slate-500 line-clamp-2 mt-0.5">{extraMeta}</div>
                  )}
                </div>
                <ZoomIn className="w-3.5 h-3.5 text-slate-400 group-hover:text-[#008689] shrink-0" />
              </div>
            </button>
          </div>
        );
      } else {
        out.push(
          <div
            key={`${keyPrefix}-figtag-${i}`}
            className="my-1.5 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-teal-50/80 border border-teal-200/80 text-[11px] text-[#008689] font-medium"
          >
            <ImageIcon className="w-3.5 h-3.5 shrink-0" />
            <span>{inner}</span>
          </div>
        );
      }
      i += 1;
      continue;
    }

    // Markdown Table (ít nhất 2 dòng bắt đầu bằng |)
    if (trimmed.startsWith('|') && i + 1 < lines.length && lines[i + 1].trim().startsWith('|')) {
      const tableLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i].trim());
        i += 1;
      }
      const parsedRows = tableLines
        .filter((l) => !/^\|(?:\s*:?-+:?\s*\|)+\s*$/.test(l))
        .map((l) =>
          l
            .replace(/^\|/, '')
            .replace(/\|$/, '')
            .split('|')
            .map((c) => c.trim())
        );

      if (parsedRows.length > 0) {
        const header = parsedRows[0];
        const bodyRows = parsedRows.slice(1);
        out.push(
          <div key={`${keyPrefix}-tbl-${i}`} className="my-2.5 overflow-x-auto rounded-xl border border-slate-200">
            <table className="min-w-full text-[11.5px] text-left border-collapse">
              <thead className="bg-slate-100 text-slate-800 font-bold">
                <tr>
                  {header.map((cell, cIdx) => (
                    <th key={cIdx} className="px-3 py-2 border-b border-slate-200">
                      <MathRenderer content={cell} inline />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {bodyRows.map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-slate-50/70">
                    {row.map((cell, cIdx) => (
                      <td key={cIdx} className="px-3 py-1.5 text-slate-700 align-top">
                        <MathRenderer content={cell} inline />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      }
      continue;
    }

    // Tiêu đề Markdown (# Chương / ## Mục)
    if (trimmed.startsWith('### ') || trimmed.startsWith('## ') || trimmed.startsWith('# ')) {
      const cleanHeading = trimmed.replace(/^#{1,3}\s+/, '');
      out.push(
        <h5 key={`${keyPrefix}-hd-${i}`} className="font-extrabold text-slate-900 text-[13px] pt-1">
          <MathRenderer content={cleanHeading} inline />
        </h5>
      );
      i += 1;
      continue;
    }

    // Gom các dòng văn bản thường liên tiếp thành đoạn mượt
    const paraLines: string[] = [];
    while (i < lines.length) {
      const cur = lines[i].trim();
      if (!cur || cur.startsWith('[HÌNH VẼ:') || /^#{1,3}\s+/.test(cur)) {
        break;
      }
      // Chỉ ngắt đoạn khi gặp BẢNG Markdown thực sự (>= 2 dòng liên tiếp bắt đầu bằng '|')
      if (cur.startsWith('|') && i + 1 < lines.length && lines[i + 1].trim().startsWith('|')) {
        break;
      }
      paraLines.push(cur);
      i += 1;
    }
    if (paraLines.length > 0) {
      out.push(
        <div key={`${keyPrefix}-p-${i}`} className="text-[12.5px] text-slate-700 leading-relaxed whitespace-pre-line break-words">
          <MathRenderer content={paraLines.join('\n')} />
        </div>
      );
    } else {
      // Bảo vệ tuyệt đối: luôn tiến con trỏ i để không bao giờ kẹt vòng lặp vô hạn
      out.push(
        <div key={`${keyPrefix}-line-${i}`} className="text-[12.5px] text-slate-700 leading-relaxed whitespace-pre-line break-words">
          <MathRenderer content={trimmed} />
        </div>
      );
      i += 1;
    }
  }

  return { nodes: out, usedImageIndices };
};

export const renderFormattedBlock = (
  rawBlock: string,
  keyPrefix: string,
  chunkImages?: ChunkReaderImage[],
  onZoomImage?: (img: { url: string; caption?: string }) => void,
  chunkIdx: number = 0
): React.ReactNode => {
  return buildFormattedBlockResult(rawBlock, keyPrefix, chunkImages, onZoomImage, chunkIdx).nodes;
};

const CHUNK_PAGE_BATCH = 50;

const parseLegacyChunkString = (raw: string, idx: number): ChunkReaderItem => {
  const pageMatch = /^\[Trang\s+([^\]]+)\]\s*([\s\S]*)$/.exec(raw || '');
  if (!pageMatch) {
    return {
      chunkId: `legacy-${idx}`,
      pageNumber: idx + 1,
      chapter: 'Trích đoạn giáo trình',
      text: cleanExtractedChunkPreview(normalizeVietnameseLegacyFont(raw || '')),
      images: [],
    };
  }
  const pg = Number.parseInt(pageMatch[1], 10);
  const pageNumber = Number.isFinite(pg) ? pg : idx + 1;
  const rest = pageMatch[2].trim();
  const firstLine = rest.split('\n')[0] || '';
  const isHeadingPrefix = /^(?:Chương|Chapter|Phần|Part|Bài|Module|Mục|Unit|Lesson|Chủ đề)\b/i.test(firstLine);
  let splitIdx = firstLine.indexOf(': ');
  if (isHeadingPrefix && splitIdx > 0) {
    const candidateWindow = firstLine.slice(0, 100);
    let cursor = splitIdx;
    while (cursor > 0) {
      const nextColon = candidateWindow.indexOf(': ', cursor + 2);
      if (nextColon < 0) break;
      if (/[.?!]\s/.test(candidateWindow.slice(0, nextColon))) break;
      cursor = nextColon;
    }
    splitIdx = cursor;
  }
  if (splitIdx > 0) {
    const chapter = rest.slice(0, splitIdx).trim();
    const body = rest.slice(splitIdx + 2).trim();
    return {
      chunkId: `legacy-${idx}`,
      pageNumber,
      chapter: normalizeVietnameseLegacyFont(chapter || 'Trích đoạn giáo trình'),
      text: cleanExtractedChunkPreview(normalizeVietnameseLegacyFont(body)),
      images: [],
    };
  }
  return {
    chunkId: `legacy-${idx}`,
    pageNumber,
    chapter: 'Trích đoạn giáo trình',
    text: cleanExtractedChunkPreview(normalizeVietnameseLegacyFont(rest)),
    images: [],
  };
};

export const InspectChunksModal: React.FC<InspectChunksModalProps> = ({
  inspectingBook, onClose, isFetchingChunks, inspectingChunks, inspectingChunkItems,
  onViewOriginal, isAdmin = false, onReprocessFont, isReprocessingFont = false, reprocessProgress, onRefresh,
}) => {
  const [zoomedImage, setZoomedImage] = useState<{ url: string; caption?: string } | null>(null);
  const [filterQuery, setFilterQuery] = useState('');
  const [visibleCount, setVisibleCount] = useState(CHUNK_PAGE_BATCH);

  useEffect(() => { setFilterQuery(''); setVisibleCount(CHUNK_PAGE_BATCH); setZoomedImage(null); }, [inspectingBook?.id]);
  useEffect(() => {
    if (!inspectingBook) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (zoomedImage) setZoomedImage(null);
      else if (!isReprocessingFont) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [inspectingBook, zoomedImage, isReprocessingFont, onClose]);

  const normalizedItems: ChunkReaderItem[] = useMemo(() => {
    if (Array.isArray(inspectingChunkItems) && inspectingChunkItems.length > 0) {
      return inspectingChunkItems.map((it) => ({
        ...it,
        chapter: normalizeVietnameseLegacyFont(String(it.chapter || 'Nội dung chung')),
        text: cleanExtractedChunkPreview(normalizeVietnameseLegacyFont(String(it.text || ''))),
      }));
    }
    if (!Array.isArray(inspectingChunks) || inspectingChunks.length === 0) {
      return [];
    }
    return inspectingChunks.map((raw, idx) => parseLegacyChunkString(raw, idx));
  }, [inspectingChunkItems, inspectingChunks]);

  const filteredItems = useMemo(() => {
    const clean = filterQuery.trim().toLowerCase();
    if (!clean) return normalizedItems;
    return normalizedItems.filter(
      (item) =>
        item.chapter.toLowerCase().includes(clean) ||
        item.text.toLowerCase().includes(clean) ||
        `trang ${item.pageNumber}`.includes(clean)
    );
  }, [normalizedItems, filterQuery]);

  const visibleItems = useMemo(() => filteredItems.slice(0, visibleCount), [filteredItems, visibleCount]);
  const corruptionReport = useMemo(() => assessVietnameseFontCorruption(normalizedItems.map((i) => i.text)), [normalizedItems]);

  if (!inspectingBook) return null;

  return (
    <div
      data-testid="textbook-inspect-modal"
      data-doc-id={inspectingBook.id}
      className="fixed inset-0 z-[65] bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={() => { if (!isReprocessingFont) onClose(); }}
    >
      <div
        className="bg-white w-full max-w-3xl rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[88vh]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-[#f8fbfc]">
          <div className="flex items-center space-x-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#e0f7fa] border border-[#008689]/25 text-[#008689] flex items-center justify-center shrink-0">
              <BookOpen className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="font-bold text-slate-900 text-sm truncate">{normalizeVietnameseLegacyFont(inspectingBook.name)}</h3>
                <WorkerStatusBadge
                  workerStatus={inspectingBook.workerStatus}
                  workerProgress={inspectingBook.workerProgress}
                  workerCompletedAt={inspectingBook.workerCompletedAt}
                  compact
                />
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">
                {inspectingBook.totalPages} trang • {inspectingBook.chaptersCount} chương • Bản đọc sạch (KaTeX &amp; Hình ảnh)
                {inspectingBook.workerStatus === 'completed' && inspectingBook.workerCompletedAt
                  ? ` • Nâng cấp lúc ${formatWorkerDateTime(inspectingBook.workerCompletedAt)}`
                  : ''}
              </p>
            </div>
          </div>
          <button
            data-testid="textbook-inspect-close-btn"
            onClick={onClose}
            className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100 transition-colors cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 flex-1 bg-slate-50/40">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Nội dung giáo trình đã bóc tách sạch theo thứ tự trang
              </span>
              {!isFetchingChunks && normalizedItems.length > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] border border-teal-200 text-[10.5px] font-bold">
                  Hiển thị {visibleItems.length}/{filteredItems.length} đoạn
                </span>
              )}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {normalizedItems.length > 0 && (
                <div className="relative">
                  <Search className="w-3 h-3 text-slate-400 absolute left-2.5 top-2" />
                  <input
                    type="text"
                    data-testid="textbook-inspect-filter-input"
                    value={filterQuery}
                    onChange={(e) => {
                      setFilterQuery(e.target.value);
                      setVisibleCount(CHUNK_PAGE_BATCH);
                    }}
                    placeholder="Lọc chương, trang, từ khóa..."
                    className="pl-7 pr-2.5 py-1 text-[11px] rounded-lg border border-slate-200 bg-white focus:outline-none focus:border-[#008689] text-slate-700 w-44 sm:w-52"
                  />
                </div>
              )}
              {isFetchingChunks && (
                <span className="text-[11px] text-[#008689] flex items-center space-x-1 font-mono">
                  <RefreshCw className="w-3 h-3 animate-spin" />
                  <span>Đang tải bản đọc...</span>
                </span>
              )}
              {onRefresh && (
                <button
                  data-testid="textbook-inspect-refresh-btn"
                  type="button"
                  disabled={isFetchingChunks}
                  onClick={() => void onRefresh()}
                  className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 text-[11px] font-semibold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                  title="Tải lại nội dung mới nhất sau khi hệ thống hoặc Worker nâng cấp"
                >
                  <RefreshCw className={`w-3 h-3 ${isFetchingChunks ? 'animate-spin' : ''}`} />
                  <span>Làm mới</span>
                </button>
              )}
            </div>
          </div>

          {!isFetchingChunks && corruptionReport.isCorrupted && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-900 flex items-start justify-between gap-3">
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">Phát hiện lỗi bảng font / lệch CMap tiếng Việt trong dữ liệu trích đoạn</p>
                  <p className="text-[11px] text-rose-700 mt-0.5">
                    Từ lỗi mẫu: {corruptionReport.sampleWords.join(', ')} ({corruptionReport.brokenCount}+ từ).{' '}
                    {isAdmin && onReprocessFont
                      ? 'Bấm sửa để chạy lại OCR & cập nhật RAG cho cuốn này.'
                      : 'Thầy/Cô có thể bấm nút (!) Báo cáo để Quản trị viên chạy phục hồi tài liệu này.'}
                  </p>
                </div>
              </div>
              {isAdmin && onReprocessFont && (
                <button
                  data-testid="textbook-inspect-reprocess-banner-btn"
                  type="button"
                  disabled={isReprocessingFont}
                  onClick={() => void onReprocessFont(inspectingBook)}
                  className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-bold text-[11px] shrink-0 disabled:opacity-60 cursor-pointer inline-flex items-center gap-1"
                >
                  {isReprocessingFont ? <RefreshCw className="w-3 h-3 animate-spin" /> : <Wrench className="w-3 h-3" />}
                  <span>{isReprocessingFont ? 'Đang phục hồi...' : 'Sửa lỗi ngay'}</span>
                </button>
              )}
            </div>
          )}

          {!isFetchingChunks && normalizedItems.length === 0 && (
            <div className="text-center py-8 text-slate-400 text-xs">
              {inspectingBook.status === 'ready'
                ? 'Tài liệu chưa có đoạn trích văn bản nào để hiển thị.'
                : 'Nội dung giáo trình đang trong tiến trình xử lý mục lục.'}
            </div>
          )}

          {!isFetchingChunks && normalizedItems.length > 0 && filteredItems.length === 0 && (
            <div className="text-center py-8 text-slate-400 text-xs">
              Không tìm thấy đoạn trích nào khớp với từ khóa &ldquo;{filterQuery}&rdquo;.
            </div>
          )}

          {visibleItems.map((item, idx) => {
            const { nodes: blockNodes, usedImageIndices } = buildFormattedBlockResult(
              item.text,
              item.chunkId || `chunk-${idx}`,
              item.images,
              setZoomedImage,
              idx
            );
            const remainingImages = Array.isArray(item.images)
              ? item.images
                  .map((im, imIdx) => ({ im, imIdx }))
                  .filter(({ imIdx }) => !usedImageIndices.has(imIdx))
              : [];

            return (
              <div
                key={item.chunkId || idx}
                className="p-4 bg-white border border-slate-200/80 rounded-2xl shadow-sm space-y-2.5"
              >
                <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-100">
                  <span className="text-[11px] font-bold text-[#008689] truncate">{item.chapter}</span>
                  <span className="shrink-0 px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-mono text-[10.5px] font-bold">
                    Trang {item.pageNumber}
                  </span>
                </div>

                <div className="space-y-1.5">{blockNodes}</div>

                {remainingImages.length > 0 && (
                  <div className="pt-2 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {remainingImages.map(({ im, imIdx }) => {
                      const imgSrc = resolveImageUrl(im.url || '');
                      if (!imgSrc) return null;
                      return (
                        <div
                          key={im.id || `${idx}-img-${imIdx}`}
                          className="group relative rounded-xl border border-slate-200 bg-slate-50 overflow-hidden"
                        >
                          <button
                            type="button"
                            data-testid={`textbook-inspect-zoom-img-btn-${idx}-${imIdx}`}
                            onClick={() => setZoomedImage({ url: imgSrc, caption: im.caption })}
                            className="w-full block text-left cursor-pointer"
                            title="Bấm để phóng to hình minh họa"
                          >
                            <img
                              src={imgSrc}
                              alt={im.caption || 'Hình minh họa'}
                              loading="lazy"
                              className="w-full max-h-44 object-contain bg-white p-1.5"
                            />
                            <div className="px-2.5 py-1.5 bg-slate-50 border-t border-slate-200/70 flex items-center justify-between gap-2">
                              <span className="text-[10.5px] text-slate-600 truncate">
                                {im.caption || `Hình minh họa trang ${item.pageNumber}`}
                              </span>
                              <ZoomIn className="w-3.5 h-3.5 text-slate-400 group-hover:text-[#008689] shrink-0" />
                            </div>
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}

          {!isFetchingChunks && visibleCount < filteredItems.length && (
            <div className="pt-1 flex justify-center">
              <button
                type="button"
                data-testid="textbook-inspect-load-more-btn"
                onClick={() => setVisibleCount((prev) => prev + CHUNK_PAGE_BATCH)}
                className="px-4 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 text-xs font-bold shadow-sm transition-colors cursor-pointer"
              >
                Xem thêm đoạn ({filteredItems.length - visibleCount} đoạn còn lại)
              </button>
            </div>
          )}
        </div>

        <div className="p-4 border-t border-slate-100 bg-slate-50 flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            {onViewOriginal && (
              <button
                data-testid="textbook-inspect-view-original-btn"
                type="button"
                onClick={() => {
                  const target = inspectingBook;
                  onClose();
                  onViewOriginal(target);
                }}
                className="px-3.5 py-2 bg-[#e0f7fa] hover:bg-[#b2ebf2] text-[#008689] border border-[#008689]/30 rounded-xl text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>Xem file gốc (PDF/Word)</span>
              </button>
            )}
            {isAdmin && onReprocessFont && (
              <button
                data-testid="textbook-inspect-reprocess-btn"
                type="button"
                disabled={isReprocessingFont || isFetchingChunks}
                onClick={() => void onReprocessFont(inspectingBook)}
                className="px-3.5 py-2 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-xl text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5 disabled:opacity-60"
                title="Chỉ Quản trị viên: Chạy lại bộ lọc 4 tầng & OCR trang lỗi CMap, cập nhật lại dữ liệu RAG"
              >
                {isReprocessingFont ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Wrench className="w-3.5 h-3.5" />}
                <span>
                  {isReprocessingFont
                    ? `Đang quét sửa font${typeof reprocessProgress === 'number' && reprocessProgress > 0 ? ` (${reprocessProgress}%)` : ''}...`
                    : 'Quét & Sửa lỗi font (Admin)'}
                </span>
              </button>
            )}
          </div>
          <button
            data-testid="textbook-inspect-footer-close-btn"
            onClick={onClose}
            className="px-4 py-2 bg-slate-900 text-white rounded-xl text-xs font-bold hover:bg-slate-800 transition-colors cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </div>

      {zoomedImage && (
        <div
          data-testid="textbook-inspect-image-lightbox"
          className="fixed inset-0 z-[75] bg-slate-950/80 flex items-center justify-center p-6"
          onClick={() => setZoomedImage(null)}
        >
          <div
            className="relative max-w-4xl max-h-[88vh] bg-white rounded-2xl overflow-hidden shadow-2xl border border-slate-200 flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-4 py-2.5 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <span className="text-xs font-bold text-slate-800 truncate">{zoomedImage.caption || 'Hình minh họa giáo trình'}</span>
              <button
                type="button"
                data-testid="textbook-inspect-zoom-close-btn"
                onClick={() => setZoomedImage(null)}
                className="p-1 rounded-lg text-slate-500 hover:bg-slate-200 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-3 bg-white overflow-auto flex items-center justify-center">
              <img src={zoomedImage.url} alt={zoomedImage.caption || 'Zoom'} className="max-h-[75vh] object-contain" />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default InspectChunksModal;
