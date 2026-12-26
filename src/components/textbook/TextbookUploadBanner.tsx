import React, { useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  Info,
  Languages,
  Sparkles,
  UploadCloud,
  XCircle,
} from 'lucide-react';
import { UploadGuardStatus, UploadProgressState } from './textbookDocHelpers';

export const SCAN_LANGUAGE_OPTIONS = [
  { value: 'auto', label: 'Tự động (AI nhận diện)' },
  { value: 'vi', label: 'Tiếng Việt' },
  { value: 'en', label: 'Tiếng Anh' },
  { value: 'zh', label: 'Tiếng Trung (Giản thể / HSK)' },
  { value: 'zh-tw', label: 'Tiếng Trung (Phồn thể)' },
  { value: 'ja', label: 'Tiếng Nhật' },
  { value: 'ko', label: 'Tiếng Hàn' },
  { value: 'ru', label: 'Tiếng Nga (Cyrillic)' },
  { value: 'de', label: 'Tiếng Đức' },
  { value: 'fr', label: 'Tiếng Pháp' },
];

export interface TextbookUploadBannerProps {
  uploadProgressState: UploadProgressState | null;
  uploadGuardStatus?: UploadGuardStatus | null;
  activeFileInputRef: React.RefObject<HTMLInputElement>;
  effectiveMaxDocs: number;
  activeDocsCount: number;
  maxUploadMb: number;
  scanLanguage: string;
  setScanLanguage?: (lang: string) => void;
  handleUploadFiles: (files: File[]) => void | Promise<void>;
  onAbortUpload?: () => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenPricingModal?: () => void;
}

export const TextbookUploadBanner: React.FC<TextbookUploadBannerProps> = ({
  uploadProgressState,
  uploadGuardStatus,
  activeFileInputRef,
  effectiveMaxDocs,
  activeDocsCount,
  maxUploadMb,
  scanLanguage,
  setScanLanguage,
  handleUploadFiles,
  onAbortUpload,
  onShowToast,
  onOpenPricingModal,
}) => {
  const [isDragging, setIsDragging] = useState(false);
  const [showUploadRules, setShowUploadRules] = useState(false);

  return (
    <>
      <input
        data-testid="textbook-my-file-input"
        type="file"
        ref={activeFileInputRef}
        multiple
        onChange={(e) => {
          if (e.target.files && e.target.files.length > 0) {
            void handleUploadFiles(Array.from(e.target.files));
            e.target.value = '';
          }
        }}
        accept=".pdf,.docx,.txt"
        className="hidden"
      />

      {uploadGuardStatus && uploadGuardStatus.warningLevel !== 'none' && (
        <div
          data-testid="textbook-my-guard-banner"
          className={`rounded-2xl border px-4 py-3 flex items-start gap-3 text-xs ${
            uploadGuardStatus.isCooldownActive
              ? 'bg-rose-50 border-rose-200 text-rose-900'
              : 'bg-amber-50 border-amber-200 text-amber-900'
          }`}
        >
          <AlertTriangle
            className={`w-4 h-4 shrink-0 mt-0.5 ${
              uploadGuardStatus.isCooldownActive ? 'text-rose-600' : 'text-amber-600'
            }`}
          />
          <div className="space-y-0.5">
            <p className="font-bold">
              {uploadGuardStatus.isCooldownActive
                ? `Quyền tải tệp mới đang tạm khóa (${Math.max(1, Math.ceil((uploadGuardStatus.cooldownRemainingSeconds || 60) / 60))} phút)`
                : 'Cảnh báo quy chuẩn tải tài liệu'}
            </p>
            <p className="text-[11px] leading-relaxed opacity-90">
              Hệ thống ghi nhận {uploadGuardStatus.unresolvedViolations24h} tài liệu chưa đạt quy chuẩn trong 24h qua (Điểm vi phạm: {uploadGuardStatus.strikePoints24h}).
              Nếu bộ lọc nhận diện nhầm, Thầy/Cô có thể bấm <strong>Khiếu nại</strong> ngay ở tài liệu bên dưới để Quản trị viên kiểm tra lại mà không cần tải lại tệp.
            </p>
          </div>
        </div>
      )}

      {uploadProgressState ? (
        <div className="rounded-2xl p-5 border-2 border-dashed border-[#008689] bg-white shadow-sm space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center space-x-3 min-w-0">
              <div className="w-10 h-10 rounded-xl bg-[#e0f7fa] text-[#008689] flex items-center justify-center animate-pulse shrink-0">
                <Sparkles className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <h4 className="text-xs font-bold text-slate-900 truncate">{uploadProgressState.fileName}</h4>
                <p className="text-[11px] text-slate-500 font-mono">
                  {uploadProgressState.fileSize} • {uploadProgressState.stage}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3 shrink-0">
              <span className="text-sm font-extrabold text-[#008689] font-mono">
                {uploadProgressState.progress}%
              </span>
              {onAbortUpload && (
                <button
                  type="button"
                  data-testid="textbook-upload-abort-btn"
                  onClick={onAbortUpload}
                  className="px-2.5 py-1 text-[11px] font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1.5"
                  title="Ngắt quá trình tải tệp lên máy chủ"
                >
                  <XCircle className="w-3.5 h-3.5" />
                  <span>Hủy tải</span>
                </button>
              )}
            </div>
          </div>

          <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden">
            <div
              className="bg-[#008689] h-2.5 rounded-full transition-all duration-300"
              style={{ width: `${uploadProgressState.progress}%` }}
            />
          </div>
        </div>
      ) : (
        <div className="space-y-2.5">
          <div
            data-testid="textbook-my-upload-dropzone"
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                void handleUploadFiles(Array.from(e.dataTransfer.files));
              }
            }}
            onClick={() => {
              if (effectiveMaxDocs < 999999 && activeDocsCount >= effectiveMaxDocs) {
                onShowToast(
                  'warning',
                  'Đã Đạt Hạn Mức Gói Hiện Tại',
                  `Tài khoản hiện cho phép lưu trữ tối đa ${effectiveMaxDocs} tài liệu giáo trình. Vui lòng nâng cấp lên Gói PRO để nạp không giới hạn!`
                );
                onOpenPricingModal?.();
                return;
              }
              activeFileInputRef.current?.click();
            }}
            className={`rounded-2xl py-6 px-5 text-center transition-all cursor-pointer border-2 border-dashed ${
              isDragging
                ? 'border-[#008689] bg-[#e0f7fa]/50'
                : activeDocsCount >= effectiveMaxDocs && effectiveMaxDocs < 999999
                ? 'bg-rose-50/30 border-rose-200 hover:border-rose-400'
                : 'bg-white border-slate-300 hover:border-[#008689]'
            }`}
          >
            <div className="flex flex-col items-center gap-2.5">
              <div className="w-11 h-11 rounded-xl bg-[#e0f7fa] text-[#008689] flex items-center justify-center">
                <UploadCloud className="w-5 h-5" />
              </div>
              <div className="space-y-1.5">
                <p className="text-xs font-bold text-slate-800">
                  Kéo thả một hoặc nhiều tệp giáo trình vào đây, hoặc bấm để chọn tệp
                </p>
                <div className="flex flex-wrap items-center justify-center gap-1.5 text-[11px] text-slate-500">
                  <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold font-mono text-[10px]">.PDF</span>
                  <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold font-mono text-[10px]">.DOCX</span>
                  <span className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 font-semibold font-mono text-[10px]">.TXT</span>
                  <span className="text-slate-300">•</span>
                  <span>Tối đa {maxUploadMb}MB/tệp</span>
                  <span className="text-slate-300">•</span>
                  <span>Nạp hàng loạt &amp; bảo mật riêng tư 100%</span>
                </div>
              </div>
            </div>
          </div>

          <div className="bg-white border border-slate-200/80 rounded-xl px-3.5 py-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[11px] text-slate-600">
              <button
                type="button"
                data-testid="textbook-my-rules-toggle-btn"
                onClick={() => setShowUploadRules((prev) => !prev)}
                className="inline-flex items-center gap-1.5 font-semibold text-slate-700 hover:text-[#008689] rounded-lg transition-colors cursor-pointer"
              >
                <Info className="w-4 h-4 text-[#008689]" />
                <span>Quy chuẩn học liệu &amp; 8 ngôn ngữ hỗ trợ</span>
                <ChevronDown className={`w-3.5 h-3.5 transition-transform ${showUploadRules ? 'rotate-180' : ''}`} />
              </button>
              <span className="hidden md:inline text-slate-400">
                • Chỉ nạp giáo trình, slide, đề thi (chặn manga/18+)
              </span>
            </div>

            {setScanLanguage && (
              <div className="flex items-center gap-2 shrink-0">
                <Languages className="w-4 h-4 text-[#008689] shrink-0" />
                <label
                  htmlFor="textbook-my-scan-lang-select-id"
                  className="text-[11px] font-semibold text-slate-600 whitespace-nowrap"
                >
                  Ngôn ngữ PDF Scan:
                </label>
                <select
                  id="textbook-my-scan-lang-select-id"
                  data-testid="textbook-my-scan-lang-select"
                  value={scanLanguage}
                  onChange={(e) => setScanLanguage(e.target.value)}
                  className="bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1 text-[11px] font-bold text-slate-800 focus:outline-none focus:border-[#008689] cursor-pointer"
                >
                  {SCAN_LANGUAGE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {showUploadRules && (
            <div className="bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-[11px] text-slate-600 space-y-1.5 leading-relaxed">
              <p>
                <strong className="text-slate-800">Định dạng &amp; 8 ngôn ngữ:</strong> Hỗ trợ <code>.pdf</code>, <code>.docx</code>, <code>.txt</code> bằng <strong>Việt, Anh, Trung, Nhật, Hàn, Nga, Đức, Pháp</strong>. Nếu bạn có tệp <code>.doc</code> cũ, vui lòng mở bằng Word và chọn <em>Save As → .docx</em> trước khi tải lên.
              </p>
              <p>
                <strong className="text-slate-800">Quy chuẩn học liệu:</strong> Chỉ nạp giáo trình, slide bài giảng, đề cương, đề thi hoặc tài liệu tham khảo (không tải truyện tranh/manga, nội dung 18+, ngôn từ tục tĩu hay tệp khóa mật khẩu). Tài liệu scan mờ hoặc chứa nhiều công thức toán khó có thể giảm độ chính xác; cố tình tải sai quy chuẩn nhiều lần sẽ bị hệ thống cảnh báo hoặc tạm khóa tải tệp.
              </p>
            </div>
          )}
        </div>
      )}
    </>
  );
};
