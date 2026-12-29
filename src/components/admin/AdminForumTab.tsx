import React from 'react';
import { createPortal } from 'react-dom';
import { MessageSquare, Plus, Power, RefreshCw } from 'lucide-react';
import { useAdminForum } from './forum/useAdminForum';
import { AdminForumPostListPane } from './forum/AdminForumPostListPane';
import { AdminForumPostDetailPane } from './forum/AdminForumPostDetailPane';
import {
  AdminForumCreatePostModal,
  AdminForumDeleteConfirmModal,
} from './forum/AdminForumCreatePostModal';

export interface AdminForumTabProps {
  actorEmail?: string;
  actorName?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  headerActionsSlot?: HTMLDivElement | null;
}

export const AdminForumTab: React.FC<AdminForumTabProps> = ({
  actorEmail = 'quizgen.ai.team@gmail.com',
  actorName = 'Ban Quản Trị QuizGen AI',
  onShowToast,
  headerActionsSlot,
}) => {
  const forum = useAdminForum({ actorEmail, actorName, onShowToast });

  const actionButtons = (
    <>
      <button
        type="button"
        data-testid="admin-forum-feature-toggle-btn"
        disabled={forum.busyKey === 'toggle-forum-feature'}
        onClick={() => void forum.handleToggleForumFeature()}
        title={forum.forumEnabled ? 'Diễn đàn: Đang Mở (Bấm để tạm đóng)' : 'Diễn đàn: Đang Đóng (Bấm để mở lại)'}
        className={`w-9 h-9 rounded-xl border inline-flex items-center justify-center transition-colors cursor-pointer shadow-sm ${
          forum.forumEnabled
            ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
            : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
        }`}
      >
        <Power className="w-4 h-4" />
      </button>

      <button
        type="button"
        data-testid="admin-forum-refresh-btn"
        onClick={() => void forum.loadData()}
        disabled={forum.loading}
        title="Làm mới danh sách bài viết"
        className="w-9 h-9 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 inline-flex items-center justify-center cursor-pointer shadow-sm"
      >
        <RefreshCw className={`w-4 h-4 ${forum.loading ? 'animate-spin' : ''}`} />
      </button>

      <button
        type="button"
        data-testid="admin-forum-new-post-btn"
        onClick={() => forum.setShowCreateModal(true)}
        title="Đăng bài / Thông báo mới"
        className="w-9 h-9 rounded-xl bg-[#008689] hover:bg-[#006e70] text-white inline-flex items-center justify-center shadow-sm cursor-pointer"
      >
        <Plus className="w-4 h-4" />
      </button>
    </>
  );

  return (
    <div className="space-y-2.5 animate-fade-in">
      {headerActionsSlot ? (
        createPortal(actionButtons, headerActionsSlot)
      ) : (
        <div className="bg-white border border-slate-200 rounded-2xl px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 shadow-sm">
          <h3 className="text-xs sm:text-sm font-extrabold text-slate-900 flex items-center gap-2 min-w-0">
            <MessageSquare className="w-4 h-4 text-[#008689] shrink-0" />
            <span className="truncate">Quản lý Diễn đàn học thuật</span>
          </h3>
          <div className="flex items-center gap-1.5 shrink-0">{actionButtons}</div>
        </div>
      )}

      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[600px]">
        <AdminForumPostListPane
          postsCount={forum.posts.length}
          filteredPosts={forum.filteredPosts}
          loading={forum.loading}
          search={forum.search}
          onSearchChange={forum.setSearch}
          filter={forum.filter}
          onFilterChange={forum.setFilter}
          selectedId={forum.selectedId}
          onSelectPost={forum.setSelectedId}
        />

        <AdminForumPostDetailPane
          selectedPost={forum.selectedPost}
          selectedParsed={forum.selectedParsed}
          busyKey={forum.busyKey}
          isEditing={forum.isEditing}
          editTag={forum.editTag}
          editContent={forum.editContent}
          commentText={forum.commentText}
          onToggleEdit={() => forum.setIsEditing((prev) => !prev)}
          onEditTagChange={forum.setEditTag}
          onEditContentChange={forum.setEditContent}
          onSaveEdit={() => void forum.handleSaveEdit()}
          onCancelEdit={() => forum.setIsEditing(false)}
          onRunPostAction={(postId, action) => void forum.runPostAction(postId, action)}
          onRequestDelete={(postId) => forum.setConfirmDeleteId(postId)}
          onDeleteComment={(commentId) => void forum.handleDeleteComment(commentId)}
          onCommentTextChange={forum.setCommentText}
          onSendAdminComment={(e) => void forum.handleSendAdminComment(e)}
        />
      </div>

      <AdminForumCreatePostModal
        isOpen={forum.showCreateModal}
        newTag={forum.newTag}
        newContent={forum.newContent}
        newPinned={forum.newPinned}
        isSubmitting={forum.busyKey === 'create-post'}
        onTagChange={forum.setNewTag}
        onContentChange={forum.setNewContent}
        onPinnedChange={forum.setNewPinned}
        onClose={() => forum.setShowCreateModal(false)}
        onSubmit={(e) => void forum.handleCreatePost(e)}
      />

      <AdminForumDeleteConfirmModal
        post={forum.confirmDeletePost}
        isDeleting={!!forum.confirmDeleteId && forum.busyKey === `${forum.confirmDeleteId}-delete`}
        onCancel={() => forum.setConfirmDeleteId(null)}
        onConfirm={() => {
          if (forum.confirmDeleteId) {
            void forum.runPostAction(forum.confirmDeleteId, 'delete');
          }
        }}
      />
    </div>
  );
};
