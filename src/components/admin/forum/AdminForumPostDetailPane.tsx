import React from 'react';
import {
  Check,
  Edit3,
  Eye,
  EyeOff,
  Lock,
  MessageSquare,
  Pin,
  Send,
  ShieldCheck,
  Trash2,
  Unlock,
} from 'lucide-react';
import { ParsedForumPost } from './useAdminForum';

const renderInlineMarkdown = (text: string): React.ReactNode => {
  const parts = text.split(/(\*\*[^*\n]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-bold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={idx} className="italic">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={idx} className="px-1 py-0.5 rounded bg-slate-200/70 text-slate-800 font-mono text-[11px]">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
};

export interface AdminForumPostDetailPaneProps {
  selectedPost: any | null;
  selectedParsed: ParsedForumPost | null;
  busyKey: string | null;
  isEditing: boolean;
  editTag: string;
  editContent: string;
  commentText: string;
  onToggleEdit: () => void;
  onEditTagChange: (val: string) => void;
  onEditContentChange: (val: string) => void;
  onSaveEdit: () => void;
  onCancelEdit: () => void;
  onRunPostAction: (postId: string, action: string) => void;
  onRequestDelete: (postId: string) => void;
  onDeleteComment: (commentId: string) => void;
  onCommentTextChange: (val: string) => void;
  onSendAdminComment: (e: React.FormEvent) => void;
}

export const AdminForumPostDetailPane: React.FC<AdminForumPostDetailPaneProps> = ({
  selectedPost,
  selectedParsed,
  busyKey,
  isEditing,
  editTag,
  editContent,
  commentText,
  onToggleEdit,
  onEditTagChange,
  onEditContentChange,
  onSaveEdit,
  onCancelEdit,
  onRunPostAction,
  onRequestDelete,
  onDeleteComment,
  onCommentTextChange,
  onSendAdminComment,
}) => (
  <div className="lg:col-span-7 min-w-0 flex flex-col bg-white">
    {!selectedPost ? (
      <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
        <MessageSquare className="w-8 h-8 mb-2 text-slate-300" />
        <p>Chọn một bài viết bên trái để kiểm duyệt, chỉnh sửa hoặc bình luận.</p>
      </div>
    ) : (
      <>
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#008689] shrink-0" />
              <span className="text-xs font-extrabold text-slate-900 truncate">{selectedPost.authorName}</span>
              <span className="text-[11px] text-slate-400 truncate">({selectedPost.authorEmail})</span>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Tag: <strong>{selectedPost.tag}</strong> • {selectedPost.department || 'Khoa'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              data-testid="admin-forum-pin-btn"
              onClick={() => onRunPostAction(selectedPost.id, selectedPost.isPinned ? 'unpin' : 'pin')}
              className="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
            >
              <Pin className="w-3 h-3" />
              <span>{selectedPost.isPinned ? 'Bỏ ghim' : 'Ghim'}</span>
            </button>
            <button
              type="button"
              data-testid="admin-forum-hide-btn"
              onClick={() => onRunPostAction(selectedPost.id, selectedPost.isHidden ? 'unhide' : 'hide')}
              className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
            >
              {selectedPost.isHidden ? <Eye className="w-3 h-3" /> : <EyeOff className="w-3 h-3" />}
              <span>{selectedPost.isHidden ? 'Hiện bài' : 'Ẩn bài'}</span>
            </button>
            <button
              type="button"
              data-testid="admin-forum-lock-comments-btn"
              onClick={() =>
                onRunPostAction(selectedPost.id, selectedPost.commentsLocked ? 'unlock_comments' : 'lock_comments')
              }
              className="px-2.5 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
            >
              {selectedPost.commentsLocked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
              <span>{selectedPost.commentsLocked ? 'Mở BL' : 'Khóa BL'}</span>
            </button>
            <button
              type="button"
              data-testid="admin-forum-edit-btn"
              onClick={onToggleEdit}
              className="px-2.5 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
            >
              <Edit3 className="w-3 h-3" />
              <span>Sửa</span>
            </button>
            <button
              type="button"
              data-testid="admin-forum-delete-btn"
              onClick={() => onRequestDelete(selectedPost.id)}
              className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
              title="Xóa bài viết vĩnh viễn"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[450px]">
          {isEditing ? (
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
              <input
                type="text"
                data-testid="admin-forum-edit-tag-input"
                value={editTag}
                onChange={(e) => onEditTagChange(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-semibold"
                placeholder="Tag chủ đề..."
              />
              <textarea
                data-testid="admin-forum-edit-content-input"
                rows={4}
                value={editContent}
                onChange={(e) => onEditContentChange(e.target.value)}
                className="w-full px-3 py-2 rounded-lg border border-slate-200 bg-white text-xs leading-relaxed"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  data-testid="admin-forum-edit-cancel-btn"
                  onClick={onCancelEdit}
                  className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-bold text-slate-600 cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="button"
                  data-testid="admin-forum-edit-save-btn"
                  disabled={busyKey === 'edit-post' || !editContent.trim()}
                  onClick={onSaveEdit}
                  className="px-3 py-1.5 rounded-lg bg-[#008689] disabled:opacity-50 text-white text-xs font-bold inline-flex items-center gap-1 cursor-pointer"
                >
                  <Check className="w-3.5 h-3.5" /> Lưu chỉnh sửa
                </button>
              </div>
            </div>
          ) : (
            <div className="p-4 rounded-xl bg-slate-50/70 border border-slate-200/80">
              {selectedParsed?.title && (
                <h3 className="text-sm font-bold text-slate-900 mb-2 leading-snug">{selectedParsed.title}</h3>
              )}
              <div className="text-xs text-slate-800 whitespace-pre-line leading-relaxed break-words">
                {renderInlineMarkdown(selectedParsed?.body || '')}
              </div>
            </div>
          )}

          <div className="space-y-2">
            <h4 className="text-[11px] font-extrabold uppercase tracking-wider text-slate-500">
              Bình luận ({(selectedPost.comments || []).length})
            </h4>
            {(selectedPost.comments || []).length === 0 ? (
              <p className="text-xs text-slate-400 py-3">Chưa có bình luận nào.</p>
            ) : (
              (selectedPost.comments || []).map((c: any) => (
                <div
                  key={c.id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                      <span className="font-bold text-slate-800">{c.authorName || c.authorEmail}</span>
                      {c.authorRole === 'Ban Quản Trị' && (
                        <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[9px] font-bold">
                          Admin
                        </span>
                      )}
                      <span className="text-slate-400">• {c.timestamp || ''}</span>
                    </div>
                    <p className="text-xs text-slate-700 mt-1 whitespace-pre-line break-words">{c.content}</p>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-forum-del-comment-btn"
                    disabled={busyKey === `del-c-${c.id}`}
                    onClick={() => onDeleteComment(c.id)}
                    className="p-1.5 rounded-lg hover:bg-rose-100 text-rose-600 shrink-0 cursor-pointer"
                    title="Xóa bình luận này"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        <form onSubmit={onSendAdminComment} className="p-3.5 border-t border-slate-100 flex items-center gap-2">
          <input
            type="text"
            data-testid="admin-forum-comment-input"
            value={commentText}
            onChange={(e) => onCommentTextChange(e.target.value)}
            placeholder="Bình luận với vai trò Ban Quản Trị..."
            className="flex-1 min-w-0 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
          />
          <button
            type="submit"
            data-testid="admin-forum-comment-send-btn"
            disabled={!commentText.trim() || busyKey === 'send-comment'}
            className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007072] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 shrink-0 cursor-pointer"
          >
            <Send className="w-3.5 h-3.5" />
            <span>Gửi</span>
          </button>
        </form>
      </>
    )}
  </div>
);
