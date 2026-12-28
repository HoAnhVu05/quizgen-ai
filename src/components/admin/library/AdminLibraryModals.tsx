import React from 'react';
import { Edit3, X, Trash2 } from 'lucide-react';
import { TextbookFile } from '../../../types';

interface AdminLibraryEditModalProps {
  editingDoc: TextbookFile | null;
  editName: string;
  setEditName: (v: string) => void;
  editAuthor: string;
  setEditAuthor: (v: string) => void;
  editMajor: string;
  setEditMajor: (v: string) => void;
  editFaculty: string;
  setEditFaculty: (v: string) => void;
  editUniversity: string;
  setEditUniversity: (v: string) => void;
  editSubject: string;
  setEditSubject: (v: string) => void;
  editIsShared: boolean;
  setEditIsShared: (v: boolean) => void;
  isSavingEdit: boolean;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminLibraryEditModal: React.FC<AdminLibraryEditModalProps> = ({
  editingDoc,
  editName,
  setEditName,
  editAuthor,
  setEditAuthor,
  editMajor,
  setEditMajor,
  editFaculty,
  setEditFaculty,
  editUniversity,
  setEditUniversity,
  editSubject,
  setEditSubject,
  editIsShared,
  setEditIsShared,
  isSavingEdit,
  onClose,
  onSubmit,
}) => {
  if (!editingDoc) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
      <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden">
        <div className="bg-slate-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Edit3 className="w-5 h-5 text-[#008689]" />
            <h4 className="text-sm font-bold text-slate-900">Chỉnh Sửa Thông Tin Giáo Trình</h4>
          </div>
          <button
            type="button"
            data-testid="admin-library-edit-close-btn"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={onSubmit} className="p-6 space-y-4">
          <div>
            <label className="text-xs font-bold text-slate-700 block mb-1">Tên Giáo Trình</label>
            <input
              type="text"
              data-testid="admin-library-edit-name-input"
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
              data-testid="admin-library-edit-author-input"
              value={editAuthor}
              onChange={(e) => setEditAuthor(e.target.value)}
              className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">Ngành học</label>
              <input
                type="text"
                data-testid="admin-library-edit-major-input"
                value={editMajor}
                onChange={(e) => setEditMajor(e.target.value)}
                placeholder="VD: Công nghệ thông tin"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
              />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">Khoa / Bộ môn</label>
              <input
                type="text"
                data-testid="admin-library-edit-faculty-input"
                value={editFaculty}
                onChange={(e) => setEditFaculty(e.target.value)}
                placeholder="VD: Khoa Công nghệ Thông tin"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">Trường / Học viện / NXB</label>
              <input
                type="text"
                data-testid="admin-library-edit-university-input"
                value={editUniversity}
                onChange={(e) => setEditUniversity(e.target.value)}
                placeholder="VD: ĐH Giao thông Vận tải TP.HCM"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
              />
            </div>
            <div>
              <label className="text-xs font-bold text-slate-700 block mb-1">Môn học / Chuyên đề</label>
              <input
                type="text"
                data-testid="admin-library-edit-subject-input"
                value={editSubject}
                onChange={(e) => setEditSubject(e.target.value)}
                placeholder="VD: Hệ điều hành"
                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2 text-xs font-medium text-slate-800 outline-none focus:border-[#008689] focus:bg-white"
              />
            </div>
          </div>

          <div className="pt-2">
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                data-testid="admin-library-edit-shared-checkbox"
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
              data-testid="admin-library-edit-cancel-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="admin-library-edit-submit-btn"
              disabled={isSavingEdit}
              className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-sm transition-all cursor-pointer disabled:opacity-50"
            >
              {isSavingEdit ? 'Đang lưu...' : 'Lưu Thay Đổi'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

interface AdminLibraryDeleteModalProps {
  confirmDeleteDoc: TextbookFile | null;
  deletingId: string | null;
  onClose: () => void;
  onConfirm: (doc: TextbookFile) => void;
}

export const AdminLibraryDeleteModal: React.FC<AdminLibraryDeleteModalProps> = ({
  confirmDeleteDoc,
  deletingId,
  onClose,
  onConfirm,
}) => {
  if (!confirmDeleteDoc) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
        <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
          <div className="flex items-center gap-2 text-rose-800 font-bold text-sm">
            <Trash2 className="w-4 h-4 text-rose-600" />
            <span>Xác nhận xóa giáo trình</span>
          </div>
          <button
            type="button"
            data-testid="admin-library-delete-close-btn"
            onClick={onClose}
            disabled={deletingId === confirmDeleteDoc.id}
            className="p-1 text-slate-400 hover:text-slate-600 rounded-lg"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
        <div className="p-6 space-y-2 text-xs text-slate-600">
          <p>
            Bạn có chắc chắn muốn xóa{' '}
            {(confirmDeleteDoc.versionCount || 1) > 1
              ? `phiên bản v${confirmDeleteDoc.versionNumber || 1} của giáo trình `
              : 'hoàn toàn giáo trình '}
            <strong className="text-slate-900">&ldquo;{confirmDeleteDoc.name}&rdquo;</strong>?
          </p>
          {(confirmDeleteDoc.versionCount || 1) > 1 && (
            <p className="text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
              Đời sách này có {confirmDeleteDoc.versionCount} phiên bản. Thao tác này chỉ xóa riêng bản đang chọn; các bản anh em còn lại sẽ được giữ nguyên (tự đôn bản khỏe mạnh làm mặc định nếu cần).
            </p>
          )}
          <p className="text-rose-600">
            Thao tác này sẽ dọn sạch tệp vật lý, siêu dữ liệu và toàn bộ vector ChromaDB trong RAG và không thể hoàn tác.
          </p>
        </div>
        <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
          <button
            type="button"
            data-testid="admin-library-delete-cancel-btn"
            onClick={onClose}
            disabled={deletingId === confirmDeleteDoc.id}
            className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200"
          >
            Hủy
          </button>
          <button
            type="button"
            data-testid="admin-library-delete-submit-btn"
            onClick={() => onConfirm(confirmDeleteDoc)}
            disabled={deletingId === confirmDeleteDoc.id}
            className="px-4 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm disabled:opacity-50"
          >
            {deletingId === confirmDeleteDoc.id ? 'Đang xóa...' : 'Xóa vĩnh viễn'}
          </button>
        </div>
      </div>
    </div>
  );
};
