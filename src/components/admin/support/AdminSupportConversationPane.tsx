import React from 'react';
import {
  Activity,
  Check,
  Maximize2,
  MessageSquare,
  Paperclip,
  Send,
  Star,
  X,
} from 'lucide-react';
import {
  formatSupportVnDateTime,
  SUPPORT_CANNED_RESPONSES,
  SUPPORT_PRIORITY_BADGES,
} from './useAdminSupport';

export interface AdminSupportConversationPaneProps {
  selectedTicket: any | null;
  statusUpdate: string;
  setStatusUpdate: (v: string) => void;
  isUpdatingStatus: boolean;
  onUpdateStatus: (newStatus: string) => Promise<void>;
  onDeselectTicket: () => void;
  replyText: string;
  setReplyText: (v: string) => void;
  isSendingReply: boolean;
  onSendReply: () => Promise<void>;
  onOpenLightbox: (url: string) => void;
}

function appendAuthTokenToAttachment(rawUrl: string): string {
  if (!rawUrl || rawUrl.startsWith('data:')) return rawUrl;
  try {
    const tok =
      sessionStorage.getItem('quizgen_token') ||
      localStorage.getItem('quizgen_token') ||
      '';
    if (!tok) return rawUrl;
    const u = new URL(rawUrl, window.location.origin);
    if (!u.searchParams.has('token')) u.searchParams.set('token', tok);
    return u.toString();
  } catch (err) {
    console.warn('[ADMIN SUPPORT] Không thể gắn token vào attachment URL:', err);
    return rawUrl;
  }
}

export const AdminSupportConversationPane: React.FC<AdminSupportConversationPaneProps> = ({
  selectedTicket,
  statusUpdate,
  setStatusUpdate,
  isUpdatingStatus,
  onUpdateStatus,
  onDeselectTicket,
  replyText,
  setReplyText,
  isSendingReply,
  onSendReply,
  onOpenLightbox,
}) => {
  if (!selectedTicket) {
    return (
      <div className="lg:col-span-8 flex flex-col bg-white min-h-[500px] lg:min-h-0">
        <div className="flex-1 flex flex-col items-center justify-center p-10 text-center bg-slate-50/20">
          <div className="w-12 h-12 rounded-2xl bg-[#008689]/10 text-[#008689] flex items-center justify-center mb-3">
            <MessageSquare className="w-5 h-5" />
          </div>
          <h4 className="font-bold text-slate-800 text-sm">Chọn một phiếu để bắt đầu xử lý</h4>
          <p className="text-xs text-slate-400 mt-1 max-w-xs leading-relaxed">
            Nhấp vào phiếu ở cột bên trái để xem thông số chẩn đoán F12, ảnh đính kèm và phản hồi trực tiếp.
          </p>
        </div>
      </div>
    );
  }

  let errCtx: Record<string, any> | null = null;
  if (selectedTicket.error_context_json) {
    try {
      errCtx =
        typeof selectedTicket.error_context_json === 'string'
          ? JSON.parse(selectedTicket.error_context_json)
          : selectedTicket.error_context_json;
    } catch (err) {
      console.warn('[ADMIN SUPPORT] Không thể parse error_context_json:', err);
    }
  }

  return (
    <div className="lg:col-span-8 flex flex-col bg-white min-h-[500px] lg:min-h-0">
      {/* Top Bar */}
      <div className="px-5 py-3 border-b border-slate-100 bg-white flex items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-8 h-8 rounded-full bg-slate-900 text-white font-bold text-[11px] flex items-center justify-center shrink-0 uppercase">
            {(selectedTicket.user_email || 'GV').slice(0, 2)}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h4 className="text-sm font-bold text-slate-900 truncate">
                {selectedTicket.subject || selectedTicket.title}
              </h4>
              <span
                className={`px-1.5 py-0.5 rounded text-[9px] font-bold shrink-0 ${
                  SUPPORT_PRIORITY_BADGES[selectedTicket.priority]?.bg ||
                  'bg-slate-100 text-slate-600'
                }`}
              >
                {SUPPORT_PRIORITY_BADGES[selectedTicket.priority]?.label ||
                  selectedTicket.priority}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-slate-400 mt-0.5 truncate">
              <span className="font-mono">#{selectedTicket.id.slice(0, 8)}</span>
              <span>•</span>
              <span className="text-slate-600 font-medium truncate">
                {selectedTicket.user_email}
              </span>
              <span className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] font-bold text-[9px] uppercase shrink-0">
                {selectedTicket.user_tier || selectedTicket.user_plan_tier || 'FREE'}
              </span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <select
            data-testid="admin-support-status-select"
            value={statusUpdate}
            onChange={(e) => setStatusUpdate(e.target.value)}
            title="Đổi trạng thái phiếu"
            className="px-2.5 py-1.5 rounded-lg bg-slate-50 hover:bg-slate-100 border border-slate-200/80 text-[11px] font-semibold text-slate-700 focus:outline-none focus:border-[#008689] cursor-pointer"
          >
            <option value="OPEN">Chờ xử lý</option>
            <option value="IN_PROGRESS">Đang xử lý</option>
            <option value="WAITING_USER">Chờ người dùng</option>
            <option value="RESOLVED">Đã giải quyết</option>
            <option value="CLOSED">Đã đóng</option>
          </select>
          <button
            type="button"
            data-testid="admin-support-save-status-btn"
            onClick={() => void onUpdateStatus(statusUpdate)}
            disabled={isUpdatingStatus || statusUpdate === selectedTicket.status}
            title="Lưu trạng thái phiếu"
            className="w-8 h-8 rounded-lg inline-flex items-center justify-center bg-[#008689] hover:bg-[#007073] disabled:opacity-30 text-white transition-all cursor-pointer"
          >
            <Check className="w-4 h-4" />
          </button>
          <button
            type="button"
            data-testid="admin-support-close-detail-btn"
            onClick={onDeselectTicket}
            title="Đóng chi tiết phiếu"
            className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4 bg-slate-50/30">
        <div className="bg-white border border-slate-200/70 rounded-xl p-4 space-y-3">
          <div className="flex items-center justify-between text-[10px] font-bold text-slate-400 uppercase tracking-wider">
            <span>Mô tả sự cố</span>
            {selectedTicket.category && (
              <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 normal-case font-semibold">
                {selectedTicket.category}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-800 leading-relaxed whitespace-pre-line">
            {selectedTicket.description}
          </p>

          {errCtx && (
            <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center gap-1.5 text-[10px] font-mono text-slate-600">
              <Activity className="w-3 h-3 text-[#008689] mr-0.5" />
              {errCtx.os && (
                <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200/70">
                  {errCtx.os}
                </span>
              )}
              {errCtx.browser && (
                <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200/70">
                  {errCtx.browser}
                </span>
              )}
              {errCtx.resolution && (
                <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200/70">
                  {errCtx.resolution}
                </span>
              )}
              {errCtx.last_http_status && (
                <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-700 font-bold">
                  HTTP {errCtx.last_http_status}
                </span>
              )}
              {errCtx.url && (
                <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200/70 truncate max-w-[260px]">
                  {errCtx.url}
                </span>
              )}
              {!errCtx.os &&
                !errCtx.browser &&
                !errCtx.resolution &&
                !errCtx.last_http_status &&
                !errCtx.url && (
                  <span className="text-slate-400">Không ghi nhận thông số thiết bị</span>
                )}
            </div>
          )}

          {selectedTicket.attachments && selectedTicket.attachments.length > 0 && (
            <div className="pt-2.5 border-t border-slate-100 flex flex-wrap gap-2">
              {selectedTicket.attachments.map((att: any, idx: number) => {
                const isImg =
                  att.file_name?.match(/\.(png|jpg|jpeg|webp|gif)$/i) ||
                  att.file_url?.match(/\.(png|jpg|jpeg|webp|gif)$/i) ||
                  att.file_url?.startsWith('data:image');
                const attHref = appendAuthTokenToAttachment(att.file_url || '');
                return (
                  <div
                    key={att.id || idx}
                    onClick={() => isImg && onOpenLightbox(attHref)}
                    className="group relative w-24 h-16 rounded-lg overflow-hidden border border-slate-200 bg-slate-100 flex items-center justify-center cursor-pointer hover:border-[#008689] transition-all"
                  >
                    {isImg ? (
                      <img
                        src={attHref}
                        alt={att.file_name || 'Screenshot'}
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                      />
                    ) : (
                      <Paperclip className="w-4 h-4 text-slate-400" />
                    )}
                    <div className="absolute inset-0 bg-slate-950/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white">
                      <Maximize2 className="w-3.5 h-3.5" />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {selectedTicket.feedback && (
          <div className="px-4 py-3 bg-amber-50/60 border border-amber-200/70 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="space-y-0.5">
              <div className="flex items-center gap-1">
                {[1, 2, 3, 4, 5].map((star) => (
                  <Star
                    key={star}
                    className={`w-3.5 h-3.5 ${
                      star <= selectedTicket.feedback.rating_stars
                        ? 'text-amber-500 fill-amber-400'
                        : 'text-slate-300'
                    }`}
                  />
                ))}
                <span className="text-[11px] font-bold text-amber-900 ml-1">
                  CSAT {selectedTicket.feedback.rating_stars}/5
                </span>
              </div>
              {selectedTicket.feedback.feedback_text && (
                <p className="text-xs text-slate-700 italic">
                  &ldquo;{selectedTicket.feedback.feedback_text}&rdquo;
                </p>
              )}
            </div>
            {selectedTicket.feedback.created_at && (
              <span className="text-[10px] text-amber-700/70 font-mono shrink-0">
                {formatSupportVnDateTime(selectedTicket.feedback.created_at)}
              </span>
            )}
          </div>
        )}

        <div className="space-y-3">
          {(selectedTicket.messages || []).length === 0 ? (
            <p className="text-center text-[11px] text-slate-400 py-6">
              Chưa có tin nhắn trao đổi nào. Nhập phản hồi bên dưới để bắt đầu.
            </p>
          ) : (
            (selectedTicket.messages || []).map((msg: any) => {
              const roleUpper = (msg.sender_role || '').toUpperCase();
              const isAdminSender = ['ADMIN', 'SUPER_ADMIN', 'SUPPORT_STAFF', 'STAFF'].includes(
                roleUpper
              );
              const text = msg.message_body || msg.content || '';
              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${isAdminSender ? 'items-end' : 'items-start'}`}
                >
                  <div className="flex items-center gap-1.5 mb-1 px-1 text-[10px] text-slate-400">
                    {!isAdminSender ? (
                      <>
                        <span className="font-semibold text-slate-600">
                          {msg.sender_name || 'Giảng viên'}
                        </span>
                        <span>• {formatSupportVnDateTime(msg.created_at)}</span>
                      </>
                    ) : (
                      <>
                        <span>{formatSupportVnDateTime(msg.created_at)} •</span>
                        <span className="font-semibold text-[#008689]">Kỹ thuật viên</span>
                      </>
                    )}
                  </div>
                  <div
                    className={`px-3.5 py-2.5 rounded-2xl text-xs max-w-[82%] leading-relaxed whitespace-pre-line ${
                      isAdminSender
                        ? 'bg-[#008689] text-white rounded-tr-xs'
                        : 'bg-white text-slate-800 rounded-tl-xs border border-slate-200/80'
                    }`}
                  >
                    {text}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Composer */}
      <div className="p-3.5 border-t border-slate-100 bg-white space-y-2 shrink-0">
        <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
          {SUPPORT_CANNED_RESPONSES.map((cr, idx) => (
            <button
              key={idx}
              type="button"
              data-testid={`admin-support-canned-reply-${idx}-btn`}
              onClick={() => setReplyText(cr)}
              className="px-2.5 py-1 rounded-full bg-slate-100/90 hover:bg-teal-50 hover:text-[#008689] text-slate-500 text-[10px] font-medium transition-colors cursor-pointer whitespace-nowrap shrink-0"
            >
              {cr.slice(0, 38)}…
            </button>
          ))}
        </div>

        <div className="flex items-end gap-2 rounded-xl border border-slate-200/90 bg-slate-50/70 focus-within:bg-white focus-within:border-[#008689] px-3 py-2 transition-all">
          <textarea
            data-testid="admin-support-reply-input"
            value={replyText}
            onChange={(e) => setReplyText(e.target.value)}
            placeholder="Nhập phản hồi gửi đến giảng viên..."
            rows={2}
            className="flex-1 bg-transparent text-xs text-slate-800 placeholder-slate-400 focus:outline-none leading-relaxed resize-none"
          />
          <button
            type="button"
            data-testid="admin-support-reply-send-btn"
            onClick={() => void onSendReply()}
            disabled={isSendingReply || !replyText.trim()}
            title="Gửi phản hồi"
            className="w-9 h-9 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-35 text-white inline-flex items-center justify-center transition-all cursor-pointer shrink-0"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
