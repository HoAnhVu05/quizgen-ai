import React from 'react';
import { ArrowRight, BookOpen, FileText, Sparkles } from 'lucide-react';

interface ShortcutBook {
  id: string;
  name: string;
  subject: string;
  totalPages: number | null;
  author: string;
  tag: string;
}

interface DashboardLibraryShortcutsProps {
  books: ShortcutBook[];
  totalSharedCount: number;
  onOpenLibrary: () => void;
  onQuickUseBook: (bookId: string, bookName: string) => void;
}

export const DashboardLibraryShortcuts: React.FC<DashboardLibraryShortcutsProps> = ({
  books,
  totalSharedCount,
  onOpenLibrary,
  onQuickUseBook,
}) => {
  return (
    <div className="bg-white rounded-3xl border border-slate-200 p-4 sm:p-6 shadow-sm space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-2xl bg-teal-50 text-[#008689] border border-teal-200 flex items-center justify-center shrink-0">
            <BookOpen className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-sm sm:text-base font-extrabold text-slate-900 truncate">
                Lối tắt Thư viện Giáo trình
              </h3>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800">
                Sinh Đề 1-Chạm
              </span>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5 truncate">
              Chọn nhanh giáo trình chuẩn để bắt đầu sinh câu hỏi mà không cần tải lại tệp.
            </p>
          </div>
        </div>

        <button
          type="button"
          data-testid="dashboard-library-open-btn"
          onClick={onOpenLibrary}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold shadow-sm transition-colors cursor-pointer self-start sm:self-auto shrink-0"
        >
          <span>Vào Thư Viện Tra Cứu ({totalSharedCount || '54'} giáo trình)</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        {books.map((book, idx) => (
          <div
            key={book.id || idx}
            className="p-4 rounded-2xl border border-slate-200 hover:border-[#008689]/50 bg-gradient-to-b from-white to-slate-50/40 hover:shadow-md transition-all flex flex-col justify-between space-y-3"
          >
            <div className="space-y-1.5">
              <div className="flex items-start justify-between gap-2">
                <div className="w-8 h-8 rounded-lg bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
                  <FileText className="w-4 h-4" />
                </div>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-600">
                  {book.tag}
                </span>
              </div>
              <h4 className="font-bold text-xs text-slate-900 line-clamp-2 leading-snug" title={book.name}>
                {book.name}
              </h4>
              <p className="text-[11px] text-slate-500 truncate">{book.subject}</p>
              {book.totalPages !== null && (
                <p className="text-[10px] text-slate-400 font-mono">{book.totalPages} trang</p>
              )}
            </div>

            <button
              type="button"
              data-testid={`dashboard-library-use-btn-${book.id || idx}`}
              data-doc-id={book.id}
              onClick={() => onQuickUseBook(book.id, book.name)}
              className="w-full py-2 px-3 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5 text-amber-200" />
              <span>Dùng Sinh Đề Ngay</span>
            </button>
          </div>
        ))}
      </div>

      {totalSharedCount > 4 && (
        <div className="pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] text-slate-500 border-t border-slate-100">
          <span>
            Hiển thị 4 trong tổng số <strong>{totalSharedCount}</strong> giáo trình dùng chung.
          </span>
          <button
            type="button"
            data-testid="dashboard-library-view-more-btn"
            onClick={onOpenLibrary}
            className="text-[#008689] hover:underline font-semibold text-[11px] flex items-center gap-1 cursor-pointer self-start sm:self-auto"
          >
            <span>Xem thêm {totalSharedCount - 4} giáo trình</span>
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>
      )}
    </div>
  );
};
