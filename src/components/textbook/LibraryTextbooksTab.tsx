import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Search,
  CheckCircle2,
  Building2,
  Eye,
  FileText,
  Filter,
  GitBranch,
  Share2,
  Zap,
} from 'lucide-react';
import { TextbookFile, UserProfile } from '../../types';
import { normalizeValidUniversity } from './universityUtils';
import { WorkerStatusBadge } from './WorkerStatusBadge';

export interface LibraryTextbooksTabProps {
  librarySearchQuery: string;
  setLibrarySearchQuery: (query: string) => void;
  filteredLibraryBooks: TextbookFile[];
  isLoading?: boolean;
  handleInspectChunks: (book: TextbookFile) => void | Promise<void>;
  handleViewOriginalDocument: (book: TextbookFile) => void;
  onShareBook?: (book: TextbookFile) => void;
  onReportBook?: (book: TextbookFile) => void;
  handleUseBook: (book: TextbookFile) => void;
  currentUser?: UserProfile | null;
  onStatusChange?: (updated: TextbookFile) => void;
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  onOpenLineage?: (book: TextbookFile) => void;
}

export const LibraryTextbooksTab: React.FC<LibraryTextbooksTabProps> = ({
  librarySearchQuery,
  setLibrarySearchQuery,
  filteredLibraryBooks,
  handleInspectChunks,
  handleViewOriginalDocument,
  onShareBook,
  onReportBook,
  handleUseBook,
  onOpenLineage,
}) => {
  const [majorFilter, setMajorFilter] = useState<string>('all');
  const [facultyFilter, setFacultyFilter] = useState<string>('all');
  const [universityFilter, setUniversityFilter] = useState<string>('all');

  const distinctMajors = useMemo(
    () => Array.from(new Set(filteredLibraryBooks.map((b) => (b.major || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredLibraryBooks]
  );
  const distinctFaculties = useMemo(
    () => Array.from(new Set(filteredLibraryBooks.map((b) => (b.faculty || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredLibraryBooks]
  );
  const distinctUniversities = useMemo(
    () => Array.from(new Set(filteredLibraryBooks.map((b) => normalizeValidUniversity(b.university)).filter(Boolean))).sort((a, b) => a.localeCompare(b)),
    [filteredLibraryBooks]
  );
  const otherUniversityCount = useMemo(
    () => filteredLibraryBooks.filter((b) => !normalizeValidUniversity(b.university)).length,
    [filteredLibraryBooks]
  );

  const visibleBooks = useMemo(
    () =>
      filteredLibraryBooks.filter((b) => {
        if (majorFilter !== 'all' && (b.major || '').trim() !== majorFilter) return false;
        if (facultyFilter !== 'all' && (b.faculty || '').trim() !== facultyFilter) return false;
        if (universityFilter === '__other__') {
          if (normalizeValidUniversity(b.university)) return false;
        } else if (universityFilter !== 'all' && normalizeValidUniversity(b.university) !== universityFilter) {
          return false;
        }
        return true;
      }),
    [filteredLibraryBooks, majorFilter, facultyFilter, universityFilter]
  );

  return (
    <div className="space-y-5 animate-in fade-in duration-150">
      <div className="bg-gradient-to-r from-blue-900 via-indigo-900 to-slate-900 rounded-3xl p-6 text-white shadow-md relative overflow-hidden">
        <div className="relative z-10 space-y-2 max-w-3xl">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-black uppercase tracking-wider bg-white/20 text-blue-200 border border-white/30">
            <BookOpen className="w-3.5 h-3.5" />
            Kho Học Liệu &amp; Tri Thức Số
          </span>
          <h2 className="text-lg sm:text-xl font-black text-white">Thư Viện Giáo Trình</h2>
          <p className="text-xs text-white/90 leading-relaxed">
            Kho lưu trữ các giáo trình chuẩn đã được bóc tách nội dung và cấu trúc mục lục sẵn. Quý Thầy/Cô chỉ cần bấm <strong className="text-amber-300">&quot;Dùng Sinh Đề Ngay&quot;</strong> để tạo câu hỏi thi Bloom tức thì mà không cần tự tải lên lại.
          </p>
        </div>
      </div>

      <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
            <input
              data-testid="textbook-library-search-input"
              type="text"
              value={librarySearchQuery}
              onChange={(e) => setLibrarySearchQuery(e.target.value)}
              placeholder="Tìm giáo trình theo tên môn học, tác giả, ngành, khoa, trường..."
              className="w-full py-2 pl-10 pr-4 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-blue-600 text-slate-800 placeholder-slate-400"
            />
          </div>
          <div className="text-xs text-slate-600 font-semibold shrink-0">
            Có <strong className="text-blue-700">{visibleBooks.length}</strong> giáo trình trong Thư viện
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs pt-2 border-t border-slate-100">
          <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600">
            <Filter className="w-3.5 h-3.5 text-blue-600" /> Lọc theo ngành / khoa / trường:
          </span>
          <select
            data-testid="textbook-library-major-filter"
            value={majorFilter}
            onChange={(e) => setMajorFilter(e.target.value)}
            className="py-1.5 px-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 outline-none focus:border-blue-600"
          >
            <option value="all">Tất cả Ngành ({distinctMajors.length})</option>
            {distinctMajors.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
          <select
            data-testid="textbook-library-faculty-filter"
            value={facultyFilter}
            onChange={(e) => setFacultyFilter(e.target.value)}
            className="py-1.5 px-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 outline-none focus:border-blue-600"
          >
            <option value="all">Tất cả Khoa ({distinctFaculties.length})</option>
            {distinctFaculties.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </select>
          <select
            data-testid="textbook-library-university-filter"
            value={universityFilter}
            onChange={(e) => setUniversityFilter(e.target.value)}
            className="py-1.5 px-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 outline-none focus:border-blue-600"
          >
            <option value="all">Tất cả Trường ({distinctUniversities.length})</option>
            {distinctUniversities.map((u) => (
              <option key={u} value={u}>{u}</option>
            ))}
            {otherUniversityCount > 0 && <option value="__other__">Khác ({otherUniversityCount})</option>}
          </select>
          {(majorFilter !== 'all' || facultyFilter !== 'all' || universityFilter !== 'all') && (
            <button
              type="button"
              data-testid="textbook-library-clear-filter-btn"
              onClick={() => {
                setMajorFilter('all');
                setFacultyFilter('all');
                setUniversityFilter('all');
              }}
              className="py-1.5 px-3 rounded-xl text-xs font-semibold text-rose-600 hover:bg-rose-50 cursor-pointer"
            >
              Xóa lọc
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {visibleBooks.length === 0 ? (
          <div className="col-span-full bg-white rounded-2xl p-10 text-center border border-slate-200 text-slate-500 space-y-2">
            <BookOpen className="w-8 h-8 text-slate-400 mx-auto" />
            <p className="text-xs font-semibold">Chưa có giáo trình nào phù hợp với tìm kiếm trong Thư viện.</p>
            <p className="text-xs text-slate-500">Thầy/Cô có thể vào tab &quot;Giáo trình của tôi&quot; để chia sẻ tài liệu lên Thư viện!</p>
          </div>
        ) : (
          visibleBooks.map((book) => {
            const uni = normalizeValidUniversity(book.university);
            const allMeta = [book.major, book.faculty, uni].filter(Boolean) as string[];
            const visibleTags = [
              book.major ? { label: book.major, cls: 'bg-teal-50 text-[#008689] border-teal-200 font-bold' } : null,
              book.faculty ? { label: book.faculty, cls: 'bg-indigo-50 text-indigo-700 border-indigo-200' } : null,
              uni ? { label: uni, cls: 'bg-amber-50 text-amber-800 border-amber-200' } : null,
            ].filter(Boolean) as Array<{ label: string; cls: string }>;

            return (
              <div
                key={book.id}
                data-doc-id={book.id}
                data-testid={`textbook-library-card-${book.id}`}
                title={allMeta.length > 0 ? `${book.name} — ${allMeta.join(' · ')}` : book.name}
                className="bg-white rounded-2xl p-5 border border-slate-200 hover:border-blue-300 shadow-sm hover:shadow-md transition-all flex flex-col justify-between space-y-4"
              >
                <div className="space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-700 border border-blue-200 flex items-center justify-center shrink-0">
                      <BookOpen className="w-5 h-5" />
                    </div>
                    <div className="flex flex-wrap items-center justify-end gap-1">
                      {book.status === 'ready' && (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                          Sẵn sàng sinh đề
                        </span>
                      )}
                      <WorkerStatusBadge
                        workerStatus={book.workerStatus}
                        workerProgress={book.workerProgress}
                        workerCompletedAt={book.workerCompletedAt}
                        compact
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h4 className="font-extrabold text-slate-900 text-sm leading-snug line-clamp-2" title={book.name}>
                        {book.name}
                      </h4>
                      {onOpenLineage && (
                        <button
                          type="button"
                          data-testid={`textbook-library-lineage-btn-${book.id}`}
                          data-doc-id={book.id}
                          onClick={() => onOpenLineage(book)}
                          className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200 hover:bg-teal-100 cursor-pointer"
                          title="Xem các phiên bản Đời sách"
                        >
                          <GitBranch className="w-3 h-3" />
                          <span>v{book.versionNumber || 1}{(book.versionCount || 1) > 1 ? ` · ${book.versionCount}` : ''}</span>
                        </button>
                      )}
                    </div>
                    <p className="text-[11px] text-blue-700 font-semibold mt-1 flex items-center gap-1">
                      <Building2 className="w-3.5 h-3.5 shrink-0" />
                      <span className="truncate">Đóng góp bởi: {book.authorName || 'Bộ môn Chuyên ngành'}</span>
                    </p>
                    {visibleTags.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 mt-2" title={allMeta.join(' · ')}>
                        {visibleTags.map((tag, i) => (
                          <span key={`${tag.label}-${i}`} className={`px-2 py-0.5 rounded-md text-[10px] font-semibold truncate max-w-full border ${tag.cls}`}>
                            {tag.label}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-100 text-[11px] text-slate-500 font-mono">
                    <div>Quy mô: <strong className="text-slate-800">{book.totalPages} trang</strong></div>
                    <div>Chương mục: <strong className="text-slate-800">{book.chaptersCount} mục</strong></div>
                    <div>Dung lượng: <strong className="text-slate-800">{book.size}</strong></div>
                    <div>Đồng bộ: <strong className="text-slate-800">{book.uploadedAt.slice(0, 10)}</strong></div>
                  </div>
                </div>

                <div className="pt-2.5 border-t border-slate-100 flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid={`textbook-library-inspect-btn-${book.id}`}
                    data-doc-id={book.id}
                    onClick={() => void handleInspectChunks(book)}
                    className="w-8 h-8 rounded-lg border border-slate-200 text-slate-600 hover:text-slate-900 hover:bg-slate-50 transition-colors cursor-pointer inline-flex items-center justify-center shrink-0"
                    title="Xem trích đoạn đã bóc tách"
                  >
                    <Eye className="w-4 h-4" />
                  </button>

                  <button
                    type="button"
                    data-testid={`textbook-library-view-original-btn-${book.id}`}
                    data-doc-id={book.id}
                    onClick={() => handleViewOriginalDocument(book)}
                    className="w-8 h-8 rounded-lg border border-teal-200 bg-teal-50/70 text-[#008689] hover:bg-teal-100 transition-colors cursor-pointer inline-flex items-center justify-center shrink-0"
                    title="Xem file giáo trình gốc (PDF/Word)"
                  >
                    <FileText className="w-4 h-4" />
                  </button>

                  {onShareBook && (
                    <button
                      type="button"
                      data-testid={`textbook-library-share-btn-${book.id}`}
                      data-doc-id={book.id}
                      onClick={() => onShareBook(book)}
                      className="w-8 h-8 rounded-lg border border-slate-200 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 hover:border-indigo-200 transition-colors cursor-pointer inline-flex items-center justify-center shrink-0"
                      title="Chia sẻ qua Q-Group, Diễn đàn hoặc Email"
                    >
                      <Share2 className="w-4 h-4" />
                    </button>
                  )}

                  {onReportBook && (
                    <button
                      type="button"
                      data-testid={`textbook-library-report-btn-${book.id}`}
                      data-doc-id={book.id}
                      onClick={() => onReportBook(book)}
                      className="w-8 h-8 rounded-lg border border-slate-200 text-slate-500 hover:text-rose-600 hover:bg-rose-50 hover:border-rose-200 transition-colors cursor-pointer inline-flex items-center justify-center shrink-0"
                      title="Báo cáo giáo trình bị lỗi font/công thức hoặc vi phạm tới Admin"
                    >
                      <AlertCircle className="w-4 h-4" />
                    </button>
                  )}

                  <button
                    type="button"
                    data-testid={`textbook-library-use-btn-${book.id}`}
                    data-doc-id={book.id}
                    onClick={() => handleUseBook(book)}
                    className="ml-auto px-3 py-1.5 rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white text-[11px] font-bold shadow-sm transition-colors cursor-pointer inline-flex items-center justify-center gap-1.5 whitespace-nowrap"
                    title="Dùng giáo trình này để sinh đề thi AI"
                  >
                    <Zap className="w-3.5 h-3.5 text-amber-200 fill-amber-200 shrink-0" />
                    <span>Dùng Sinh Đề Ngay</span>
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

export default LibraryTextbooksTab;
