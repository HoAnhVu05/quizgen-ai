import React from 'react';
import {
  ArrowLeft,
  ArrowUp,
  ArrowDown,
  Sparkles,
  Paperclip,
  Mic,
  MicOff,
  Trash2,
  RefreshCw,
  X,
  Layers,
  ChevronDown,
  Plus,
  Square,
} from 'lucide-react';
import type { WorkspaceSession } from './secret/secretMarkdown';
import { useSecretCommandCenter } from './secret/useSecretCommandCenter';
import { SecretChatStream } from './secret/SecretChatStream';
import { SecretSessionDrawer } from './secret/SecretSessionDrawer';

export type { WorkspaceSession };

interface AdminSecretCommandCenterScreenProps {
  onExit: () => void;
  currentUser?: {
    email?: string;
    fullName?: string;
    academicTitle?: string;
  } | null;
}

export const AdminSecretCommandCenterScreen: React.FC<AdminSecretCommandCenterScreenProps> = ({
  onExit,
  currentUser,
}) => {
  const s = useSecretCommandCenter({ currentUser });

  const lastMsg = s.chatMessages.length > 0 ? s.chatMessages[s.chatMessages.length - 1] : null;
  const isAgentWorking = s.isSubmitting || s.isServerBusy || (lastMsg !== null && lastMsg.sender === 'user');

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    s.setPromptText(e.target.value);
    e.target.style.height = 'auto';
    e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px`;
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void s.handleSendMessage();
    }
  };

  return (
    <div className="fixed inset-0 z-[200] bg-black text-zinc-100 flex flex-col font-sans select-none overflow-hidden">
      {/* 1. ULTRA-SLEEK TOPBAR & MICRO-TELEMETRY */}
      <div className="px-3 py-2 bg-black/95 border-b border-zinc-900 flex items-center justify-between backdrop-blur-md shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            data-testid="admin-secret-exit-btn"
            onClick={onExit}
            className="p-1.5 -ml-1 text-zinc-400 hover:text-white rounded-full hover:bg-zinc-900 transition-colors cursor-pointer"
            title="Đóng phiên"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>

          <div className="flex items-center gap-2 min-w-0">
            <div className="relative w-7 h-7 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center text-zinc-200 shadow-inner shrink-0">
              <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
              <span className="absolute -top-0.5 -right-0.5 w-1.5 h-1.5 rounded-full bg-emerald-500 shadow-[0_0_6px_rgba(16,185,129,0.9)]" />
            </div>

            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="text-xs font-bold text-white tracking-tight">Antigravity Remote</span>
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[9px] font-mono font-medium bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  ACTIVE
                </span>
              </div>

              <div className="flex items-center gap-1.5 text-[10px] font-mono text-zinc-400 tracking-tight">
                <span>CPU {s.sysStats?.cpuUsage || '14%'}</span>
                <span className="text-zinc-700">•</span>
                <span>RAM {s.sysStats?.ramUsage?.split('/')[0]?.trim() || '4.2GB'}</span>
                <span className="text-zinc-700">•</span>
                <span className="text-emerald-400 font-medium">8/8 OK</span>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            data-testid="admin-secret-sync-btn"
            onClick={() => void s.fetchLiveMirror()}
            className="p-1.5 text-zinc-500 hover:text-zinc-200 rounded-full hover:bg-zinc-900 transition-colors cursor-pointer"
            title="Đồng bộ lại"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            data-testid="admin-secret-clear-chat-btn"
            onClick={s.handleClearChat}
            className="p-1.5 text-zinc-500 hover:text-rose-400 rounded-full hover:bg-zinc-900 transition-colors cursor-pointer"
            title="Xóa lịch sử chat"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* 1.5 WORKSPACE SESSION SELECTOR */}
      <div className="px-3 py-1.5 bg-zinc-950 border-b border-zinc-900 flex items-center justify-between gap-2 shrink-0">
        <button
          type="button"
          data-testid="admin-secret-session-drawer-btn"
          onClick={() => {
            void s.fetchSessions();
            s.setShowSessionDrawer(true);
          }}
          className="flex items-center gap-1.5 min-w-0 max-w-[75%] px-2.5 py-1 rounded-lg bg-zinc-900/90 hover:bg-zinc-800 border border-zinc-800 text-left transition-colors cursor-pointer group"
          title="Chọn phiên làm việc từ workspace laptop"
        >
          <Layers className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          <span className="font-mono text-[11px] text-zinc-200 truncate">
            {s.sessions.find((item) => item.id === s.selectedSessionId)?.title || s.sessions[0]?.title || 'Phiên làm việc'}
          </span>
          <ChevronDown className="w-3 h-3 text-zinc-500 group-hover:text-zinc-300 shrink-0" />
        </button>

        <button
          type="button"
          data-testid="admin-secret-new-session-open-btn"
          onClick={() => {
            s.setIsCreatingNewSession(true);
            s.setShowSessionDrawer(true);
          }}
          className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 font-medium text-[11px] shrink-0 transition-colors cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Phiên mới</span>
        </button>
      </div>

      {/* 2. CHAT STREAM */}
      <SecretChatStream
        chatMessages={s.chatMessages}
        liveActions={s.liveActions}
        copiedId={s.copiedId}
        isThinkingExpanded={s.isThinkingExpanded}
        setIsThinkingExpanded={s.setIsThinkingExpanded}
        isAgentWorking={isAgentWorking}
        onCopyText={s.handleCopyText}
        onScroll={s.handleScroll}
        chatContainerRef={s.chatContainerRef}
        chatEndRef={s.chatEndRef}
      />

      {s.showScrollBottomBtn && (
        <button
          type="button"
          data-testid="admin-secret-scroll-bottom-btn"
          onClick={() => {
            s.isAtBottomRef.current = true;
            s.scrollToBottom('smooth');
            s.setShowScrollBottomBtn(false);
          }}
          className="absolute bottom-20 right-4 z-30 px-3 py-1.5 rounded-full bg-zinc-800/95 hover:bg-zinc-700 text-zinc-200 border border-zinc-700 shadow-2xl text-xs flex items-center gap-1.5 backdrop-blur-md transition-all active:scale-95 cursor-pointer"
        >
          <ArrowDown className="w-3.5 h-3.5 text-emerald-400" />
          <span>Xuống mới nhất</span>
        </button>
      )}

      {/* 4. BOTTOM COMPOSER */}
      <div className="px-3 py-2.5 bg-zinc-950 border-t border-zinc-900 flex flex-col space-y-2 shrink-0">
        {s.commandQueue.length > 0 && (
          <div className="flex items-center justify-between px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-300">
            <div className="flex items-center gap-2 min-w-0">
              <span className="w-2 h-2 rounded-full bg-amber-400 animate-ping shrink-0" />
              <span className="font-semibold shrink-0">Hàng đợi ({s.commandQueue.length} lệnh):</span>
              <span className="text-zinc-300 truncate font-mono">&ldquo;{s.commandQueue[0]?.prompt}&rdquo;</span>
            </div>
            <button
              type="button"
              data-testid="admin-secret-queue-cancel-btn"
              onClick={() => void s.handleCancelAgent()}
              className="text-rose-400 hover:text-rose-300 font-mono text-[10px] flex items-center gap-1 shrink-0 ml-2 cursor-pointer"
              title="Hủy toàn bộ hàng đợi"
            >
              <X className="w-3 h-3" />
              <span>Hủy hàng đợi</span>
            </button>
          </div>
        )}

        {s.attachedImage && (
          <div className="relative inline-block self-start">
            <img src={s.attachedImage} alt="Ảnh đính kèm" className="w-14 h-14 rounded-xl object-cover border border-zinc-700 shadow-md" />
            <button
              type="button"
              data-testid="admin-secret-remove-attachment-btn"
              onClick={() => s.setAttachedImage(null)}
              className="absolute -top-1.5 -right-1.5 w-4 h-4 rounded-full bg-zinc-800 border border-zinc-700 text-white flex items-center justify-center shadow-md hover:bg-rose-600 transition-colors"
            >
              <X className="w-2.5 h-2.5" />
            </button>
          </div>
        )}

        {s.voiceNotice && (
          <div className="mb-2 px-3 py-1.5 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-300 text-xs flex items-center justify-between gap-2">
            <span>{s.voiceNotice}</span>
            <button
              type="button"
              data-testid="admin-secret-voice-notice-close-btn"
              onClick={() => s.setVoiceNotice(null)}
              className="text-amber-300 hover:text-white cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        <div className="flex items-end gap-2">
          <input
            type="file"
            data-testid="admin-secret-file-input"
            ref={s.fileInputRef}
            accept="image/*"
            onChange={s.handleImageUpload}
            className="hidden"
          />

          <button
            type="button"
            data-testid="admin-secret-attach-btn"
            onClick={() => s.fileInputRef.current?.click()}
            className="p-2.5 rounded-full text-zinc-400 hover:text-white hover:bg-zinc-900 transition-colors cursor-pointer shrink-0 mb-0.5"
            title="Đính kèm ảnh minh chứng"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <div className="flex-1 min-w-0 bg-zinc-900 border border-zinc-800 rounded-3xl px-3.5 py-1.5 flex items-center gap-2 focus-within:border-zinc-700 transition-all">
            <textarea
              data-testid="admin-secret-prompt-textarea"
              ref={s.textareaRef}
              rows={1}
              value={s.promptText}
              onChange={handleTextareaChange}
              onKeyDown={handleKeyDown}
              placeholder="Nhắn tin hoặc ra lệnh cho Antigravity..."
              className="w-full bg-transparent text-white placeholder-zinc-500 text-xs focus:outline-none resize-none leading-relaxed max-h-32 font-sans"
            />

            <button
              type="button"
              data-testid="admin-secret-voice-toggle-btn"
              onClick={s.toggleVoiceRecording}
              className={`p-1.5 rounded-full transition-all cursor-pointer shrink-0 ${
                s.isRecordingVoice ? 'bg-rose-600 text-white animate-pulse' : 'text-zinc-400 hover:text-white'
              }`}
              title={s.isRecordingVoice ? 'Dừng ghi âm' : 'Nói giọng nói Tiếng Việt'}
            >
              {s.isRecordingVoice ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            </button>
          </div>

          {(isAgentWorking || s.commandQueue.length > 0) && (
            <button
              type="button"
              data-testid="admin-secret-stop-agent-btn"
              onClick={() => void s.handleCancelAgent()}
              disabled={s.isCancelling}
              className="w-9 h-9 rounded-full bg-rose-500/20 border border-rose-500/50 text-rose-400 hover:bg-rose-500/30 active:scale-95 flex items-center justify-center transition-all cursor-pointer shrink-0 mb-0.5 shadow-md group"
              title="Dừng / Hủy thực thi (Stop/Cancel giống Antigravity IDE)"
            >
              <Square className="w-3.5 h-3.5 fill-rose-400 group-hover:scale-110 transition-transform" />
            </button>
          )}

          <button
            type="button"
            data-testid="admin-secret-send-btn"
            onClick={() => void s.handleSendMessage()}
            disabled={!s.promptText.trim() && !s.attachedImage}
            className="w-9 h-9 rounded-full bg-white text-black hover:bg-zinc-200 active:scale-95 flex items-center justify-center transition-all disabled:opacity-20 disabled:scale-100 cursor-pointer shrink-0 mb-0.5 shadow-md"
            title={isAgentWorking ? 'Đưa vào hàng đợi lệnh' : 'Gửi tin nhắn'}
          >
            <ArrowUp className="w-4 h-4 font-bold" />
          </button>
        </div>
      </div>

      {/* 5. SESSION DRAWER */}
      <SecretSessionDrawer
        isOpen={s.showSessionDrawer}
        sessions={s.sessions}
        selectedSessionId={s.selectedSessionId}
        isCreatingNewSession={s.isCreatingNewSession}
        setIsCreatingNewSession={s.setIsCreatingNewSession}
        promptText={s.promptText}
        setPromptText={s.setPromptText}
        editingSessionId={s.editingSessionId}
        setEditingSessionId={s.setEditingSessionId}
        editingTitleText={s.editingTitleText}
        setEditingTitleText={s.setEditingTitleText}
        isRenaming={s.isRenaming}
        isDeletingSessionId={s.isDeletingSessionId}
        onClose={() => {
          s.setShowSessionDrawer(false);
          s.setIsCreatingNewSession(false);
        }}
        onCreateAndRun={() => {
          if (s.promptText.trim()) {
            s.setShowSessionDrawer(false);
            void s.handleSendMessage();
          }
        }}
        onSelectSession={s.selectSession}
        onRenameSession={s.handleRenameSession}
        onDeleteSession={s.handleDeleteSession}
      />

      {/* 6. DELETE SESSION CONFIRM MODAL */}
      {s.pendingDeleteSession && (
        <div
          className="fixed inset-0 z-[260] flex items-center justify-center bg-black/75 backdrop-blur-sm p-4"
          data-testid="admin-secret-delete-modal"
        >
          <div className="bg-zinc-900 border border-zinc-800 rounded-2xl max-w-md w-full p-5 space-y-4 shadow-2xl">
            <h3 className="text-base font-bold text-white">Xóa vĩnh viễn phiên làm việc</h3>
            <p className="text-sm text-zinc-300 leading-relaxed">
              Anh có chắc muốn XÓA VĨNH VIỄN phiên &ldquo;{s.pendingDeleteSession.title}&rdquo; trên cả laptop và điện thoại không?
            </p>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                data-testid="admin-secret-delete-cancel-btn"
                disabled={s.isDeletingSessionId === s.pendingDeleteSession.id}
                onClick={() => s.setPendingDeleteSession(null)}
                className="px-4 py-2 rounded-xl text-sm font-medium bg-zinc-800 text-zinc-200 hover:bg-zinc-700 transition-colors cursor-pointer disabled:opacity-50"
              >
                Hủy bỏ
              </button>
              <button
                type="button"
                data-testid="admin-secret-delete-confirm-btn"
                disabled={s.isDeletingSessionId === s.pendingDeleteSession.id}
                onClick={() => void s.executeDeleteSession(s.pendingDeleteSession!.id)}
                className="px-4 py-2 rounded-xl text-sm font-medium bg-rose-600 text-white hover:bg-rose-500 transition-colors cursor-pointer disabled:opacity-50"
              >
                {s.isDeletingSessionId === s.pendingDeleteSession.id ? 'Đang xóa...' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
