import React from 'react';
import {
  X,
  Download,
  ExternalLink,
  FileText,
  File as FileIcon,
  Eye,
  ArrowLeft,
} from 'lucide-react';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export interface OfficeLiveViewerProps {
  fileName: string;
  googleViewerUrl: string;
  allowDownload: boolean;
  onBack: () => void;
  handleSafeClose: () => void;
  onDownload: () => void;
}

export const OfficeLiveViewer: React.FC<OfficeLiveViewerProps> = ({
  fileName,
  googleViewerUrl,
  allowDownload,
  onBack,
  handleSafeClose,
  onDownload,
}) => (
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
      <div className="h-12 px-4 border-b border-slate-200 flex items-center justify-between bg-slate-50 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0 pr-3">
          <button
            data-testid="docpreview-office-back-btn"
            type="button"
            onClick={onBack}
            className="p-1.5 rounded-lg hover:bg-slate-200 text-slate-600 hover:text-slate-900 transition-colors flex items-center gap-1 text-xs font-medium cursor-pointer"
            title="Quay lại thẻ tệp"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Quay lại</span>
          </button>
          <span className="text-slate-300">|</span>
          <span className="font-semibold text-xs text-slate-800 truncate max-w-md">
            {normalizeVietnameseLegacyFont(fileName)}
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {allowDownload && (
            <a
              data-testid="docpreview-office-open-newtab-link"
              href={googleViewerUrl}
              target="_blank"
              rel="noopener noreferrer"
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

      <div className="flex-1 w-full bg-slate-100">
        <iframe
          src={googleViewerUrl}
          title={fileName}
          className="w-full h-full border-0 bg-white"
        />
      </div>
    </div>
  </div>
);

export interface QuicklookCardProps {
  fileName: string;
  fileSize?: string;
  resolvedFileUrl: string;
  isWord: boolean;
  isPpt: boolean;
  isVideo: boolean;
  isAudio: boolean;
  allowDownload: boolean;
  onOpenLiveViewer: () => void;
  handleSafeClose: () => void;
  onDownload: () => void;
}

export const QuicklookCard: React.FC<QuicklookCardProps> = ({
  fileName,
  fileSize,
  resolvedFileUrl,
  isWord,
  isPpt,
  isVideo,
  isAudio,
  allowDownload,
  onOpenLiveViewer,
  handleSafeClose,
  onDownload,
}) => (
  <div
    data-testid="docpreview-quicklook-modal"
    role="dialog"
    aria-modal="true"
    className="fixed inset-0 z-[65] flex items-center justify-center p-4 bg-slate-950/40 backdrop-blur-sm animate-fade-in select-none"
    onClick={handleSafeClose}
  >
    <div
      className="relative max-w-md w-full bg-white rounded-3xl shadow-[0_20px_50px_rgba(0,0,0,0.18)] border border-slate-100 p-6 sm:p-7 text-center overflow-hidden animate-scale-up"
      onClick={(e) => e.stopPropagation()}
    >
      {/* Top Close Button */}
      <button
        data-testid="docpreview-quicklook-close-btn"
        type="button"
        onClick={handleSafeClose}
        className="absolute top-4 right-4 w-7 h-7 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-400 hover:text-slate-700 flex items-center justify-center transition-colors cursor-pointer"
        title="Đóng"
      >
        <X className="w-4 h-4" />
      </button>

      {/* Floating Minimalist Document Badge */}
      <div className="pt-2 flex justify-center">
        <div
          className={`w-16 h-16 rounded-2xl flex items-center justify-center shadow-md transition-transform ${
            isWord
              ? 'bg-blue-50 text-blue-600 border border-blue-100'
              : isPpt
              ? 'bg-amber-50 text-amber-600 border border-amber-100'
              : 'bg-slate-50 text-slate-600 border border-slate-200'
          }`}
        >
          {isWord ? <FileText className="w-8 h-8" /> : <FileIcon className="w-8 h-8" />}
        </div>
      </div>

      {/* Document Title & Metadata */}
      <div className="mt-4 space-y-1">
        <h3 className="font-bold text-sm text-slate-900 truncate px-2" title={fileName}>
          {fileName}
        </h3>
        <p className="text-[11px] text-slate-400 font-medium flex items-center justify-center gap-1.5">
          {fileSize && (
            <span className="font-mono bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded font-semibold text-[10px]">
              {fileSize}
            </span>
          )}
          <span>
            {isWord
              ? 'Tài liệu Microsoft Word'
              : isPpt
              ? 'Bản trình chiếu PowerPoint'
              : isVideo
              ? 'Tệp video'
              : isAudio
              ? 'Tệp âm thanh'
              : 'Tài liệu học thuật'}
          </span>
        </p>
      </div>

      {/* Minimalist Info Pill */}
      <div className="mt-5 p-3 rounded-xl bg-slate-50 border border-slate-100 text-left text-[11px] text-slate-600 space-y-1">
        <p className="font-semibold text-slate-700">Tùy chọn xem &amp; tải tệp:</p>
        <p className="text-slate-500 leading-relaxed">
          {allowDownload
            ? 'Tệp được bảo toàn cấu trúc chuẩn. Bạn có thể mở xem trực tuyến bằng Google Docs hoặc tải về máy để chỉnh sửa.'
            : 'Tệp được chia sẻ ở chế độ chỉ xem trực tuyến.'}
        </p>
      </div>

      {/* Action Buttons */}
      <div className="mt-6 flex items-center gap-2">
        <button
          data-testid="docpreview-quicklook-preview-btn"
          type="button"
          onClick={onOpenLiveViewer}
          className="flex-1 py-2.5 px-3 rounded-xl bg-teal-600 hover:bg-teal-700 active:scale-95 text-white font-semibold text-xs flex items-center justify-center gap-1.5 shadow-sm transition-all cursor-pointer"
          title="Xem trực tiếp trên trình duyệt"
        >
          <Eye className="w-3.5 h-3.5" />
          <span>Xem trực tuyến</span>
        </button>

        {allowDownload && (
          <>
            <button
              data-testid="docpreview-quicklook-download-btn"
              type="button"
              onClick={onDownload}
              className="flex-1 py-2.5 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 active:scale-95 text-white font-semibold text-xs flex items-center justify-center gap-1.5 shadow-sm transition-all cursor-pointer"
              title="Tải tệp về máy"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Tải về máy</span>
            </button>

            <a
              data-testid="docpreview-quicklook-open-newtab-link"
              href={resolvedFileUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="p-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-slate-900 transition-colors cursor-pointer"
              title="Mở tab mới"
            >
              <ExternalLink className="w-4 h-4" />
            </a>
          </>
        )}
      </div>
    </div>
  </div>
);
