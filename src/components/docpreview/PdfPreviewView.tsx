import React, { useState, useEffect } from 'react';
import {
  X,
  Download,
  ExternalLink,
  FileText,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import apiClient from '../../services/apiClient';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { buildInlineStreamUrl, openAuthenticatedBlobInNewTab } from './docxBrowserParser';

export interface PdfPreviewViewProps {
  isOpen: boolean;
  safeFileUrl: string;
  resolvedFileUrl: string;
  fileName: string;
  fileSize?: string;
  initialPage?: number;
  allowDownload: boolean;
  handleSafeClose: () => void;
  onDownload: () => void;
}

export const PdfPreviewView: React.FC<PdfPreviewViewProps> = ({
  isOpen,
  safeFileUrl,
  resolvedFileUrl,
  fileName,
  fileSize,
  initialPage,
  allowDownload,
  handleSafeClose,
  onDownload,
}) => {
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);
  const [isLoadingPdf, setIsLoadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);

  // ── Load PDF natively as Blob URL to avoid auto-download & allow embedded viewing ──
  useEffect(() => {
    if (!isOpen || !safeFileUrl) {
      setPdfBlobUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setIsLoadingPdf(false);
      setPdfError(null);
      return;
    }

    let isMounted = true;
    let createdUrl = '';
    setIsLoadingPdf(true);
    setPdfError(null);

    const streamUrl = buildInlineStreamUrl(resolvedFileUrl);

    apiClient
      .fetch(streamUrl)
      .then(async (res) => {
        if (!res.ok) {
          let detail = '';
          try {
            const body = await res.json();
            if (typeof body?.detail === 'string' && body.detail.trim()) detail = body.detail.trim();
          } catch {}
          throw new Error(detail || `Mã lỗi HTTP ${res.status}: Không thể tải tệp PDF.`);
        }
        const ct = (res.headers?.get?.('content-type') || '').toLowerCase();
        if (ct.includes('application/json')) {
          throw new Error('Máy chủ trả về phản hồi JSON thay vì tệp PDF hợp lệ.');
        }
        const blob = await res.blob();
        if (!isMounted) return;
        const pdfBlob = new Blob([blob], { type: 'application/pdf' });
        createdUrl = URL.createObjectURL(pdfBlob);
        setPdfBlobUrl((prev) => {
          if (prev && prev !== createdUrl) URL.revokeObjectURL(prev);
          return createdUrl;
        });
        setIsLoadingPdf(false);
      })
      .catch((err: any) => {
        if (!isMounted) return;
        console.error('Lỗi khi nạp tài liệu PDF:', err);
        setPdfError(err.message || 'Không thể tải nội dung tệp PDF.');
        setIsLoadingPdf(false);
      });

    return () => {
      isMounted = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [isOpen, safeFileUrl, resolvedFileUrl]);

  const streamUrl = buildInlineStreamUrl(resolvedFileUrl);
  const pdfOpenHref = pdfBlobUrl
    ? `${pdfBlobUrl}${initialPage && initialPage > 0 ? `#page=${initialPage}` : ''}`
    : '#';

  return (
    <div
      data-testid="docpreview-pdf-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-[65] flex items-center justify-center p-3 sm:p-6 bg-black/60 backdrop-blur-sm animate-fade-in select-none"
      onClick={handleSafeClose}
    >
      <div
        className="relative max-w-5xl w-full h-[90vh] bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col animate-scale-up"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="h-12 px-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0 pr-3">
            <div className="w-6 h-6 rounded-md bg-rose-50 text-rose-600 border border-rose-200 flex items-center justify-center shrink-0">
              <FileText className="w-3.5 h-3.5" />
            </div>
            <span className="font-semibold text-xs text-slate-800 truncate max-w-md">
              {normalizeVietnameseLegacyFont(fileName)}
            </span>
            {fileSize && (
              <span className="text-[10px] text-slate-400 font-mono">
                ({fileSize})
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {allowDownload && (
              <a
                data-testid="docpreview-pdf-open-newtab-link"
                href={pdfOpenHref}
                target="_blank"
                rel="noopener noreferrer"
                onClick={(e) => {
                  if (!pdfBlobUrl) {
                    e.preventDefault();
                    void openAuthenticatedBlobInNewTab(streamUrl, 'application/pdf');
                  }
                }}
                className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
                title="Mở tab mới"
              >
                <ExternalLink className="w-4 h-4" />
              </a>
            )}
            {allowDownload && (
              <button
                data-testid="docpreview-pdf-download-btn"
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
              data-testid="docpreview-pdf-close-btn"
              type="button"
              onClick={handleSafeClose}
              className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-400 hover:text-slate-700 transition-colors cursor-pointer"
              title="Đóng"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 w-full bg-slate-100 relative overflow-hidden">
          {isLoadingPdf ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 bg-white gap-3">
              <Loader2 className="w-8 h-8 text-teal-600 animate-spin" />
              <p className="text-xs font-semibold text-slate-700">
                Đang nạp dữ liệu giáo trình PDF...
              </p>
              <span className="text-[11px] text-slate-400">
                Vui lòng đợi trong giây lát
              </span>
            </div>
          ) : pdfError ? (
            <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center bg-white gap-3">
              <AlertCircle className="w-10 h-10 text-rose-500" />
              <p className="text-sm font-bold text-slate-800">
                Không thể hiển thị tệp PDF
              </p>
              <p className="text-xs text-slate-500 max-w-md">
                {pdfError}
              </p>
              <div className="flex items-center gap-2 pt-2">
                {allowDownload && (
                  <button
                    data-testid="docpreview-pdf-error-download-btn"
                    type="button"
                    onClick={onDownload}
                    className="px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs flex items-center gap-1.5 shadow-sm transition-colors cursor-pointer"
                  >
                    <Download className="w-4 h-4" />
                    <span>Tải tệp về máy</span>
                  </button>
                )}
                <button
                  data-testid="docpreview-pdf-error-close-btn"
                  type="button"
                  onClick={handleSafeClose}
                  className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs transition-colors cursor-pointer"
                >
                  Đóng
                </button>
              </div>
            </div>
          ) : pdfBlobUrl ? (
            <iframe
              key={`${pdfBlobUrl}-${initialPage || 0}`}
              src={`${pdfBlobUrl}#${initialPage && initialPage > 0 ? `page=${initialPage}&` : ''}toolbar=1&navpanes=0`}
              title={normalizeVietnameseLegacyFont(fileName)}
              className="w-full h-full border-0 bg-white"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-xs text-slate-400">
              Chưa có dữ liệu PDF.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
