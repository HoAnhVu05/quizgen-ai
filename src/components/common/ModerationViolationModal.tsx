import React, { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle, CopyCheck, Download, ExternalLink, Eye, EyeOff,
  FileText, Image as ImageIcon, Info, Loader2, MapPin, ShieldAlert, X,
} from 'lucide-react';
import apiClient, { resolveApiUrl } from '../../services/apiClient';

interface EvidenceItem {
  type: string;
  page?: number | null;
  tileIndex?: number | null;
  matchedTerm?: string;
  snippet?: string;
  score?: number | null;
  note?: string;
  thumbnailBase64?: string;
}

interface ModerationEvidenceResponse {
  documentId: string;
  name: string;
  ext: string;
  status: string;
  totalPages: number;
  moderationCategory: string;
  moderationReason: string;
  strikeNotice?: string;
  moderationConfidence?: number | null;
  hasPhysicalFile: boolean;
  evidence: {
    evidenceVersion?: number;
    summary: string;
    strikeNotice?: string;
    category: string;
    totalPages: number;
    items: EvidenceItem[];
  };
  inlinePreviewPages: Array<{ page: number; text: string; imageBase64?: string }>;
}

export interface ModerationViolationModalProps {
  documentId: string | null;
  documentName?: string;
  initialFocusPage?: number | null;
  onClose: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const CAT_BADGE_MAP: Record<string, { label: string; cls: string }> = {
  nsfw_explicit: { label: 'Nội dung 18+ / Nhạy cảm', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  harmful_spam: { label: 'Spam / Độc hại', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  spam_ads_scam: { label: 'Quảng cáo / Lừa đảo', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  repeat_evasion_similar: { label: 'Tái tải đối phó tệp cấm', cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  manga_comic: { label: 'Truyện tranh / Manga', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  fiction_novel: { label: 'Tiểu thuyết giải trí', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  unrelated_junk: { label: 'Phi học thuật / Rác', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
};

function renderHighlighted(snippet: string, term?: string): React.ReactNode {
  const cleanTerm = (term || '').trim();
  if (!cleanTerm) return snippet;
  const escaped = cleanTerm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return snippet.split(new RegExp(`(${escaped})`, 'gi')).map((part, idx) =>
    part.toLowerCase() === cleanTerm.toLowerCase() ? (
      <mark key={idx} className="bg-rose-200/80 text-rose-950 font-bold rounded px-0.5">{part}</mark>
    ) : (
      <React.Fragment key={idx}>{part}</React.Fragment>
    )
  );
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
  const [downloading, setDownloading] = useState(false);
  const [activePage, setActivePage] = useState<number | null>(initialFocusPage);

  useEffect(() => { setActivePage(initialFocusPage); }, [initialFocusPage]);

  const fetchEvidence = useCallback(async () => {
    if (!documentId) return;
    setLoading(true);
    setError(null);
    setRevealSensitive(false);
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
  }, [documentId]);

  useEffect(() => {
    if (!documentId) { setData(null); return; }
    void fetchEvidence();
  }, [documentId, fetchEvidence]);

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
  const isPdf = (data?.ext || '').toLowerCase() === 'pdf';

  const openPdfAtPage = async (page?: number | null) => {
    setOpeningPdf(true);
    const previewWin = window.open('about:blank', '_blank');
    try {
      const url = resolveApiUrl(`/api/v1/documents/${encodeURIComponent(documentId)}/quarantine-preview`);
      const res = await apiClient.fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blobUrl = URL.createObjectURL(new Blob([await res.blob()], { type: 'application/pdf' }));
      if (previewWin && !previewWin.closed) previewWin.location.href = page && page > 0 ? `${blobUrl}#page=${page}` : blobUrl;
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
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
      a.download = data?.name || documentName || `${documentId}.${data?.ext || 'docx'}`;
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
  const locationPages = Array.from(new Set(evidenceItems.map((it) => it.page).filter((p): p is number => typeof p === 'number' && p > 0))).sort((a, b) => a - b);
  const targetPdfPage = locationPages.length > 0 ? (activePage && locationPages.includes(activePage) ? activePage : locationPages[0]) : null;
  const blurCls = isSensitive && !revealSensitive ? 'blur-sm select-none' : '';
  const hasAnyImage = evidenceItems.some((it) => Boolean(it.thumbnailBase64)) || inlinePages.some((pg) => Boolean(pg.imageBase64));
  const hasSensitiveSnippet = isSensitive && (evidenceItems.some((it) => Boolean((it.snippet || '').trim())) || inlinePages.some((pg) => Boolean((pg.text || '').trim())));
  const showToggleReveal = hasAnyImage || hasSensitiveSnippet;
  const hasEvidenceContent = evidenceItems.length > 0 || inlinePages.length > 0;

  return createPortal(
    <div data-testid="moderation-violation-modal" onClick={onClose} className="fixed inset-0 z-[140] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4">
      <div onClick={(e) => e.stopPropagation()} className="bg-white w-full max-w-2xl max-h-[88vh] rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden">
        {/* Header */}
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

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {loading ? (
            <div className="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
              <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
              <span>Đang tải bằng chứng kiểm duyệt...</span>
            </div>
          ) : error ? (
            <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 text-xs text-rose-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : data ? (
            <>
              {/* Khối 1 — Lý do chặn */}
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
                          onClick={() => setActivePage(p)}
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

              {/* Khối 2 — Bằng chứng thực tế (1 khối duy nhất, không lặp summary) */}
              <div className="space-y-2.5">
                <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
                  Bằng chứng thực tế{evidenceItems.length > 0 ? ` (${evidenceItems.length})` : ''}
                </h4>

                {!hasEvidenceContent ? (
                  <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-4 text-xs text-slate-600 flex items-start gap-2.5">
                    <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                    <span className="leading-relaxed">
                      Chưa có tọa độ trang tự động cho tệp kiểm duyệt cũ — bấm{' '}
                      <strong className="text-slate-800">{isPdf ? 'Mở xem tệp PDF gốc' : 'Tải tệp gốc'}</strong>{' '}
                      bên dưới để đối chiếu trực tiếp.
                    </span>
                  </div>
                ) : (
                  <>
                    {evidenceItems.map((item, idx) => {
                      const isDup = item.type === 'duplicate_hash' || item.type === 'repeat_similar';
                      const isVisual = item.type === 'visual_image';
                      const cleanSnippet = (item.snippet || '').trim();
                      const showSnippet =
                        Boolean(cleanSnippet) &&
                        !(isVisual && item.thumbnailBase64) &&
                        cleanSnippet !== summaryText;
                      const locBadge = [
                        item.page ? `Trang ${item.page}` : '',
                        item.tileIndex ? `Ô #${item.tileIndex}` : '',
                      ].filter(Boolean).join(' · ');

                      return (
                        <div key={`${item.type}-${idx}`} className={`rounded-xl border p-3 space-y-2 ${targetPdfPage && item.page === targetPdfPage ? 'border-[#008689] bg-teal-50/25' : 'border-slate-200 bg-white'}`}>
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                            <span className="font-bold text-slate-800 inline-flex items-center gap-1.5">
                              {isVisual ? <ImageIcon className="w-3.5 h-3.5 text-rose-500" /> : isDup ? <CopyCheck className="w-3.5 h-3.5 text-amber-600" /> : <FileText className="w-3.5 h-3.5 text-[#008689]" />}
                              <span>{item.note || (locBadge ? `${locBadge} — vị trí vi phạm` : 'Bằng chứng ghi nhận')}</span>
                            </span>
                            <div className="flex items-center gap-1.5">
                              {locBadge && <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-semibold text-[10px]">{locBadge}</span>}
                              {item.score != null && item.score > 0 && <span className="font-mono text-[10.5px] text-slate-500">{item.score}%</span>}
                            </div>
                          </div>

                          {isDup && (
                            <p className="text-xs text-slate-700 bg-amber-50/70 border border-amber-200/80 rounded-lg px-3 py-2">
                              Tệp cấm đối chiếu: <strong className="text-slate-900">{item.matchedTerm || 'Không rõ tên'}</strong>
                              {item.score != null && item.score > 0 ? ` · Tương đồng ${item.score}%` : ''}
                            </p>
                          )}

                          {showSnippet && !isDup && (
                            <p className={`text-xs text-slate-700 leading-relaxed whitespace-pre-wrap break-words bg-slate-50 rounded-lg p-2.5 border border-slate-100 transition-all ${blurCls}`}>
                              {renderHighlighted(cleanSnippet, item.matchedTerm)}
                            </p>
                          )}

                          {item.thumbnailBase64 && (
                            <div className="relative flex justify-center overflow-hidden rounded-xl border border-slate-200 bg-slate-50/60 p-1">
                              <img
                                src={`data:image/jpeg;base64,${item.thumbnailBase64}`}
                                alt={item.note || 'Ảnh vi phạm'}
                                className={`max-h-72 w-auto object-contain rounded-xl border border-slate-200 mx-auto transition-all ${isSensitive && !revealSensitive ? 'blur-md scale-[1.02]' : ''}`}
                              />
                              {isSensitive && !revealSensitive && (
                                <button
                                  type="button"
                                  data-testid={`moderation-violation-reveal-img-btn-${idx}`}
                                  onClick={() => setRevealSensitive(true)}
                                  className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-slate-900/25 text-white text-xs font-bold cursor-pointer hover:bg-slate-900/35 transition-colors"
                                >
                                  <Eye className="w-5 h-5" />
                                  <span>Nội dung nhạy cảm — Bấm để xem đối chiếu</span>
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}

                    {inlinePages.map((pg) => (
                      <div key={`pg-${pg.page}`} className="rounded-xl border border-slate-200/90 bg-slate-50/70 p-3 space-y-2">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="font-bold text-[#142B45]">Trang {pg.page} (Đối chiếu trực tiếp)</span>
                        </div>
                        {pg.imageBase64 && (
                          <div className="relative flex justify-center overflow-hidden rounded-xl border border-slate-200 bg-white p-1">
                            <img
                              src={`data:image/jpeg;base64,${pg.imageBase64}`}
                              alt={`Ảnh trang ${pg.page}`}
                              className={`max-h-72 w-auto object-contain rounded-xl border border-slate-200 mx-auto transition-all ${isSensitive && !revealSensitive ? 'blur-md scale-[1.02]' : ''}`}
                            />
                            {isSensitive && !revealSensitive && (
                              <button
                                type="button"
                                data-testid={`moderation-violation-reveal-img-btn-pg-${pg.page}`}
                                onClick={() => setRevealSensitive(true)}
                                className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-slate-900/25 text-white text-xs font-bold cursor-pointer hover:bg-slate-900/35 transition-colors"
                              >
                                <Eye className="w-5 h-5" />
                                <span>Nội dung nhạy cảm — Bấm để xem đối chiếu</span>
                              </button>
                            )}
                          </div>
                        )}
                        {(pg.text || !pg.imageBase64) && (
                          <p className={`text-xs text-slate-700 leading-relaxed whitespace-pre-wrap break-words ${blurCls}`}>
                            {pg.text || '(Trang không có văn bản)'}
                          </p>
                        )}
                      </div>
                    ))}
                  </>
                )}
              </div>
            </>
          ) : null}
        </div>

        {/* Footer */}
        <div className="px-5 py-3 border-t border-slate-100 bg-slate-50/60 flex flex-wrap items-center justify-between gap-2 shrink-0">
          <div className="flex flex-wrap items-center gap-2">
            {data?.hasPhysicalFile && isPdf && (
              <button type="button" data-testid="moderation-violation-open-pdf-btn" disabled={openingPdf} onClick={() => void openPdfAtPage(targetPdfPage)} className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white text-xs font-semibold cursor-pointer disabled:opacity-50">
                {openingPdf ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ExternalLink className="w-3.5 h-3.5" />}
                <span>{targetPdfPage != null ? `Mở đúng Trang ${targetPdfPage}` : 'Mở xem tệp PDF gốc'}</span>
              </button>
            )}
            {data?.hasPhysicalFile && (
              <button type="button" data-testid="moderation-violation-download-btn" disabled={downloading} onClick={() => void downloadOriginal()} className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-600 text-xs font-semibold cursor-pointer disabled:opacity-50">
                {downloading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                <span>Tải tệp gốc ({data.ext ? `.${data.ext}` : 'file'})</span>
              </button>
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
