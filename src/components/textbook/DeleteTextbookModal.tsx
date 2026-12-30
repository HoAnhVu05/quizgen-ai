import React from 'react';
import { AlertTriangle, GitBranch, Loader2, Trash2, X } from 'lucide-react';
import { TextbookFile } from '../../types';

export interface DeleteTextbookModalProps {
  isOpen: boolean;
  book: TextbookFile | null;
  fixedVersionOnly?: boolean;
  isDeleting?: boolean;
  onClose: () => void;
  onConfirmDelete: (docId: string, name: string, scope: 'version' | 'lineage') => Promise<void> | void;
}

export const DeleteTextbookModal: React.FC<DeleteTextbookModalProps> = ({
  isOpen,
  book,
  fixedVersionOnly = false,
  isDeleting = false,
  onClose,
  onConfirmDelete,
}) => {
  if (!isOpen || !book) return null;

  const verNum = book.versionNumber || 1;
  const verCount = book.versionCount || 1;
  const isMultiVersionBook = verCount > 1;
  const hasMultipleVersions = !fixedVersionOnly && isMultiVersionBook;

  return (
    <div
      data-testid="textbook-delete-modal"
      data-doc-id={book.id}
      role="dialog"
      className="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm animate-in fade-in duration-150"
    >
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
        <div className="px-5 py-4 bg-rose-50 border-b border-rose-200 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-rose-600 text-white flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">
                {hasMultipleVersions
                  ? 'Xác nhận xóa giáo trình / Đời sách'
                  : isMultiVersionBook
                    ? `Xác nhận xóa phiên bản v${verNum}`
                    : 'Xác nhận xóa giáo trình'}
              </h3>
              <p className="text-[11px] text-rose-700 mt-0.5">
                Hành động này sẽ gỡ tệp gốc, dữ liệu bóc tách và vector RAG liên quan.
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="textbook-delete-close-btn"
            disabled={isDeleting}
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-rose-100/70 transition-colors cursor-pointer disabled:opacity-50"
            aria-label="Đóng hộp thoại xóa giáo trình"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-3 text-xs text-slate-700">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
            <p className="font-bold text-slate-900 truncate" title={book.name}>{book.name}</p>
            {isMultiVersionBook && (
              <p className="text-[11px] text-slate-500 font-mono flex items-center gap-1.5 flex-wrap">
                <GitBranch className="w-3 h-3 text-[#008689]" />
                <span>Phiên bản v{verNum}</span>
                {hasMultipleVersions && <span>· Tổng cộng {verCount} phiên bản trong Đời sách</span>}
              </p>
            )}
          </div>
          {hasMultipleVersions ? (
            <p className="leading-relaxed text-slate-600">
              Thầy/Cô có thể chỉ xóa riêng phiên bản <strong>v{verNum}</strong> (hệ thống tự động chuyển bản mặc định sang phiên bản khỏe mạnh kế cận) hoặc xóa toàn bộ <strong>{verCount} phiên bản</strong> của Đời sách này.
            </p>
          ) : isMultiVersionBook ? (
            <p className="leading-relaxed text-slate-600">
              Phiên bản <strong>v{verNum}</strong> sẽ bị xóa vĩnh viễn khỏi kho cá nhân. Thao tác không thể hoàn tác.
            </p>
          ) : (
            <p className="leading-relaxed text-slate-600">
              Giáo trình này sẽ bị xóa vĩnh viễn khỏi kho cá nhân. Thao tác không thể hoàn tác.
            </p>
          )}
        </div>

        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-100 flex flex-col sm:flex-row items-stretch sm:items-center justify-end gap-2">
          <button
            type="button"
            data-testid="textbook-delete-cancel-btn"
            disabled={isDeleting}
            onClick={onClose}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 transition-colors cursor-pointer disabled:opacity-50"
          >
            Hủy
          </button>
          <button
            type="button"
            data-testid="textbook-delete-version-confirm-btn"
            disabled={isDeleting}
            onClick={() => void onConfirmDelete(book.id, book.name, 'version')}
            className={`inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold text-white transition-colors cursor-pointer disabled:opacity-50 ${
              isMultiVersionBook ? 'bg-amber-600 hover:bg-amber-700' : 'bg-rose-600 hover:bg-rose-700'
            }`}
          >
            {isDeleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
            <span>{isMultiVersionBook ? `Chỉ xóa phiên bản v${verNum}` : 'Xóa giáo trình'}</span>
          </button>
          {hasMultipleVersions && (
            <button
              type="button"
              data-testid="textbook-delete-lineage-confirm-btn"
              disabled={isDeleting}
              onClick={() => void onConfirmDelete(book.id, book.name, 'lineage')}
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 transition-colors cursor-pointer disabled:opacity-50"
            >
              {isDeleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
              <span>Xóa toàn bộ ({verCount} bản)</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
