import React from 'react';
import {
  BookOpen,
  Download,
  Edit3,
  Eye,
  FileText,
  Globe,
  Lock,
  Sparkles,
  Trash2,
  Wrench,
  Loader2,
  Cpu,
  AlertCircle,
  Clock,
  X,
} from 'lucide-react';
import { TextbookFile } from '../../../types';
import { resolveApiUrl } from '../../../services/apiClient';
import { formatVietnameseDateTime } from '../../../utils/dateUtils';
import { WorkerStatusBadge } from '../../textbook/WorkerStatusBadge';
import { isEligibleForBatchReprocess } from '../../../utils/adminLibraryFilters';
import { normalizeValidUniversity } from '../../textbook/universityUtils';
import type { BatchReprocessStatus } from './useAdminLibraryData';

interface AdminLibraryTableProps {
  pagedDocs: TextbookFile[];
  selectedIds: string[];
  allPagedSelected: boolean;
  selectablePagedIds: string[];
  batchStatus: BatchReprocessStatus | null;
  analyzingId: string | null;
  reprocessingDocId: string | null;
  deletingId: string | null;
  onToggleSelectAllOnPage: () => void;
  onToggleSelectRow: (docId: string) => void;
  onOpenPreview: (doc: TextbookFile) => void;
  onViewOriginalDocument: (doc: TextbookFile) => void;
  onAnalyzeMetadata: (doc: TextbookFile) => void;
  onReprocessSingleDoc: (doc: TextbookFile) => void;
  onOpenEdit: (doc: TextbookFile) => void;
  onRequestDelete: (doc: TextbookFile) => void;
}

export const AdminLibraryTable: React.FC<AdminLibraryTableProps> = ({
  pagedDocs,
  selectedIds,
  allPagedSelected,
  selectablePagedIds,
  batchStatus,
  analyzingId,
  reprocessingDocId,
  deletingId,
  onToggleSelectAllOnPage,
  onToggleSelectRow,
  onOpenPreview,
  onViewOriginalDocument,
  onAnalyzeMetadata,
  onReprocessSingleDoc,
  onOpenEdit,
  onRequestDelete,
}) => (
  <div className="overflow-x-auto">
    <table className="w-full text-left text-xs text-slate-700">
      <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
        <tr>
          <th className="py-3 pl-4 pr-2 w-9">
            <input
              type="checkbox"
              data-testid="admin-library-select-all-checkbox"
              checked={allPagedSelected}
              disabled={selectablePagedIds.length === 0}
              onChange={onToggleSelectAllOnPage}
              title="Chọn hoặc bỏ chọn tất cả giáo trình hợp lệ trên trang này"
              className="w-3.5 h-3.5 rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer"
            />
          </th>
          <th className="py-3 px-4">Giáo trình</th>
          <th className="py-3 px-4">Tác giả</th>
          <th className="py-3 px-4">Quy mô</th>
          <th className="py-3 px-4">Phạm vi &amp; RAG</th>
          <th className="py-3 px-4">Ngày tải lên</th>
          <th className="py-3 pl-4 pr-5 text-right whitespace-nowrap">Thao tác</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100/90">
        {pagedDocs.length === 0 ? (
          <tr>
            <td colSpan={7} className="py-12 text-center text-slate-400 text-xs">
              <FileText className="w-7 h-7 mx-auto text-slate-300 mb-2" />
              Không tìm thấy giáo trình nào phù hợp.
            </td>
          </tr>
        ) : (
          pagedDocs.map((doc) => {
            const isQuarantinedOrBlocked = !isEligibleForBatchReprocess(doc) && (doc.status === 'quarantined' || doc.status === 'rejected_final');
            const batchQueueItem = batchStatus?.items?.find((it) => it.id === doc.id);
            const isBatchTarget = Boolean(
              batchStatus?.running && (batchStatus.currentDocId === doc.id || batchQueueItem?.status === 'running')
            );
            const isQueuedInBatch = Boolean(batchStatus?.running && batchQueueItem?.status === 'pending');
            const activeProgress = isBatchTarget
              ? Math.max(5, batchQueueItem?.progress ?? batchStatus?.currentDocProgress ?? 15)
              : Math.max(5, doc.progress || 15);
            const isExtracting = doc.status === 'extracting' || doc.status === 'uploading';
            const isEmbedding = doc.status === 'embedding';

            return (
              <tr key={doc.id} data-doc-id={doc.id} className="hover:bg-slate-50/70 transition-colors">
                <td className="py-3 pl-4 pr-2 align-middle">
                  <input
                    type="checkbox"
                    data-testid={`admin-library-row-select-checkbox-${doc.id}`}
                    checked={selectedIds.includes(doc.id)}
                    disabled={isQuarantinedOrBlocked}
                    onChange={() => onToggleSelectRow(doc.id)}
                    title={isQuarantinedOrBlocked ? 'Tài liệu đang cách ly hoặc bị từ chối vĩnh viễn' : `Chọn "${doc.name}" để xử lý lại hàng loạt`}
                    className="w-3.5 h-3.5 rounded border-slate-300 text-[#008689] focus:ring-[#008689] cursor-pointer disabled:opacity-40"
                  />
                </td>
                <td className="py-3 px-4">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
                      <BookOpen className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 truncate max-w-xs" title={doc.name}>{doc.name}</div>
                      <div className="flex flex-wrap items-center gap-1 mt-1">
                        <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 text-[10px] font-bold font-mono">
                          v{doc.versionNumber || 1}{(doc.versionCount || 1) > 1 ? ` · ${doc.versionCount} bản` : ''}
                        </span>
                        {doc.major && (
                          <span className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] border border-teal-200/80 text-[10px] font-semibold">{doc.major}</span>
                        )}
                        {doc.faculty && (
                          <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200/80 text-[10px] font-semibold">{doc.faculty}</span>
                        )}
                        {normalizeValidUniversity(doc.university) && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200/80 text-[10px] font-semibold truncate max-w-[200px]" title={normalizeValidUniversity(doc.university)}>
                            {normalizeValidUniversity(doc.university)}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-400 font-mono truncate mt-0.5">{doc.id}</div>
                    </div>
                  </div>
                </td>

                <td className="py-3 px-4">
                  <div className="font-medium text-slate-800">{doc.authorName || 'Chưa cập nhật'}</div>
                  <div className="text-[10px] text-slate-400 font-mono">{doc.userId || '—'}</div>
                </td>

                <td className="py-3 px-4">
                  <div className="font-medium text-slate-800">{doc.totalPages || 0} trang</div>
                  <div className="text-[11px] text-slate-400">{doc.size || 'N/A'}</div>
                </td>

                <td className="py-3 px-4 min-w-[165px]">
                  {isQueuedInBatch ? (
                    <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-slate-100 text-slate-600 text-[10px] font-semibold">
                      <Clock className="w-3 h-3 shrink-0" /><span>Đang xếp hàng RAG...</span>
                    </div>
                  ) : isBatchTarget || isExtracting || isEmbedding ? (
                    <div className="space-y-1">
                      <div className="flex items-center justify-between text-[10px]">
                        <span className={`font-bold flex items-center gap-1 ${isEmbedding ? 'text-[#008689]' : 'text-amber-700'}`}>
                          {isEmbedding ? <Cpu className="w-3 h-3 animate-spin" /> : <Clock className="w-3 h-3 animate-spin" />}
                          {isEmbedding ? 'Đang vector RAG...' : 'Đang bóc tách/OCR...'}
                        </span>
                        <span className="font-mono font-bold text-slate-800">{activeProgress}%</span>
                      </div>
                      <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                        <div
                          className={`h-1.5 rounded-full transition-all duration-300 ${isEmbedding ? 'bg-gradient-to-r from-teal-500 to-cyan-500' : 'bg-amber-500'}`}
                          style={{ width: `${Math.min(100, activeProgress)}%` }}
                        />
                      </div>
                    </div>
                  ) : doc.status === 'screening' ? (
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-bold text-sky-700"><Loader2 className="w-3.5 h-3.5 animate-spin text-sky-600 shrink-0" /><span>Đang tiền kiểm an toàn...</span></div>
                  ) : doc.status === 'awaiting_ocr_confirm' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700"><Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" /><span>Chờ xác nhận OCR</span></div>
                  ) : doc.status === 'cancelled' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-slate-600"><X className="w-3.5 h-3.5 text-slate-500 shrink-0" /><span>Đã hủy xử lý</span></div>
                  ) : doc.status === 'quarantined' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700"><AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" /><span>Đang cách ly kiểm duyệt</span></div>
                  ) : doc.status === 'appealing' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-indigo-700"><Clock className="w-3.5 h-3.5 text-indigo-600 shrink-0" /><span>Đang khiếu nại</span></div>
                  ) : doc.status === 'rejected_final' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700"><AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" /><span>Từ chối vĩnh viễn</span></div>
                  ) : doc.status === 'error' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-rose-700" title={doc.errorMessage || 'Quá trình bóc tách / RAG gặp sự cố'}>
                      <AlertCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" /><span>Lỗi xử lý RAG</span>
                    </div>
                  ) : doc.status === 'awaiting_lineage_confirm' ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700"><AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" /><span>Chờ xác nhận trùng lặp</span></div>
                  ) : (doc.totalPages || 0) === 0 ? (
                    <div className="inline-flex items-center gap-1 text-[11px] font-bold text-amber-700"><AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" /><span>0 trang • Chưa có RAG</span></div>
                  ) : (
                    <div className="space-y-1">
                      <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700"><span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />RAG sẵn sàng</div>
                      <div><WorkerStatusBadge workerStatus={doc.workerStatus} workerProgress={doc.workerProgress} workerCompletedAt={doc.workerCompletedAt} compact /></div>
                    </div>
                  )}
                  <div className="mt-0.5">
                    {doc.isShared ? (
                      <span className="inline-flex items-center gap-1 text-[10px] text-teal-700 font-medium"><Globe className="w-3 h-3 text-[#008689]" />Dùng chung</span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[10px] text-slate-400 font-medium"><Lock className="w-3 h-3" />Riêng tư</span>
                    )}
                  </div>
                </td>

                <td className="py-3 px-4 text-slate-500 font-mono text-[11px] whitespace-nowrap">
                  {formatVietnameseDateTime(doc.uploadedAt)}
                </td>

                <td className="py-3 pl-4 pr-5 text-right">
                  <div className="inline-flex items-center justify-end gap-0.5">
                    <button
                      type="button"
                      data-testid={`admin-library-preview-${doc.id}-btn`}
                      onClick={() => onOpenPreview(doc)}
                      title="Đọc văn bản & kiểm tra Chunks RAG"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                    ><Eye className="w-4 h-4" /></button>

                    <button
                      type="button"
                      data-testid={`admin-library-original-${doc.id}-btn`}
                      onClick={() => onViewOriginalDocument(doc)}
                      title="Xem trực tiếp giáo trình gốc (PDF / Word)"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-cyan-700 hover:bg-cyan-50 transition-colors cursor-pointer"
                    ><FileText className="w-3.5 h-3.5" /></button>

                    <button
                      type="button"
                      data-testid={`admin-library-analyze-${doc.id}-btn`}
                      onClick={() => onAnalyzeMetadata(doc)}
                      disabled={analyzingId === doc.id}
                      title="AI đọc giáo trình để đánh dấu Ngành, Khoa, Trường, Tác giả"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-amber-600 hover:bg-amber-50 transition-colors disabled:opacity-40 cursor-pointer"
                    ><Sparkles className={`w-3.5 h-3.5 ${analyzingId === doc.id ? 'animate-spin text-amber-600' : ''}`} /></button>

                    {!isQuarantinedOrBlocked && (
                      <button
                        type="button"
                        data-testid={`admin-library-row-unified-reprocess-btn-${doc.id}`}
                        onClick={() => onReprocessSingleDoc(doc)}
                        disabled={reprocessingDocId === doc.id || doc.status === 'extracting' || doc.status === 'embedding' || doc.status === 'screening'}
                        title={batchStatus?.running ? 'Xử lý lại & RAG ngay cho cuốn này (ưu tiên chạy trước hàng loạt)' : 'Xử lý lại text/font & Đồng bộ lại RAG (ảnh/công thức scan sẽ tự xếp hàng Worker)'}
                        className="px-2 h-8 rounded-lg inline-flex items-center gap-1 text-[11px] font-semibold text-amber-700 hover:bg-amber-50 border border-amber-200/70 transition-colors disabled:opacity-40 cursor-pointer whitespace-nowrap"
                      >
                        <Wrench className={`w-3.5 h-3.5 shrink-0 ${reprocessingDocId === doc.id || doc.status === 'extracting' || doc.status === 'embedding' ? 'animate-spin text-amber-600' : ''}`} />
                        <span>Xử lý lại &amp; RAG</span>
                      </button>
                    )}

                    <button
                      type="button"
                      data-testid={`admin-library-edit-${doc.id}-btn`}
                      onClick={() => onOpenEdit(doc)}
                      title="Chỉnh sửa tên giáo trình, tác giả, ngành, khoa, trường"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors cursor-pointer"
                    ><Edit3 className="w-3.5 h-3.5" /></button>

                    <a
                      data-testid={`admin-library-download-${doc.id}-link`}
                      href={resolveApiUrl(`/api/v1/documents/${doc.id}/download`)}
                      download
                      title="Tải tệp gốc về máy"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 transition-colors"
                    ><Download className="w-3.5 h-3.5" /></a>

                    <button
                      type="button"
                      data-testid={`admin-library-delete-${doc.id}-btn`}
                      onClick={() => onRequestDelete(doc)}
                      disabled={deletingId === doc.id}
                      title="Xóa vĩnh viễn khỏi CSDL & chỉ mục vector RAG"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40 cursor-pointer"
                    ><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                </td>
              </tr>
            );
          })
        )}
      </tbody>
    </table>
  </div>
);
