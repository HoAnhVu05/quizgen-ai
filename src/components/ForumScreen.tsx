import React, { useState, useCallback } from 'react';
import { MessageSquare } from 'lucide-react';
import { UserProfile, ScreenId } from '../types';
import { ImageLightboxModal } from './ImageLightboxModal';
import { ForumPost, removeVietnameseTones } from './forum/forumTypesAndData';
import { filterForumPosts, type ForumCategoryFilter } from './forum/forumSearchUtils';
import { useForumFeedSync } from './forum/useForumFeedSync';
import { useForumPostActions } from './forum/useForumPostActions';
import { ForumHeaderAndFilters } from './forum/ForumHeaderAndFilters';
import { ForumComposerModal, type ForumComposerDraft } from './forum/ForumComposerModal';
import { ForumEditPostModal } from './forum/ForumEditPostModal';
import { ForumShareModal } from './forum/ForumShareModal';
import { ForumPostCard } from './forum/ForumPostCard';
import { ForumDeleteConfirmModal } from './forum/ForumDeleteConfirmModal';

interface ForumScreenProps {
  currentUser?: UserProfile | null;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export type { ForumPost };
export { removeVietnameseTones };

export const ForumScreen: React.FC<ForumScreenProps> = ({
  currentUser,
  onShowToast,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategory, setSelectedCategory] = useState<ForumCategoryFilter>('all');
  const [filterWithFileOnly, setFilterWithFileOnly] = useState(false);

  // Focus Deep-link & Lightbox State
  const [lightboxImage, setLightboxImage] = useState<{ url: string; title?: string } | null>(null);
  const [deleteConfirmPostId, setDeleteConfirmPostId] = useState<string | null>(null);
  const [deleteConfirmComment, setDeleteConfirmComment] = useState<{ postId: string; commentId: string } | null>(null);

  // Comments Visibility State (Mặc định ẩn, bấm vào mới sổ ra)
  const [expandedComments, setExpandedComments] = useState<Record<string, boolean>>({});
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [editingComment, setEditingComment] = useState<{ postId: string; commentId: string; text: string } | null>(null);

  // Modals & Menu State
  const [isComposerOpen, setIsComposerOpen] = useState(false);
  const [composerDraft, setComposerDraft] = useState<ForumComposerDraft | null>(null);
  const [editingPost, setEditingPost] = useState<ForumPost | null>(null);
  const [sharingPost, setSharingPost] = useState<ForumPost | null>(null);
  const [activeMenuId, setActiveMenuId] = useState<string | null>(null);

  const handleOpenComposerDraft = useCallback((draft: ForumComposerDraft) => {
    setComposerDraft(draft);
    setIsComposerOpen(true);
  }, []);

  const handleResetFiltersForDeepLink = useCallback(() => {
    setSelectedCategory('all');
    setSearchQuery('');
    setFilterWithFileOnly(false);
  }, []);

  const {
    posts,
    setPosts,
    savePosts,
    highlightedPostId,
    highlightBadgeText,
  } = useForumFeedSync({
    currentUser,
    onOpenComposerDraft: handleOpenComposerDraft,
    onResetFiltersForDeepLink: handleResetFiltersForDeepLink,
  });

  const {
    handleCopyPostLink,
    handlePostCreated,
    handleSaveEditPost,
    handleDeletePost,
    handleConfirmDeletePost,
    handleDownloadFile,
    handleToggleLike,
    handleAddComment,
    handleSaveEditComment,
    handleDeleteComment,
    handleConfirmDeleteComment,
  } = useForumPostActions({
    posts,
    setPosts,
    savePosts,
    currentUser,
    onShowToast,
    setActiveMenuId,
    deleteConfirmPostId,
    setDeleteConfirmPostId,
    deleteConfirmComment,
    setDeleteConfirmComment,
    replyDrafts,
    setReplyDrafts,
    editingComment,
    setEditingComment,
  });

  const filteredPosts = filterForumPosts(posts, selectedCategory, filterWithFileOnly, searchQuery);

  return (
    <div
      onClick={() => {
        if (activeMenuId) setActiveMenuId(null);
      }}
      className="flex-1 flex flex-col h-full overflow-hidden bg-[#f8fafc] text-slate-800"
    >
      {/* ─── 1. TOP EXECUTIVE HEADER ─────────── */}
      <ForumHeaderAndFilters
        searchQuery={searchQuery}
        onChangeSearchQuery={setSearchQuery}
        selectedCategory={selectedCategory}
        onSelectCategory={setSelectedCategory}
        filterWithFileOnly={filterWithFileOnly}
        onToggleFilterWithFile={() => setFilterWithFileOnly(!filterWithFileOnly)}
        onOpenComposer={() => setIsComposerOpen(true)}
      />

      {/* ─── 2. MAIN DISCUSSION FEED ───────────────────────────────────────── */}
      <section
        data-testid="forum-main-feed"
        aria-label="Bảng tin Diễn đàn"
        className="flex-1 overflow-y-auto p-3 sm:p-6 space-y-3 sm:space-y-3.5 max-w-5xl mx-auto w-full"
      >
        <ForumComposerModal
          isOpen={isComposerOpen}
          onClose={() => {
            setIsComposerOpen(false);
            setComposerDraft(null);
          }}
          currentUser={currentUser}
          onShowToast={onShowToast}
          onPostCreated={handlePostCreated}
          initialDraft={composerDraft}
        />

        {filteredPosts.length === 0 ? (
          <div className="bg-white rounded-xl p-10 text-center border border-slate-200 text-slate-400 space-y-2 shadow-sm">
            <MessageSquare className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-xs font-semibold text-slate-600">Không tìm thấy chủ đề nào phù hợp.</p>
            <p className="text-[11px]">Thử tìm với từ khóa khác hoặc bấm nút "+ Tạo thảo luận" ở trên.</p>
          </div>
        ) : (
          filteredPosts.map((post) => (
            <ForumPostCard
              key={post.id}
              post={post}
              currentUser={currentUser}
              isHighlighted={highlightedPostId === post.id}
              highlightedPostId={highlightedPostId}
              highlightBadgeText={highlightBadgeText}
              activeMenuId={activeMenuId}
              setActiveMenuId={setActiveMenuId}
              isCommentsExpanded={Boolean(expandedComments[post.id])}
              onToggleComments={() =>
                setExpandedComments((prev) => ({
                  ...prev,
                  [post.id]: !prev[post.id],
                }))
              }
              replyDraft={replyDrafts[post.id] || ''}
              onChangeReplyDraft={(text) => setReplyDrafts({ ...replyDrafts, [post.id]: text })}
              onAddComment={() => handleAddComment(post.id)}
              editingComment={editingComment}
              setEditingComment={setEditingComment}
              onSaveEditComment={handleSaveEditComment}
              onDeleteComment={(commentId) => handleDeleteComment(post.id, commentId)}
              onToggleLike={() => handleToggleLike(post.id)}
              onStartEdit={() => setEditingPost(post)}
              onDeletePost={() => handleDeletePost(post.id)}
              onOpenShareModal={() => setSharingPost(post)}
              onCopyPostLink={() => handleCopyPostLink(post)}
              onDownloadFile={handleDownloadFile}
              onOpenLightbox={(img) => setLightboxImage(img)}
            />
          ))
        )}
      </section>

      {/* ─── 3. MODAL CHỈNH SỬA CHỦ ĐỀ ─────────────────────────────────────── */}
      <ForumEditPostModal
        post={editingPost}
        onClose={() => setEditingPost(null)}
        currentUser={currentUser}
        onShowToast={onShowToast}
        onSaveEdit={handleSaveEditPost}
      />

      {/* ─── 4. MODAL CHIA SẺ VÀO QGROUP ───────────────────────────────────── */}
      <ForumShareModal
        post={sharingPost}
        onClose={() => setSharingPost(null)}
        currentUser={currentUser}
        onShowToast={onShowToast}
      />

      {/* Lightbox Modal Xem Ảnh Đầy Đủ Nội Bộ */}
      {lightboxImage && (
        <ImageLightboxModal
          isOpen={Boolean(lightboxImage)}
          imageUrl={lightboxImage.url}
          title={lightboxImage.title || 'Xem ảnh'}
          onClose={() => setLightboxImage(null)}
        />
      )}

      {/* ─── 5. MODAL XÁC NHẬN XÓA BÀI VIẾT / BÌNH LUẬN ──────────────────── */}
      <ForumDeleteConfirmModal
        isOpen={Boolean(deleteConfirmPostId || deleteConfirmComment)}
        isComment={Boolean(deleteConfirmComment)}
        onCancel={() => {
          setDeleteConfirmPostId(null);
          setDeleteConfirmComment(null);
        }}
        onConfirm={() => {
          if (deleteConfirmComment) void handleConfirmDeleteComment();
          else void handleConfirmDeletePost();
        }}
      />
    </div>
  );
};
