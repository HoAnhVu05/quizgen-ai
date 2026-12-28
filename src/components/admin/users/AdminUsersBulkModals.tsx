import React from 'react';
import { Crown, Lock, Unlock, Trash2, X } from 'lucide-react';
import { UserProfile } from '../../../types';

interface AdminUsersBulkModalsProps {
  selectedCount: number;
  isProcessingBulk: boolean;
  isBulkGrantModalOpen: boolean;
  setIsBulkGrantModalOpen: (v: boolean) => void;
  bulkGrantPlan: string;
  setBulkGrantPlan: (v: string) => void;
  bulkGrantDuration: string;
  setBulkGrantDuration: (v: string) => void;
  bulkGrantReason: string;
  setBulkGrantReason: (v: string) => void;
  onBulkGrantSubmit: () => void;
  isBulkLockModalOpen: boolean;
  setIsBulkLockModalOpen: (v: boolean) => void;
  bulkLockType: string;
  setBulkLockType: (v: string) => void;
  bulkLockDuration: string;
  setBulkLockDuration: (v: string) => void;
  bulkLockReason: string;
  setBulkLockReason: (v: string) => void;
  onBulkLockSubmit: () => void;
  isBulkUnlockModalOpen: boolean;
  setIsBulkUnlockModalOpen: (v: boolean) => void;
  onBulkUnlockSubmit: () => void;
  permanentDeleteTarget: UserProfile | null;
  setPermanentDeleteTarget: (u: UserProfile | null) => void;
  isPermanentDeleting: boolean;
  setIsPermanentDeleting: (v: boolean) => void;
  onPermanentDelete?: (user: UserProfile) => Promise<void> | void;
}

export const AdminUsersBulkModals: React.FC<AdminUsersBulkModalsProps> = ({
  selectedCount,
  isProcessingBulk,
  isBulkGrantModalOpen,
  setIsBulkGrantModalOpen,
  bulkGrantPlan,
  setBulkGrantPlan,
  bulkGrantDuration,
  setBulkGrantDuration,
  bulkGrantReason,
  setBulkGrantReason,
  onBulkGrantSubmit,
  isBulkLockModalOpen,
  setIsBulkLockModalOpen,
  bulkLockType,
  setBulkLockType,
  bulkLockDuration,
  setBulkLockDuration,
  bulkLockReason,
  setBulkLockReason,
  onBulkLockSubmit,
  isBulkUnlockModalOpen,
  setIsBulkUnlockModalOpen,
  onBulkUnlockSubmit,
  permanentDeleteTarget,
  setPermanentDeleteTarget,
  isPermanentDeleting,
  setIsPermanentDeleting,
  onPermanentDelete,
}) => (
  <>
    {isBulkGrantModalOpen && (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
        <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-lg overflow-hidden flex flex-col">
          <div className="bg-gradient-to-r from-amber-50 to-orange-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-amber-500 text-white flex items-center justify-center font-bold shadow-sm"><Crown className="w-5 h-5" /></div>
              <div>
                <h4 className="font-bold text-slate-900 text-sm">Cấp Gói Cước Hàng Loạt</h4>
                <p className="text-[11px] text-slate-500">Áp dụng cho <strong>{selectedCount}</strong> tài khoản đang chọn</p>
              </div>
            </div>
            <button type="button" data-testid="admin-bulk-grant-close-btn" onClick={() => setIsBulkGrantModalOpen(false)} className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"><X className="w-5 h-5" /></button>
          </div>
          <div className="p-6 space-y-4 text-xs">
            <div>
              <label className="font-bold text-slate-700 block mb-1">1. Chọn Gói Dịch Vụ Cấp:</label>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { id: 'FREE', name: 'Gói Free (Trải Nghiệm)' },
                  { id: 'PRO_MONTH', name: 'Gói PRO (1 Tháng)' },
                  { id: 'PRO_YEAR', name: 'Gói PRO (1 Năm)' },
                  { id: 'ENTERPRISE', name: 'Gói Enterprise (Viện/Khoa)' },
                ].map((p) => (
                  <button key={p.id} type="button" data-testid={`admin-bulk-grant-tier-${p.id}-btn`} onClick={() => setBulkGrantPlan(p.id)} className={`p-2.5 rounded-xl border text-left font-bold transition-all ${bulkGrantPlan === p.id ? 'border-[#008689] bg-teal-50 text-[#008689] ring-2 ring-[#008689]/20' : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}`}>{p.name}</button>
                ))}
              </div>
            </div>
            <div>
              <label className="font-bold text-slate-700 block mb-1">2. Thời Hạn Hiệu Lực:</label>
              <div className="grid grid-cols-4 gap-2">
                {[
                  { id: '30d', label: '30 ngày' },
                  { id: '90d', label: '90 ngày' },
                  { id: '365d', label: '1 năm' },
                  { id: 'permanent', label: 'Vĩnh viễn' },
                ].map((dur) => (
                  <button key={dur.id} type="button" data-testid={`admin-bulk-grant-dur-${dur.id}-btn`} onClick={() => setBulkGrantDuration(dur.id)} className={`py-1.5 px-2 rounded-xl border text-center font-semibold transition-all ${bulkGrantDuration === dur.id ? 'bg-[#008689] text-white border-[#008689]' : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'}`}>{dur.label}</button>
                ))}
              </div>
            </div>
            <div>
              <label className="font-bold text-slate-700 block mb-1">3. Lý Do Cấp Gói (Lưu Audit Log):</label>
              <input type="text" data-testid="admin-bulk-grant-reason-input" value={bulkGrantReason} onChange={(e) => setBulkGrantReason(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 outline-none focus:border-[#008689] focus:bg-white" placeholder="VD: Cấp gói cho giảng viên tham gia kỳ thi đợt 1..." />
            </div>
          </div>
          <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
            <button type="button" data-testid="admin-bulk-grant-cancel-btn" onClick={() => setIsBulkGrantModalOpen(false)} disabled={isProcessingBulk} className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200">Hủy</button>
            <button type="button" data-testid="admin-bulk-grant-submit-btn" onClick={onBulkGrantSubmit} disabled={isProcessingBulk} className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"><Crown className="w-3.5 h-3.5" /><span>{isProcessingBulk ? 'Đang cập nhật...' : `Xác Nhận Cấp Gói (${selectedCount})`}</span></button>
          </div>
        </div>
      </div>
    )}

    {isBulkLockModalOpen && (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-150">
        <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-md overflow-hidden flex flex-col">
          <div className="bg-gradient-to-r from-rose-50 to-amber-50 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-rose-600 text-white flex items-center justify-center font-bold shadow-sm"><Lock className="w-5 h-5" /></div>
              <div>
                <h4 className="font-bold text-slate-900 text-sm">Khóa Tài Khoản Hàng Loạt</h4>
                <p className="text-[11px] text-slate-500">Áp dụng cho <strong>{selectedCount}</strong> tài khoản đang chọn</p>
              </div>
            </div>
            <button type="button" data-testid="admin-bulk-lock-close-btn" onClick={() => setIsBulkLockModalOpen(false)} className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100"><X className="w-5 h-5" /></button>
          </div>
          <div className="p-6 space-y-4 text-xs">
            <div>
              <label className="font-bold text-slate-700 block mb-1">1. Hình Thức Khóa:</label>
              <div className="grid grid-cols-2 gap-2">
                <button type="button" data-testid="admin-bulk-lock-type-temporary-btn" onClick={() => setBulkLockType('temporary')} className={`p-2.5 rounded-xl border text-center font-bold transition-all ${bulkLockType === 'temporary' ? 'border-amber-500 bg-amber-50 text-amber-900 ring-2 ring-amber-500/20' : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}`}>Tạm Khóa (Có hẹn giờ)</button>
                <button type="button" data-testid="admin-bulk-lock-type-permanent-btn" onClick={() => setBulkLockType('permanent')} className={`p-2.5 rounded-xl border text-center font-bold transition-all ${bulkLockType === 'permanent' ? 'border-rose-500 bg-rose-50 text-rose-900 ring-2 ring-rose-500/20' : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'}`}>Khóa Vĩnh Viễn</button>
              </div>
            </div>
            {bulkLockType === 'temporary' && (
              <div>
                <label className="font-bold text-slate-700 block mb-1">2. Thời Hạn Tự Động Mở Khóa:</label>
                <div className="grid grid-cols-5 gap-1.5">
                  {[
                    { id: '5m', label: '5 phút' },
                    { id: '15m', label: '15 phút' },
                    { id: '1h', label: '1 giờ' },
                    { id: '24h', label: '24 giờ' },
                    { id: '7d', label: '7 ngày' },
                  ].map((d) => (
                    <button key={d.id} type="button" data-testid={`admin-bulk-lock-dur-${d.id}-btn`} onClick={() => setBulkLockDuration(d.id)} className={`py-1.5 px-2 rounded-xl border text-center font-semibold transition-all ${bulkLockDuration === d.id ? 'bg-rose-600 text-white border-rose-600' : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'}`}>{d.label}</button>
                  ))}
                </div>
              </div>
            )}
            <div>
              <label className="font-bold text-slate-700 block mb-1">3. Lý Do Khóa (*):</label>
              <input type="text" data-testid="admin-bulk-lock-reason-input" value={bulkLockReason} onChange={(e) => setBulkLockReason(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 outline-none focus:border-rose-500 focus:bg-white" placeholder="Nhập lý do khóa tài khoản..." />
            </div>
          </div>
          <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
            <button type="button" data-testid="admin-bulk-lock-cancel-btn" onClick={() => setIsBulkLockModalOpen(false)} disabled={isProcessingBulk} className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200">Hủy</button>
            <button type="button" data-testid="admin-bulk-lock-submit-btn" onClick={onBulkLockSubmit} disabled={isProcessingBulk} className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"><Lock className="w-3.5 h-3.5" /><span>{isProcessingBulk ? 'Đang thực hiện...' : `Xác Nhận Khóa (${selectedCount})`}</span></button>
          </div>
        </div>
      </div>
    )}

    {isBulkUnlockModalOpen && (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
          <div className="px-6 py-4 bg-emerald-50 border-b border-emerald-100 flex items-center justify-between">
            <div className="flex items-center gap-2 text-emerald-800 font-bold text-sm"><Unlock className="w-4 h-4 text-emerald-600" /><span>Xác nhận mở khóa hàng loạt</span></div>
            <button type="button" data-testid="admin-bulk-unlock-close-btn" onClick={() => setIsBulkUnlockModalOpen(false)} disabled={isProcessingBulk} className="p-1 text-slate-400 hover:text-slate-600 rounded-lg"><X className="w-4 h-4" /></button>
          </div>
          <div className="p-6 text-xs text-slate-600 leading-relaxed">Xác nhận mở khóa đồng loạt cho <strong className="text-slate-900">{selectedCount} tài khoản</strong> đang được chọn? Toàn bộ các tài khoản bị khóa sẽ được khôi phục quyền đăng nhập ngay lập tức.</div>
          <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
            <button type="button" data-testid="admin-bulk-unlock-cancel-btn" onClick={() => setIsBulkUnlockModalOpen(false)} disabled={isProcessingBulk} className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200">Hủy</button>
            <button type="button" data-testid="admin-bulk-unlock-submit-btn" onClick={onBulkUnlockSubmit} disabled={isProcessingBulk} className="px-5 py-2 rounded-xl text-xs font-bold bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5"><Unlock className="w-3.5 h-3.5" /><span>{isProcessingBulk ? 'Đang xử lý...' : `Mở khóa (${selectedCount})`}</span></button>
          </div>
        </div>
      </div>
    )}

    {permanentDeleteTarget && (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full overflow-hidden">
          <div className="px-6 py-4 bg-rose-50 border-b border-rose-100 flex items-center justify-between">
            <div className="flex items-center gap-2 text-rose-800 font-bold text-sm"><Trash2 className="w-4 h-4 text-rose-600" /><span>Xóa vĩnh viễn khỏi Database</span></div>
            <button type="button" data-testid="admin-permanent-delete-close-btn" onClick={() => setPermanentDeleteTarget(null)} disabled={isPermanentDeleting} className="p-1 text-slate-400 hover:text-slate-600 rounded-lg cursor-pointer"><X className="w-4 h-4" /></button>
          </div>
          <div className="p-6 text-xs text-slate-600 leading-relaxed space-y-2">
            <p>Bạn có chắc chắn muốn xóa vĩnh viễn tài khoản <strong className="text-slate-900">{permanentDeleteTarget.fullName}</strong> (<span className="font-mono text-rose-700">{permanentDeleteTarget.email}</span>) khỏi cơ sở dữ liệu?</p>
            <p className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200/80 rounded-xl p-2.5">Hành động này không thể hoàn tác. Tài khoản và token đăng nhập sẽ bị xóa sạch — coi như chưa từng tồn tại, và email này có thể đăng ký lại từ đầu.</p>
          </div>
          <div className="px-6 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2">
            <button type="button" data-testid="admin-permanent-delete-cancel-btn" onClick={() => setPermanentDeleteTarget(null)} disabled={isPermanentDeleting} className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 cursor-pointer">Hủy</button>
            <button
              type="button"
              data-testid="admin-permanent-delete-confirm-btn"
              onClick={async () => {
                if (!onPermanentDelete || !permanentDeleteTarget) return;
                setIsPermanentDeleting(true);
                try {
                  await onPermanentDelete(permanentDeleteTarget);
                  setPermanentDeleteTarget(null);
                } finally {
                  setIsPermanentDeleting(false);
                }
              }}
              disabled={isPermanentDeleting}
              className="px-5 py-2 rounded-xl text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white shadow-sm transition-all disabled:opacity-50 flex items-center gap-1.5 cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" /><span>{isPermanentDeleting ? 'Đang xóa...' : 'Xác nhận xóa luôn'}</span>
            </button>
          </div>
        </div>
      </div>
    )}
  </>
);
