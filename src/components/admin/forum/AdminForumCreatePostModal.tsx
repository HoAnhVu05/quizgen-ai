import React, { useEffect } from 'react';
import { AlertTriangle, Loader2, X } from 'lucide-react';
import { parseAdminForumPost } from './useAdminForum';

export interface AdminForumCreatePostModalProps {
  isOpen: boolean;
  newTag: string;
  newContent: string;
  newPinned: boolean;
  isSubmitting: boolean;
  onTagChange: (val: string) => void;
  onContentChange: (val: string) => void;
  onPinnedChange: (checked: boolean) => void;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminForumCreatePostModal: React.FC<AdminForumCreatePostModalProps> = ({
  isOpen,
  newTag,
  newContent,
  newPinned,
  isSubmitting,
  onTagChange,
  onContentChange,
  onPinnedChange,
  onClose,
  onSubmit,
}) => {
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSubmitting) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, isSubmitting, onClose]);

  if (!isOpen) return null;

  return (
    <div
      data-testid="admin-forum-create-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
    >
      <form
        onSubmit={onSubmit}
        className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden"
      >
        <div className="px-5 py-3.5 bg-[#008689] text-white flex items-center justify-between">
          <span className="text-sm font-extrabold">Đăng Bài / Thông Báo Chính Thức Từ Admin</span>
          <button
            type="button"
            data-testid="admin-forum-create-close-btn"
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-white/15 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-5 space-y-3 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">Chủ đề / Tag</label>
            <input
              type="text"
              data-testid="admin-forum-create-tag-input"
              value={newTag}
              onChange={(e) => onTagChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200"
            />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Nội dung bài viết</label>
            <textarea
              data-testid="admin-forum-create-content-input"
              rows={5}
              value={newContent}
              onChange={(e) => onContentChange(e.target.value)}
              placeholder="Nhập thông báo hoặc bài thảo luận gửi tới toàn thể giảng viên..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200"
              required
            />
          </div>
          <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              data-testid="admin-forum-create-pin-checkbox"
              checked={newPinned}
              onChange={(e) => onPinnedChange(e.target.checked)}
            />
            <span>Ghim bài viết lên đầu Diễn đàn ngay</span>
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              data-testid="admin-forum-create-cancel-btn"
              onClick={onClose}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-600 font-bold cursor-pointer"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="admin-forum-create-submit-btn"
              disabled={!newContent.trim() || isSubmitting}
              className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold cursor-pointer disabled:opacity-50"
            >
              Đăng bài ngay
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};

export interface AdminForumDeleteConfirmModalProps {
  post: any | null;
  isDeleting: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export const AdminForumDeleteConfirmModal: React.FC<AdminForumDeleteConfirmModalProps> = ({
  post,
  isDeleting,
  onCancel,
  onConfirm,
}) => {
  useEffect(() => {
    if (!post) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isDeleting) onCancel();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [post, isDeleting, onCancel]);

  if (!post) return null;
  const parsed = parseAdminForumPost(post);

  return (
    <div
      data-testid="admin-forum-delete-modal"
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
    >
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
        <div className="px-5 py-3.5 bg-rose-600 text-white flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="text-sm font-extrabold">Xác nhận xóa bài viết vĩnh viễn</span>
        </div>
        <div className="p-5 space-y-3 text-xs text-slate-700">
          <p>
            Hành động này sẽ gỡ hoàn toàn bài viết của{' '}
            <strong>{post.authorName || post.authorEmail || 'người dùng'}</strong> cùng toàn bộ bình luận liên quan.
          </p>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-slate-600 line-clamp-3">
            {parsed.title || parsed.plainPreview || post.id}
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              data-testid="admin-forum-cancel-del-btn"
              disabled={isDeleting}
              onClick={onCancel}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-700 font-bold cursor-pointer disabled:opacity-50"
            >
              Hủy
            </button>
            <button
              type="button"
              data-testid="admin-forum-confirm-del-btn"
              disabled={isDeleting}
              onClick={onConfirm}
              className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
            >
              {isDeleting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              <span>Xác nhận xóa</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
