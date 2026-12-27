import React, { useRef, useState } from 'react';
import { CheckCircle2, LifeBuoy, Mail, Paperclip, PhoneCall, Send, X } from 'lucide-react';
import { SUPPORT_CONFIG } from '../../../config/supportConfig';
import type { SupportTicketActionData } from '../../QuantaMarkdownRenderer';

export const SupportTicketCard: React.FC<{
  data: SupportTicketActionData;
  onSubmitTicket?: (data: SupportTicketActionData) => Promise<boolean> | void;
}> = ({ data, onSubmitTicket }) => {
  const [editableTitle, setEditableTitle] = useState(data.title || '');
  const [editableDesc, setEditableDesc] = useState(data.description || '');
  const [note, setNote] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [previews, setPreviews] = useState<{ id: string; url: string; name: string; size: string }[]>([]);
  const [isSent, setIsSent] = useState<boolean>(Boolean(data.autoSubmit));
  const [isExpandedNote, setIsExpandedNote] = useState(false);
  const [sentFileCount, setSentFileCount] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleAddFiles = (newFiles: FileList | File[]) => {
    const validFiles: File[] = [];
    const newPreviews: { id: string; url: string; name: string; size: string }[] = [];
    Array.from(newFiles).forEach((f) => {
      if (f.type.startsWith('image/') && f.size <= 10 * 1024 * 1024) {
        validFiles.push(f);
        newPreviews.push({
          id: `${Date.now()}-${Math.random().toString(36).substring(2, 7)}`,
          url: URL.createObjectURL(f),
          name: f.name,
          size: f.size > 1024 * 1024 ? `${(f.size / (1024 * 1024)).toFixed(1)} MB` : `${Math.round(f.size / 1024)} KB`,
        });
      }
    });
    if (validFiles.length > 0) {
      setFiles((prev) => [...prev, ...validFiles]);
      setPreviews((prev) => [...prev, ...newPreviews]);
    }
  };

  const handleRemoveFile = (index: number) => {
    if (previews[index]?.url) URL.revokeObjectURL(previews[index].url);
    setFiles((prev) => prev.filter((_, i) => i !== index));
    setPreviews((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSend = async () => {
    setIsSubmitting(true);
    setSentFileCount(files.length);
    try {
      let ok = false;
      if (onSubmitTicket) {
        const res = await onSubmitTicket({
          ...data,
          title: editableTitle.trim() || data.title,
          description: `${editableDesc.trim() || data.description}${note.trim() ? ` (Ghi chú: ${note.trim()})` : ''}`,
          files,
        });
        ok = res !== false;
      }
      if (ok) setIsSent(true);
    } catch {
      // Giữ nguyên biểu mẫu chưa gửi để người dùng có thể thử lại.
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="my-3 p-3.5 bg-gradient-to-br from-amber-50 to-orange-50 border border-amber-200/90 rounded-2xl shadow-sm text-slate-800 space-y-2.5"
      onPaste={(e) => {
        if (e.clipboardData.files?.length) {
          e.preventDefault();
          handleAddFiles(e.clipboardData.files);
        }
      }}
    >
      <div className="flex items-center justify-between pb-2 border-b border-amber-200/70">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-amber-500 text-white flex items-center justify-center shrink-0">
            <LifeBuoy className="w-4 h-4" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900 tracking-tight">Phiếu Hỗ Trợ Kỹ Thuật &amp; Đối Soát</h4>
            <span className="text-[11px] text-amber-800">Quanta Butler lập phiếu ưu tiên</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-amber-200/70 text-amber-900 rounded-full text-[10px] font-bold">
          {data.category === 'payment' ? 'Thanh toán' : 'Sự cố'}
        </span>
      </div>

      <div className="space-y-2 text-xs">
        {!isSent ? (
          <div className="bg-white p-2.5 rounded-xl border border-amber-200/70 space-y-2">
            <input
              data-testid="markdown-ticket-title-input"
              type="text"
              value={editableTitle}
              onChange={(e) => setEditableTitle(e.target.value)}
              placeholder="Tiêu đề sự cố / yêu cầu..."
              className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs font-semibold text-slate-900 focus:outline-none focus:border-amber-500"
            />
            <textarea
              data-testid="markdown-ticket-desc-input"
              rows={4}
              value={editableDesc}
              onChange={(e) => setEditableDesc(e.target.value)}
              placeholder="Mô tả chi tiết lỗi hoặc nội dung cần hỗ trợ..."
              className="w-full min-h-[110px] p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs leading-relaxed text-slate-700 focus:outline-none focus:border-amber-500 break-words whitespace-pre-wrap resize-y"
            />
            <input
              data-testid="markdown-ticket-note-input"
              type="text"
              placeholder="Mã giao dịch / ghi chú thêm (không bắt buộc)..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs placeholder:text-slate-400 focus:outline-none focus:border-amber-500 text-slate-800"
            />
            <div>
              <input
                data-testid="markdown-ticket-file-input"
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) handleAddFiles(e.target.files);
                  e.target.value = '';
                }}
              />
              {previews.length > 0 && (
                <div className="grid grid-cols-3 gap-2 mb-2">
                  {previews.map((item, idx) => (
                    <div key={item.id} className="relative rounded-lg overflow-hidden border border-slate-200 aspect-video">
                      <img src={item.url} alt={item.name} className="w-full h-full object-cover" />
                      <span className="absolute bottom-0.5 left-0.5 px-1 py-0.5 bg-black/60 text-white text-[9px] rounded">{item.size}</span>
                      <button
                        type="button"
                        data-testid={`markdown-ticket-remove-file-btn-${idx}`}
                        onClick={() => handleRemoveFile(idx)}
                        className="absolute top-1 right-1 w-5 h-5 bg-rose-600 text-white rounded-full flex items-center justify-center cursor-pointer"
                        title="Xóa ảnh này"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <button
                type="button"
                data-testid="markdown-ticket-attach-btn"
                onClick={() => fileInputRef.current?.click()}
                className="w-full py-1.5 px-2 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-dashed border-amber-300 rounded-lg text-[11px] font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Paperclip className="w-3.5 h-3.5 text-amber-600" />
                <span>{previews.length > 0 ? `Đã chọn ${previews.length} ảnh (Thêm)` : 'Đính kèm ảnh lỗi / biên lai (Ctrl+V)'}</span>
              </button>
            </div>

            <div className="flex items-center gap-2 pt-0.5">
              <button
                type="button"
                data-testid="markdown-ticket-submit-btn"
                onClick={() => void handleSend()}
                disabled={isSubmitting || (!editableTitle.trim() && !editableDesc.trim())}
                className="flex-1 py-2 px-3 bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs rounded-xl shadow-sm transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-40"
              >
                <Send className="w-3.5 h-3.5" />
                <span>{isSubmitting ? 'Đang gửi...' : 'Gửi Ticket Đến Ban Quản Trị'}</span>
              </button>
              <a
                href={SUPPORT_CONFIG.zaloUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="py-2 px-3 bg-white hover:bg-amber-50 border border-amber-200 text-amber-900 rounded-xl text-xs font-bold flex items-center gap-1 shrink-0"
              >
                <PhoneCall className="w-3.5 h-3.5 text-amber-600" />
                <span>Zalo</span>
              </a>
            </div>
          </div>
        ) : (
          <>
            <div className="bg-white p-2.5 rounded-xl border border-slate-200 space-y-1">
              <p className="font-semibold text-slate-900 text-xs">{editableTitle || data.title}</p>
              <p className="text-xs text-slate-600 leading-relaxed break-words whitespace-pre-wrap">{editableDesc || data.description}</p>
            </div>

            <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-900 space-y-1.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  <span className="font-bold">Đã gửi phiếu tới Ban Quản Trị!</span>
                </div>
                <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 text-xs font-bold rounded">Đã tiếp nhận</span>
              </div>
              <p className="text-xs text-emerald-800 leading-relaxed">
                {sentFileCount > 0
                  ? `Kèm ${sentFileCount} ảnh chụp sự cố đã đồng bộ vào Helpdesk.`
                  : `Helpdesk đã tạo ticket và phân công xử lý ưu tiên (SLA ${SUPPORT_CONFIG.slaMinutes} phút).`}
              </p>
              <div className="flex items-center justify-between pt-1 border-t border-emerald-200/70 gap-2 flex-wrap">
                <button
                  type="button"
                  data-testid="markdown-ticket-toggle-note-btn"
                  onClick={() => setIsExpandedNote(!isExpandedNote)}
                  className="text-emerald-800 hover:text-emerald-950 font-semibold text-xs flex items-center gap-1 cursor-pointer"
                >
                  <Paperclip className="w-3.5 h-3.5" />
                  <span>{isExpandedNote ? 'Thu gọn' : 'Bổ sung ảnh / ghi chú'}</span>
                </button>
                <a
                  href={SUPPORT_CONFIG.zaloUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="px-2 py-1 bg-white border border-emerald-200 text-emerald-900 rounded-lg text-xs font-bold flex items-center gap-1"
                >
                  <PhoneCall className="w-3 h-3 text-emerald-600" />
                  <span>Zalo {SUPPORT_CONFIG.zaloPhone}</span>
                </a>
              </div>
            </div>
          </>
        )}

        {isSent && isExpandedNote && (
          <div className="p-2.5 bg-white rounded-xl border border-slate-200 space-y-2 mt-2">
            <textarea
              data-testid="markdown-ticket-extra-note-input"
              rows={2}
              placeholder="Bổ sung ghi chú thêm cho Admin..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="w-full min-h-[56px] p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:outline-none focus:border-[#008689] text-slate-800 resize-y"
            />
            <input
              data-testid="markdown-ticket-extra-file-input"
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files) handleAddFiles(e.target.files);
                e.target.value = '';
              }}
            />
            {previews.length > 0 && (
              <div className="grid grid-cols-3 gap-2">
                {previews.map((item, idx) => (
                  <div key={item.id} className="relative rounded-lg overflow-hidden border border-slate-200 aspect-video">
                    <img src={item.url} alt={item.name} className="w-full h-full object-cover" />
                    <button
                      type="button"
                      data-testid={`markdown-ticket-add-remove-btn-${idx}`}
                      onClick={() => handleRemoveFile(idx)}
                      className="absolute top-1 right-1 w-5 h-5 bg-rose-600 text-white rounded-full flex items-center justify-center cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <button
              type="button"
              data-testid="markdown-ticket-add-attach-btn"
              onClick={() => fileInputRef.current?.click()}
              className="w-full py-1.5 px-2 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-dashed border-amber-300 rounded-lg text-[11px] font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Paperclip className="w-3.5 h-3.5 text-amber-600" />
              <span>{previews.length > 0 ? `Đã chọn ${previews.length} ảnh (Thêm)` : 'Chọn ảnh / biên lai (Ctrl+V)'}</span>
            </button>
            <button
              type="button"
              data-testid="markdown-ticket-update-btn"
              onClick={() => void handleSend()}
              disabled={isSubmitting || (files.length === 0 && !note.trim())}
              className="w-full py-2 px-3 bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-40"
            >
              {isSubmitting ? 'Đang cập nhật...' : 'Cập nhật bổ sung vào Phiếu'}
            </button>
          </div>
        )}
      </div>

      <div className="pt-1.5 border-t border-slate-200/80 flex items-center justify-between text-xs text-slate-600 flex-wrap gap-1">
        <span className="flex items-center gap-1">
          <PhoneCall className="w-3 h-3 text-slate-500" />
          Zalo: <strong className="text-slate-800 font-mono">{SUPPORT_CONFIG.zaloPhone}</strong>
        </span>
        <span className="flex items-center gap-1">
          <Mail className="w-3 h-3 text-slate-500" />
          <span className="font-mono">{SUPPORT_CONFIG.supportEmail}</span>
        </span>
      </div>
    </div>
  );
};
