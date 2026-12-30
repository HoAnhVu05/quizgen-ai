import React from 'react';
import { X, Download, ExternalLink, FileText, File as FileIcon, Eye } from 'lucide-react';
import { openAuthenticatedBlobInNewTab } from './docxBrowserParser';

export interface QuicklookCardProps {
  fileName: string;
  fileSize?: string;
  resolvedFileUrl: string;
  isWord: boolean;
  isPpt: boolean;
  isVideo: boolean;
  isAudio: boolean;
  isText?: boolean;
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
  isText,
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
      <button
        data-testid="docpreview-quicklook-close-btn"
        type="button"
        onClick={handleSafeClose}
        className="absolute top-4 right-4 w-7 h-7 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-400 hover:text-slate-700 flex items-center justify-center transition-colors cursor-pointer"
        title="Đóng"
      >
        <X className="w-4 h-4" />
      </button>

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
          {isWord || isText ? <FileText className="w-8 h-8" /> : <FileIcon className="w-8 h-8" />}
        </div>
      </div>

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
              : isText
              ? 'Tài liệu văn bản'
              : isVideo
              ? 'Tệp video'
              : isAudio
              ? 'Tệp âm thanh'
              : 'Tài liệu học thuật'}
          </span>
        </p>
      </div>

      <div className="mt-5 p-3 rounded-xl bg-slate-50 border border-slate-100 text-left text-[11px] text-slate-600 space-y-1">
        <p className="font-semibold text-slate-700">Tùy chọn xem &amp; tải tệp:</p>
        <p className="text-slate-500 leading-relaxed">
          {allowDownload
            ? 'Tệp được bảo toàn cấu trúc chuẩn. Bạn có thể xem trực tiếp trong trình duyệt hoặc tải về máy để chỉnh sửa.'
            : 'Tệp được chia sẻ ở chế độ chỉ xem trực tuyến.'}
        </p>
      </div>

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
              onClick={(e) => {
                e.preventDefault();
                void openAuthenticatedBlobInNewTab(resolvedFileUrl);
              }}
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
