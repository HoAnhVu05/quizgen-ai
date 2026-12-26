import React, { useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, FileText, Loader2, Maximize2, Minimize2, Search } from 'lucide-react';
import { apiClient } from '../../services/apiClient';
import { MathRenderer } from '../MathRenderer';
import { cleanExtractedChunkPreview, normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export interface InlineSourceDocReaderProps {
  docId: string;
  docName: string;
  initialPage?: number;
  apiBase: string;
  onOpenFullModal: () => void;
  isFullscreen?: boolean;
  onToggleFullscreen?: () => void;
}

interface ReaderChunk {
  id: string;
  pageNumber: number;
  chapter: string;
  text: string;
}

export const InlineSourceDocReader: React.FC<InlineSourceDocReaderProps> = ({
  docId,
  docName,
  initialPage = 1,
  apiBase,
  onOpenFullModal,
  isFullscreen = false,
  onToggleFullscreen,
}) => {
  const isPdf = useMemo(() => (docName || '').toLowerCase().endsWith('.pdf'), [docName]);
  const [readerTab, setReaderTab] = useState<'pdf' | 'text'>(() => {
    if (!isPdf) return 'text';
    if (typeof window !== 'undefined' && window.innerWidth < 768) return 'text';
    return 'pdf';
  });
  const [pageInput, setPageInput] = useState<string>(String(initialPage || 1));
  const [activePdfPage, setActivePdfPage] = useState<number>(initialPage || 1);
  const [pageJumpNonce, setPageJumpNonce] = useState<number>(0);
  const [pageNotice, setPageNotice] = useState<string>('');
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string>('');
  const [isLoadingPdf, setIsLoadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState('');
  const [pdfRetryNonce, setPdfRetryNonce] = useState(0);

  const [chunks, setChunks] = useState<ReaderChunk[]>([]);
  const [isLoadingChunks, setIsLoadingChunks] = useState(false);
  const [chunkSearch, setChunkSearch] = useState('');
  const chunkListRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setPageInput(String(initialPage || 1));
    setActivePdfPage(initialPage || 1);
    setPageNotice('');
  }, [initialPage, docId]);

  useEffect(() => {
    if (!isPdf) {
      setReaderTab('text');
      setPdfBlobUrl('');
    } else {
      setPdfBlobUrl('');
    }
  }, [docId, isPdf]);

  useEffect(() => {
    if (readerTab !== 'text' || chunks.length === 0 || !chunkListRef.current) return;
    const targetPage = Math.max(1, Number(initialPage || activePdfPage || 1));
    const container = chunkListRef.current;
    const exact = container.querySelector(`[data-chunk-page="${targetPage}"]`) as HTMLElement | null;
    if (exact) {
      exact.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    const items = Array.from(container.querySelectorAll('[data-chunk-page]')) as HTMLElement[];
    const fallback = items.find((el) => Number(el.dataset.chunkPage || '0') >= targetPage);
    if (fallback) {
      fallback.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [readerTab, chunks.length, initialPage, activePdfPage]);

  useEffect(() => {
    if (!docId || !isPdf || readerTab !== 'pdf') return;
    let revokedUrl = '';
    let cancelled = false;
    setIsLoadingPdf(true);
    setPdfError('');

    apiClient
      .fetch(`${apiBase}/documents/documents/${encodeURIComponent(docId)}/stream`)
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        if (cancelled) return;
        revokedUrl = URL.createObjectURL(blob);
        setPdfBlobUrl(revokedUrl);
      })
      .catch(() => {
        if (!cancelled) {
          setPdfError('Không tải được khung PDF nhúng trực tiếp. Vui lòng thử tải lại hoặc chuyển sang bản Văn bản sạch.');
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoadingPdf(false);
      });

    return () => {
      cancelled = true;
      if (revokedUrl) URL.revokeObjectURL(revokedUrl);
    };
  }, [docId, isPdf, readerTab, apiBase, pdfRetryNonce]);

  useEffect(() => {
    if (!docId || readerTab !== 'text' || chunks.length > 0) return;
    let cancelled = false;
    setIsLoadingChunks(true);
    apiClient
      .fetch(`${apiBase}/rag/documents/${encodeURIComponent(docId)}/chunks?limit=120`)
      .then((res) => (res.ok ? res.json() : null))
      .then((payload) => {
        if (cancelled || !payload) return;
        const raw = Array.isArray(payload) ? payload : payload?.chunks || [];
        setChunks(
          raw.map((c: any, idx: number) => ({
            id: String(c?.id || `chunk-${idx}`),
            pageNumber: Number(c?.metadata?.page_number ?? c?.pageNumber ?? 1) || 1,
            chapter: normalizeVietnameseLegacyFont(String(c?.metadata?.chapter ?? c?.chapter ?? '')),
            text: cleanExtractedChunkPreview(String(c?.text ?? c?.textSnippet ?? '')),
          }))
        );
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setIsLoadingChunks(false);
      });
    return () => {
      cancelled = true;
    };
  }, [docId, readerTab, apiBase, chunks.length]);

  useEffect(() => {
    setChunks([]);
  }, [docId]);

  const filteredChunks = useMemo(() => {
    const q = chunkSearch.trim().toLowerCase();
    if (!q) return chunks;
    return chunks.filter(
      (c) =>
        c.text.toLowerCase().includes(q) ||
        c.chapter.toLowerCase().includes(q) ||
        String(c.pageNumber) === q
    );
  }, [chunks, chunkSearch]);

  const handleJumpToPage = (targetPage: number) => {
    setActivePdfPage(targetPage);
    setPageJumpNonce((n) => n + 1);
    setPageNotice('');
    if (readerTab === 'text' && chunks.length > 0) {
      if (chunkSearch.trim()) {
        setChunkSearch('');
      }
      setTimeout(() => {
        const exact = chunks.find((c) => c.pageNumber === targetPage);
        const nearest =
          exact ||
          chunks.reduce(
            (best, cur) =>
              Math.abs(cur.pageNumber - targetPage) < Math.abs(best.pageNumber - targetPage) ? cur : best,
            chunks[0]
          );
        if (nearest && chunkListRef.current) {
          const el = chunkListRef.current.querySelector<HTMLElement>(`[data-chunk-id="${nearest.id}"]`);
          el?.scrollIntoView({ behavior: 'smooth', block: 'start' });
          if (!exact) {
            setPageNotice(`Không có đoạn trích trang ${targetPage}, đã chuyển tới trang gần nhất (${nearest.pageNumber}).`);
          }
        }
      }, 40);
    }
  };

  return (
    <div className={isFullscreen ? 'flex-1 min-h-0 flex flex-col gap-2.5' : 'space-y-3'}>
      <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-xl p-2 shrink-0">
        <div className="inline-flex bg-white p-0.5 rounded-lg border border-slate-200 text-[11px] font-bold">
          {isPdf && (
            <button
              data-testid="review-reader-tab-pdf-btn"
              type="button"
              onClick={() => setReaderTab('pdf')}
              className={`px-2.5 py-1 rounded-md cursor-pointer inline-flex items-center gap-1 ${
                readerTab === 'pdf' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <FileText className="w-3 h-3" />
              <span>PDF gốc</span>
            </button>
          )}
          <button
            data-testid="review-reader-tab-text-btn"
            type="button"
            onClick={() => setReaderTab('text')}
            className={`px-2.5 py-1 rounded-md cursor-pointer inline-flex items-center gap-1 ${
              readerTab === 'text' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <BookOpen className="w-3 h-3" />
            <span>Văn bản sạch</span>
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = Number.parseInt(pageInput, 10);
              if (Number.isFinite(parsed) && parsed >= 1) {
                handleJumpToPage(parsed);
              }
            }}
            className="flex items-center gap-1"
          >
            <span className="text-[11px] text-slate-500">Trang:</span>
            <input
              data-testid="review-reader-page-input"
              type="number"
              min={1}
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value)}
              className="w-14 px-1.5 py-0.5 text-center text-[11px] font-bold border border-slate-200 rounded bg-white focus:outline-none focus:border-[#008689]"
            />
            <button
              data-testid="review-reader-page-go-btn"
              type="submit"
              className="px-2.5 py-0.5 rounded bg-white border border-slate-200 hover:bg-teal-50 text-[11px] font-bold text-[#008689] cursor-pointer transition-colors"
            >
              Tới
            </button>
          </form>
          <button
            data-testid="review-reader-fullscreen-btn"
            type="button"
            onClick={onToggleFullscreen || onOpenFullModal}
            className={`px-2.5 py-1 rounded-lg border text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5 transition-colors ${
              isFullscreen
                ? 'bg-slate-900 hover:bg-slate-800 text-white border-slate-900'
                : 'bg-white border-slate-200 hover:bg-teal-50 text-slate-700 hover:text-[#008689]'
            }`}
            title={isFullscreen ? 'Thu nhỏ thoát chế độ toàn màn hình (Esc)' : 'Mở đọc song song 2 nửa toàn màn hình'}
          >
            {isFullscreen ? <Minimize2 className="w-3 h-3" /> : <Maximize2 className="w-3 h-3" />}
            <span>{isFullscreen ? 'Thu nhỏ (Esc)' : 'Toàn màn hình'}</span>
          </button>
          {isPdf && (
            <button
              data-testid="review-reader-open-newtab-btn"
              type="button"
              onClick={() => {
                if (pdfBlobUrl) {
                  window.open(`${pdfBlobUrl}#page=${activePdfPage}`, '_blank', 'noopener,noreferrer');
                } else {
                  onOpenFullModal();
                }
              }}
              className="px-2.5 py-1 rounded-lg border border-teal-200 bg-teal-50 hover:bg-teal-100 text-xs font-semibold text-[#006d70] cursor-pointer inline-flex items-center gap-1 transition-colors"
              title="Mở tệp PDF gốc trong tab mới để đọc trên điện thoại hoặc màn hình riêng"
            >
              <FileText className="w-3 h-3" />
              <span>Mở tab mới</span>
            </button>
          )}
        </div>
      </div>

      {pageNotice && (
        <div className="px-3 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] text-amber-800 font-medium shrink-0">
          {pageNotice}
        </div>
      )}

      {readerTab === 'pdf' ? (
        <div
          className={`${
            isFullscreen ? 'flex-1 min-h-0 h-full' : 'h-[640px]'
          } rounded-xl border border-slate-200 bg-slate-100 overflow-hidden relative flex items-center justify-center`}
        >
          {isLoadingPdf ? (
            <div className="flex flex-col items-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-5 h-5 animate-spin text-[#008689]" />
              <span>Đang tải giáo trình gốc (trang {activePdfPage})...</span>
            </div>
          ) : pdfError ? (
            <div className="p-5 flex flex-col items-center gap-3 text-center max-w-sm">
              <p className="text-xs text-amber-700 font-medium">{pdfError}</p>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <button
                  data-testid="review-reader-retry-pdf-btn"
                  type="button"
                  onClick={() => setPdfRetryNonce((n) => n + 1)}
                  className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer"
                >
                  Thử tải lại PDF
                </button>
                <button
                  data-testid="review-reader-switch-text-btn"
                  type="button"
                  onClick={() => setReaderTab('text')}
                  className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold cursor-pointer"
                >
                  Chuyển sang Văn bản sạch
                </button>
              </div>
            </div>
          ) : pdfBlobUrl ? (
            <iframe
              key={`${docId}-${activePdfPage}-${pageJumpNonce}`}
              title={docName}
              src={`${pdfBlobUrl}#page=${activePdfPage}&view=FitH`}
              className="w-full h-full border-0"
            />
          ) : (
            <div className="p-4 text-xs text-slate-500">Chưa chọn tệp PDF.</div>
          )}
        </div>
      ) : (
        <div className={isFullscreen ? 'flex-1 min-h-0 flex flex-col gap-2' : 'space-y-2'}>
          <div className="relative shrink-0">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              data-testid="review-reader-search-input"
              type="text"
              value={chunkSearch}
              onChange={(e) => setChunkSearch(e.target.value)}
              placeholder="Tìm từ khóa, chương hoặc số trang trong sách..."
              className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
            />
          </div>
          <div
            ref={chunkListRef}
            className={`${isFullscreen ? 'flex-1 min-h-0' : 'h-[590px]'} overflow-y-auto space-y-2.5 pr-1`}
          >
            {isLoadingChunks ? (
              <div className="flex items-center justify-center gap-2 py-12 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
                <span>Đang tải nội dung từng đoạn của giáo trình...</span>
              </div>
            ) : filteredChunks.length === 0 ? (
              <div className="text-center py-10 text-xs text-slate-400">
                Không có đoạn văn bản phù hợp.
              </div>
            ) : (
              filteredChunks.map((c) => (
                <div
                  key={c.id}
                  data-chunk-id={c.id}
                  data-chunk-page={c.pageNumber}
                  className={`p-3 rounded-xl border text-xs leading-relaxed ${
                    c.pageNumber === activePdfPage
                      ? 'bg-teal-50/70 border-[#008689]/40'
                      : 'bg-slate-50 border-slate-200/80'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1 text-[10px] font-bold text-[#008689]">
                    <span className="truncate">{c.chapter || 'Nội dung giáo trình'}</span>
                    <span className="px-1.5 py-0.5 rounded bg-white border border-teal-200 shrink-0">
                      Trang {c.pageNumber}
                    </span>
                  </div>
                  <div className="text-slate-700 whitespace-pre-line break-words">
                    <MathRenderer content={c.text} />
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
