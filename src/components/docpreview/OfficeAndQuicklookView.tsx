import React, { useEffect, useMemo, useState } from 'react';
import {
  X, Download, ExternalLink, FileText, File as FileIcon,
  ArrowLeft, Loader2, AlertCircle, Search, RefreshCw,
} from 'lucide-react';
import apiClient from '../../services/apiClient';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  buildInlineStreamUrl,
  DocxPreviewBlock,
  extractDocxBlocks,
  isProtectedOrLocalUrl,
  openAuthenticatedBlobInNewTab,
} from './docxBrowserParser';

export { QuicklookCard } from './QuicklookCard';
export type { QuicklookCardProps } from './QuicklookCard';

export interface OfficeLiveViewerProps {
  fileName: string;
  resolvedFileUrl: string;
  googleViewerUrl: string;
  ext: string;
  isWord: boolean;
  isPpt: boolean;
  isVideo: boolean;
  isAudio: boolean;
  isText: boolean;
  allowDownload: boolean;
  onBack: () => void;
  handleSafeClose: () => void;
  onDownload: () => void;
}

export const OfficeLiveViewer: React.FC<OfficeLiveViewerProps> = ({
  fileName,
  resolvedFileUrl,
  googleViewerUrl,
  ext,
  isWord,
  isPpt,
  isVideo,
  isAudio,
  isText,
  allowDownload,
  onBack,
  handleSafeClose,
  onDownload,
}) => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [docxBlocks, setDocxBlocks] = useState<DocxPreviewBlock[] | null>(null);
  const [textContent, setTextContent] = useState<string | null>(null);
  const [mediaBlobUrl, setMediaBlobUrl] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [retryNonce, setRetryNonce] = useState(0);

  const isDocx = ext === 'docx' || (isWord && ext !== 'doc');
  const isProtected = isProtectedOrLocalUrl(resolvedFileUrl);
  const canTryPublicGoogleViewer = !isProtected && !isDocx && !isText && !isVideo && !isAudio && Boolean(googleViewerUrl);
  const shouldFetchNatively = isDocx || isText || isVideo || isAudio;

  useEffect(() => {
    setDocxBlocks(null);
    setTextContent(null);
    setError(null);
    setSearchQuery('');
    setMediaBlobUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    if (!shouldFetchNatively || !resolvedFileUrl) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    let createdBlobUrl = '';
    setLoading(true);

    apiClient
      .fetch(buildInlineStreamUrl(resolvedFileUrl))
      .then(async (res) => {
        if (!res.ok) {
          let detail = '';
          try {
            const j = await res.json();
            if (typeof j?.detail === 'string') detail = j.detail;
          } catch {}
          throw new Error(detail || `Mã lỗi HTTP ${res.status}: Không thể tải tệp tài liệu.`);
        }
        if (isDocx) {
          const blocks = await extractDocxBlocks(await res.arrayBuffer());
          if (!cancelled) setDocxBlocks(blocks);
        } else if (isText) {
          const decoded = normalizeVietnameseLegacyFont(new TextDecoder('utf-8').decode(await res.arrayBuffer()));
          if (!cancelled) setTextContent(decoded);
        } else {
          const blob = await res.blob();
          if (cancelled) return;
          createdBlobUrl = URL.createObjectURL(blob);
          setMediaBlobUrl(createdBlobUrl);
        }
      })
      .catch((err: any) => {
        if (!cancelled) setError(err?.message || 'Không thể hiển thị nội dung tệp.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (createdBlobUrl) URL.revokeObjectURL(createdBlobUrl);
    };
  }, [resolvedFileUrl, shouldFetchNatively, isDocx, isText, retryNonce]);

  const filteredBlocks = useMemo(() => {
    if (!docxBlocks) return [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return docxBlocks;
    return docxBlocks.filter((b) =>
      b.kind === 'table'
        ? b.rows.some((r) => r.some((cell) => cell.toLowerCase().includes(q)))
        : b.text.toLowerCase().includes(q)
    );
  }, [docxBlocks, searchQuery]);

  const filteredText = useMemo(() => {
    if (textContent === null) return '';
    const q = searchQuery.trim().toLowerCase();
    if (!q) return textContent;
    return textContent.split('\n').filter((line) => line.toLowerCase().includes(q)).join('\n');
  }, [textContent, searchQuery]);

  const displayName = normalizeVietnameseLegacyFont(fileName);
  const renderDownloadFallbackBtn = (label: string) =>
    allowDownload ? (
      <button
        data-testid="docpreview-office-error-download-btn"
        type="button"
        onClick={onDownload}
        className="px-3.5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
      >
        <Download className="w-3.5 h-3.5" />
        <span>{label}</span>
      </button>
    ) : null;

  return (
    <div
      data-testid="docpreview-office-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-[65] flex items-center justify-center p-3 sm:p-6 bg-black/60 backdrop-blur-sm animate-fade-in select-none"
      onClick={handleSafeClose}
    >
      <div
        className="relative max-w-5xl w-full h-[90vh] bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col animate-scale-up"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="h-12 px-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0 gap-2">
          <div className="flex items-center gap-2.5 min-w-0 pr-2">
            <button
              data-testid="docpreview-office-back-btn"
              type="button"
              onClick={onBack}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-600 hover:text-slate-900 transition-colors flex items-center gap-1 text-xs font-medium cursor-pointer shrink-0"
              title="Quay lại thẻ tệp"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Quay lại</span>
            </button>
            <span className="text-slate-300">|</span>
            <span className="font-semibold text-xs text-slate-800 truncate max-w-md">{displayName}</span>
          </div>

          {(isDocx || isText) && !loading && !error && (
            <div className="hidden sm:flex items-center relative max-w-[220px] w-full">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 pointer-events-none" />
              <input
                data-testid="docpreview-office-search-input"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm trong tài liệu..."
                className="w-full text-[11px] pl-8 pr-2.5 py-1 bg-white border border-slate-200 rounded-lg focus:outline-none focus:border-teal-500 text-slate-800"
              />
            </div>
          )}

          <div className="flex items-center gap-2 shrink-0">
            {allowDownload && (
              <a
                data-testid="docpreview-office-open-newtab-link"
                href={resolvedFileUrl}
                target="_blank"
                rel="noopener noreferrer"
                onClick={(e) => {
                  e.preventDefault();
                  void openAuthenticatedBlobInNewTab(resolvedFileUrl);
                }}
                className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                title="Mở toàn màn hình trong tab mới"
              >
                <ExternalLink className="w-4 h-4" />
              </a>
            )}
            {allowDownload && (
              <button
                data-testid="docpreview-office-download-btn"
                type="button"
                onClick={onDownload}
                className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm transition-all cursor-pointer"
                title="Tải tệp về máy"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Tải về</span>
              </button>
            )}
            <button
              data-testid="docpreview-office-close-btn"
              type="button"
              onClick={handleSafeClose}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
              title="Đóng"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 w-full bg-slate-100 overflow-auto relative">
          {loading ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 bg-white gap-3">
              <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
              <p className="text-xs font-semibold text-slate-700">Đang đọc nội dung tài liệu trực tiếp...</p>
            </div>
          ) : error ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-white gap-3">
              <AlertCircle className="w-10 h-10 text-rose-500" />
              <p className="text-sm font-bold text-slate-800">Không thể hiển thị nội dung tệp</p>
              <p className="text-xs text-slate-500 max-w-md">{error}</p>
              <div className="flex items-center gap-2 pt-1">
                <button
                  data-testid="docpreview-office-retry-btn"
                  type="button"
                  onClick={() => setRetryNonce((n) => n + 1)}
                  className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs inline-flex items-center gap-1.5 cursor-pointer"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>Thử lại</span>
                </button>
                {renderDownloadFallbackBtn('Tải về máy')}
              </div>
            </div>
          ) : isDocx && docxBlocks ? (
            docxBlocks.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center p-8 text-center bg-white gap-3">
                <FileText className="w-10 h-10 text-slate-300" />
                <p className="text-xs text-slate-600">Tệp Word này chưa có nội dung văn bản để hiển thị trực tiếp.</p>
                {renderDownloadFallbackBtn('Tải về máy')}
              </div>
            ) : (
              <div className="max-w-3xl mx-auto my-6 bg-white rounded-xl border border-slate-200 shadow-sm p-6 sm:p-10 space-y-4 select-text">
                {filteredBlocks.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-8">Không tìm thấy đoạn văn bản khớp từ khóa.</p>
                ) : (
                  filteredBlocks.map((block, idx) => {
                    if (block.kind === 'heading') {
                      const cls =
                        block.level === 1
                          ? 'text-lg font-extrabold text-slate-900 pt-2'
                          : block.level === 2
                          ? 'text-base font-bold text-slate-900 pt-1.5'
                          : 'text-sm font-bold text-slate-800';
                      return <div key={idx} className={cls}>{block.text}</div>;
                    }
                    if (block.kind === 'table') {
                      return (
                        <div key={idx} className="overflow-x-auto my-2">
                          <table className="w-full border-collapse text-xs text-slate-700">
                            <tbody>
                              {block.rows.map((row, rIdx) => (
                                <tr key={rIdx} className={rIdx === 0 ? 'bg-slate-50 font-semibold' : ''}>
                                  {row.map((cell, cIdx) => (
                                    <td key={cIdx} className="border border-slate-300 px-2.5 py-1.5 align-top whitespace-pre-wrap">
                                      {cell}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      );
                    }
                    return (
                      <p key={idx} className="text-[13px] leading-relaxed text-slate-700 whitespace-pre-wrap break-words">
                        {block.text}
                      </p>
                    );
                  })
                )}
              </div>
            )
          ) : isText && textContent !== null ? (
            <div className="max-w-4xl mx-auto my-6 bg-white rounded-xl border border-slate-200 shadow-sm p-6 select-text">
              <pre className="text-xs leading-relaxed text-slate-700 whitespace-pre-wrap break-words font-sans">
                {filteredText || 'Không có nội dung văn bản phù hợp.'}
              </pre>
            </div>
          ) : isVideo && mediaBlobUrl ? (
            <div className="h-full flex items-center justify-center p-4 bg-slate-950">
              <video controls src={mediaBlobUrl} className="max-h-full max-w-full rounded-xl shadow-lg" />
            </div>
          ) : isAudio && mediaBlobUrl ? (
            <div className="h-full flex flex-col items-center justify-center p-8 gap-4 bg-white">
              <FileIcon className="w-12 h-12 text-teal-600" />
              <p className="text-sm font-semibold text-slate-800">{displayName}</p>
              <audio controls src={mediaBlobUrl} className="w-full max-w-lg" />
            </div>
          ) : canTryPublicGoogleViewer ? (
            <iframe src={googleViewerUrl} title={displayName} className="w-full h-full border-0 bg-white" />
          ) : (
            <div className="h-full flex flex-col items-center justify-center p-8 text-center bg-white gap-3">
              <div className="w-12 h-12 rounded-2xl bg-amber-50 text-amber-600 border border-amber-200 flex items-center justify-center">
                <AlertCircle className="w-6 h-6" />
              </div>
              <p className="text-sm font-bold text-slate-800">
                Chưa hỗ trợ xem trực tiếp định dạng {ext ? `.${ext}` : isPpt ? 'PowerPoint' : 'nhị phân'} bảo mật
              </p>
              <p className="text-xs text-slate-500 max-w-md leading-relaxed">
                Vì lý do bảo mật quyền truy cập, hệ thống không gửi tệp nội bộ ra dịch vụ bên ngoài như Google Docs.{' '}
                {allowDownload
                  ? 'Vui lòng tải tệp về máy để mở xem đầy đủ định dạng gốc.'
                  : 'Vui lòng mở bản Văn bản sạch (nếu có) hoặc liên hệ chủ sở hữu tài liệu.'}
              </p>
              {renderDownloadFallbackBtn('Tải tệp về máy')}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
