import React from 'react';

interface ForumDeleteConfirmModalProps {
  isOpen: boolean;
  isComment: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export const ForumDeleteConfirmModal: React.FC<ForumDeleteConfirmModalProps> = ({
  isOpen,
  isComment,
  onCancel,
  onConfirm,
}) => {
  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in"
      role="dialog"
      aria-modal="true"
    >
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-100 space-y-4">
        <h3 className="text-base font-bold text-slate-800">
          {isComment ? 'Xác nhận xóa phản hồi' : 'Xác nhận xóa chủ đề'}
        </h3>
        <p className="text-sm text-slate-600">
          {isComment
            ? 'Thầy/Cô có chắc chắn muốn xóa phản hồi này không? Hành động này không thể hoàn tác.'
            : 'Thầy/Cô có chắc chắn muốn xóa chủ đề thảo luận này không? Hành động này không thể hoàn tác.'}
        </p>
        <div className="flex justify-end items-center gap-2 pt-2">
          <button
            data-testid="forum-confirm-cancel-btn"
            type="button"
            onClick={onCancel}
            className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            Hủy bỏ
          </button>
          <button
            type="button"
            data-testid="forum-confirm-delete-btn"
            onClick={onConfirm}
            className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 transition-colors shadow-sm cursor-pointer"
          >
            {isComment ? 'Xóa phản hồi' : 'Xóa chủ đề'}
          </button>
        </div>
      </div>
    </div>
  );
};
