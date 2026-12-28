import React from 'react';
import { X } from 'lucide-react';

interface AdminQGroupCreateModalProps {
  isOpen: boolean;
  newName: string;
  setNewName: (v: string) => void;
  newDept: string;
  setNewDept: (v: string) => void;
  newDesc: string;
  setNewDesc: (v: string) => void;
  newMembersRaw: string;
  setNewMembersRaw: (v: string) => void;
  busyKey: string | null;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminQGroupCreateModal: React.FC<AdminQGroupCreateModalProps> = ({
  isOpen,
  newName,
  setNewName,
  newDept,
  setNewDept,
  newDesc,
  setNewDesc,
  newMembersRaw,
  setNewMembersRaw,
  busyKey,
  onClose,
  onSubmit,
}) => {
  if (!isOpen) return null;

  return (
    <div data-testid="admin-qgroup-create-modal" className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
      <form onSubmit={onSubmit} className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
        <div className="px-5 py-3.5 bg-[#008689] text-white flex items-center justify-between">
          <span className="text-sm font-extrabold">Tạo Hội Nhóm Q-Group Mới (Admin)</span>
          <button type="button" data-testid="admin-qgroup-create-close-btn" onClick={onClose} className="p-1 rounded-lg hover:bg-white/15 cursor-pointer"><X className="w-4 h-4" /></button>
        </div>
        <div className="p-5 space-y-3 text-xs">
          <div>
            <label className="block font-bold text-slate-700 mb-1">Tên nhóm</label>
            <input type="text" data-testid="admin-qgroup-create-name-input" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="VD: Hội đồng Thẩm định Đề thi CNTT" className="w-full px-3 py-2 rounded-xl border border-slate-200" required />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Khoa / Bộ môn</label>
            <input type="text" data-testid="admin-qgroup-create-dept-input" value={newDept} onChange={(e) => setNewDept(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Mô tả</label>
            <textarea data-testid="admin-qgroup-create-desc-input" rows={2} value={newDesc} onChange={(e) => setNewDesc(e.target.value)} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
          </div>
          <div>
            <label className="block font-bold text-slate-700 mb-1">Danh sách email thành viên (phân tách bằng dấu phẩy)</label>
            <input type="text" data-testid="admin-qgroup-create-members-input" value={newMembersRaw} onChange={(e) => setNewMembersRaw(e.target.value)} placeholder="nguyentann0804@gmail.com, tannv2615@uut.edu.vn" className="w-full px-3 py-2 rounded-xl border border-slate-200" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" data-testid="admin-qgroup-create-cancel-btn" onClick={onClose} className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-600 font-bold cursor-pointer">Hủy</button>
            <button type="submit" data-testid="admin-qgroup-create-submit-btn" disabled={!newName.trim() || busyKey === 'create-group'} className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold cursor-pointer">Tạo nhóm ngay</button>
          </div>
        </div>
      </form>
    </div>
  );
};
