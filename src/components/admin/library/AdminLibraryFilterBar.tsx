import React from 'react';
import { Filter, Search, X } from 'lucide-react';
import { OcrPipelineFilter } from '../../../utils/adminLibraryFilters';

interface AdminLibraryFilterBarProps {
  totalDocs: number;
  totalShared: number;
  totalPrivate: number;
  search: string;
  setSearch: (v: string) => void;
  scopeFilter: 'all' | 'shared' | 'private';
  setScopeFilter: (v: 'all' | 'shared' | 'private') => void;
  majorFilter: string;
  setMajorFilter: (v: string) => void;
  facultyFilter: string;
  setFacultyFilter: (v: string) => void;
  universityFilter: string;
  setUniversityFilter: (v: string) => void;
  ocrFilter: OcrPipelineFilter;
  setOcrFilter: (v: OcrPipelineFilter) => void;
  distinctMajors: string[];
  distinctFaculties: string[];
  distinctUniversities: string[];
  otherUniversityCount: number;
  ocrBuckets: { all: number; not_upgraded: number; upgraded: number; worker_active: number; rag_error: number };
  selectableFilteredCount: number;
  allFilteredSelected: boolean;
  selectedCount: number;
  onToggleSelectAllFiltered: () => void;
}

export const AdminLibraryFilterBar: React.FC<AdminLibraryFilterBarProps> = ({
  totalDocs, totalShared, totalPrivate, search, setSearch,
  scopeFilter, setScopeFilter, majorFilter, setMajorFilter,
  facultyFilter, setFacultyFilter, universityFilter, setUniversityFilter,
  ocrFilter, setOcrFilter, distinctMajors, distinctFaculties,
  distinctUniversities, otherUniversityCount, ocrBuckets,
  selectableFilteredCount, allFilteredSelected, selectedCount, onToggleSelectAllFiltered,
}) => (
  <>
    <div className="px-4 py-3 border-b border-slate-100 flex flex-col gap-3">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative w-full sm:w-80">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input type="text" data-testid="admin-library-search-input" placeholder="Tìm tên giáo trình, tác giả, ngành, khoa, trường..." value={search} onChange={(e) => setSearch(e.target.value)} className="w-full bg-slate-50/80 border border-slate-200/80 rounded-xl pl-9 pr-7 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-colors" />
          {search && (
            <button type="button" data-testid="admin-library-search-clear-btn" onClick={() => setSearch('')} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"><X className="w-3 h-3" /></button>
          )}
        </div>
        <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl self-start sm:self-auto">
          {[{ id: 'all', label: `Tất cả (${totalDocs})` }, { id: 'shared', label: `Dùng chung (${totalShared})` }, { id: 'private', label: `Riêng tư (${totalPrivate})` }].map((sc) => (
            <button key={sc.id} type="button" data-testid={`admin-library-scope-${sc.id}-btn`} onClick={() => setScopeFilter(sc.id as any)} className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap ${scopeFilter === sc.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>{sc.label}</button>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500"><Filter className="w-3 h-3 text-[#008689]" /> Lọc AI:</span>
        <select data-testid="admin-library-major-filter" value={majorFilter} onChange={(e) => setMajorFilter(e.target.value)} className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]">
          <option value="all">Tất cả Ngành ({distinctMajors.length})</option>
          {distinctMajors.map((m) => <option key={m} value={m}>{m}</option>)}
        </select>
        <select data-testid="admin-library-faculty-filter" value={facultyFilter} onChange={(e) => setFacultyFilter(e.target.value)} className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]">
          <option value="all">Tất cả Khoa ({distinctFaculties.length})</option>
          {distinctFaculties.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
        <select data-testid="admin-library-university-filter" value={universityFilter} onChange={(e) => setUniversityFilter(e.target.value)} className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200/80 text-[11px] font-semibold text-slate-700 outline-none focus:border-[#008689]">
          <option value="all">Tất cả Trường ({distinctUniversities.length})</option>
          {distinctUniversities.map((u) => <option key={u} value={u}>{u}</option>)}
          {otherUniversityCount > 0 && <option value="__other__">Khác ({otherUniversityCount})</option>}
        </select>
        <select data-testid="admin-library-ocr-filter" value={ocrFilter} onChange={(e) => setOcrFilter(e.target.value as OcrPipelineFilter)} className="px-2.5 py-1.5 rounded-xl bg-teal-50/70 border border-teal-200/80 text-[11px] font-semibold text-[#006d70] outline-none focus:border-[#008689]" title="Lọc nhanh các giáo trình chưa nâng cấp OCR/LaTeX hoặc đang lỗi RAG để chạy lại hàng loạt">
          <option value="all">Tất cả OCR &amp; RAG ({ocrBuckets.all})</option>
          <option value="not_upgraded">Chưa nâng cấp OCR/LaTeX ({ocrBuckets.not_upgraded})</option>
          <option value="upgraded">Đã nâng cấp OCR/LaTeX ({ocrBuckets.upgraded})</option>
          <option value="worker_active">Đang chờ / chạy Worker ({ocrBuckets.worker_active})</option>
          <option value="rag_error">Lỗi xử lý RAG / Worker ({ocrBuckets.rag_error})</option>
        </select>
        {(majorFilter !== 'all' || facultyFilter !== 'all' || universityFilter !== 'all' || ocrFilter !== 'all') && (
          <button type="button" data-testid="admin-library-clear-filters-btn" onClick={() => { setMajorFilter('all'); setFacultyFilter('all'); setUniversityFilter('all'); setOcrFilter('all'); }} className="px-2 py-1 rounded-lg text-[11px] font-semibold text-rose-600 hover:bg-rose-50 cursor-pointer">Xóa lọc</button>
        )}
      </div>
    </div>

    <div className="px-4 py-2 bg-slate-50/70 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
      <span>Luồng hợp nhất: Server tự động sửa text/font &amp; lập chỉ mục RAG; các phần ảnh/công thức scan phức tạp tự động xếp hàng sang Worker GPU/CPU.</span>
      <div className="flex flex-wrap items-center gap-2">
        {selectableFilteredCount > 0 && (
          <button type="button" data-testid="admin-library-select-filtered-btn" onClick={onToggleSelectAllFiltered} title="Chọn hoặc bỏ chọn toàn bộ giáo trình hợp lệ đang hiển thị theo bộ lọc hiện tại" className={`px-2.5 py-1 rounded-lg border text-[11px] font-bold transition-colors cursor-pointer ${allFilteredSelected ? 'bg-teal-50 border-teal-300 text-[#008689] hover:bg-teal-100' : 'bg-white border-slate-200 text-slate-700 hover:border-[#008689]/50 hover:text-[#008689]'}`}>
            {allFilteredSelected ? `Bỏ chọn đang lọc (${selectableFilteredCount})` : `Chọn tất cả đang lọc (${selectableFilteredCount})`}
          </button>
        )}
        {selectedCount > 0 && <span className="font-bold text-[#008689]">Đang chọn {selectedCount} giáo trình</span>}
      </div>
    </div>
  </>
);
