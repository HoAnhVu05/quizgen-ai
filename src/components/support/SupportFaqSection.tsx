import React from 'react';
import {
  ArrowLeft,
  ChevronRight,
  Cpu,
  CreditCard,
  Download,
  FileText,
  Search,
  ThumbsUp,
  X,
} from 'lucide-react';
import { FAQArticle, FAQCategory } from './supportTypes';

export interface SupportFaqSectionProps {
  categories: FAQCategory[];
  filteredArticles: FAQArticle[];
  selectedCategoryId: string | null;
  setSelectedCategoryId: React.Dispatch<React.SetStateAction<string | null>>;
  selectedCategoryObj: FAQCategory | null;
  selectedArticle: FAQArticle | null;
  setSelectedArticle: (a: FAQArticle | null) => void;
  searchQuery: string;
  setSearchQuery: (v: string) => void;
  helpfulVotedIds: Record<string, boolean>;
  helpfulVotingId: string | null;
  helpfulFeedback: { id: string; text: string; isError?: boolean } | null;
  onVoteHelpful: () => void;
}

export const SupportFaqSection: React.FC<SupportFaqSectionProps> = ({
  categories,
  filteredArticles,
  selectedCategoryId,
  setSelectedCategoryId,
  selectedCategoryObj,
  selectedArticle,
  setSelectedArticle,
  searchQuery,
  setSearchQuery,
  helpfulVotedIds,
  helpfulVotingId,
  helpfulFeedback,
  onVoteHelpful,
}) => (
  <div className="space-y-6">
    {/* Search Banner */}
    <div className="rounded-2xl bg-white border border-slate-200 p-6 text-center space-y-3 shadow-sm">
      <h2 className="text-base font-extrabold text-slate-900">
        Tra cứu cẩm nang xử lý sự cố &amp; hướng dẫn chuẩn học thuật
      </h2>
      <p className="text-xs text-slate-500 max-w-xl mx-auto">
        Nhập từ khóa như: <span className="font-semibold text-[#008689]">in OMR A4</span>, <span className="font-semibold text-[#008689]">công thức LaTeX</span>, <span className="font-semibold text-[#008689]">VietQR</span>, <span className="font-semibold text-[#008689]">Canvas LMS</span>
      </p>
      <div className="max-w-xl mx-auto relative">
        <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
        <input
          type="text"
          data-testid="support-faq-search-input"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Tìm kiếm giải pháp hoặc bài viết hướng dẫn..."
          className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-10 pr-4 py-2.5 text-xs sm:text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:border-[#008689] focus:bg-white transition-all shadow-sm"
        />
      </div>
    </div>

    {/* Selected Article Detail View */}
    {selectedArticle ? (
      <div className="bg-white border border-slate-200/90 rounded-2xl p-6 shadow-sm space-y-4">
        <button
          type="button"
          data-testid="support-faq-back-btn"
          onClick={() => setSelectedArticle(null)}
          className="inline-flex items-center gap-1.5 text-xs font-bold text-[#008689] hover:underline cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Quay lại cẩm nang</span>
        </button>
        <h2 className="text-lg font-extrabold text-slate-900">{selectedArticle.title}</h2>
        <div className="flex items-center gap-4 text-xs text-slate-400 pb-4 border-b border-slate-100">
          <span>Lượt xem: {selectedArticle.view_count}</span>
          <span>Đánh giá hữu ích: {selectedArticle.helpful_count} ⭐</span>
          {selectedArticle.tags && (
            <span className="text-[#008689] font-mono font-medium">#{selectedArticle.tags}</span>
          )}
        </div>
        <div className="text-slate-700 text-xs sm:text-sm leading-relaxed whitespace-pre-line py-2">
          {selectedArticle.content_markdown}
        </div>
        <div className="pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <span className="text-xs text-slate-500 block">Bài viết này có giúp Thầy/Cô giải quyết sự cố không?</span>
            {helpfulFeedback && helpfulFeedback.id === selectedArticle.id && (
              <span
                role="status"
                className={`text-[11px] font-medium block ${helpfulFeedback.isError ? 'text-rose-600' : 'text-emerald-700'}`}
              >
                {helpfulFeedback.text}
              </span>
            )}
          </div>
          <button
            type="button"
            data-testid="support-faq-helpful-btn"
            disabled={Boolean(helpfulVotedIds[selectedArticle.id]) || helpfulVotingId === selectedArticle.id}
            onClick={onVoteHelpful}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors ${
              helpfulVotedIds[selectedArticle.id]
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200 cursor-default'
                : 'bg-teal-50 text-[#008689] hover:bg-teal-100 border-teal-200 cursor-pointer disabled:opacity-60'
            }`}
          >
            <ThumbsUp className="w-3.5 h-3.5" />
            <span>
              {helpfulVotedIds[selectedArticle.id] ? 'Đã đánh giá hữu ích' : 'Hữu ích'} ({selectedArticle.helpful_count})
            </span>
          </button>
        </div>
      </div>
    ) : (
      <>
        {/* 4 Core Categories Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {categories.map((cat) => {
            const isActiveCat = selectedCategoryId === cat.id;
            return (
              <button
                type="button"
                key={cat.id}
                data-testid={`support-faq-cat-${cat.id}-btn`}
                onClick={() => setSelectedCategoryId((prev) => (prev === cat.id ? null : cat.id))}
                className={`text-left p-5 rounded-2xl border transition-all cursor-pointer group shadow-sm ${
                  isActiveCat
                    ? 'bg-teal-50/70 border-[#008689] ring-2 ring-[#008689]/20'
                    : 'bg-white hover:bg-slate-50 border-slate-200/90 hover:border-[#008689]/60'
                }`}
              >
                <div className="w-10 h-10 rounded-xl bg-teal-50 border border-teal-100 flex items-center justify-center text-[#008689] mb-3 group-hover:scale-105 transition-transform">
                  {cat.icon === 'Download' ? (
                    <Download className="w-5 h-5" />
                  ) : cat.icon === 'CreditCard' ? (
                    <CreditCard className="w-5 h-5" />
                  ) : cat.icon === 'Cpu' ? (
                    <Cpu className="w-5 h-5" />
                  ) : (
                    <FileText className="w-5 h-5" />
                  )}
                </div>
                <h3 className="text-sm font-bold text-slate-900 group-hover:text-[#008689] transition-colors">
                  {cat.name}
                </h3>
                <p className="text-xs text-slate-500 mt-1 line-clamp-2 leading-relaxed">{cat.description}</p>
                <span className="inline-block mt-3 text-[11px] font-mono text-[#008689] font-bold">
                  {cat.articles_count} bài viết chuyên sâu →
                </span>
              </button>
            );
          })}
        </div>

        {/* Articles List */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
              {selectedCategoryObj
                ? `${selectedCategoryObj.name} (${filteredArticles.length})`
                : `Bài viết cẩm nang phổ biến (${filteredArticles.length})`}
            </h3>
            {selectedCategoryObj && (
              <button
                type="button"
                data-testid="support-faq-clear-cat-btn"
                onClick={() => setSelectedCategoryId(null)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-teal-50 text-[#008689] border border-teal-200 text-[11px] font-bold hover:bg-teal-100 cursor-pointer"
              >
                <span>Xem tất cả chuyên mục</span>
                <X className="w-3 h-3" />
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {filteredArticles.map((art) => (
              <button
                type="button"
                key={art.id}
                data-testid={`support-faq-art-${art.id}-btn`}
                onClick={() => setSelectedArticle(art)}
                className="text-left p-4 rounded-xl bg-white hover:bg-slate-50 border border-slate-200/80 hover:border-[#008689]/50 transition-all cursor-pointer group flex items-start justify-between gap-3 shadow-sm"
              >
                <div className="space-y-1">
                  <h4 className="text-xs font-bold text-slate-900 group-hover:text-[#008689] transition-colors">
                    {art.title}
                  </h4>
                  <p className="text-[11px] text-slate-500 line-clamp-2 leading-relaxed">{art.content_markdown}</p>
                </div>
                <ChevronRight className="w-4 h-4 text-slate-400 group-hover:translate-x-1 group-hover:text-[#008689] transition-all shrink-0 mt-1" />
              </button>
            ))}
          </div>
        </div>
      </>
    )}
  </div>
);
