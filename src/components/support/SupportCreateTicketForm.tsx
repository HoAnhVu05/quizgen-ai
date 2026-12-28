import React from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileText,
  Image as ImageIcon,
  Info,
  LifeBuoy,
  Send,
  Sparkles,
  X,
} from 'lucide-react';
import { UserProfile } from '../../types';
import { AttachmentPreview, formatApiErrorMessage } from './supportTypes';

export interface SupportCreateTicketFormProps {
  currentUser?: UserProfile | null;
  submitSuccess: boolean;
  submitErrorMessage: string | null;
  formSubject: string;
  setFormSubject: (v: string) => void;
  formCategory: string;
  setFormCategory: (v: string) => void;
  formPriority: string;
  setFormPriority: (v: string) => void;
  formDescription: string;
  setFormDescription: (v: string) => void;
  isDraggingCreate: boolean;
  setIsDraggingCreate: (v: boolean) => void;
  createFileInputRef: React.RefObject<HTMLInputElement>;
  appendCreateFiles: (files: File[]) => void;
  removeCreateFile: (idx: number) => void;
  createPreviews: AttachmentPreview[];
  aiTip: string | null;
  isSubmitting: boolean;
  onCancel: () => void;
  onSubmit: (e: React.FormEvent) => void;
  onOpenLightbox: (url: string, caption: string) => void;
}

export const SupportCreateTicketForm: React.FC<SupportCreateTicketFormProps> = ({
  currentUser,
  submitSuccess,
  submitErrorMessage,
  formSubject,
  setFormSubject,
  formCategory,
  setFormCategory,
  formPriority,
  setFormPriority,
  formDescription,
  setFormDescription,
  isDraggingCreate,
  setIsDraggingCreate,
  createFileInputRef,
  appendCreateFiles,
  removeCreateFile,
  createPreviews,
  aiTip,
  isSubmitting,
  onCancel,
  onSubmit,
  onOpenLightbox,
}) => (
  <div className="max-w-3xl mx-auto bg-white border border-slate-200/90 rounded-2xl p-6 sm:p-8 shadow-sm space-y-6">
    <div className="border-b border-slate-100 pb-4">
      <h2 className="text-base sm:text-lg font-extrabold text-slate-900 flex items-center gap-2">
        <LifeBuoy className="w-5 h-5 text-[#008689]" />
        <span>Tạo Phiếu Hỗ Trợ Kỹ Thuật &amp; Báo Lỗi Hệ Thống</span>
      </h2>
      <p className="text-xs text-slate-500 mt-1">
        Kỹ sư QuizGen AI cam kết phản hồi trong vòng{' '}
        <strong className="text-[#008689]">
          {currentUser?.planTier === 'ENTERPRISE' ? '1 giờ' : '4 giờ'}
        </strong>{' '}
        theo tiêu chuẩn chất lượng dịch vụ SLA.
      </p>
    </div>

    {submitSuccess ? (
      <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-8 text-center my-6 animate-in zoom-in-95 duration-200">
        <CheckCircle2 className="w-12 h-12 text-emerald-600 mx-auto mb-2 animate-bounce" />
        <h4 className="text-sm font-extrabold text-slate-900">Gửi phiếu hỗ trợ thành công!</h4>
        <p className="text-xs text-slate-600 mt-1">
          Mã ticket đã được cấp phát. Đang mở luồng trao đổi trực tiếp với Đội ngũ Kỹ sư...
        </p>
      </div>
    ) : (
      <form onSubmit={onSubmit} className="space-y-4 sm:space-y-5">
        {submitErrorMessage && (
          <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{typeof submitErrorMessage === 'string' ? submitErrorMessage : formatApiErrorMessage(submitErrorMessage)}</span>
          </div>
        )}

        <div>
          <label className="block text-xs font-bold text-slate-700 mb-1.5">
            Tiêu đề sự cố / Yêu cầu <span className="text-rose-500">*</span>
          </label>
          <input
            type="text"
            data-testid="support-ticket-subject-input"
            required
            value={formSubject}
            onChange={(e) => setFormSubject(e.target.value)}
            placeholder="VD: Lỗi vỡ font công thức toán khi xuất file Word hoặc lệch lề phiếu OMR"
            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:border-[#008689] focus:bg-white transition-all shadow-sm"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1.5">Phân hệ phát sinh sự cố</label>
            <select
              data-testid="support-ticket-category-select"
              value={formCategory}
              onChange={(e) => setFormCategory(e.target.value)}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs text-slate-800 focus:outline-none focus:border-[#008689] focus:bg-white"
            >
              <option value="EXAM_EXPORT_ERROR">1. Đóng gói &amp; Xuất Word / PDF OMR / Canvas QTI</option>
              <option value="DOC_PARSING_ERROR">2. Nạp &amp; Bóc tách Giáo trình (PDF/DOCX/OCR)</option>
              <option value="AI_HALLUCINATION">3. Chất lượng câu hỏi AI &amp; Thang đo Bloom</option>
              <option value="PAYMENT_BILLING">4. Cổng thanh toán VietQR &amp; Gói cước PRO</option>
              <option value="ACCOUNT_SECURITY">5. Tài khoản &amp; Đăng nhập Google SSO</option>
              <option value="FEATURE_REQUEST">6. Đề xuất Tính năng Mới</option>
              <option value="GENERAL_INQUIRY">7. Hỏi đáp Chung</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1.5">Mức độ ưu tiên</label>
            <select
              data-testid="support-ticket-priority-select"
              value={formPriority}
              onChange={(e) => setFormPriority(e.target.value)}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2.5 text-xs text-slate-800 focus:outline-none focus:border-[#008689] focus:bg-white"
            >
              <option value="LOW">Thấp (Tư vấn, đóng góp ý kiến)</option>
              <option value="MEDIUM">Trung bình (Lỗi thông thường)</option>
              <option value="HIGH">Cao (Ảnh hưởng tiến độ biên soạn đề)</option>
              <option value="CRITICAL">Khẩn cấp (Trường thi đang chờ in ấn gấp)</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-bold text-slate-700 mb-1.5">
            Mô tả chi tiết sự cố <span className="text-rose-500">*</span>
          </label>
          <textarea
            data-testid="support-ticket-description-input"
            required
            rows={4}
            value={formDescription}
            onChange={(e) => setFormDescription(e.target.value)}
            placeholder="Mô tả cụ thể các bước gây ra lỗi, câu hỏi nào bị ảnh hưởng hoặc mã đề thi đang thao tác..."
            className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:border-[#008689] focus:bg-white leading-relaxed"
          />
        </div>

        {/* ─── KHAY ĐÍNH KÈM ẢNH LỖI TIỆN LỢI ─── */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
              <ImageIcon className="w-4 h-4 text-[#008689]" />
              <span>Ảnh chụp màn hình lỗi &amp; Tệp minh chứng</span>
            </label>
            <span className="text-[11px] text-[#008689] font-mono">
              (Bấm <strong>Win + Shift + S</strong> rồi <strong>Ctrl + V</strong> để dán ảnh)
            </span>
          </div>

          <label
            data-testid="support-create-file-dropzone"
            onDragOver={(e) => {
              e.preventDefault();
              setIsDraggingCreate(true);
            }}
            onDragLeave={() => setIsDraggingCreate(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDraggingCreate(false);
              if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                appendCreateFiles(Array.from(e.dataTransfer.files));
              }
            }}
            className={`block p-5 rounded-2xl border-2 border-dashed transition-all text-center cursor-pointer ${
              isDraggingCreate
                ? 'border-[#008689] bg-teal-50/50 scale-[1.01]'
                : 'border-slate-300 hover:border-[#008689] bg-slate-50/60'
            }`}
          >
            <input
              id="support-create-file-input"
              data-testid="support-create-file-input"
              type="file"
              ref={createFileInputRef}
              multiple
              accept="image/*,.pdf,.docx,.xlsx,.zip"
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) appendCreateFiles(Array.from(e.target.files));
                e.target.value = '';
              }}
              className="hidden"
            />
            <div className="flex flex-col items-center gap-1.5">
              <div className="w-10 h-10 rounded-xl bg-white border border-slate-200 flex items-center justify-center text-[#008689] shadow-sm">
                <ImageIcon className="w-5 h-5" />
              </div>
              <p className="text-xs font-bold text-slate-800 mt-1">
                Bấm vào đây để chọn ảnh hoặc kéo thả tệp vào đây
              </p>
              <p className="text-[11px] text-slate-400">
                Hỗ trợ ảnh PNG, JPG, WEBP hoặc tệp Word, PDF, ZIP (Tối đa 5 tệp, 15MB/tệp)
              </p>
            </div>
          </label>

          {createPreviews.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 pt-2">
              {createPreviews.map((p, idx) => (
                <div
                  key={idx}
                  className="relative group rounded-xl overflow-hidden border border-slate-200 bg-white p-2 flex items-center gap-2.5 shadow-sm"
                >
                  {p.isImage ? (
                    <img
                      src={p.url}
                      alt={p.name}
                      className="w-12 h-12 object-cover rounded-lg shrink-0 cursor-pointer hover:opacity-90 transition-opacity border border-slate-100"
                      onClick={(e) => {
                        e.stopPropagation();
                        onOpenLightbox(p.url, p.name);
                      }}
                    />
                  ) : (
                    <div className="w-12 h-12 rounded-lg bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center shrink-0">
                      <FileText className="w-6 h-6" />
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-bold text-slate-800 truncate">{p.name}</p>
                    <span className="text-[10px] text-slate-400 font-mono">{p.size}</span>
                  </div>
                  <button
                    type="button"
                    data-testid={`support-create-att-remove-btn-${idx}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      removeCreateFile(idx);
                    }}
                    className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg cursor-pointer transition-colors"
                    title="Xóa tệp này"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {aiTip && (
          <div className="bg-teal-50 border border-teal-200 rounded-xl p-3.5 flex items-start gap-3">
            <Sparkles className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
            <p className="text-xs text-teal-900 leading-relaxed font-medium">{aiTip}</p>
          </div>
        )}

        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 flex items-center gap-2.5 text-[11px] text-slate-500">
          <Info className="w-4 h-4 text-[#008689] shrink-0" />
          <span>
            Hệ thống tự động ghi nhận phiên bản trình duyệt, độ phân giải màn hình và URL để kỹ thuật viên chẩn đoán lỗi nhanh nhất.
          </span>
        </div>

        <div className="pt-2 flex items-center justify-end gap-3">
          <button
            type="button"
            data-testid="support-ticket-cancel-btn"
            onClick={onCancel}
            className="px-4 py-2.5 rounded-xl text-xs font-bold text-slate-500 hover:text-slate-800 hover:bg-slate-100 cursor-pointer"
          >
            Hủy bỏ
          </button>
          <button
            type="submit"
            data-testid="support-ticket-submit-btn"
            disabled={isSubmitting}
            className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs transition-all shadow-sm disabled:opacity-50 cursor-pointer"
          >
            <Send className="w-4 h-4" />
            <span>{isSubmitting ? 'Đang gửi...' : 'Gửi phiếu hỗ trợ'}</span>
          </button>
        </div>
      </form>
    )}
  </div>
);
