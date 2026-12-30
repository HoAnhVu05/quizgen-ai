import React, { useEffect, useState } from 'react';
import {
  X,
  ZoomIn,
  ZoomOut,
  RotateCw,
  Download,
  ArrowLeft,
  Move,
  Loader2,
  AlertCircle,
} from 'lucide-react';
import apiClient from '../../services/apiClient';
import { usePinchZoom } from '../../hooks/usePinchZoom';
import { isProtectedOrLocalUrl } from './docxBrowserParser';

export interface ImageLightboxViewProps {
  fileUrl: string;
  fileName: string;
  allowDownload?: boolean;
  handleSafeClose: () => void;
  onDownload: () => void;
}

// Subcomponent chuyên biệt cho ảnh, hỗ trợ Pinch-to-zoom 2 ngón & Lăn chuột có tâm tại con trỏ (đặt ngoài component cha để tránh unmount)
export const ImageLightboxView: React.FC<ImageLightboxViewProps> = ({
  fileUrl,
  fileName,
  allowDownload = true,
  handleSafeClose,
  onDownload,
}) => {
  const {
    scale,
    containerRef,
    zoomIn,
    zoomOut,
    rotate,
    reset,
    transformStyle,
    bind,
  } = usePinchZoom({ minScale: 0.5, maxScale: 5, step: 0.25 });

  const needsAuthFetch =
    Boolean(fileUrl) &&
    !fileUrl.startsWith('blob:') &&
    !fileUrl.startsWith('data:') &&
    isProtectedOrLocalUrl(fileUrl);

  const [authBlobUrl, setAuthBlobUrl] = useState<string | null>(null);
  const [imgLoading, setImgLoading] = useState(needsAuthFetch);
  const [imgError, setImgError] = useState<string | null>(null);

  useEffect(() => {
    if (!needsAuthFetch) {
      setAuthBlobUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return null;
      });
      setImgLoading(false);
      setImgError(null);
      return;
    }

    let cancelled = false;
    let createdUrl = '';
    setImgLoading(true);
    setImgError(null);

    apiClient
      .fetch(fileUrl)
      .then(async (res) => {
        if (!res.ok) throw new Error(`Mã lỗi HTTP ${res.status}: Không thể tải ảnh.`);
        const blob = await res.blob();
        if (cancelled) return;
        createdUrl = URL.createObjectURL(blob);
        setAuthBlobUrl((prev) => {
          if (prev && prev !== createdUrl) URL.revokeObjectURL(prev);
          return createdUrl;
        });
      })
      .catch((err: any) => {
        if (!cancelled) setImgError(err?.message || 'Không thể tải hình ảnh.');
      })
      .finally(() => {
        if (!cancelled) setImgLoading(false);
      });

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [fileUrl, needsAuthFetch]);

  const effectiveSrc = needsAuthFetch ? authBlobUrl : fileUrl;

  return (
    <div
      data-testid="docpreview-image-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-[65] flex items-center justify-center p-2 sm:p-4 bg-black/90 backdrop-blur-md animate-fadeIn select-none"
      onClick={handleSafeClose}
    >
      {/* Mobile-Safe Fixed Top Header */}
      <div
        className="fixed top-0 left-0 right-0 z-[66] px-3 py-3 sm:px-6 bg-gradient-to-b from-black/90 via-black/60 to-transparent flex items-center justify-between"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          data-testid="docpreview-image-back-btn"
          type="button"
          onClick={handleSafeClose}
          className="flex items-center gap-1.5 px-3 py-2 rounded-full bg-white/20 hover:bg-white/30 active:bg-white/40 text-white font-medium text-xs backdrop-blur-sm transition-all cursor-pointer shadow-md"
          title="Quay lại"
        >
          <ArrowLeft className="w-4 h-4" />
          <span className="hidden sm:inline">Quay lại</span>
        </button>

        <span className="text-xs text-white/90 font-medium truncate max-w-[150px] sm:max-w-md mx-2 text-center">
          {fileName}
        </span>

        {/* Action Controls */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          <div className="flex items-center bg-black/50 border border-white/20 rounded-full p-0.5 sm:p-1 backdrop-blur-sm">
            <button
              data-testid="docpreview-image-zoom-in-btn"
              type="button"
              onClick={zoomIn}
              className="p-1 sm:p-1.5 hover:bg-white/20 rounded-full text-white/90 hover:text-white transition-colors cursor-pointer"
              title="Phóng to"
            >
              <ZoomIn className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
            </button>
            <button
              data-testid="docpreview-image-zoom-out-btn"
              type="button"
              onClick={zoomOut}
              className="p-1 sm:p-1.5 hover:bg-white/20 rounded-full text-white/90 hover:text-white transition-colors cursor-pointer"
              title="Thu nhỏ"
            >
              <ZoomOut className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
            </button>
            <button
              data-testid="docpreview-image-rotate-btn"
              type="button"
              onClick={rotate}
              className="p-1 sm:p-1.5 hover:bg-white/20 rounded-full text-white/90 hover:text-white transition-colors cursor-pointer"
              title="Xoay 90°"
            >
              <RotateCw className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
            </button>
            <button
              data-testid="docpreview-image-reset-btn"
              type="button"
              onClick={reset}
              className="px-1.5 sm:px-2 py-0.5 text-[10px] sm:text-xs text-white/80 hover:text-white font-mono cursor-pointer"
              title="Khôi phục kích thước ban đầu"
            >
              {Math.round(scale * 100)}%
            </button>
          </div>

          <button
            data-testid="docpreview-image-close-btn"
            type="button"
            onClick={handleSafeClose}
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-white/20 hover:bg-white/30 active:bg-white/40 text-white flex items-center justify-center transition-all cursor-pointer shadow-md"
            title="Đóng xem ảnh"
          >
            <X className="w-4 h-4 sm:w-5 sm:h-5" />
          </button>
        </div>
      </div>

      {/* Main Image Viewport with full 2-finger pinch & mouse-wheel zoom centered at cursor */}
      <div
        ref={containerRef}
        className="relative max-w-5xl w-full h-[75vh] sm:h-[80vh] flex flex-col items-center justify-center mt-12 sm:mt-10 overflow-hidden touch-none cursor-grab active:cursor-grabbing"
        onClick={(e) => e.stopPropagation()}
        {...bind}
      >
        <div style={transformStyle} className="flex items-center justify-center pointer-events-none">
          {imgLoading ? (
            <div className="flex flex-col items-center gap-2 text-white/80">
              <Loader2 className="w-8 h-8 animate-spin text-teal-400" />
              <span className="text-xs">Đang tải hình ảnh...</span>
            </div>
          ) : imgError || !effectiveSrc ? (
            <div className="flex flex-col items-center gap-2 text-rose-200 px-6 text-center">
              <AlertCircle className="w-8 h-8 text-rose-400" />
              <span className="text-xs">{imgError || 'Không tìm thấy dữ liệu ảnh.'}</span>
            </div>
          ) : (
            <img
              src={effectiveSrc}
              alt={fileName}
              draggable={false}
              className="max-w-full max-h-[68vh] sm:max-h-[75vh] object-contain rounded-xl shadow-2xl border border-white/10 select-none pointer-events-none"
            />
          )}
        </div>

        {/* Floating Mobile Tip */}
        <div className="absolute bottom-2 left-1/2 -translate-x-1/2 px-3 py-1 rounded-full bg-black/60 backdrop-blur-md border border-white/10 text-[10px] sm:text-xs text-white/80 flex items-center gap-1.5 pointer-events-none shadow-lg whitespace-nowrap">
          <Move className="w-3 h-3 text-teal-400" />
          <span>Chụm 2 ngón thu/phóng • Lăn chuột phóng to tại con trỏ • Kéo rê di chuyển</span>
        </div>
      </div>

      {/* Floating Bottom Download Pill */}
      <div
        className="fixed bottom-4 left-1/2 -translate-x-1/2 z-[66] flex items-center gap-2 sm:gap-4 bg-slate-900/90 text-white px-4 py-2 rounded-full text-xs shadow-2xl backdrop-blur-md border border-white/15"
        onClick={(e) => e.stopPropagation()}
      >
        <span className="font-medium truncate max-w-[120px] sm:max-w-sm">{fileName}</span>
        <div className="h-3 w-[1px] bg-white/20 mx-1" />
        {allowDownload && (
          <button
            data-testid="docpreview-image-download-btn"
            type="button"
            onClick={onDownload}
            className="flex items-center gap-1.5 text-teal-400 hover:text-teal-300 font-bold cursor-pointer hover:underline"
          >
            <Download className="w-4 h-4" />
            <span>Tải về</span>
          </button>
        )}
        <button
          data-testid="docpreview-image-footer-close-btn"
          type="button"
          onClick={handleSafeClose}
          className="flex items-center gap-1 text-rose-300 hover:text-rose-200 font-semibold px-2 py-0.5 rounded hover:bg-white/10 cursor-pointer"
          title="Đóng xem ảnh"
        >
          <X className="w-3.5 h-3.5" />
          <span>Đóng</span>
        </button>
      </div>
    </div>
  );
};
