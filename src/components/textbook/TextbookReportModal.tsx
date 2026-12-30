import React, { useEffect, useState } from 'react';
import { AlertCircle, Loader2, Send, X } from 'lucide-react';
import { TextbookFile } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';

export interface TextbookReportModalProps {
  book: TextbookFile | null;
  onClose: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const REPORT_CATEGORIES = [
  { id: 'font_or_math_error', label: 'Lỗi font chữ / Mất công thức / Vỡ bảng' },
  { id: 'inappropriate_18plus', label: 'Nội dung 18+ / Phản cảm / Chửi bậy lọt lọc' },
  { id: 'junk_non_academic', label: 'Tài liệu rác / Truyện tranh / Không phải học thuật' },
  { id: 'wrong_metadata_duplicate', label: 'Sai môn học / Trường hoặc trùng lặp' },
  { id: 'other', label: 'Vấn đề khác' },
] as const;

export const TextbookReportModal: React.FC<TextbookReportModalProps> = ({
  book,
  onClose,
  onShowToast,
}) => {
  const [category, setCategory] = useState<string>('font_or_math_error');
  const [pageHint, setPageHint] = useState<string>('');
  const [reason, setReason] = useState<string>('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setCategory('font_or_math_error');
    setPageHint('');
    setReason('');
  }, [book?.id]);

  useEffect(() => {
    if (!book) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submitting) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [book, submitting, onClose]);

  if (!book) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanReason = reason.trim();
    if (cleanReason.length < 5) {
      onShowToast?.('warning', 'Thiếu mô tả', 'Vui lòng mô tả ngắn gọn lỗi gặp phải (ít nhất 5 ký tự).');
      return;
    }
    setSubmitting(true);
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'report',
        documentId: book.id,
        documentName: book.name,
        category,
        pageHint: pageHint.trim() || undefined,
        reason: cleanReason,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) {
        throw new Error(cmdRes.data?.detail || cmdRes.error || 'Vui lòng thử lại sau.');
      }
      onShowToast?.(
        'success',
        'Đã gửi báo cáo giáo trình',
        `Cảm ơn Thầy/Cô đã phản ánh về "${book.name}". Quản trị viên sẽ kiểm tra sớm.`
      );
      setReason('');
      setPageHint('');
      onClose();
    } catch (err: any) {
      onShowToast?.('error', 'Không thể gửi báo cáo', err?.message || 'Vui lòng thử lại sau.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      data-testid="textbook-report-modal"
      data-doc-id={book.id}
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="bg-white w-full max-w-md rounded-2xl shadow-2xl border border-slate-200 overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-slate-200 bg-rose-50/70 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-rose-100 text-rose-600 flex items-center justify-center shrink-0">
              <AlertCircle className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-xs font-extrabold text-slate-900">Báo cáo giáo trình trên Thư viện</h3>
              <p className="text-[11px] text-slate-500 truncate">{book.name}</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="textbook-report-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-3.5 text-xs">
          <div className="space-y-1">
            <label className="block font-bold text-slate-700">Loại vấn đề gặp phải</label>
            <select
              data-testid="textbook-report-category-select"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-slate-800 font-semibold outline-none focus:border-[#008689]"
            >
              {REPORT_CATEGORIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block font-bold text-slate-700">Trang / Chương lỗi (không bắt buộc)</label>
            <input
              type="text"
              data-testid="textbook-report-page-input"
              value={pageHint}
              onChange={(e) => setPageHint(e.target.value)}
              placeholder="Ví dụ: Trang 14 - Chương 2"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-800 outline-none focus:border-[#008689]"
            />
          </div>

          <div className="space-y-1">
            <label className="block font-bold text-slate-700">Mô tả chi tiết *</label>
            <textarea
              data-testid="textbook-report-reason-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={3}
              required
              placeholder="Mô tả rõ trang nào bị vỡ font/mất công thức hoặc chứa nội dung không phù hợp..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-slate-800 outline-none focus:border-[#008689] resize-none"
            />
          </div>
        </div>

        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-100 flex items-center justify-end gap-2">
          <button
            type="button"
            data-testid="textbook-report-cancel-btn"
            onClick={onClose}
            disabled={submitting}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer"
          >
            Hủy
          </button>
          <button
            type="submit"
            data-testid="textbook-report-submit-btn"
            disabled={submitting}
            className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            {submitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            <span>{submitting ? 'Đang gửi...' : 'Gửi báo cáo Admin'}</span>
          </button>
        </div>
      </form>
    </div>
  );
};

export default TextbookReportModal;
