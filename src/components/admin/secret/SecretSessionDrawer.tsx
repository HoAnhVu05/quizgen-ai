import React from 'react';
import {
  Layers,
  X,
  Plus,
  Check,
  Pencil,
  Trash2,
} from 'lucide-react';
import type { WorkspaceSession } from './secretMarkdown';

interface SecretSessionDrawerProps {
  isOpen: boolean;
  sessions: WorkspaceSession[];
  selectedSessionId: string | null;
  isCreatingNewSession: boolean;
  setIsCreatingNewSession: (v: boolean) => void;
  promptText: string;
  setPromptText: (v: string) => void;
  editingSessionId: string | null;
  setEditingSessionId: (id: string | null) => void;
  editingTitleText: string;
  setEditingTitleText: (v: string) => void;
  isRenaming: boolean;
  isDeletingSessionId: string | null;
  onClose: () => void;
  onCreateAndRun: () => void;
  onSelectSession: (id: string) => void;
  onRenameSession: (id: string, title: string) => void;
  onDeleteSession: (id: string, e: React.MouseEvent) => void;
}

export const SecretSessionDrawer: React.FC<SecretSessionDrawerProps> = ({
  isOpen,
  sessions,
  selectedSessionId,
  isCreatingNewSession,
  setIsCreatingNewSession,
  promptText,
  setPromptText,
  editingSessionId,
  setEditingSessionId,
  editingTitleText,
  setEditingTitleText,
  isRenaming,
  isDeletingSessionId,
  onClose,
  onCreateAndRun,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[250] bg-black/80 backdrop-blur-sm flex flex-col justify-end">
      <div className="fixed inset-0 cursor-pointer" onClick={onClose} />
      <div className="relative bg-zinc-950 border-t border-zinc-800 rounded-t-3xl p-4 max-h-[82vh] flex flex-col shadow-2xl z-10 select-none">
        <div className="flex items-center justify-between pb-3 border-b border-zinc-900">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-bold text-white tracking-wide uppercase">
              Phiên làm việc Workspace ({sessions.length})
            </span>
          </div>
          <button
            type="button"
            data-testid="admin-secret-drawer-close-btn"
            onClick={onClose}
            className="p-1 text-zinc-400 hover:text-white rounded-full hover:bg-zinc-900 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {isCreatingNewSession ? (
          <div className="py-3 border-b border-zinc-900 flex flex-col gap-2">
            <label className="text-[11px] text-zinc-400 font-medium">
              Nhập yêu cầu để mở phiên làm việc mới trên laptop:
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                data-testid="admin-secret-new-session-input"
                value={promptText}
                onChange={(e) => setPromptText(e.target.value)}
                placeholder="VD: Sửa thanh menu, Tối ưu database..."
                className="flex-1 px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-sans"
                autoFocus
              />
              <button
                type="button"
                data-testid="admin-secret-new-session-submit-btn"
                onClick={onCreateAndRun}
                className="px-3.5 py-2 rounded-xl bg-emerald-500 text-black font-semibold text-xs hover:bg-emerald-400 cursor-pointer shrink-0"
              >
                Tạo &amp; Chạy
              </button>
            </div>
          </div>
        ) : (
          <div className="py-3">
            <button
              type="button"
              data-testid="admin-secret-new-session-start-btn"
              onClick={() => setIsCreatingNewSession(true)}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 text-xs font-medium transition-colors cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              <span>➕ Bắt đầu phiên mới trên laptop</span>
            </button>
          </div>
        )}

        <div className="overflow-y-auto flex-1 divide-y divide-zinc-900 py-1 space-y-1">
          {sessions.map((s) => {
            const isSelected = s.id === selectedSessionId;
            const isEditing = editingSessionId === s.id;
            const isDeleting = isDeletingSessionId === s.id;

            return (
              <div
                key={s.id}
                onClick={() => {
                  if (!isEditing) onSelectSession(s.id);
                }}
                className={`w-full text-left p-3 rounded-xl transition-all flex items-start justify-between gap-3 cursor-pointer ${
                  isSelected
                    ? 'bg-emerald-500/10 border border-emerald-500/30 text-white'
                    : 'hover:bg-zinc-900/60 text-zinc-300'
                } ${isDeleting ? 'opacity-40 pointer-events-none' : ''}`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-[10px] font-mono text-zinc-500">{s.formattedTime}</span>
                    {s.isCurrent && (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-medium bg-emerald-500/20 text-emerald-400 border border-emerald-500/40">
                        ĐANG MỞ TRÊN LAPTOP
                      </span>
                    )}
                    {isSelected && !s.isCurrent && (
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-medium bg-blue-500/20 text-blue-400 border border-blue-500/40">
                        ĐANG CHỌN
                      </span>
                    )}
                  </div>

                  {isEditing ? (
                    <div className="flex items-center gap-1.5 mt-1" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="text"
                        data-testid={`admin-secret-session-rename-${s.id}-input`}
                        value={editingTitleText}
                        onChange={(e) => setEditingTitleText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') void onRenameSession(s.id, editingTitleText);
                          if (e.key === 'Escape') setEditingSessionId(null);
                        }}
                        autoFocus
                        placeholder="Tên phiên mới..."
                        className="flex-1 bg-zinc-900 border border-emerald-500/50 rounded-lg px-2 py-1 text-xs text-white focus:outline-none"
                      />
                      <button
                        type="button"
                        data-testid={`admin-secret-session-rename-save-${s.id}-btn`}
                        disabled={isRenaming}
                        onClick={() => void onRenameSession(s.id, editingTitleText)}
                        className="p-1 rounded-lg bg-emerald-500 text-black hover:bg-emerald-400 cursor-pointer"
                        title="Lưu tên phiên"
                      >
                        <Check className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        data-testid={`admin-secret-session-rename-cancel-${s.id}-btn`}
                        onClick={() => setEditingSessionId(null)}
                        className="p-1 rounded-lg bg-zinc-800 text-zinc-400 hover:text-white cursor-pointer"
                        title="Hủy"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ) : (
                    <div className="text-xs font-medium line-clamp-2 leading-relaxed">{s.title}</div>
                  )}

                  <div className="text-[10px] font-mono text-zinc-600 mt-1 truncate">ID: {s.id}</div>
                </div>

                {!isEditing && (
                  <div className="flex items-center gap-1 shrink-0 mt-0.5">
                    <button
                      type="button"
                      data-testid={`admin-secret-session-edit-${s.id}-btn`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setEditingSessionId(s.id);
                        setEditingTitleText(s.title);
                      }}
                      className="p-1.5 rounded-lg text-zinc-500 hover:text-emerald-400 hover:bg-zinc-800/80 transition-colors cursor-pointer"
                      title="Đổi tên phiên này trên cả laptop"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      data-testid={`admin-secret-session-delete-${s.id}-btn`}
                      onClick={(e) => onDeleteSession(s.id, e)}
                      className="p-1.5 rounded-lg text-zinc-500 hover:text-rose-400 hover:bg-zinc-800/80 transition-colors cursor-pointer"
                      title="Xóa phiên này trên cả laptop"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                    {isSelected && <Check className="w-4 h-4 text-emerald-400 shrink-0 ml-1" />}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
