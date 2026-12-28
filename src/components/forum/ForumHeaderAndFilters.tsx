import React from 'react';
import {
  Search,
  X,
  Plus,
  FileText,
  HelpCircle,
  BookOpen,
  Paperclip,
} from 'lucide-react';
import type { ForumCategoryFilter } from './forumSearchUtils';

interface ForumHeaderAndFiltersProps {
  searchQuery: string;
  onChangeSearchQuery: (val: string) => void;
  selectedCategory: ForumCategoryFilter;
  onSelectCategory: (cat: ForumCategoryFilter) => void;
  filterWithFileOnly: boolean;
  onToggleFilterWithFile: () => void;
  onOpenComposer: () => void;
}

export const ForumHeaderAndFilters: React.FC<ForumHeaderAndFiltersProps> = ({
  searchQuery,
  onChangeSearchQuery,
  selectedCategory,
  onSelectCategory,
  filterWithFileOnly,
  onToggleFilterWithFile,
  onOpenComposer,
}) => (
  <header className="bg-white border-b border-slate-200 px-3 sm:px-6 py-2 sm:py-2.5 shrink-0 shadow-sm">
    <div className="flex items-center justify-between gap-2 sm:gap-3 max-w-5xl mx-auto w-full">
      <div className="shrink-0">
        <div className="hidden sm:flex items-center gap-2">
          <span className="text-[10px] font-bold tracking-wider uppercase text-slate-400">Không Gian Trao Đổi</span>
        </div>
        <h1 className="text-sm sm:text-base font-bold text-slate-900 tracking-tight leading-tight">
          Diễn Đàn Chuyên Môn
        </h1>
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2 flex-1 justify-end max-w-md">
        {/* Search Input */}
        <div className="relative flex-1 max-w-[200px] sm:max-w-xs">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
          <input
            data-testid="forum-search-input"
            type="text"
            value={searchQuery}
            onChange={(e) => onChangeSearchQuery(e.target.value)}
            placeholder="Tìm môn, tác giả, đề..."
            className="w-full pl-8 pr-7 py-1 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:bg-white focus:border-slate-800 text-slate-800 placeholder-slate-400 transition-all"
          />
          {searchQuery && (
            <button
              data-testid="forum-search-clear-btn"
              type="button"
              onClick={() => onChangeSearchQuery('')}
              className="absolute right-2 top-1.5 text-slate-400 hover:text-slate-600 cursor-pointer"
            >
              <X className="w-3 h-3" />
            </button>
          )}
        </div>

        {/* New Discussion Button */}
        <button
          type="button"
          data-action="create-post"
          data-testid="create-post-btn"
          onClick={onOpenComposer}
          className="px-2.5 sm:px-3 py-1 bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold rounded-lg shadow-sm transition-all flex items-center gap-1.5 cursor-pointer active:scale-95 shrink-0"
          title="Tạo chủ đề thảo luận mới"
        >
          <Plus className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Tạo thảo luận</span>
        </button>
      </div>
    </div>

    {/* Categories Bar & Filter Chips */}
    <div className="flex items-center gap-1.5 overflow-x-auto pt-1.5 mt-1.5 border-t border-slate-100 max-w-5xl mx-auto w-full text-xs scrollbar-none whitespace-nowrap">
      <button
        data-testid="forum-category-all-btn"
        type="button"
        onClick={() => onSelectCategory('all')}
        className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-semibold transition-all cursor-pointer shrink-0 ${
          selectedCategory === 'all'
            ? 'bg-slate-900 text-white'
            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
        }`}
        title="Xem tất cả các bài viết"
      >
        Tất cả
      </button>

      <button
        data-testid="forum-category-exam-btn"
        type="button"
        onClick={() => onSelectCategory('exam')}
        className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
          selectedCategory === 'exam'
            ? 'bg-slate-900 text-white font-semibold'
            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
        }`}
        title="Đề thi & Ma trận Bloom"
      >
        <FileText className="w-3.5 h-3.5" />
        <span>Đề thi &amp; Ma trận</span>
      </button>

      <button
        data-testid="forum-category-qa-btn"
        type="button"
        onClick={() => onSelectCategory('qa')}
        className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
          selectedCategory === 'qa'
            ? 'bg-slate-900 text-white font-semibold'
            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
        }`}
        title="Hỏi đáp Khảo thí & Nghiệp vụ"
      >
        <HelpCircle className="w-3.5 h-3.5" />
        <span>Hỏi đáp Khảo thí</span>
      </button>

      <button
        data-testid="forum-category-textbook-btn"
        type="button"
        onClick={() => onSelectCategory('textbook')}
        className={`px-2.5 sm:px-3 py-0.5 sm:py-1 rounded-md text-xs font-medium transition-all flex items-center gap-1 cursor-pointer shrink-0 ${
          selectedCategory === 'textbook'
            ? 'bg-slate-900 text-white font-semibold'
            : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
        }`}
        title="Giáo trình & Học liệu RAG"
      >
        <BookOpen className="w-3.5 h-3.5" />
        <span>Giáo trình &amp; Học liệu</span>
      </button>

      <div className="h-3.5 w-[1px] bg-slate-200 mx-0.5 shrink-0"></div>

      <button
        type="button"
        data-testid="forum-filter-file-btn"
        onClick={onToggleFilterWithFile}
        className={`px-2.5 py-0.5 sm:py-1 rounded-md text-xs transition-all flex items-center gap-1 font-medium cursor-pointer shrink-0 border ${
          filterWithFileOnly
            ? 'bg-slate-900 border-slate-900 text-white font-semibold shadow-sm'
            : 'bg-white border-slate-200 text-slate-600 hover:text-slate-900 hover:border-slate-300'
        }`}
        title="Bấm để lọc chỉ bài có đính kèm file"
      >
        <Paperclip className="w-3 h-3" />
        <span>{filterWithFileOnly ? 'Đang lọc: Có file' : 'Lọc bài có tệp'}</span>
        {filterWithFileOnly && (
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 inline-block animate-pulse"></span>
        )}
      </button>
    </div>
  </header>
);
