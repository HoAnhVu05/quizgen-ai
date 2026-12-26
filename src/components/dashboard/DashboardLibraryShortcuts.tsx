import React from 'react';
import { ArrowRight, BookOpen, FileText, Sparkles } from 'lucide-react';
import { Button } from '../common/Button';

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
    <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm space-y-3.5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] border border-teal-200 flex items-center justify-center shrink-0">
            <BookOpen className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-slate-900 truncate">
              Lối tắt Thư viện Giáo trình
            </h3>
            <p className="text-xs text-slate-500 mt-0.5 truncate">
              Chọn nhanh giáo trình chuẩn để bắt đầu sinh câu hỏi mà không cần tải lại tệp.
            </p>
          </div>
        </div>

        <Button
          variant="secondary"
          size="md"
          data-testid="dashboard-library-open-btn"
          rightIcon={<ArrowRight className="w-3.5 h-3.5" />}
          onClick={onOpenLibrary}
          className="border-teal-200 text-[#006d70] hover:bg-teal-50 self-start sm:self-auto"
        >
          {totalSharedCount > 0 ? `Vào Thư viện (${totalSharedCount})` : 'Vào Thư viện'}
        </Button>
      </div>

      {books.length === 0 ? (
        <div className="py-6 text-center text-xs text-slate-500">
          Chưa có giáo trình dùng chung nào được đồng bộ. Thầy/Cô có thể mở Thư viện hoặc nạp tệp PDF/DOCX mới ở Bước 1.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {books.map((book, idx) => (
            <div
              key={book.id || idx}
              className="p-3.5 rounded-xl border border-slate-200 hover:border-[#008689]/50 bg-white hover:shadow-sm transition-all flex flex-col justify-between space-y-3"
            >
              <div className="space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="w-8 h-8 rounded-lg bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
                    <FileText className="w-4 h-4" />
                  </div>
                  <span className="px-2 py-0.5 rounded-md text-xs font-medium bg-slate-100 text-slate-600">
                    {book.tag}
                  </span>
                </div>
                <h4 className="font-semibold text-xs text-slate-900 line-clamp-2 leading-snug" title={book.name}>
                  {book.name}
                </h4>
                <p className="text-xs text-slate-500 truncate">{book.subject}</p>
                {book.totalPages !== null && (
                  <p className="text-xs text-slate-500 font-mono">{book.totalPages} trang</p>
                )}
              </div>

              <Button
                variant="primary"
                size="md"
                data-testid={`dashboard-library-use-btn-${book.id || idx}`}
                data-doc-id={book.id}
                leftIcon={<Sparkles className="w-3.5 h-3.5" />}
                onClick={() => onQuickUseBook(book.id, book.name)}
                className="w-full"
              >
                Sinh đề ngay
              </Button>
            </div>
          ))}
        </div>
      )}

      {totalSharedCount > 4 && (
        <div className="pt-2 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-500 border-t border-slate-100">
          <span>
            Hiển thị 4 trong tổng số <strong>{totalSharedCount}</strong> giáo trình dùng chung.
          </span>
          <button
            type="button"
            data-testid="dashboard-library-view-more-btn"
            onClick={onOpenLibrary}
            className="text-[#008689] hover:underline font-semibold text-xs flex items-center gap-1 cursor-pointer self-start sm:self-auto"
          >
            <span>Xem thêm {totalSharedCount - 4} giáo trình</span>
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>
      )}
    </div>
  );
};
