import React, { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle, Download, ExternalLink, Eye, EyeOff,
  Loader2, MapPin, RefreshCw, ShieldAlert, X,
} from 'lucide-react';
import apiClient, { resolveApiUrl } from '../../services/apiClient';
import { DocxRichBlock, extractDocxBlocksWithMedia } from '../docpreview/docxRichMediaParser';
import { ModerationEvidenceList } from './ModerationEvidenceList';
import { ModerationInlineDocxViewer } from './ModerationInlineDocxViewer';
import {
  CAT_BADGE_MAP,
  collectViolationPages,
  ModerationEvidenceResponse,
  normalizeDocExt,
} from './moderationViolationHelpers';

export interface ModerationViolationModalProps {
  documentId: string | null;
  documentName?: string;
  initialFocusPage?: number | null;
  onClose: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const ModerationViolationModal: React.FC<ModerationViolationModalProps> = ({
  documentId,
  documentName,
  initialFocusPage = null,
  onClose,
  onShowToast,
}) => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<ModerationEvidenceResponse | null>(null);
  const [revealSensitive, setRevealSensitive] = useState(false);
  const [openingPdf, setOpeningPdf] = useState(false);
  const [openingDocx, setOpeningDocx] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [activePage, setActivePage] = useState<number | null>(initialFocusPage);
  const [inlinePdfViewer, setInlinePdfViewer] = useState<{ blobUrl: string; page: number | null } | null>(null);
  const [inlineDocxViewer, setInlineDocxViewer] = useState<{ blocks: DocxRichBlock[]; page: number | null; mediaPath: string | null } | null>(null);
  const docxBlocksCacheRef = useRef<{ docId: string; blocks: DocxRichBlock[] } | null>(null);
  const bodyScrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => { setActivePage(initialFocusPage); }, [initialFocusPage]);

  const closeInlinePdfViewer = useCallback(() => {
    setInlinePdfViewer((prev) => {
      if (prev?.blobUrl) URL.revokeObjectURL(prev.blobUrl);
      return null;
    });
    setInlineDocxViewer(null);
  }, []);

  useEffect(() => {
    return () => {
      setInlinePdfViewer((prev) => {
        if (prev?.blobUrl) URL.revokeObjectURL(prev.blobUrl);
        return null;
      });
    };
  }, [documentId]);

  const fetchEvidence = useCallback(async () => {
    if (!documentId) return;
    setLoading(true);
    setError(null);
    setRevealSensitive(false);
    closeInlinePdfViewer();
    try {
      const res = await apiClient.get<ModerationEvidenceResponse>(
        `/documents/${encodeURIComponent(documentId)}/moderation-evidence`
      );
      setData(res);
    } catch (err: any) {
      setError(err?.message || 'Không thể tải chi tiết vị trí vi phạm.');
    } finally {
      setLoading(false);
    }
  }, [documentId, closeInlinePdfViewer]);

  useEffect(() => {
    if (!documentId) { setData(null); closeInlinePdfViewer(); return; }
    void fetchEvidence();
  }, [documentId, fetchEvidence, closeInlinePdfViewer]);

  useEffect(() => {
    if (!documentId) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [documentId, onClose]);

  if (!documentId || typeof document === 'undefined') return null;

  const isSensitive = ['nsfw_explicit', 'harmful_spam', 'spam_ads_scam'].includes(data?.moderationCategory || '');
  const catMeta = CAT_BADGE_MAP[data?.moderationCategory || ''] || {
    label: data?.moderationCategory || 'Chưa đạt chuẩn',
    cls: 'bg-slate-100 text-slate-700 border-slate-200',
  };
  const normalizedExt = normalizeDocExt(data?.ext, data?.name || documentName);
  const isPdf = normalizedExt === 'pdf';
  const isDocx = normalizedExt === 'docx';

  const scrollToViolationPage = (page: number) => {
    setActivePage(page);
    const root = bodyScrollRef.current;
    if (!root) return;
    const previewEl = root.querySelector(`[data-violation-preview-page="${page}"]`) as HTMLElement | null;
    const itemEl = root.querySelector(`[data-violation-item-page="${page}"]`) as HTMLElement | null;
    (previewEl || itemEl)?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
  };

  const openDocxAtLocation = async (page?: number | null, mediaPath?: string | null) => {
    setOpeningDocx(true);
    try {
      let blocks = docxBlocksCacheRef.current?.docId === documentId ? docxBlocksCacheRef.current.blocks : null;
      if (!blocks) {
        const url = resolveApiUrl(`/api/v1/documents/${encodeURIComponent(documentId)}/quarantine-preview`);
        const res = await apiClient.fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        blocks = await extractDocxBlocksWithMedia(await res.arrayBuffer());
        docxBlocksCacheRef.current = { docId: documentId, blocks };
      }
      setInlineDocxViewer({ blocks, page: page && page > 0 ? page : null, mediaPath: mediaPath || null });
      bodyScrollRef.current?.scrollTo?.({ top: 0, behavior: 'smooth' });
    } catch (err: any) {
      onShowToast?.('error', 'Không mở được tệp Word', err?.message || 'Tệp gốc không còn khả dụng.');
    } finally {
      setOpeningDocx(false);
    }
  };

  const openPdfAtPage = async (page?: number | null) => {
    setOpeningPdf(true);
    const previewWin = window.open('about:blank', '_blank');
    try {
      const url = resolveApiUrl(`/api/v1/documents/${encodeURIComponent(documentId)}/quarantine-preview`);
      const res = await apiClient.fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blobUrl = URL.createObjectURL(new Blob([await res.blob()], { type: 'application/pdf' }));
      if (previewWin && !previewWin.closed) {
        previewWin.location.href = page && page > 0 ? `${blobUrl}#page=${page}` : blobUrl;
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
      } else {
        setInlinePdfViewer((prev) => {
          if (prev?.blobUrl) URL.revokeObjectURL(prev.blobUrl);
          return { blobUrl, page: page && page > 0 ? page : null };
        });
        onShowToast?.(
          'info',
          'Đã mở PDF ngay trong cửa sổ',
          'Trình duyệt chặn mở tab mới nên hệ thống đã hiển thị trực tiếp tệp PDF ở bên trong.'
        );
      }
    } catch (err: any) {
      if (previewWin && !previewWin.closed) previewWin.close();
      onShowToast?.('error', 'Không mở được PDF', err?.message || 'Tệp gốc không còn khả dụng.');
    } finally {
      setOpeningPdf(false);
    }
  };

  const downloadOriginal = async () => {
    setDownloading(true);
    try {
      const url = resolveApiUrl(`/api/v1/documents/${encodeURIComponent(documentId)}/quarantine-preview?download=1`);
      const res = await apiClient.fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blobUrl = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = data?.name || documentName || `${documentId}.${normalizedExt || 'docx'}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 30_000);
    } catch (err: any) {
      onShowToast?.('error', 'Tải tệp thất bại', err?.message || 'Không thể tải tệp gốc.');
    } finally {
      setDownloading(false);
    }
  };

  const evidenceItems = data?.evidence?.items || [];
  const inlinePages = data?.inlinePreviewPages || [];
  const summaryText = (data?.evidence?.summary || data?.moderationReason || '').trim();
  const strikeNotice = (data?.strikeNotice || data?.evidence?.strikeNotice || '').trim();
  const locationPages = collectViolationPages(evidenceItems, inlinePages);
  const primaryMediaPath = evidenceItems.find((it) => Boolean(it.mediaPath))?.mediaPath || null;
  const targetPdfPage =
    locationPages.length > 0
      ? activePage && locationPages.includes(activePage)
        ? activePage
        : locationPages[0]
      : null;
  const blurCls = isSensitive && !revealSensitive ? 'blur-sm select-none' : '';
  const hasAnyImage = evidenceItems.some((it) => Boolean(it.thumbnailBase64)) || inlinePages.some((pg) => Boolean(pg.imageBase64));
  const hasSensitiveSnippet = isSensitive && (evidenceItems.some((it) => Boolean((it.snippet || '').trim())) || inlinePages.some((pg) => Boolean((pg.text || '').trim())));
  const showToggleReveal = hasAnyImage || hasSensitiveSnippet;

  return createPortal(
    <div data-testid="moderation-violation-modal" onClick={onClose} className="fixed inset-0 z-[140] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div onClick={(e) => e.stopPropagation()} className="bg-white w-full max-w-2xl max-h-[88vh] rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0" />
              <h3 className="text-sm font-extrabold text-[#142B45]">Chi tiết vị trí vi phạm</h3>
              {data && <span className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold border ${catMeta.cls}`}>{catMeta.label}</span>}
              {data?.moderationConfidence != null && <span className="text-[10.5px] font-mono text-slate-500">Tin cậy AI: {data.moderationConfidence}%</span>}
            </div>
            <p className="text-xs text-slate-500 truncate" title={data?.name || documentName || documentId}>
              {data?.name || documentName || documentId}{data?.totalPages ? ` • ${data.totalPages} trang` : ''}
            </p>
          </div>
          <button type="button" data-testid="moderation-violation-close-btn" onClick={onClose} className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer shrink-0" title="Đóng cửa sổ">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div ref={bodyScrollRef} className="flex-1 overflow-y-auto p-5 space-y-4">
          {inlinePdfViewer && (
            <div className="rounded-xl border border-[#008689]/40 bg-slate-100 overflow-hidden">
              <div className="px-3 py-2 bg-teal-50 border-b border-teal-200 flex items-center justify-between text-[11px]">
                <span className="font-bold text-[#006f72]">
                  Xem trực tiếp PDF gốc{inlinePdfViewer.page ? ` — Trang ${inlinePdfViewer.page}` : ''}
                </span>
                <button
                  type="button"
                  data-testid="moderation-violation-inline-pdf-close-btn"
                  onClick={closeInlinePdfViewer}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white border border-teal-200 text-slate-700 hover:bg-slate-100 font-semibold cursor-pointer"
                >
                  <X className="w-3 h-3" />
                  <span>Đóng khung PDF</span>
                </button>
              </div>
              <iframe
                key={`${inlinePdfViewer.blobUrl}-${inlinePdfViewer.page || 0}`}
                title={data?.name || documentName || 'PDF gốc'}
                src={`${inlinePdfViewer.blobUrl}#page=${inlinePdfViewer.page || 1}&toolbar=1`}
                className="w-full h-[420px] border-0 bg-white"
              />
            </div>
          )}

          {inlineDocxViewer && (
            <ModerationInlineDocxViewer
              blocks={inlineDocxViewer.blocks}
              fileName={data?.name || documentName || 'Tài liệu Word'}
              focusPage={inlineDocxViewer.page}
              focusMediaPath={inlineDocxViewer.mediaPath}
              isSensitive={isSensitive}
              revealSensitive={revealSensitive}
              onRevealSensitive={() => setRevealSensitive(true)}
              onClose={() => setInlineDocxViewer(null)}
            />
          )}

          {loading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
              <span>Đang tải bằng chứng kiểm duyệt...</span>
            </div>
          ) : error ? (
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs text-rose-700 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                data-testid="moderation-violation-retry-btn"
                onClick={() => void fetchEvidence()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-rose-200 text-rose-700 hover:bg-rose-100 font-semibold cursor-pointer"
              >
                <RefreshCw className="w-3 h-3" />
                <span>Thử lại</span>
              </button>
            </div>
          ) : data ? (
            <>
              <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-3.5 text-xs text-slate-700 leading-relaxed space-y-2.5">
                <p><strong className="text-slate-900">Lý do chặn:</strong> {summaryText || 'Tài liệu không đạt tiêu chuẩn kiểm duyệt học liệu.'}</p>
                {strikeNotice && (
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-50 border border-amber-200 text-[11px] font-semibold text-amber-800">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-600" />
                    <span>{strikeNotice}</span>
                  </div>
                )}
                {(locationPages.length > 0 || showToggleReveal) && (
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {locationPages.map((p) => (
                        <button
                          key={p}
                          type="button"
                          data-testid={`moderation-violation-page-chip-${p}`}
                          onClick={() => scrollToViolationPage(p)}
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold border cursor-pointer ${
                            targetPdfPage === p ? 'bg-[#008689] text-white border-[#008689]' : 'bg-white text-slate-700 border-slate-200 hover:border-[#008689]'
                          }`}
                        >
                          <MapPin className="w-3 h-3" /><span>Trang {p}</span>
                        </button>
                      ))}
                    </div>
                    {showToggleReveal && (
                      <button
                        type="button"
                        data-testid="moderation-violation-toggle-blur-btn"
                        onClick={() => setRevealSensitive((prev) => !prev)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-white border border-slate-200 text-slate-700 hover:border-[#008689] cursor-pointer"
                      >
                        {revealSensitive ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                        <span>{revealSensitive ? 'Ẩn nội dung gốc' : 'Hiện nội dung gốc'}</span>
                      </button>
                    )}
                  </div>
                )}
              </div>

              <ModerationEvidenceList
                evidenceItems={evidenceItems}
                inlinePages={inlinePages}
                summaryText={summaryText}
                targetPdfPage={targetPdfPage}
                hasPhysicalFile={Boolean(data.hasPhysicalFile)}
                isPdf={isPdf}
                isDocx={isDocx}
                isSensitive={isSensitive}
                revealSensitive={revealSensitive}
                blurCls={blurCls}
                onRevealSensitive={() => setRevealSensitive(true)}
                onJumpToPage={(page, mediaPath) => {
                  if (page) setActivePage(page);
                  if (isPdf && data.hasPhysicalFile) {
                    void openPdfAtPage(page);
                  } else if (isDocx && data.hasPhysicalFile) {
                    void openDocxAtLocation(page, mediaPath || primaryMediaPath);
                  } else if (page) {
                    scrollToViolationPage(page);
                  }
                }}
              />
            </>
          ) : null}
        </div>

        <div className="px-5 py-3 border-t border-slate-100 bg-slate-50/60 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div className="flex flex-wrap items-center gap-2">
            {data?.hasPhysicalFile && isPdf && (
              <button type="button" data-testid="moderation-violation-open-pdf-btn" disabled={openingPdf} onClick={() => void openPdfAtPage(targetPdfPage)} className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold cursor-pointer disabled:opacity-50">
                {openingPdf ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ExternalLink className="w-3.5 h-3.5" />}
                <span>{targetPdfPage != null ? `Mở đúng Trang ${targetPdfPage}` : 'Mở xem tệp PDF gốc'}</span>
              </button>
            )}
            {data?.hasPhysicalFile && isDocx && (
              <button type="button" data-testid="moderation-violation-open-docx-btn" disabled={openingDocx} onClick={() => void openDocxAtLocation(targetPdfPage, primaryMediaPath)} className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold cursor-pointer disabled:opacity-50">
                {openingDocx ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ExternalLink className="w-3.5 h-3.5" />}
                <span>{targetPdfPage != null ? `Mở đúng Trang ${targetPdfPage} (DOCX)` : 'Mở xem tệp DOCX gốc'}</span>
              </button>
            )}
            {data?.hasPhysicalFile && (
              <button type="button" data-testid="moderation-violation-download-btn" disabled={downloading} onClick={() => void downloadOriginal()} className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 text-xs font-semibold cursor-pointer disabled:opacity-50">
                {downloading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                <span>Tải tệp gốc ({normalizedExt ? `.${normalizedExt}` : 'file'})</span>
              </button>
            )}
            {data && !data.hasPhysicalFile && (
              <span className="text-[11px] text-slate-500 italic">
                Tệp gốc đã được dọn khỏi máy chủ — chỉ lưu bằng chứng kiểm duyệt
              </span>
            )}
          </div>
          <button type="button" data-testid="moderation-violation-done-btn" onClick={onClose} className="h-8 px-3.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold cursor-pointer">
            Đóng
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};

export default ModerationViolationModal;
