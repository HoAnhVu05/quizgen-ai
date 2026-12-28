import React, { useEffect, useState } from 'react';
import { X, ShieldAlert, FileCheck2, Send, Loader2, Eye } from 'lucide-react';
import { TextbookFile } from '../../types';

export interface TextbookAppealModalProps {
  book: TextbookFile | null;
  onClose: () => void;
  onSubmit: (docId: string, reason: string) => Promise<boolean>;
  onInspectViolation?: (doc: { id: string; name?: string }) => void;
}

export const TextbookAppealModal: React.FC<TextbookAppealModalProps> = ({
  book,
  onClose,
  onSubmit,
  onInspectViolation,
}) => {
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (book) setReason('');
  }, [book]);

  if (!book) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (reason.trim().length < 8 || submitting) return;
    setSubmitting(true);
    try {
      const ok = await onSubmit(book.id, reason.trim());
      if (ok) onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      data-testid="textbook-appeal-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4 animate-in fade-in duration-150"
    >
      <div className="bg-white w-full max-w-lg rounded-2xl border border-slate-200 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 bg-amber-50/60">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-amber-100 text-amber-700 flex items-center justify-center">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">
                Khiếu nại &amp; Yêu cầu kiểm tra lại tài liệu
              </h3>
              <p className="text-[11px] text-slate-500 truncate max-w-[330px]" title={book.name}>
                {book.name}
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="textbook-appeal-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
            title="Đóng cửa sổ khiếu nại"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="p-5 space-y-4">
          <div className="rounded-xl bg-rose-50/70 border border-rose-200 p-3 text-xs text-rose-800 space-y-2">
            <div>
              <p className="font-bold">Lý do hệ thống tạm chặn:</p>
              <p className="leading-relaxed">
                {book.moderationReason || book.errorMessage || 'Tài liệu chưa khớp tiêu chuẩn học liệu tự động.'}
              </p>
            </div>
            {onInspectViolation && (
              <button
                type="button"
                data-testid="textbook-appeal-inspect-violation-btn"
                onClick={() => onInspectViolation({ id: book.id, name: book.name })}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white hover:bg-rose-100 border border-rose-200 text-[11px] font-bold text-rose-700 cursor-pointer"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Xem vị trí vi phạm</span>
              </button>
            )}
          </div>

          <div className="rounded-xl bg-teal-50/70 border border-teal-200 p-3 flex items-start gap-2.5 text-xs text-teal-900">
            <FileCheck2 className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
            <p className="leading-relaxed">
              <strong>Không cần tải lại tệp lần 2:</strong> Tệp gốc của bạn vẫn đang được hệ thống bảo lưu an toàn.
              Nếu Quản trị viên xác nhận bộ lọc tự động nhầm lẫn, tài liệu sẽ được tự động nạp lại ngay vào thư viện của bạn.
            </p>
          </div>

          <div className="space-y-1.5">
            <label className="block text-xs font-bold text-slate-700">
              Nội dung giải trình gửi Quản trị viên <span className="text-rose-500">*</span>
            </label>
            <textarea
              data-testid="textbook-appeal-reason-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              maxLength={500}
              required
              placeholder="Ví dụ: Đây là giáo trình Đồ họa Kỹ thuật / Y học có nhiều hình minh họa chứ không phải truyện tranh..."
              className="w-full px-3.5 py-2.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689] focus:ring-2 focus:ring-teal-500/15 resize-none"
            />
            <div className="flex items-center justify-between text-[10.5px] text-slate-400">
              <span>Tối thiểu 8 ký tự để Quản trị viên đối chiếu nhanh</span>
              <span>{reason.trim().length}/500</span>
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
            <button
              type="button"
              data-testid="textbook-appeal-cancel-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              Hủy bỏ
            </button>
            <button
              type="submit"
              data-testid="textbook-appeal-submit-btn"
              disabled={reason.trim().length < 8 || submitting}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#006b6e] text-white cursor-pointer disabled:opacity-50"
            >
              {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              <span>{submitting ? 'Đang gửi...' : 'Gửi Admin kiểm tra'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default TextbookAppealModal;
