import React from 'react';
import { AlertTriangle, Clock, FileScan, Loader2, X, XCircle } from 'lucide-react';
import { TextbookFile } from '../../types';

export interface TextbookOcrConfirmModalProps {
  book: TextbookFile | null;
  isSubmitting: boolean;
  onClose: () => void;
  onDecision: (docId: string, action: 'proceed' | 'cancel') => void | Promise<void>;
}

/**
 * Modal xác nhận trước khi đưa tệp PDF scan hoặc lỗi CMap vào hàng đợi OCR bằng Tesseract.
 */
export const TextbookOcrConfirmModal: React.FC<TextbookOcrConfirmModalProps> = ({
  book,
  isSubmitting,
  onClose,
  onDecision,
}) => {
  if (!book || book.status !== 'awaiting_ocr_confirm') return null;

  const meta = book.ocrMeta || {};
  const totalPages = meta.totalPages || book.totalPages || 0;
  const textOkPages = meta.textOkPages || 0;
  const imageScanPages = meta.imageScanPages || 0;
  const brokenCmapPages = meta.brokenCmapPages || 0;
  const ocrNeededPages = meta.ocrNeededPages || imageScanPages + brokenCmapPages || totalPages;
  const maxOcrLimit = meta.maxOcrLimit || 300;
  const queueAhead = meta.queueAhead || 0;
  const estimatedLabel = meta.estimatedLabelVi || 'tùy thuộc mật độ chữ và công thức trên mỗi trang';
  const kindLabel =
    meta.kind === 'hybrid_pdf'
      ? 'PDF hỗn hợp (vừa có trang chữ gốc vừa có trang ảnh scan / lỗi font)'
      : meta.kind === 'broken_cmap_pdf' || meta.kind === 'broken_cmap'
      ? 'PDF lỗi bảng mã font nặng (CMap hỏng)'
      : meta.kind === 'hybrid_docx' || meta.kind === 'scanned_docx'
      ? 'Tệp Word (.docx) chứa nhiều trang ảnh scan'
      : 'PDF dạng ảnh scan';

  return (
    <div
      data-testid="textbook-ocr-confirm-modal"
      className="fixed inset-0 z-[65] flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4"
    >
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg overflow-hidden">
        <div className="px-5 py-4 bg-amber-50 border-b border-amber-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5 text-amber-900 font-bold text-sm">
            <FileScan className="w-5 h-5 text-amber-600 shrink-0" />
            <span>Xác nhận quét OCR cho tệp scan / lỗi font</span>
          </div>
          <button
            type="button"
            data-testid="textbook-ocr-confirm-close-btn"
            onClick={onClose}
            disabled={isSubmitting}
            className="text-amber-700 hover:text-amber-900 p-1 rounded-lg cursor-pointer disabled:opacity-50"
            title="Đóng tạm hộp thoại (tệp vẫn giữ trạng thái chờ xác nhận)"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="text-xs text-slate-700 space-y-1.5">
            <div>
              Tệp giáo trình: <strong className="text-slate-900 break-all">{book.name}</strong>
            </div>
            <div>
              Phân loại phát hiện: <span className="font-semibold text-amber-800">{kindLabel}</span>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 text-center bg-slate-50 border border-slate-200 rounded-xl p-3">
            <div>
              <div className="text-[11px] text-slate-500">Tổng số trang</div>
              <div className="text-sm font-extrabold text-slate-900 font-mono">{totalPages}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Trang chữ đọc trực tiếp</div>
              <div className="text-sm font-extrabold text-emerald-700 font-mono">{textOkPages}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Trang cần OCR (≤ {maxOcrLimit})</div>
              <div className="text-sm font-extrabold text-amber-700 font-mono">{ocrNeededPages}</div>
            </div>
          </div>

          <div className="rounded-xl bg-teal-50/70 border border-teal-200 p-3 flex items-start gap-2.5 text-xs text-teal-900">
            <Clock className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">
                Thời gian dự kiến hoàn tất: <span className="text-[#008689]">{estimatedLabel}</span>
              </div>
              {queueAhead > 0 && (
                <div className="text-[11px] text-teal-700 mt-0.5">
                  Hiện có {queueAhead} tệp scan đang chạy trước trong hàng đợi OCR — tệp của bạn sẽ tự chạy tuần tự và có thể bấm dừng bất kỳ lúc nào.
                </div>
              )}
            </div>
          </div>

          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3.5 flex items-start gap-2.5 text-xs text-amber-900 leading-relaxed">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="font-bold">Lưu ý quan trọng về giới hạn công nghệ OCR:</div>
              <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-amber-800">
                <li>
                  Quá trình nhận diện chữ bằng Tesseract chạy trên CPU máy chủ nên <strong>tốn nhiều thời gian hơn bản PDF chữ thường</strong>.
                </li>
                <li>
                  Hệ thống OCR <strong>không đảm bảo lấy trọn vẹn 100% nội dung</strong>: công thức toán/lý/hóa, ký hiệu đặc biệt, bảng biểu phức tạp hoặc trang chia 2 cột có thể bị sai lệch hoặc thiếu chữ.
                </li>
                <li>
                  Nếu bạn có bản PDF xuất từ Word/LaTeX (bôi đen copy chữ được), hãy ưu tiên tải bản đó để AI sinh đề chính xác nhất.
                </li>
              </ul>
            </div>
          </div>
        </div>

        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
          <button
            type="button"
            data-testid="textbook-ocr-confirm-cancel-btn"
            onClick={() => void onDecision(book.id, 'cancel')}
            disabled={isSubmitting}
            className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-xl hover:bg-slate-100 cursor-pointer disabled:opacity-50 inline-flex items-center gap-1.5"
          >
            <XCircle className="w-3.5 h-3.5 text-rose-500" />
            <span>Hủy & chọn tệp khác</span>
          </button>
          <button
            type="button"
            data-testid="textbook-ocr-confirm-proceed-btn"
            onClick={() => void onDecision(book.id, 'proceed')}
            disabled={isSubmitting}
            className="px-4 py-2 text-xs font-bold text-white bg-[#008689] hover:bg-[#006e70] rounded-xl disabled:opacity-60 cursor-pointer inline-flex items-center gap-1.5"
          >
            {isSubmitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileScan className="w-3.5 h-3.5" />}
            <span>{isSubmitting ? 'Đang đưa vào hàng đợi...' : 'Chấp nhận quét OCR'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
