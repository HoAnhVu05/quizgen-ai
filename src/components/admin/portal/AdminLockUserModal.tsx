import React from 'react';
import { Lock, X, Clock, Calendar, AlertTriangle } from 'lucide-react';
import { UserProfile } from '../../../types';

interface AdminLockUserModalProps {
  isOpen: boolean;
  targetUser: UserProfile | null;
  lockType: 'temporary' | 'permanent';
  setLockType: (t: 'temporary' | 'permanent') => void;
  lockReason: string;
  setLockReason: (val: string) => void;
  lockedUntil: string;
  setLockedUntil: (val: string) => void;
  isSubmittingLock: boolean;
  onSetPresetMinutes: (minutes: number) => void;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminLockUserModal: React.FC<AdminLockUserModalProps> = ({
  isOpen,
  targetUser,
  lockType,
  setLockType,
  lockReason,
  setLockReason,
  lockedUntil,
  setLockedUntil,
  isSubmittingLock,
  onSetPresetMinutes,
  onClose,
  onSubmit,
}) => {
  if (!isOpen || !targetUser) return null;

  return (
    <div
      data-testid="admin-lock-user-modal"
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4"
    >
      <div className="bg-white border border-slate-200 rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2 text-[#da1c2d] font-bold text-sm">
            <Lock className="w-5 h-5 text-[#da1c2d]" />
            <span>Khóa Tài Khoản Người Dùng</span>
          </div>
          <button
            type="button"
            data-testid="admin-lock-close-btn"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Target User Info Banner */}
        <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold text-slate-900">{targetUser.fullName}</span>
            <span className="font-mono text-slate-500 text-[11px]">{targetUser.email}</span>
          </div>
          <div className="text-[11px] text-slate-500">
            Vai trò hiện tại: <strong className="text-slate-700 uppercase">{targetUser.role}</strong> • Đơn vị: {targetUser.department || 'Khoa CNTT'}
          </div>
        </div>

        {/* Form */}
        <form onSubmit={onSubmit} className="space-y-4 text-xs">
          {/* Lock Type Selector */}
          <div className="space-y-2">
            <label className="block text-slate-700 font-semibold">Hình thức khóa (*)</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                data-testid="admin-lock-type-temporary-btn"
                onClick={() => setLockType('temporary')}
                className={`p-3 rounded-xl border text-left transition-all ${
                  lockType === 'temporary'
                    ? 'border-amber-400 bg-amber-50/60 text-amber-900 font-bold ring-1 ring-amber-400/30'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center gap-1.5 font-bold mb-1">
                  <Clock className="w-3.5 h-3.5 text-amber-600" />
                  <span>Tạm khóa có thời hạn</span>
                </div>
                <p className="text-[10px] text-slate-500 font-normal">
                  Tự động mở khóa khi hết thời hạn quy định.
                </p>
              </button>

              <button
                type="button"
                data-testid="admin-lock-type-permanent-btn"
                onClick={() => setLockType('permanent')}
                className={`p-3 rounded-xl border text-left transition-all ${
                  lockType === 'permanent'
                    ? 'border-rose-400 bg-rose-50/60 text-[#da1c2d] font-bold ring-1 ring-rose-400/30'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center gap-1.5 font-bold mb-1">
                  <Lock className="w-3.5 h-3.5 text-[#da1c2d]" />
                  <span>Khóa vĩnh viễn</span>
                </div>
                <p className="text-[10px] text-slate-500 font-normal">
                  Vô thời hạn cho đến khi Admin chủ động mở lại.
                </p>
              </button>
            </div>
          </div>

          {lockType === 'temporary' && (
            <div className="space-y-2.5 p-3.5 rounded-xl bg-amber-50/40 border border-amber-200/60">
              <div className="flex items-center justify-between">
                <label className="text-amber-900 font-semibold flex items-center gap-1.5">
                  <Calendar className="w-3.5 h-3.5 text-amber-700" />
                  <span>Thời gian tự động mở khóa (*)</span>
                </label>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-slate-500 mr-1">Chọn nhanh:</span>
                {[
                  { label: '+5 Phút', mins: 5 },
                  { label: '+15 Phút', mins: 15 },
                  { label: '+1 Giờ', mins: 60 },
                  { label: '+24 Giờ', mins: 24 * 60 },
                  { label: '+7 Ngày', mins: 7 * 24 * 60 },
                  { label: '+30 Ngày', mins: 30 * 24 * 60 },
                ].map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    data-testid={`admin-lock-preset-${preset.mins}-btn`}
                    onClick={() => onSetPresetMinutes(preset.mins)}
                    className="px-2.5 py-1 rounded-lg text-[10px] font-bold bg-white hover:bg-amber-100 text-slate-700 border border-slate-200 transition-colors cursor-pointer"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              <div>
                <input
                  type="datetime-local"
                  data-testid="admin-lock-until-input"
                  required
                  value={lockedUntil}
                  onChange={(e) => setLockedUntil(e.target.value)}
                  className="w-full bg-white border border-slate-300 rounded-xl px-3 py-2 text-slate-800 font-mono outline-none focus:border-amber-500"
                />
              </div>
            </div>
          )}

          <div className="space-y-1.5">
            <label className="block text-slate-700 font-semibold">
              Lý do khóa tài khoản (*) <span className="text-slate-400 font-normal">(Người dùng sẽ nhìn thấy lý do này khi bị đăng xuất)</span>
            </label>
            <textarea
              required
              rows={3}
              data-testid="admin-lock-reason-input"
              value={lockReason}
              onChange={(e) => setLockReason(e.target.value)}
              placeholder="Ví dụ: Vi phạm quy chế học thuật / Nghi vấn sao chép đề thi trái phép / Chờ xác minh danh tính cán bộ..."
              className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3 text-slate-800 placeholder-slate-400 outline-none focus:border-[#da1c2d] focus:bg-white resize-none"
            />
          </div>

          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-2.5 text-[11px] text-[#da1c2d]">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <p>
              <strong>Thực thi tức thì:</strong> Ngay khi xác nhận, toàn bộ phiên đăng nhập (JWT &amp; Refresh Token) của tài khoản này sẽ bị thu hồi. Bên tài khoản bị khóa sẽ lập tức hiển thị thông báo lý do bị khóa và bị đăng xuất khỏi hệ thống ngay tức thì.
            </p>
          </div>

          <div className="pt-2 flex justify-end gap-2.5">
            <button
              type="button"
              data-testid="admin-lock-cancel-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold"
            >
              Hủy bỏ
            </button>
            <button
              type="submit"
              data-testid="admin-lock-submit-btn"
              disabled={isSubmittingLock}
              className="px-5 py-2 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold transition-all shadow-sm disabled:opacity-50 flex items-center gap-1.5"
            >
              <Lock className="w-3.5 h-3.5" />
              <span>{isSubmittingLock ? 'Đang thực thi khóa...' : 'Xác Nhận Khóa Tài Khoản'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
