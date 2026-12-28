import React from 'react';
import {
  ArrowLeft,
  Clock,
  Download,
  FileText,
  Maximize2,
  Paperclip,
  Send,
  ShieldCheck,
  X,
} from 'lucide-react';
import { UserProfile } from '../../types';
import { resolveApiUrl } from '../../services/apiClient';
import { openUserProfile } from '../../utils/userProfileModalHelper';
import {
  AttachmentPreview,
  formatVnDateTime,
  SupportTicket,
  withSupportToken,
} from './supportTypes';
import { SupportCsatCard } from './SupportCsatCard';

export interface SupportTicketDetailViewProps {
  currentUser?: UserProfile | null;
  selectedTicket: SupportTicket;
  onBackToList: () => void;
  onUpdateStatus: (status: 'CLOSED' | 'OPEN') => void;
  onOpenLightbox: (url: string, caption: string) => void;
  replyMessage: string;
  setReplyMessage: (v: string) => void;
  replyPreviews: AttachmentPreview[];
  replyFileInputRef: React.RefObject<HTMLInputElement>;
  appendReplyFiles: (files: File[]) => void;
  removeReplyFile: (idx: number) => void;
  replyFilesCount: number;
  isSendingReply: boolean;
  onSendReply: () => void;
  csatRating: number;
  setCsatRating: (n: number) => void;
  csatHover: number;
  setCsatHover: (n: number) => void;
  csatComment: string;
  setCsatComment: (v: string) => void;
  isSubmittingCsat: boolean;
  onSubmitCsat: () => void;
}

export const SupportTicketDetailView: React.FC<SupportTicketDetailViewProps> = ({
  currentUser,
  selectedTicket,
  onBackToList,
  onUpdateStatus,
  onOpenLightbox,
  replyMessage,
  setReplyMessage,
  replyPreviews,
  replyFileInputRef,
  appendReplyFiles,
  removeReplyFile,
  replyFilesCount,
  isSendingReply,
  onSendReply,
  csatRating,
  setCsatRating,
  csatHover,
  setCsatHover,
  csatComment,
  setCsatComment,
  isSubmittingCsat,
  onSubmitCsat,
}) => (
  <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-sm flex flex-col gap-4">
    <div className="flex items-center justify-between pb-3 border-b border-slate-100">
      <button
        type="button"
        data-testid="support-ticket-back-list-btn"
        onClick={onBackToList}
        className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-600 hover:text-[#008689] transition-colors cursor-pointer"
      >
        <ArrowLeft className="w-4 h-4" />
        <span>Quay lại danh sách phiếu</span>
      </button>

      <div className="flex items-center gap-2 flex-wrap">
        {selectedTicket.status !== 'CLOSED' && selectedTicket.status !== 'CANCELLED' && (
          <button
            type="button"
            data-testid="support-ticket-close-btn"
            onClick={() => onUpdateStatus('CLOSED')}
            className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-rose-50 text-slate-700 hover:text-rose-700 border border-slate-200 hover:border-rose-200 text-[11px] font-bold transition-colors cursor-pointer"
          >
            Đóng phiếu
          </button>
        )}
        {(selectedTicket.status === 'CLOSED' || selectedTicket.status === 'RESOLVED') && (
          <button
            type="button"
            data-testid="support-ticket-reopen-btn"
            onClick={() => onUpdateStatus('OPEN')}
            className="px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[11px] font-bold transition-colors cursor-pointer"
          >
            Mở lại phiếu
          </button>
        )}
        <span className="flex items-center gap-1.5 text-[11px] text-emerald-700 font-mono bg-emerald-50 px-2.5 py-0.5 rounded-full border border-emerald-200">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-ping" />
          Live Chat Sync (3.5s)
        </span>
      </div>
    </div>

    {/* Ticket Header & SLA */}
    <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 bg-slate-50 p-4 rounded-xl border border-slate-200/70">
      <div>
        <div className="flex items-center gap-2.5">
          <span className="font-mono text-xs font-bold text-[#008689] bg-teal-50 border border-teal-200 px-2 py-0.5 rounded-md">
            {selectedTicket.ticket_code}
          </span>
          <span
            className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
              selectedTicket.status === 'RESOLVED'
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : selectedTicket.status === 'IN_PROGRESS'
                ? 'bg-amber-50 text-amber-700 border border-amber-200'
                : 'bg-blue-50 text-blue-700 border border-blue-200'
            }`}
          >
            {selectedTicket.status}
          </span>
          <span className="text-xs text-slate-500">Mức độ: <strong>{selectedTicket.priority}</strong></span>
        </div>
        <h2 className="text-base font-extrabold text-slate-900 mt-1">{selectedTicket.subject}</h2>
      </div>

      <div className="text-right text-xs text-slate-500">
        <p className="flex items-center gap-1 justify-end text-amber-700 font-bold">
          <Clock className="w-3.5 h-3.5" /> Cam kết phản hồi SLA:
        </p>
        <p className="font-mono text-slate-700 mt-0.5">
          Trước {new Date(selectedTicket.sla_first_response_due).toLocaleTimeString('vi-VN')} ({new Date(selectedTicket.sla_first_response_due).toLocaleDateString('vi-VN')})
        </p>
      </div>
    </div>

    {/* Luồng tin nhắn đàm thoại */}
    <div className="py-2 space-y-3.5 max-h-[460px] overflow-y-auto pr-2 scrollbar-thin">
      <div className="bg-slate-50 rounded-xl p-4 border border-slate-200/80 space-y-2">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span className="font-bold text-slate-800 flex items-center gap-1.5">
            <FileText className="w-3.5 h-3.5 text-[#008689]" /> Mô tả sự cố ban đầu
          </span>
          <span className="font-mono">{new Date(selectedTicket.created_at).toLocaleString('vi-VN')}</span>
        </div>
        <p className="text-xs sm:text-sm text-slate-700 whitespace-pre-line leading-relaxed">
          {selectedTicket.description}
        </p>

        {selectedTicket.attachments && selectedTicket.attachments.length > 0 && (
          <div className="pt-2 border-t border-slate-200/60 space-y-1.5">
            <span className="text-[11px] font-bold text-slate-500 flex items-center gap-1">
              <Paperclip className="w-3 h-3 text-[#008689]" /> Tệp đính kèm khi mở phiếu:
            </span>
            <div className="flex flex-wrap gap-2">
              {selectedTicket.attachments.map((att) => {
                const isImg = att.mime_type.startsWith('image/');
                const attSrc = withSupportToken(resolveApiUrl(`/api/v1/support/attachments/${encodeURIComponent(att.file_name)}`));
                return isImg ? (
                  <div
                    key={att.id}
                    onClick={() => onOpenLightbox(attSrc, att.file_name)}
                    className="relative rounded-lg overflow-hidden border border-slate-200 group cursor-pointer hover:border-[#008689] transition-colors shadow-sm"
                  >
                    <img src={attSrc} alt={att.file_name} className="w-24 h-20 object-cover rounded-lg group-hover:scale-105 transition-transform" />
                    <div className="absolute inset-0 bg-slate-900/30 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity">
                      <Maximize2 className="w-4 h-4 text-white" />
                    </div>
                  </div>
                ) : (
                  <a
                    key={att.id}
                    href={attSrc}
                    download
                    className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white border border-slate-200 hover:border-[#008689] text-xs text-slate-700 transition-colors shadow-sm"
                  >
                    <FileText className="w-3.5 h-3.5 text-amber-500" />
                    <span className="max-w-[150px] truncate">{att.file_name}</span>
                    <Download className="w-3 h-3 text-slate-400" />
                  </a>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Khung trò chuyện 2 bên */}
      <div className="space-y-4 max-h-[460px] overflow-y-auto p-4 bg-slate-50/70 rounded-2xl border border-slate-200/80">
        {selectedTicket.messages?.map((msg) => {
          const isMe = msg.sender_role === 'USER' || (currentUser?.id && msg.sender_id === currentUser.id);
          const text = msg.message_body || (msg as any).content || '';
          return (
            <div key={msg.id} className={`flex flex-col ${isMe ? 'items-end' : 'items-start'}`}>
              <div className="flex items-center gap-1.5 mb-1 px-1 text-[11px] text-slate-500">
                {!isMe ? (
                  <>
                    <ShieldCheck className="w-3.5 h-3.5 text-[#008689]" />
                    <button
                      type="button"
                      data-testid={`support-msg-agent-profile-btn-${msg.id}`}
                      onClick={() => openUserProfile('support@quizgen.ai', msg.sender_name || 'Kỹ sư QuizGen AI')}
                      className="font-bold text-slate-800 hover:text-[#008689] hover:underline cursor-pointer transition-colors"
                      title="Xem hồ sơ hỗ trợ"
                    >
                      Kỹ sư QuizGen AI ({msg.sender_name})
                    </button>
                    <span className="text-[10px] text-slate-400">• {formatVnDateTime(msg.created_at)}</span>
                  </>
                ) : (
                  <>
                    <span className="text-[10px] text-slate-400">{formatVnDateTime(msg.created_at)} •</span>
                    <button
                      type="button"
                      data-testid={`support-msg-me-profile-btn-${msg.id}`}
                      onClick={() => openUserProfile(currentUser?.email, currentUser?.fullName || 'Tôi')}
                      className="font-bold text-[#008689] hover:underline cursor-pointer transition-colors"
                      title="Xem hồ sơ cá nhân"
                    >
                      Tôi (Giảng viên)
                    </button>
                  </>
                )}
              </div>

              <div
                className={`px-4 py-2.5 rounded-2xl text-xs sm:text-sm max-w-[80%] leading-relaxed shadow-sm whitespace-pre-line ${
                  isMe ? 'bg-[#008689] text-white rounded-tr-xs' : 'bg-white text-slate-800 rounded-tl-xs border border-slate-200/90'
                }`}
              >
                <p>{text}</p>
                {msg.attachments && msg.attachments.length > 0 && (
                  <div className="mt-2.5 pt-2 border-t border-white/20 flex flex-wrap gap-2">
                    {msg.attachments.map((att) => {
                      const isImg = att.mime_type.startsWith('image/');
                      const msgAttSrc = withSupportToken(resolveApiUrl(`/api/v1/support/attachments/${encodeURIComponent(att.file_name)}`));
                      return isImg ? (
                        <div
                          key={att.id}
                          onClick={() => onOpenLightbox(msgAttSrc, att.file_name)}
                          className="relative rounded-lg overflow-hidden border border-slate-200/60 group cursor-pointer hover:border-white transition-colors shadow-sm"
                        >
                          <img src={msgAttSrc} alt={att.file_name} className="w-24 h-18 object-cover rounded-lg group-hover:scale-105 transition-transform" />
                          <div className="absolute inset-0 bg-slate-900/30 opacity-0 group-hover:opacity-100 flex items-center justify-center transition-opacity">
                            <Maximize2 className="w-4 h-4 text-white" />
                          </div>
                        </div>
                      ) : (
                        <a
                          key={att.id}
                          href={msgAttSrc}
                          download
                          className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/90 text-slate-800 text-[11px] font-medium transition-colors shadow-sm"
                        >
                          <FileText className="w-3.5 h-3.5 text-amber-500" />
                          <span className="max-w-[120px] truncate">{att.file_name}</span>
                          <Download className="w-3 h-3 text-slate-400" />
                        </a>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {(selectedTicket.status === 'RESOLVED' || selectedTicket.status === 'CLOSED') && (
        <SupportCsatCard
          selectedTicket={selectedTicket}
          csatRating={csatRating}
          setCsatRating={setCsatRating}
          csatHover={csatHover}
          setCsatHover={setCsatHover}
          csatComment={csatComment}
          setCsatComment={setCsatComment}
          isSubmittingCsat={isSubmittingCsat}
          onSubmitCsat={onSubmitCsat}
        />
      )}
    </div>

    {/* Khay xem trước ảnh lỗi sắp gửi trong phản hồi */}
    {replyPreviews.length > 0 && (
      <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center gap-2 overflow-x-auto">
        <span className="text-[10px] text-slate-500 font-bold uppercase shrink-0">Tệp đính kèm ({replyPreviews.length}):</span>
        {replyPreviews.map((p, idx) => (
          <div key={idx} className="relative group shrink-0 rounded-lg overflow-hidden border border-slate-200 bg-white p-1 flex items-center gap-2 shadow-sm">
            {p.isImage ? <img src={p.url} alt={p.name} className="w-10 h-10 object-cover rounded" /> : <FileText className="w-6 h-6 text-amber-500 mx-1" />}
            <div className="text-[10px] max-w-[100px] truncate text-slate-700 font-medium">{p.name}</div>
            <button
              type="button"
              data-testid={`support-reply-att-remove-btn-${idx}`}
              onClick={() => removeReplyFile(idx)}
              className="p-1 text-slate-400 hover:text-rose-500 cursor-pointer"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        ))}
      </div>
    )}

    {/* Khung gửi phản hồi 2 chiều & Đính kèm */}
    {selectedTicket.status === 'CLOSED' || selectedTicket.status === 'CANCELLED' ? (
      <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-3 bg-slate-50 rounded-xl px-4 py-3 text-xs text-slate-600">
        <span>Phiếu hỗ trợ này đã đóng. Nhấn &ldquo;Mở lại phiếu&rdquo; nếu bạn cần trao đổi thêm.</span>
      </div>
    ) : (
      <div className="pt-2 border-t border-slate-100 flex items-center gap-2">
        <input
          data-testid="support-reply-file-input"
          type="file"
          ref={replyFileInputRef}
          multiple
          accept="image/*,.pdf,.docx,.xlsx,.zip"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) appendReplyFiles(Array.from(e.target.files));
          }}
          className="hidden"
        />
        <button
          type="button"
          data-testid="support-reply-attach-btn"
          onClick={() => replyFileInputRef.current?.click()}
          title="Đính kèm ảnh chụp lỗi hoặc tệp minh chứng (Hỗ trợ Ctrl+V)"
          className="p-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-600 hover:text-[#008689] border border-slate-200 transition-colors cursor-pointer shrink-0"
        >
          <Paperclip className="w-4 h-4" />
        </button>

        <input
          data-testid="support-reply-input"
          type="text"
          value={replyMessage}
          onChange={(e) => setReplyMessage(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              onSendReply();
            }
          }}
          placeholder="Gửi phản hồi tới kỹ sư... (Bấm Win+Shift+S rồi Ctrl+V để dán ảnh chụp lỗi)"
          className="flex-1 bg-slate-50 border border-slate-200 rounded-xl px-4 py-2.5 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:border-[#008689] focus:bg-white"
        />
        <button
          type="button"
          data-testid="support-reply-send-btn"
          onClick={onSendReply}
          disabled={isSendingReply || (!replyMessage.trim() && replyFilesCount === 0)}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs transition-all shadow-sm disabled:opacity-50 cursor-pointer shrink-0"
        >
          <Send className="w-3.5 h-3.5" />
          <span>{isSendingReply ? 'Đang gửi...' : 'Gửi'}</span>
        </button>
      </div>
    )}
  </div>
);
