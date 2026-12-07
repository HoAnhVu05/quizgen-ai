import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Download,
  Edit3,
  Eye,
  FileText,
  Filter,
  Globe,
  Lock,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
  Check,
  ArrowLeft,
} from 'lucide-react';
import { TextbookFile } from '../../types';
import apiClient, { resolveApiUrl } from '../../services/apiClient';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { InspectChunksModal } from '../textbook/InspectChunksModal';
import { DonutChartCard, LollipopChartCard } from './AdminMiniCharts';

export interface AdminLibraryTabProps {
  isLoading?: boolean;
  onBackToExams?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminLibraryTab: React.FC<AdminLibraryTabProps> = ({
  isLoading,
  onBackToExams,
  onShowToast,
}) => {
  const [documents, setDocuments] = useState<TextbookFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState('');
  const [scopeFilter, setScopeFilter] = useState<'all' | 'shared' | 'private'>('all');

  // Preview & Chunks state
  const [previewDoc, setPreviewDoc] = useState<TextbookFile | null>(null);
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);

  const handleOpenPreview = async (doc: TextbookFile) => {
    setPreviewDoc(doc);
    setIsFetchingChunks(true);
    try {
      const res = await apiClient.get<any>(`/documents/${doc.id}/chunks`);
      const chunks = res?.chunks || res || [];
      setInspectingChunks(
        Array.isArray(chunks)
          ? chunks.map((c: any) => (typeof c === 'string' ? c : c.text || JSON.stringify(c)))
          : []
      );
    } catch {
      setInspectingChunks(['Chưa có trích đoạn văn bản cho tài liệu này hoặc đang xử lý.']);
    } finally {
      setIsFetchingChunks(false);
    }
  };

  // Edit Metadata state
  const [editingDoc, setEditingDoc] = useState<TextbookFile | null>(null);
  const [confirmDeleteDoc, setConfirmDeleteDoc] = useState<TextbookFile | null>(null);
  const [editName, setEditName] = useState('');
  const [editAuthor, setEditAuthor] = useState('');
  const [editIsShared, setEditIsShared] = useState(false);
  const [isSavingEdit, setIsSavingEdit] = useState(false);

  // Delete state
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const fetchAllDocs = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<TextbookFile[]>('/documents?scope=all');
      setDocuments(Array.isArray(res) ? res : []);
    } catch (e) {
      console.error('[AdminLibraryTab] Lỗi tải tài liệu:', e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchAllDocs();
  }, []);

  const handleOpenEdit = (doc: TextbookFile) => {
    setEditingDoc(doc);
    setEditName(doc.name);
    setEditAuthor(doc.authorName || 'Giảng viên UTH');
    setEditIsShared(Boolean(doc.isShared));
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingDoc) return;
    setIsSavingEdit(true);
    try {
      await apiClient.patch(`/documents/${editingDoc.id}`, {
        name: editName.trim(),
        author_name: editAuthor.trim(),
        is_shared: editIsShared,
        sharing_scope: editIsShared ? 'department' : 'private',
      });
      setDocuments((prev) =>
        prev.map((d) =>
          d.id === editingDoc.id
            ? {
                ...d,
                name: editName.trim(),
                authorName: editAuthor.trim(),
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
      const res = await apiClient.fetch(resolveApiUrl(`/api/v1/documents/${doc.id}`), { method: 'DELETE' });
      if (res.ok) {
        setDocuments((prev) => prev.filter((d) => d.id !== doc.id));
        setConfirmDeleteDoc(null);
        onShowToast?.('success', 'Đã xóa giáo trình', `Đã xóa "${doc.name}" cùng dữ liệu RAG liên quan.`);
      } else {
        onShowToast?.('error', 'Không thể xóa tài liệu', 'Máy chủ không thể xóa giáo trình này.');
      }
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi khi xóa tài liệu', err?.message || 'Lỗi kết nối máy chủ.');
    } finally {
      setDeletingId(null);
    }
  };

  const filteredDocs = documents.filter((d) => {
    const matchSearch =
      (d.name || '').toLowerCase().includes(search.toLowerCase()) ||
      (d.authorName || '').toLowerCase().includes(search.toLowerCase()) ||
      (d.userId || '').toLowerCase().includes(search.toLowerCase());

    const matchScope =
      scopeFilter === 'all'
        ? true
        : scopeFilter === 'shared'
        ? Boolean(d.isShared)
        : !Boolean(d.isShared);

    return matchSearch && matchScope;
  });

  const totalShared = documents.filter((d) => d.isShared).length;
  const totalPrivate = documents.length - totalShared;

  return (
    <div className="space-y-5">
      {/* Minimalist Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <BookOpen className="w-4.5 h-4.5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Thư viện giáo trình &amp; RAG
              </h3>
              <span className="text-xs font-semibold text-slate-400">
                • {documents.length} tài liệu
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Quản lý tài liệu học thuật, phạm vi chia sẻ và dữ liệu vector hóa RAG
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-start sm:self-auto">
          {onBackToExams && (
            <button
              type="button"
              onClick={onBackToExams}
              title="Quay lại quản lý đề thi"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 font-semibold text-xs rounded-xl border border-slate-200/90 transition-colors shadow-2xs cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>Về Đề thi</span>
            </button>
          )}
          <button
            type="button"
            onClick={fetchAllDocs}
            disabled={loading}
            title="Làm mới danh sách giáo trình"
            className="w-9 h-9 rounded-xl bg-white border border-slate-200/90 hover:border-[#008689]/40 hover:bg-teal-50/40 text-slate-500 hover:text-[#008689] inline-flex items-center justify-center transition-colors shadow-2xs cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-[#008689]' : ''}`} />
          </button>
        </div>
      </div>

      {/* Diverse Real-Data Library Charts (Donut Scope/Status + Lollipop Pages) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-stretch">
        <DonutChartCard
          title="Phân Bổ Phạm Vi Lưu Trữ Giáo Trình"
          subtitle="Số liệu thực tế từ documents.db"
          centerLabel="Giáo trình"
          data={[
            { label: 'Kho Dùng Chung (Public)', value: totalShared, color: '#10b981' },
            { label: 'Kho Riêng Tư (Private)', value: totalPrivate, color: '#008689' },
          ]}
        />
        <LollipopChartCard
          title="Quy Mô Trang Giáo Trình"
          subtitle="Tổng số trang đã phân tích của từng tài liệu"
          data={documents.slice(0, 6).map((d, i) => ({
            id: d.id,
            label: d.name,
            value: d.totalPages || 0,
            color: ['#008689', '#6366f1', '#f59e0b', '#10b981', '#ec4899', '#0ea5e9'][i % 6],
          }))}
          valueFormatter={(v) => `${v} trang`}
        />
      </div>

      {/* Unified Minimalist Documents Card */}
      <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-2xs">
        <div className="px-4 py-3 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-72">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              placeholder="Tìm tên giáo trình, tác giả..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full bg-slate-50/80 border border-slate-200/80 rounded-xl pl-9 pr-7 py-1.5 text-xs text-slate-800 placeholder-slate-400 outline-none focus:border-[#008689] focus:bg-white transition-colors"
            />
            {search && (
              <button
                type="button"
                onClick={() => setSearch('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-3 h-3" />
              </button>
            )}
          </div>

          <div className="inline-flex items-center gap-0.5 bg-slate-100/80 p-0.5 rounded-xl self-start sm:self-auto">
            {[
              { id: 'all', label: `Tất cả (${documents.length})` },
              { id: 'shared', label: `Dùng chung (${totalShared})` },
              { id: 'private', label: `Riêng tư (${totalPrivate})` },
            ].map((sc) => (
              <button
                key={sc.id}
                type="button"
                onClick={() => setScopeFilter(sc.id as any)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all cursor-pointer whitespace-nowrap ${
                  scopeFilter === sc.id
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                {sc.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-700">
            <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
              <tr>
                <th className="py-3 px-4">Giáo trình</th>
                <th className="py-3 px-4">Tác giả</th>
                <th className="py-3 px-4">Quy mô</th>
                <th className="py-3 px-4">Phạm vi &amp; RAG</th>
                <th className="py-3 px-4">Ngày tải lên</th>
                <th className="py-3 pl-4 pr-5 text-right w-36">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100/90">
              {filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400 text-xs">
                    <FileText className="w-7 h-7 mx-auto text-slate-300 mb-2" />
                    Không tìm thấy giáo trình nào phù hợp.
                  </td>
                </tr>
              ) : (
                filteredDocs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded-lg bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
                          <BookOpen className="w-4 h-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="font-semibold text-slate-900 truncate max-w-xs" title={doc.name}>
                            {doc.name}
                          </div>
                          <div className="text-[10px] text-slate-400 font-mono truncate">{doc.id}</div>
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

                    <td className="py-3 px-4">
                      <div className="inline-flex items-center gap-1.5 text-[11px] font-medium text-emerald-700">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                        RAG sẵn sàng
                      </div>
                      <div className="mt-0.5">
                        {doc.isShared ? (
                          <span className="inline-flex items-center gap-1 text-[10px] text-teal-700 font-medium">
                            <Globe className="w-3 h-3 text-[#008689]" />
                            Dùng chung
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[10px] text-slate-400 font-medium">
                            <Lock className="w-3 h-3" />
                            Riêng tư
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 px-4 text-slate-500 font-mono text-[11px] whitespace-nowrap">
                      {formatVietnameseDateTime(doc.uploadedAt)}
                    </td>

                    {/* 100% Icon-Only Actions */}
                    <td className="py-3 pl-4 pr-5 text-right">
                      <div className="inline-flex items-center justify-end gap-0.5">
                        <button
                          type="button"
                          onClick={() => handleOpenPreview(doc)}
                          title="Đọc văn bản & kiểm tra Chunks RAG"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        <button
                          type="button"
                          onClick={() => handleOpenEdit(doc)}
                          title="Chỉnh sửa tên giáo trình, tác giả, chia sẻ"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 transition-colors cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>

                        <a
                          href={resolveApiUrl(`/api/v1/documents/${doc.id}/download`)}
                          download
                          title="Tải tệp gốc về máy"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-emerald-600 hover:bg-emerald-50 transition-colors"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </a>

                        <button
                          type="button"
                          onClick={() => setConfirmDeleteDoc(doc)}
                          disabled={deletingId === doc.id}
                          title="Xóa vĩnh viễn khỏi CSDL & RAG ChromaDB"
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40 cursor-pointer"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Edit Metadata Modal */}
      {editingDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden">
            <div className="bg-slate-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Edit3 className="w-5 h-5 text-[#008689]" />
                <h4 className="text-sm font-bold text-slate-900">Chỉnh Sửa Thông Tin Giáo Trình</h4>
              </div>
              <button
                onClick={() => setEditingDoc(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveEdit} className="p-6 space-y-4">
              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Tên Giáo Trình</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  required
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-slate-700 block mb-1">Tác Giả / Giảng Viên</label>
                <input
                  type="text"
                  value={editAuthor}
                  onChange={(e) => setEditAuthor(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
                />
              </div>

              <div className="pt-2">
                <label className="flex items-center gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editIsShared}
                    onChange={(e) => setEditIsShared(e.target.checked)}
                    className="w-4 h-4 rounded text-[#008689] focus:ring-[#008689] border-slate-300"
                  />
                  <div>
                    <span className="text-xs font-bold text-slate-800">Chia sẻ vào Ngân hàng Thư viện Dùng chung</span>
                    <p className="text-[11px] text-slate-500">Mọi giảng viên trong khoa đều có thể khai thác để sinh đề AI</p>
                  </div>
                </label>
              </div>

              <div className="pt-4 flex items-center justify-end gap-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setEditingDoc(null)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={isSavingEdit}
                  className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-xs transition-all cursor-pointer disabled:opacity-50"
                >
                  {isSavingEdit ? 'Đang lưu...' : 'Lưu Thay Đổi'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Confirm Delete Document Modal */}
      {confirmDeleteDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
            <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
              <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
                <Trash2 className="w-4 h-4 text-rose-600" />
                <span>Xác nhận xóa giáo trình</span>
              </div>
              <button
                type="button"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="p-1 text-slate-400 hover:text-slate-600 rounded-lg"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-6 space-y-2 text-xs text-slate-600">
              <p>
                Bạn có chắc chắn muốn xóa hoàn toàn giáo trình{' '}
                <strong className="text-slate-900">"{confirmDeleteDoc.name}"</strong>?
              </p>
              <p className="text-rose-600">
                Thao tác này sẽ dọn sạch tệp vật lý, siêu dữ liệu và toàn bộ vector ChromaDB trong RAG và không thể hoàn tác.
              </p>
            </div>
            <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmDeleteDoc(null)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
              >
                Hủy
              </button>
              <button
                type="button"
                onClick={() => handleDelete(confirmDeleteDoc)}
                disabled={deletingId === confirmDeleteDoc.id}
                className="px-4 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-xs disabled:opacity-50"
              >
                {deletingId === confirmDeleteDoc.id ? 'Đang xóa...' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Inspect Chunks & RAG Modal */}
      {previewDoc && (
        <InspectChunksModal
          inspectingBook={previewDoc}
          onClose={() => setPreviewDoc(null)}
          isFetchingChunks={isFetchingChunks}
          inspectingChunks={inspectingChunks}
        />
      )}
    </div>
  );
};
