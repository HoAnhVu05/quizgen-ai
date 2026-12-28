import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  RefreshCw,
  ArrowLeft,
  Wrench,
  Loader2,
  ShieldCheck,
  AlertCircle,
  Sliders,
} from 'lucide-react';
import { TextbookFile } from '../../types';
import apiClient from '../../services/apiClient';
import { InspectChunksModal } from '../textbook/InspectChunksModal';
import { DocumentPreviewModal } from '../DocumentPreviewModal';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import {
  countOcrFilterBuckets,
  isEligibleForBatchReprocess,
  matchesOcrPipelineFilter,
  OcrPipelineFilter,
} from '../../utils/adminLibraryFilters';
import { normalizeValidUniversity } from '../textbook/universityUtils';
import { DonutChartCard, LollipopChartCard } from './AdminMiniCharts';
import { AdminModerationPanel } from './AdminModerationPanel';
import { AdminQuarantineTab } from './AdminQuarantineTab';
import { AdminUploadPolicyPanel } from './AdminUploadPolicyPanel';
import { AdminPaginationBar } from './AdminPaginationBar';
import { useAdminLibraryData } from './library/useAdminLibraryData';
import { AdminLibraryBatchBanner } from './library/AdminLibraryBatchBanner';
import { AdminLibraryTable } from './library/AdminLibraryTable';
import { AdminLibraryFilterBar } from './library/AdminLibraryFilterBar';
import { AdminLibraryDeleteModal, AdminLibraryEditModal } from './library/AdminLibraryModals';

export interface AdminLibraryTabProps {
  isLoading?: boolean;
  actorEmail?: string;
  subViewOverride?: 'library' | 'moderation' | 'quarantine' | 'policy';
  onSubViewChange?: (view: 'library' | 'moderation' | 'quarantine' | 'policy') => void;
  hideViewTabs?: boolean;
  onBackToExams?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onQuarantinePendingCountChange?: (count: number) => void;
  onOpenPaymentsPlans?: () => void;
}

export const AdminLibraryTab: React.FC<AdminLibraryTabProps> = ({
  actorEmail,
  subViewOverride,
  onSubViewChange,
  hideViewTabs = false,
  onBackToExams,
  onShowToast,
  onQuarantinePendingCountChange,
  onOpenPaymentsPlans,
}) => {
  const [internalSubView, setInternalSubView] = useState<'library' | 'moderation' | 'quarantine' | 'policy'>(subViewOverride || 'library');
  const subView = subViewOverride || internalSubView;
  const setSubView = (next: 'library' | 'moderation' | 'quarantine' | 'policy') => {
    setInternalSubView(next);
    onSubViewChange?.(next);
  };

  const lib = useAdminLibraryData(onShowToast);
  const [search, setSearch] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'shared' | 'private'>('all');
  const [majorFilter, setMajorFilter] = useState<string>('all');
  const [universityFilter, setUniversityFilter] = useState<string>('all');
  const [facultyFilter, setFacultyFilter] = useState<string>('all');
  const [ocrFilter, setOcrFilter] = useState<OcrPipelineFilter>('all');
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  useEffect(() => {
    setCurrentPage(1);
  }, [search, scopeFilter, majorFilter, universityFilter, facultyFilter, ocrFilter]);

  // Edit / Delete state
  const [editingDoc, setEditingDoc] = useState<TextbookFile | null>(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState<TextbookFile | null>(null);
  const [editName, setEditName] = useState('');
  const [editAuthor, setEditAuthor] = useState('');
  const [editSubject, setEditSubject] = useState('');
  const [editMajor, setEditMajor] = useState('');
  const [editFaculty, setEditFaculty] = useState('');
  const [editUniversity, setEditUniversity] = useState('');
  const [editIsShared, setEditIsShared] = useState(false);
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [analyzingId, setAnalyzingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleOpenEdit = (doc: TextbookFile) => {
    setEditingDoc(doc);
    setEditName(doc.name);
    setEditAuthor(doc.authorName || 'Giảng viên UTH');
    setEditSubject(doc.subject || '');
    setEditMajor(doc.major || '');
    setEditFaculty(doc.faculty || '');
    setEditUniversity(doc.university || '');
    setEditIsShared(Boolean(doc.isShared));
  };

  const handleAnalyzeMetadata = async (doc: TextbookFile) => {
    setAnalyzingId(doc.id);
    try {
      const res = await apiClient.post<any>(`/documents/${doc.id}/analyze-metadata`, {});
      const updated = res?.document;
      if (updated) {
        lib.setDocuments((prev) =>
          prev.map((d) =>
            d.id === doc.id
              ? {
                  ...d,
                  authorName: updated.authorName || d.authorName,
                  subject: updated.subject || '',
                  major: updated.major || '',
                  faculty: updated.faculty || '',
                  university: updated.university || '',
                  academicLevel: updated.academicLevel || '',
                }
              : d
          )
        );
      }
      onShowToast?.('success', 'AI đã phân loại giáo trình', `Đã gắn nhãn Ngành/Khoa/Trường cho "${doc.name}".`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi AI phân loại', err?.message || 'Không thể phân tích giáo trình.');
    } finally {
      setAnalyzingId(null);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDoc) return;
    setIsSavingEdit(true);
    try {
      await apiClient.patch(`/documents/${editingDoc.id}`, {
        name: editName.trim(),
        author_name: editAuthor.trim(),
        subject: editSubject.trim(),
        major: editMajor.trim(),
        faculty: editFaculty.trim(),
        university: editUniversity.trim(),
        is_shared: editIsShared,
        sharing_scope: editIsShared ? 'department' : 'private',
      });
      lib.setDocuments((prev) =>
        prev.map((d) =>
          d.id === editingDoc.id
            ? {
                ...d,
                name: editName.trim(),
                authorName: editAuthor.trim(),
                subject: editSubject.trim(),
                major: editMajor.trim(),
                faculty: editFaculty.trim(),
                university: editUniversity.trim(),
                isShared: editIsShared,
                sharingScope: editIsShared ? 'department' : 'private',
              }
            : d
        )
      );
      setEditingDoc(null);
      onShowToast?.('success', 'Đã cập nhật giáo trình', `Đã lưu thay đổi cho "${editName.trim()}".`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật giáo trình', err?.message || 'Không thể lưu thông tin.');
    } finally {
      setIsSavingEdit(false);
    }
  };

  const handleDelete = async (doc: TextbookFile) => {
    setDeletingId(doc.id);
    try {
      await apiClient.delete(`/documents/${doc.id}`);
      lib.setSelectedIds((prev) => prev.filter((id) => id !== doc.id));
      setConfirmDeleteDoc(null);
      await lib.fetchAllDocs();
      onShowToast?.('success', 'Đã xóa giáo trình', `Đã xóa "${doc.name}" cùng dữ liệu RAG liên quan.`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi khi xóa tài liệu', err?.message || 'Máy chủ không thể xóa giáo trình này.');
    } finally {
      setDeletingId(null);
    }
  };

  const distinctMajors = Array.from(new Set(lib.documents.map((d) => (d.major || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
  const distinctFaculties = Array.from(new Set(lib.documents.map((d) => (d.faculty || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
  const distinctUniversities = Array.from(new Set(lib.documents.map((d) => normalizeValidUniversity(d.university)).filter(Boolean))).sort((a, b) => a.localeCompare(b));
  const otherUniversityCount = lib.documents.filter((d) => !normalizeValidUniversity(d.university)).length;

  const filteredDocs = lib.documents.filter((d) => {
    const q = search.trim().toLowerCase();
    const validUni = normalizeValidUniversity(d.university);
    const matchSearch =
      !q || (d.name || '').toLowerCase().includes(q) || (d.authorName || '').toLowerCase().includes(q) ||
      (d.userId || '').toLowerCase().includes(q) || (d.subject || '').toLowerCase().includes(q) ||
      (d.major || '').toLowerCase().includes(q) || (d.faculty || '').toLowerCase().includes(q) ||
      validUni.toLowerCase().includes(q) || (d.academicLevel || '').toLowerCase().includes(q);
    const matchScope = scopeFilter === 'all' ? true : scopeFilter === 'shared' ? Boolean(d.isShared) : !Boolean(d.isShared);
    const matchMajor = majorFilter === 'all' || (d.major || '').trim() === majorFilter;
    const matchFaculty = facultyFilter === 'all' || (d.faculty || '').trim() === facultyFilter;
    const matchUniversity = universityFilter === 'all' || (universityFilter === '__other__' ? !validUni : validUni === universityFilter);
    return matchSearch && matchScope && matchMajor && matchFaculty && matchUniversity && matchesOcrPipelineFilter(d, ocrFilter);
  });

  const ocrBuckets = countOcrFilterBuckets(lib.documents);
  const totalShared = lib.documents.filter((d) => d.isShared).length;
  const totalPrivate = lib.documents.length - totalShared;
  const safePage = Math.min(currentPage, Math.max(1, Math.ceil(filteredDocs.length / pageSize)));
  const pagedDocs = filteredDocs.slice((safePage - 1) * pageSize, safePage * pageSize);
  const selectablePagedIds = pagedDocs.filter(isEligibleForBatchReprocess).map((d) => d.id);
  const allPagedSelected = selectablePagedIds.length > 0 && selectablePagedIds.every((id) => lib.selectedIds.includes(id));
  const selectableFilteredIds = filteredDocs.filter(isEligibleForBatchReprocess).map((d) => d.id);
  const allFilteredSelected = selectableFilteredIds.length > 0 && selectableFilteredIds.every((id) => lib.selectedIds.includes(id));

  const toggleIdGroup = (targetIds: string[], allSelected: boolean) => {
    if (allSelected) {
      const targetSet = new Set(targetIds);
      lib.setSelectedIds((prev) => prev.filter((id) => !targetSet.has(id)));
      return;
    }
    lib.setSelectedIds((prev) => Array.from(new Set([...prev, ...targetIds])));
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <BookOpen className="w-[18px] h-[18px]" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">Thư viện giáo trình &amp; RAG</h3>
              <span className="text-xs font-semibold text-slate-400">• {lib.documents.length} tài liệu</span>
            </div>
            <p className="text-[11px] text-slate-500">Quản lý tài liệu học thuật, phạm vi chia sẻ và dữ liệu vector hóa RAG</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
          {!hideViewTabs && (
            <div className="inline-flex bg-slate-100/90 p-0.5 rounded-xl border border-slate-200/70">
              <button type="button" data-testid="admin-library-view-list-btn" onClick={() => setSubView('library')} className={`px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${subView === 'library' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}>Kho giáo trình &amp; RAG</button>
              <button type="button" data-testid="admin-library-view-moderation-btn" onClick={() => setSubView('moderation')} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${subView === 'moderation' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}><ShieldCheck className="w-3.5 h-3.5" /><span>Duyệt chia sẻ chung</span></button>
              <button type="button" data-testid="admin-library-view-quarantine-btn" onClick={() => setSubView('quarantine')} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${subView === 'quarantine' ? 'bg-white text-rose-700 shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}><AlertCircle className="w-3.5 h-3.5" /><span>Kiểm duyệt Rác &amp; Khiếu nại</span></button>
              <button type="button" data-testid="admin-library-view-policy-btn" onClick={() => setSubView('policy')} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${subView === 'policy' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-500 hover:text-slate-800'}`}><Sliders className="w-3.5 h-3.5" /><span>Chính sách Upload &amp; Bảo vệ</span></button>
            </div>
          )}

          <div className="inline-flex items-center gap-1.5 bg-amber-50/70 p-1 rounded-xl border border-amber-200/90">
            <button
              type="button"
              data-testid="admin-library-unified-reprocess-btn"
              disabled={lib.isStartingBatch || Boolean(lib.batchStatus?.running)}
              onClick={() => void lib.handleStartBatchReprocess()}
              title="Server sửa text/font & lập chỉ mục RAG; tài liệu scan hoặc ảnh/công thức phức tạp tự động xếp hàng sang Worker GPU/CPU"
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition-colors shadow-sm cursor-pointer disabled:opacity-60"
            >
              {lib.isStartingBatch || lib.batchStatus?.running ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Wrench className="w-3.5 h-3.5" />}
              <span>{lib.batchStatus?.running ? `Đang xử lý (${lib.batchStatus.overallPercent}%)` : lib.selectedIds.length > 0 ? `Xử lý lại & Đồng bộ RAG (${lib.selectedIds.length} đã chọn)` : 'Xử lý lại & Đồng bộ RAG (Tất cả)'}</span>
            </button>
            {lib.selectedIds.length > 0 && !lib.batchStatus?.running && (
              <button type="button" data-testid="admin-library-clear-selection-btn" onClick={() => lib.setSelectedIds([])} title="Bỏ chọn tất cả giáo trình đang đánh dấu" className="px-2 py-1 rounded-lg bg-white hover:bg-slate-100 border border-amber-200 text-[11px] font-bold text-slate-600 cursor-pointer">Bỏ chọn</button>
            )}
          </div>

          {!hideViewTabs && onBackToExams && (
            <button type="button" data-testid="admin-library-back-exams-btn" onClick={onBackToExams} title="Quay lại quản lý đề thi" className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs rounded-xl border border-slate-200/90 transition-colors shadow-sm cursor-pointer"><ArrowLeft className="w-3.5 h-3.5" /><span>Về Đề thi</span></button>
          )}
          <button type="button" data-testid="admin-library-refresh-btn" onClick={() => void lib.fetchAllDocs()} disabled={lib.loading} title="Làm mới danh sách giáo trình" className="w-9 h-9 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-500 hover:text-[#008689] inline-flex items-center justify-center transition-colors shadow-sm cursor-pointer">
            <RefreshCw className={`w-4 h-4 ${lib.loading ? 'animate-spin text-[#008689]' : ''}`} />
          </button>
        </div>
      </div>

      {lib.showBatchBanner && lib.batchStatus && lib.batchStatus.status !== 'idle' && (
        <AdminLibraryBatchBanner
          batchStatus={lib.batchStatus}
          isCancellingBatch={lib.isCancellingBatch}
          onCancel={() => void lib.handleCancelBatchReprocess()}
          onClose={() => lib.setShowBatchBanner(false)}
        />
      )}

      {subView === 'moderation' ? (
        <AdminModerationPanel actorEmail={actorEmail} onShowToast={onShowToast} />
      ) : subView === 'quarantine' ? (
        <AdminQuarantineTab onShowToast={onShowToast} onPendingCountChange={onQuarantinePendingCountChange} onApprovedReingest={() => void lib.fetchAllDocs()} />
      ) : subView === 'policy' ? (
        <AdminUploadPolicyPanel actorEmail={actorEmail} onShowToast={onShowToast} onOpenPaymentsPlans={onOpenPaymentsPlans} />
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-stretch">
            <DonutChartCard title="Phân Bổ Phạm Vi Lưu Trữ Giáo Trình" subtitle="Số liệu thực tế từ hệ thống PostgreSQL" centerLabel="Giáo trình" data={[{ label: 'Kho Dùng Chung (Public)', value: totalShared, color: '#10b981' }, { label: 'Kho Riêng Tư (Private)', value: totalPrivate, color: '#008689' }]} />
            <LollipopChartCard title="Quy Mô Trang Giáo Trình" subtitle="Tổng số trang đã phân tích của từng tài liệu" data={lib.documents.slice(0, 6).map((d, i) => ({ id: d.id, label: d.name, value: d.totalPages || 0, color: ['#008689', '#6366f1', '#f59e0b', '#10b981', '#ec4899', '#0ea5e9'][i % 6] }))} valueFormatter={(v) => `${v} trang`} />
          </div>

          <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-sm">
            <AdminLibraryFilterBar
              totalDocs={lib.documents.length} totalShared={totalShared} totalPrivate={totalPrivate}
              search={search} setSearch={setSearch} scopeFilter={scopeFilter} setScopeFilter={setScopeFilter}
              majorFilter={majorFilter} setMajorFilter={setMajorFilter} facultyFilter={facultyFilter} setFacultyFilter={setFacultyFilter}
              universityFilter={universityFilter} setUniversityFilter={setUniversityFilter} ocrFilter={ocrFilter} setOcrFilter={setOcrFilter}
              distinctMajors={distinctMajors} distinctFaculties={distinctFaculties} distinctUniversities={distinctUniversities}
              otherUniversityCount={otherUniversityCount} ocrBuckets={ocrBuckets}
              selectableFilteredCount={selectableFilteredIds.length} allFilteredSelected={allFilteredSelected}
              selectedCount={lib.selectedIds.length} onToggleSelectAllFiltered={() => toggleIdGroup(selectableFilteredIds, allFilteredSelected)}
            />

            <AdminLibraryTable
              pagedDocs={pagedDocs}
              selectedIds={lib.selectedIds}
              allPagedSelected={allPagedSelected}
              selectablePagedIds={selectablePagedIds}
              batchStatus={lib.batchStatus}
              analyzingId={analyzingId}
              reprocessingDocId={lib.reprocessingDocId}
              deletingId={deletingId}
              onToggleSelectAllOnPage={() => toggleIdGroup(selectablePagedIds, allPagedSelected)}
              onToggleSelectRow={(docId) => lib.setSelectedIds((prev) => (prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]))}
              onOpenPreview={(doc) => void lib.handleOpenPreview(doc)}
              onViewOriginalDocument={lib.handleViewOriginalDocument}
              onAnalyzeMetadata={(doc) => void handleAnalyzeMetadata(doc)}
              onReprocessSingleDoc={(doc) => void lib.handleReprocessSingleDoc(doc)}
              onOpenEdit={handleOpenEdit}
              onRequestDelete={setConfirmDeleteDoc}
            />
            <AdminPaginationBar totalItems={filteredDocs.length} currentPage={safePage} pageSize={pageSize} onPageChange={setCurrentPage} onPageSizeChange={setPageSize} itemLabel="giáo trình" testIdPrefix="admin-library" />
          </div>

          <AdminLibraryEditModal
            editingDoc={editingDoc} editName={editName} setEditName={setEditName}
            editAuthor={editAuthor} setEditAuthor={setEditAuthor} editMajor={editMajor} setEditMajor={setEditMajor}
            editFaculty={editFaculty} setEditFaculty={setEditFaculty} editUniversity={editUniversity} setEditUniversity={setEditUniversity}
            editSubject={editSubject} setEditSubject={setEditSubject} editIsShared={editIsShared} setEditIsShared={setEditIsShared}
            isSavingEdit={isSavingEdit} onClose={() => setEditingDoc(null)} onSubmit={(e) => void handleSaveEdit(e)}
          />

          <AdminLibraryDeleteModal
            confirmDeleteDoc={confirmDeleteDoc} deletingId={deletingId}
            onClose={() => setConfirmDeleteDoc(null)} onConfirm={(doc) => void handleDelete(doc)}
          />

          {lib.previewDoc && (
            <InspectChunksModal
              inspectingBook={lib.previewDoc} onClose={() => lib.setPreviewDoc(null)}
              isFetchingChunks={lib.isFetchingChunks} inspectingChunks={lib.inspectingChunks}
              inspectingChunkItems={lib.inspectingChunkItems} onViewOriginal={lib.handleViewOriginalDocument}
              isAdmin onReprocessFont={lib.handleReprocessSingleDoc}
              isReprocessingFont={lib.reprocessingDocId === lib.previewDoc.id || lib.previewDoc.status === 'extracting' || lib.previewDoc.status === 'embedding'}
              reprocessProgress={lib.reprocessProgress} onRefresh={() => void lib.handleOpenPreview(lib.previewDoc!)}
            />
          )}

          {lib.originalPreviewFile && (
            <DocumentPreviewModal
              isOpen={Boolean(lib.originalPreviewFile)}
              fileUrl={lib.originalPreviewFile.url}
              fileName={lib.originalPreviewFile.name}
              fileSize={lib.originalPreviewFile.size}
              fileType={lib.originalPreviewFile.type}
              onClose={() => lib.setOriginalPreviewFile(null)}
              onDownload={() => {
                if (lib.originalPreviewFile) {
                  void downloadFileSafely(lib.originalPreviewFile.name, lib.originalPreviewFile.url, onShowToast);
                }
              }}
            />
          )}
        </>
      )}
    </div>
  );
};
