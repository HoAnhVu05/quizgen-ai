import React from 'react';
import { Loader2, MessageSquare, Search, ThumbsUp, X } from 'lucide-react';
import { AdminForumFilter, parseAdminForumPost } from './useAdminForum';

export interface AdminForumPostListPaneProps {
  postsCount: number;
  filteredPosts: any[];
  loading: boolean;
  search: string;
  onSearchChange: (val: string) => void;
  filter: AdminForumFilter;
  onFilterChange: (next: AdminForumFilter) => void;
  selectedId: string | null;
  onSelectPost: (postId: string) => void;
}

export const AdminForumPostListPane: React.FC<AdminForumPostListPaneProps> = ({
  postsCount,
  filteredPosts,
  loading,
  search,
  onSearchChange,
  filter,
  onFilterChange,
  selectedId,
  onSelectPost,
}) => {
  const filterTabs: Array<{ id: AdminForumFilter; label: string }> = [
    { id: 'all', label: `Tất cả (${postsCount})` },
    { id: 'pinned', label: 'Đã ghim' },
    { id: 'hidden', label: 'Đã ẩn' },
    { id: 'locked', label: 'Khóa BL' },
  ];

  return (
    <div className="lg:col-span-5 min-w-0 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/40">
      <div className="p-3 bg-white border-b border-slate-100 space-y-2">
        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
          <input
            type="text"
            data-testid="admin-forum-search-input"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Tìm nội dung, tác giả, email, tag..."
            className="w-full pl-9 pr-8 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
          />
          {search && (
            <button
              data-testid="admin-forum-search-clear-btn"
              type="button"
              onClick={() => onSearchChange('')}
              title="Xóa nhanh từ khóa tìm kiếm"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
        <div className="flex flex-wrap gap-1 bg-slate-100 p-0.5 rounded-xl text-[11px]">
          {filterTabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              data-testid={`admin-forum-filter-${tab.id}-btn`}
              onClick={() => onFilterChange(tab.id)}
              className={`flex-1 min-w-[60px] py-1 px-1.5 rounded-lg font-bold transition-all cursor-pointer whitespace-nowrap ${
                filter === tab.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-slate-100 max-h-[560px]">
        {loading && postsCount === 0 ? (
          <div className="py-16 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
            <span>Đang tải Diễn đàn...</span>
          </div>
        ) : filteredPosts.length === 0 ? (
          <p className="py-12 text-center text-xs text-slate-400">Không có bài viết nào khớp điều kiện.</p>
        ) : (
          filteredPosts.map((p) => {
            const isSel = selectedId === p.id;
            const parsed = parseAdminForumPost(p);
            return (
              <div
                key={p.id}
                data-post-id={p.id}
                onClick={() => onSelectPost(p.id)}
                className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${
                  isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-xs font-bold text-slate-900 truncate">{p.authorName || p.authorEmail}</span>
                  <span className="text-[10px] text-slate-400 shrink-0">{p.tag || 'Học thuật'}</span>
                </div>
                {parsed.title && (
                  <p className="text-xs font-bold text-slate-900 line-clamp-1 mb-0.5">{parsed.title}</p>
                )}
                <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed">
                  {parsed.plainPreview || parsed.title}
                </p>
                <div className="flex flex-wrap items-center justify-between gap-2 mt-2">
                  <div className="flex items-center gap-1 flex-wrap">
                    {p.isAnnouncement && (
                      <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[10px] font-bold">
                        Ban Quản Trị
                      </span>
                    )}
                    {p.isPinned && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-bold">
                        Ghim
                      </span>
                    )}
                    {p.isHidden && (
                      <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px] font-bold">
                        Đã ẩn
                      </span>
                    )}
                    {p.commentsLocked && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-200 text-slate-700 text-[10px] font-bold">
                        Khóa BL
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] text-slate-500 flex items-center gap-2">
                    <span className="inline-flex items-center gap-0.5">
                      <ThumbsUp className="w-2.5 h-2.5" /> {p.likes || 0}
                    </span>
                    <span className="inline-flex items-center gap-0.5">
                      <MessageSquare className="w-2.5 h-2.5" /> {(p.comments || []).length}
                    </span>
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
