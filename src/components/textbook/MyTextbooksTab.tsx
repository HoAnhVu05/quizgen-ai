import React, { useMemo, useRef, useState } from 'react';
import {
  Sparkles,
  UploadCloud,
  Search,
  FileText,
  Globe,
  Lock,
  CheckCircle2,
  Cpu,
  Clock,
  AlertCircle,
  AlertTriangle,
  ShieldAlert,
  Languages,
  MessageSquareWarning,
  Mail,
  Eye,
  ArrowRight,
  GitBranch,
  Trash2,
  Info,
  ChevronDown,
  FileScan,
  RotateCcw,
  StopCircle,
  XCircle,
} from 'lucide-react';
import { TextbookFile } from '../../types';
import { normalizeValidUniversity } from './universityUtils';
import { TextbookAppealModal } from './TextbookAppealModal';
import { UploadGuardStatus } from './useTextbookDocuments';
import { WorkerStatusBadge } from './WorkerStatusBadge';

export interface UploadProgressState {
  fileName: string;
  fileSize: string;
  stage: string;
  progress: number;
}

export interface MyTextbooksTabProps {
  uploadProgressState: UploadProgressState | null;
  isPro: boolean;
  activeDocsCount: number;
  maxUploadMb: number;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenPricingModal?: () => void;
  textbooks: TextbookFile[];
  filteredMyBooks: TextbookFile[];
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  isLoadingDocuments: boolean;
  handleUploadFiles: (files: File[]) => void | Promise<void>;
  handleToggleShare: (book: TextbookFile) => void | Promise<void>;
  setSelectedBookForEmail: (book: TextbookFile) => void;
  setIsShareEmailModalOpen: (open: boolean) => void;
  handleInspectChunks: (book: TextbookFile) => void | Promise<void>;
  handleViewOriginalDocument: (book: TextbookFile) => void;
  handleUseBook: (book: TextbookFile) => void;
  handleDelete: (id: string, name: string) => void | Promise<void>;
  fileInputRef?: React.RefObject<HTMLInputElement>;
  scanLanguage?: string;
  setScanLanguage?: (lang: string) => void;
  uploadGuardStatus?: UploadGuardStatus | null;
  onSubmitAppeal?: (docId: string, reason: string) => Promise<boolean>;
  maxDocsLimit?: number;
  onOpenLineage?: (book: TextbookFile) => void;
  onAbortUpload?: () => void;
  onOpenOcrConfirm?: (book: TextbookFile) => void;
  onCancelProcessing?: (book: TextbookFile) => void | Promise<void>;
  onRetryScan?: (book: TextbookFile) => void | Promise<void>;
  retryingDocId?: string | null;
  onRequestDelete?: (book: TextbookFile, fixedVersionOnly?: boolean) => void;
  onOpenSimilarConfirm?: (
    pendingDocId: string,
    pendingName: string,
    simMeta: NonNullable<TextbookFile['similarMeta']>,
    fallbackBook: TextbookFile
  ) => void;
}

const SCAN_LANGUAGE_OPTIONS = [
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

const NON_APPEALABLE_ERROR_PATTERNS = [
  'cross_format_duplicate',
  'ocr_page_limit_exceeded',
  'zip_bomb',
  'trùng lặp',
  'vượt quá giới hạn',
  'không còn lưu trữ',
  'không tìm thấy tệp gốc',
  'tệp gốc đã bị xóa',
  'mật khẩu bảo vệ',
  'mã hóa mật khẩu',
];

const isAppealableBook = (book: TextbookFile): boolean => {
  if (book.appealStatus === 'denied') return false;
  if (book.status === 'quarantined') return true;
  if (book.status !== 'error') return false;
  const combined = `${book.moderationCategory || ''} ${book.moderationReason || ''} ${book.errorMessage || ''}`.toLowerCase();
  return !NON_APPEALABLE_ERROR_PATTERNS.some((pattern) => combined.includes(pattern));
};

export const MyTextbooksTab: React.FC<MyTextbooksTabProps> = ({
  uploadProgressState,
  isPro,
  activeDocsCount,
  maxUploadMb,
  onShowToast,
  onOpenPricingModal,
  textbooks,
  filteredMyBooks,
  searchQuery,
  setSearchQuery,
  isLoadingDocuments,
  handleUploadFiles,
  handleToggleShare,
  setSelectedBookForEmail,
  setIsShareEmailModalOpen,
  handleInspectChunks,
  handleViewOriginalDocument,
  handleUseBook,
  handleDelete,
  fileInputRef,
  scanLanguage = 'auto',
  setScanLanguage,
  uploadGuardStatus,
  onSubmitAppeal,
  maxDocsLimit,
  onOpenLineage,
  onAbortUpload,
  onOpenOcrConfirm,
  onCancelProcessing,
  onRetryScan,
  retryingDocId,
  onRequestDelete,
  onOpenSimilarConfirm,
}) => {
  const effectiveMaxDocs = maxDocsLimit ?? (isPro ? 999999 : 3);
  const internalFileInputRef = useRef<HTMLInputElement>(null);
  const activeFileInputRef = fileInputRef || internalFileInputRef;
  const [isDragging, setIsDragging] = useState(false);
  const [majorFilter, setMajorFilter] = useState<string>('all');
  const [universityFilter, setUniversityFilter] = useState<string>('all');
  const [appealingBook, setAppealingBook] = useState<TextbookFile | null>(null);
  const [showUploadRules, setShowUploadRules] = useState(false);

  const distinctMajors = useMemo(
    () => Array.from(new Set(filteredMyBooks.map((b) => (b.major || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredMyBooks]
  );
  const distinctUniversities = useMemo(
    () =>
      Array.from(
        new Set(filteredMyBooks.map((b) => normalizeValidUniversity(b.university)).filter(Boolean))
      ).sort((a, b) => a.localeCompare(b)),
    [filteredMyBooks]
  );
  const otherUniversityCount = useMemo(
    () => filteredMyBooks.filter((b) => !normalizeValidUniversity(b.university)).length,
    [filteredMyBooks]
  );
  const visibleMyBooks = useMemo(
    () =>
      filteredMyBooks.filter((b) => {
        if (majorFilter !== 'all' && (b.major || '').trim() !== majorFilter) return false;
        if (universityFilter === '__other__') {
          if (normalizeValidUniversity(b.university)) return false;
        } else if (universityFilter !== 'all' && normalizeValidUniversity(b.university) !== universityFilter) {
          return false;
        }
        return true;
      }),
    [filteredMyBooks, majorFilter, universityFilter]
  );

  return (
    <div className="space-y-5 animate-in fade-in duration-150">
      <input
        data-testid="textbook-my-file-input"
        type="file"
        ref={activeFileInputRef as React.RefObject<HTMLInputElement>}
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

      {/* Upload Guard Warning / Cooldown Banner */}
      {uploadGuardStatus && uploadGuardStatus.warningLevel !== 'none' && (
        <div
          data-testid="textbook-my-guard-banner"
          className={`rounded-2xl border px-4 py-3 flex items-start gap-3 text-xs ${
            uploadGuardStatus.isCooldownActive
              ? 'bg-rose-50 border-rose-200 text-rose-900'
              : 'bg-amber-50 border-amber-200 text-amber-900'
          }`}
        >
          <AlertTriangle className={`w-4 h-4 shrink-0 mt-0.5 ${uploadGuardStatus.isCooldownActive ? 'text-rose-600' : 'text-amber-600'}`} />
          <div className="space-y-0.5">
            <p className="font-bold">
              {uploadGuardStatus.isCooldownActive
                ? `Quyền tải tệp mới đang tạm khóa (${Math.max(1, Math.ceil((uploadGuardStatus.cooldownRemainingSeconds || 60) / 60))} phút)`
                : 'Cảnh báo quy chuẩn tải tài liệu'}
            </p>
            <p className="text-[11px] leading-relaxed opacity-90">
              Hệ thống ghi nhận {uploadGuardStatus.unresolvedViolations24h} tài liệu chưa đạt quy chuẩn trong 24h qua (Strike: {uploadGuardStatus.strikePoints24h}).
              Nếu bộ lọc nhận diện nhầm, bạn có thể bấm nút <strong>Khiếu nại</strong> ngay ở tài liệu bị chặn bên dưới để Quản trị viên kiểm tra và nạp lại mà không cần tải lại tệp.
            </p>
          </div>
        </div>
      )}

      {/* Upload Progress Banner */}
      {uploadProgressState ? (
        <div className="rounded-2xl p-5 border-2 border-dashed border-[#008689] bg-white shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 rounded-xl bg-teal-50 border border-teal-200 text-[#008689] flex items-center justify-center animate-pulse">
                <Sparkles className="w-5 h-5 text-[#008689]" />
              </div>
              <div>
                <h4 className="text-xs font-bold text-slate-900">{uploadProgressState.fileName}</h4>
                <p className="text-[11px] text-slate-500 font-mono">
                  {uploadProgressState.fileSize} • {uploadProgressState.stage}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-sm font-extrabold text-[#008689] font-mono">
                {uploadProgressState.progress}%
              </span>
              {onAbortUpload && (
                <button
                  type="button"
                  data-testid="textbook-upload-abort-btn"
                  onClick={onAbortUpload}
                  className="px-2.5 py-1 text-[11px] font-bold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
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
              <div className="space-y-1">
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

          {/* Thanh tùy chọn OCR & Quy chuẩn tách riêng khỏi vùng bấm upload */}
          <div className="bg-white border border-slate-200/80 rounded-xl px-3.5 py-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-[11px] text-slate-600">
              <button
                type="button"
                data-testid="textbook-my-rules-toggle-btn"
                onClick={() => setShowUploadRules((prev) => !prev)}
                className="inline-flex items-center gap-1.5 font-semibold text-slate-700 hover:text-[#008689] transition-colors"
              >
                <Info className="w-3.5 h-3.5 text-[#008689]" />
                <span>Quy chuẩn học liệu &amp; 8 ngôn ngữ hỗ trợ</span>
                <ChevronDown className={`w-3.5 h-3.5 transition-transform ${showUploadRules ? 'rotate-180' : ''}`} />
              </button>
              <span className="hidden md:inline text-slate-400">
                • Chỉ nạp giáo trình, slide, đề thi (chặn manga/18+)
              </span>
            </div>

            {setScanLanguage && (
              <div className="flex items-center gap-2 shrink-0">
                <Languages className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                <label
                  htmlFor="textbook-my-scan-lang-select-id"
                  className="text-[11px] font-semibold text-slate-500 whitespace-nowrap"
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
            <div className="bg-slate-50 border border-slate-200/90 rounded-xl px-4 py-3 text-[11px] text-slate-600 space-y-1.5 leading-relaxed">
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

      {/* Table of My Textbooks */}
      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-2xs">
        <div className="p-4 px-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-2">
              <span>Giáo trình cá nhân ({textbooks.length})</span>
              <span className="text-[10px] font-semibold text-slate-400 lowercase">• chỉ mình bạn có quyền truy cập</span>
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
            <select
              data-testid="textbook-my-major-filter"
              value={majorFilter}
              onChange={(e) => setMajorFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Ngành: Tất cả ({distinctMajors.length})</option>
              {distinctMajors.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <select
              data-testid="textbook-my-university-filter"
              value={universityFilter}
              onChange={(e) => setUniversityFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]"
            >
              <option value="all">Trường: Tất cả ({distinctUniversities.length})</option>
              {distinctUniversities.map((u) => (
                <option key={u} value={u}>{u}</option>
              ))}
              {otherUniversityCount > 0 && (
                <option value="__other__">Khác ({otherUniversityCount})</option>
              )}
            </select>
            <div className="relative w-full sm:w-auto">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
              <input
                data-testid="textbook-my-search-input"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm tên sách, ngành, khoa, trường..."
                className="pl-9 pr-3.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] text-slate-800 placeholder-slate-400 w-full sm:w-64"
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold text-[11px]">
                <th className="py-3 px-5">Tài liệu</th>
                <th className="py-3 px-4">Quy mô</th>
                <th className="py-3 px-4">Quyền riêng tư</th>
                <th className="py-3 px-5">Trạng thái</th>
                <th className="py-3 px-5 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {isLoadingDocuments && (
                <tr>
                  <td colSpan={5} className="py-8 px-6 text-center text-slate-400">
                    Đang đồng bộ tài liệu cá nhân...
                  </td>
                </tr>
              )}
              {!isLoadingDocuments && visibleMyBooks.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-8 px-6 text-center text-slate-400">
                    Chưa có giáo trình nào phù hợp trong tài khoản này. Hãy tải lên tệp PDF hoặc DOCX để bắt đầu.
                  </td>
                </tr>
              )}
              {visibleMyBooks.map((book) => (
                <tr key={book.id} data-doc-id={book.id} data-testid={`textbook-my-row-${book.id}`} className="hover:bg-slate-50/80 transition-colors">
                  <td className="py-3.5 px-5">
                    <div className="flex items-center space-x-3">
                      <FileText className="w-4 h-4 text-[#008689] shrink-0" />
                      <div>
                        <div className="font-semibold text-slate-900 flex items-center gap-1.5 flex-wrap">
                          <span>{book.name}</span>
                          {!['awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'cancelled', 'quarantined', 'appealing', 'rejected_final'].includes(book.status) && onOpenLineage && (
                            <button
                              type="button"
                              data-testid={`textbook-my-lineage-btn-${book.id}`}
                              data-doc-id={book.id}
                              onClick={() => onOpenLineage(book)}
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200 hover:bg-teal-100 cursor-pointer"
                              title="Xem & quản lý Đời sách (các phiên bản v1, v2...)"
                            >
                              <GitBranch className="w-2.5 h-2.5" />
                              <span>
                                v{book.versionNumber || 1}
                                {(book.versionCount || 1) > 1 ? ` · ${book.versionCount} phiên bản` : ''}
                              </span>
                            </button>
                          )}
                        </div>
                        <div className="text-[10px] text-slate-400 font-mono">
                          {book.size} • Tải lên: {book.uploadedAt}
                        </div>
                        {book.pendingVersion && (
                          <button
                            type="button"
                            data-testid={`textbook-my-pending-chip-${book.id}-btn`}
                            onClick={() => onOpenLineage?.(book)}
                            title="Bấm để mở Đời sách, xem tiến trình và thao tác cho phiên bản mới"
                            className="mt-1 inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md bg-amber-50 hover:bg-amber-100 border border-amber-200 text-[10px] font-semibold text-amber-800 cursor-pointer transition-colors"
                          >
                            <Clock className="w-3 h-3 shrink-0" />
                            <span>
                              Bản v{book.pendingVersion.versionNumber}:{' '}
                              {book.pendingVersion.status === 'awaiting_lineage_confirm'
                                ? 'Chờ xác nhận trùng lặp'
                                : book.pendingVersion.status === 'awaiting_ocr_confirm'
                                ? 'Chờ xác nhận OCR'
                                : book.pendingVersion.status === 'error'
                                ? 'Lỗi xử lý'
                                : `Đang xử lý (${book.pendingVersion.progress || 0}%)`}
                            </span>
                          </button>
                        )}
                      </div>
                    </div>
                  </td>

                  <td className="py-3.5 px-4 text-slate-600 font-mono text-[11px]">
                    {book.totalPages} trang · {book.chaptersCount} chương
                  </td>

                  {/* Privacy Column — 2-level share: outer button controls whole lineage */}
                  <td className="py-3.5 px-4">
                    {['uploading', 'screening', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'error', 'cancelled', 'quarantined', 'appealing', 'rejected_final'].includes(book.status) ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[10px] font-semibold bg-slate-100 text-slate-500 border border-slate-200">
                        <Lock className="w-3 h-3" />
                        <span>Riêng tư (Chờ kiểm duyệt)</span>
                      </span>
                    ) : (() => {
                      const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
                      const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
                      const isPartial = readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt;
                      const isAllShared = sharedCnt > 0 && sharedCnt >= readyCnt;
                      return (
                        <button
                          data-testid={`textbook-my-toggle-share-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => void handleToggleShare(book)}
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-bold border transition-all cursor-pointer ${
                            isAllShared
                              ? 'bg-blue-50 text-blue-700 border-blue-200 hover:bg-blue-100'
                              : isPartial
                              ? 'bg-teal-50 text-[#008689] border-teal-200 hover:bg-teal-100'
                              : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
                          }`}
                          title={
                            isPartial
                              ? 'Một số phiên bản đang chia sẻ. Bấm để chia sẻ toàn bộ hoặc mở Đời sách để chỉnh từng bản'
                              : isAllShared
                              ? 'Bấm để chuyển toàn bộ Đời sách về chế độ Riêng tư'
                              : 'Bấm để chia sẻ toàn bộ bản sẵn sàng lên Thư Viện Giáo Trình'
                          }
                        >
                          {isAllShared ? (
                            <>
                              <Globe className="w-3 h-3 text-blue-600" />
                              <span>Đã chia sẻ Thư viện</span>
                            </>
                          ) : isPartial ? (
                            <>
                              <Globe className="w-3 h-3 text-[#008689]" />
                              <span>Thư viện ({sharedCnt}/{readyCnt} bản)</span>
                            </>
                          ) : (
                            <>
                              <Lock className="w-3 h-3 text-slate-500" />
                              <span>Riêng tư</span>
                            </>
                          )}
                        </button>
                      );
                    })()}
                  </td>

                  <td className="py-3.5 px-5 min-w-[180px]">
                    {book.status === 'uploading' && (
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-sky-700 font-bold flex items-center gap-1">
                            <UploadCloud className="w-3 h-3 animate-pulse text-sky-600" />
                            Đang tải lên máy chủ...
                          </span>
                          <span className="font-mono text-sky-700 font-bold">{book.progress || 10}%</span>
                        </div>
                        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="bg-sky-500 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${Math.min(100, Math.max(5, book.progress || 10))}%` }}
                          />
                        </div>
                      </div>
                    )}
                    {book.status === 'screening' && (
                      <div className="space-y-1">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                          <Cpu className="w-3 h-3 animate-spin" />
                          Đang kiểm duyệt quy chuẩn...
                        </span>
                      </div>
                    )}
                    {book.status === 'awaiting_lineage_confirm' && (
                      <div className="space-y-1">
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300">
                          <AlertTriangle className="w-3 h-3 text-amber-600" />
                          Trùng lặp ~{(book.similarMeta?.similarityPct || 0).toFixed(1)}%
                        </span>
                        <p className="text-[10px] text-amber-700 leading-tight max-w-[230px]">
                          Chờ xác nhận ghép Đời sách hoặc lưu độc lập.
                        </p>
                      </div>
                    )}
                    {book.status === 'awaiting_ocr_confirm' && (
                      <div className="space-y-1">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300">
                          <FileScan className="w-3 h-3 text-amber-600" />
                          Chờ xác nhận quét OCR
                        </span>
                        <p className="text-[11px] text-amber-700 leading-tight max-w-[230px]">
                          Cần OCR {book.ocrMeta?.ocrNeededPages || book.totalPages || '?'} trang •{' '}
                          {book.ocrMeta?.estimatedLabelVi || 'bấm Xác nhận OCR để xem ước lượng'}
                        </p>
                      </div>
                    )}
                    {book.status === 'cancelled' && (
                      <div className="space-y-1">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-300">
                          <XCircle className="w-3 h-3 text-slate-500" />
                          Đã hủy quét
                        </span>
                        {book.errorMessage && (
                          <p className="text-[11px] text-slate-500 leading-tight max-w-[220px]">
                            {book.errorMessage}
                          </p>
                        )}
                      </div>
                    )}
                    {book.status === 'ready' && (
                      <div className="space-y-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                            Sẵn sàng sinh đề
                          </span>
                          <WorkerStatusBadge
                            workerStatus={book.workerStatus}
                            workerProgress={book.workerProgress}
                            workerCompletedAt={book.workerCompletedAt}
                            compact
                          />
                        </div>
                        {book.ocrMeta?.ocrWarning && (
                          <p
                            className="text-[10px] text-amber-700 leading-tight max-w-[220px]"
                            title="Tài liệu đã qua nhận diện chữ OCR, hãy kiểm tra lại công thức toán học và bảng biểu khi sinh đề."
                          >
                            Đã OCR {book.ocrMeta.completedOcrPages ?? book.ocrMeta.ocrNeededPages ?? 0}/
                            {book.ocrMeta.totalPages || book.totalPages || 0} trang
                          </p>
                        )}
                        {((book.ocrMeta?.parseWarnings?.length ?? 0) > 0 || (book.ocrMeta?.unsupportedMathTypeCount || 0) > 0) && (
                          <p
                            className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-1.5 py-0.5 leading-tight max-w-[240px]"
                            title={book.ocrMeta?.parseWarnings?.join(' • ') || ''}
                          >
                            {book.ocrMeta?.parseWarnings?.[0] ||
                              `Bỏ qua ${book.ocrMeta?.unsupportedMathTypeCount} công thức MathType cũ (.wmf/.emf) không dịch được`}
                          </p>
                        )}
                      </div>
                    )}
                    {book.status === 'embedding' && (
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-[#008689] font-bold flex items-center gap-1">
                            <Cpu className="w-3 h-3 animate-spin" />
                            Đang lập chỉ mục vector...
                          </span>
                          <span className="font-mono text-[#008689] font-bold">{book.progress}%</span>
                        </div>
                        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="bg-gradient-to-r from-teal-500 to-cyan-500 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${Math.min(100, Math.max(5, book.progress))}%` }}
                          />
                        </div>
                      </div>
                    )}
                    {book.status === 'extracting' && (
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-amber-700 font-bold flex items-center gap-1">
                            <Clock className="w-3 h-3 animate-spin text-amber-600" />
                            Đang bóc tách văn bản...
                          </span>
                          <span className="font-mono text-amber-700 font-bold">{book.progress || 25}%</span>
                        </div>
                        <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                          <div
                            className="bg-amber-500 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${Math.min(100, Math.max(5, book.progress || 25))}%` }}
                          />
                        </div>
                      </div>
                    )}
                    {(book.status === 'error' || book.status === 'quarantined' || book.status === 'appealing' || book.status === 'rejected_final') && (
                      <div className="space-y-1">
                        {book.status === 'quarantined' ? (
                          <span
                            className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-300"
                            title={book.moderationReason || book.errorMessage}
                          >
                            <ShieldAlert className="w-3 h-3 text-amber-600" />
                            Đã chặn (Chưa đạt chuẩn)
                          </span>
                        ) : book.status === 'appealing' ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-purple-50 text-purple-800 border border-purple-200">
                            <MessageSquareWarning className="w-3 h-3 text-purple-600" />
                            Đang chờ Admin duyệt
                          </span>
                        ) : book.status === 'rejected_final' ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-300">
                            <AlertCircle className="w-3 h-3 text-slate-500" />
                            Từ chối vĩnh viễn
                          </span>
                        ) : (
                          <span
                            className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-rose-50 text-rose-700 border border-rose-200"
                            title={book.errorMessage || 'Quá trình bóc tách tài liệu gặp sự cố'}
                          >
                            <AlertCircle className="w-3 h-3 text-rose-600" />
                            Lỗi xử lý
                          </span>
                        )}
                        {(book.adminReviewNote || book.moderationReason || book.errorMessage) && (
                          <p
                            className={`text-[10px] max-w-[230px] leading-snug line-clamp-2 ${
                              book.status === 'appealing' ? 'text-purple-700' : 'text-rose-600'
                            }`}
                            title={book.adminReviewNote || book.moderationReason || book.errorMessage}
                          >
                            {book.status === 'rejected_final' && book.adminReviewNote
                              ? `Admin: ${book.adminReviewNote}`
                              : book.moderationReason || book.errorMessage}
                          </p>
                        )}
                      </div>
                    )}
                  </td>

                  <td className="py-3.5 px-5 text-right space-x-1 whitespace-nowrap">
                    {((book.status === 'awaiting_lineage_confirm' && book.similarMeta) ||
                      (book.pendingVersion?.status === 'awaiting_lineage_confirm' && book.pendingVersion.similarMeta)) &&
                      onOpenSimilarConfirm && (() => {
                        const isSelf = book.status === 'awaiting_lineage_confirm' && Boolean(book.similarMeta);
                        const simDocId = isSelf ? book.id : book.pendingVersion!.id;
                        const simName = isSelf ? book.name : book.pendingVersion!.name;
                        const simMeta = (isSelf ? book.similarMeta : book.pendingVersion!.similarMeta)!;
                        return (
                          <button
                            type="button"
                            data-testid={`textbook-my-resolve-similar-btn-${simDocId}`}
                            data-doc-id={simDocId}
                            onClick={() => onOpenSimilarConfirm(simDocId, simName, simMeta, book)}
                            className="px-2.5 py-1 text-[11px] font-bold bg-amber-500 hover:bg-amber-600 text-white rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1 shadow-xs"
                            title="Xác nhận trùng lặp nội dung / ghép Đời sách"
                          >
                            <GitBranch className="w-3.5 h-3.5" />
                            <span>Xác nhận trùng lặp / Đời sách</span>
                          </button>
                        );
                      })()}
                    {book.status === 'awaiting_ocr_confirm' && onOpenOcrConfirm && (
                      <button
                        type="button"
                        data-testid={`textbook-my-ocr-confirm-btn-${book.id}`}
                        data-doc-id={book.id}
                        onClick={() => onOpenOcrConfirm(book)}
                        className="px-2.5 py-1 text-xs font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                        title="Xem cảnh báo giới hạn OCR, ước lượng thời gian và xác nhận quét"
                      >
                        <FileScan className="w-3.5 h-3.5" />
                        <span>Xác nhận OCR</span>
                      </button>
                    )}
                    {['screening', 'uploading', 'extracting', 'embedding'].includes(book.status) && onCancelProcessing && (
                      <button
                        type="button"
                        data-testid={`textbook-my-cancel-btn-${book.id}`}
                        data-doc-id={book.id}
                        onClick={() => void onCancelProcessing(book)}
                        className="px-2.5 py-1 text-xs font-bold bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                        title="Dừng ngay tiến trình kiểm duyệt hoặc quét OCR đang chạy"
                      >
                        <StopCircle className="w-3.5 h-3.5" />
                        <span>Dừng quét</span>
                      </button>
                    )}
                    {(book.status === 'cancelled' || book.status === 'error') && onRetryScan && (
                      <button
                        type="button"
                        data-testid={`textbook-my-retry-btn-${book.id}`}
                        data-doc-id={book.id}
                        disabled={retryingDocId === book.id}
                        onClick={() => void onRetryScan(book)}
                        className="px-2.5 py-1 text-xs font-bold bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1 disabled:opacity-50"
                        title="Chạy quét lại tài liệu này từ tệp gốc đã lưu trên máy chủ"
                      >
                        <RotateCcw className={`w-3.5 h-3.5 ${retryingDocId === book.id ? 'animate-spin' : ''}`} />
                        <span>{retryingDocId === book.id ? 'Đang khởi động...' : 'Quét lại'}</span>
                      </button>
                    )}
                    {isAppealableBook(book) && onSubmitAppeal && (
                      <button
                        type="button"
                        data-testid={`textbook-my-appeal-btn-${book.id}`}
                        data-doc-id={book.id}
                        onClick={() => setAppealingBook(book)}
                        className="px-2.5 py-1 text-xs font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                        title="Khiếu nại nếu hệ thống lọc nhầm (tệp gốc vẫn được giữ, không cần tải lại)"
                      >
                        <ShieldAlert className="w-3.5 h-3.5" />
                        <span>Khiếu nại</span>
                      </button>
                    )}
                    {book.status === 'ready' && (
                      <>
                        <button
                          data-testid={`textbook-my-share-email-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => {
                            setSelectedBookForEmail(book);
                            setIsShareEmailModalOpen(true);
                          }}
                          className="p-1.5 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                          title="Gửi riêng giáo trình cho đồng nghiệp qua Email"
                        >
                          <Mail className="w-3.5 h-3.5" />
                        </button>
                        <button
                          data-testid={`textbook-my-inspect-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => void handleInspectChunks(book)}
                          className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                          title="Xem trích đoạn RAG đã bóc tách"
                        >
                          <Eye className="w-4 h-4" />
                        </button>
                        <button
                          data-testid={`textbook-my-view-original-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => handleViewOriginalDocument(book)}
                          className="px-2 py-1 text-xs font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                          title="Xem file giáo trình gốc (PDF/Word)"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          <span>File gốc</span>
                        </button>
                        <button
                          data-testid={`textbook-my-use-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => handleUseBook(book)}
                          className="px-2.5 py-1 text-xs font-bold text-[#008689] hover:bg-[#e0f7fa] rounded-lg transition-colors cursor-pointer inline-flex items-center gap-1"
                          title="Sử dụng giáo trình này để sinh đề thi Bloom"
                        >
                          <span>Sinh Đề</span>
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      </>
                    )}
                    <button
                      data-testid={`textbook-my-delete-btn-${book.id}`}
                      data-doc-id={book.id}
                      onClick={() => (onRequestDelete ? onRequestDelete(book, false) : void handleDelete(book.id, book.name))}
                      className="p-1.5 text-slate-300 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition-colors cursor-pointer inline-flex items-center"
                      title="Xóa tài liệu"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {onSubmitAppeal && (
        <TextbookAppealModal
          book={appealingBook}
          onClose={() => setAppealingBook(null)}
          onSubmit={onSubmitAppeal}
        />
      )}
    </div>
  );
};

export default MyTextbooksTab;
