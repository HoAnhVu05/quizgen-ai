import React, { useEffect, useState } from 'react';
import { Loader2, Plus, Ticket, Trash2 } from 'lucide-react';
import apiClient, { API_BASE } from '../../../services/apiClient';

export interface AdminVouchersPanelProps {
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminVouchersPanel: React.FC<AdminVouchersPanelProps> = ({
  actorEmail,
  onShowToast,
}) => {
  const [vouchers, setVouchers] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [newCode, setNewCode] = useState('');
  const [newDiscount, setNewDiscount] = useState(20);
  const [newMaxUses, setNewMaxUses] = useState(50);
  const [newDesc, setNewDesc] = useState('Ưu đãi giảng viên học kỳ mới');
  const [creating, setCreating] = useState(false);

  const loadVouchers = async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers`);
      if (res.ok) {
        const json = await res.json();
        setVouchers(json.vouchers || []);
      }
    } catch (err) {
      console.warn('[ADMIN VOUCHERS] Lỗi tải danh sách voucher:', err);
      onShowToast?.('error', 'Lỗi tải Voucher', 'Không thể tải danh sách mã ưu đãi.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadVouchers();
  }, []);

  const handleCreateVoucher = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCode.trim()) return;
    setCreating(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          code: newCode.trim().toUpperCase(),
          discount_percent: Number(newDiscount),
          max_uses: Number(newMaxUses),
          description: newDesc.trim(),
          actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
        }),
      });
      const json = await res.json().catch(() => ({}));
      if (res.ok) {
        onShowToast?.(
          'success',
          'Đã phát hành Voucher',
          `Mã ${json.code} (-${newDiscount}%) đã sẵn sàng sử dụng.`
        );
        setNewCode('');
        await loadVouchers();
      } else {
        onShowToast?.('error', 'Không thể tạo mã', json.detail || 'Mã không hợp lệ.');
      }
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteVoucher = async (id: string) => {
    const res = await apiClient.fetch(
      `${API_BASE}/admin/finance/vouchers/${encodeURIComponent(id)}`,
      { method: 'DELETE' }
    );
    if (res.ok) {
      onShowToast?.('info', 'Đã thu hồi Voucher', 'Mã giảm giá đã được xóa.');
      await loadVouchers();
    } else {
      onShowToast?.('error', 'Lỗi xóa Voucher', 'Không thể thu hồi mã ưu đãi.');
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
      <div className="border-b border-slate-100 pb-3">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
          <Ticket className="w-4 h-4 text-amber-500" />
          <span>Quản lý Mã ưu đãi / Voucher</span>
        </h3>
        <p className="text-xs text-slate-500">
          Tạo mã giảm giá nâng cấp gói PRO cho giảng viên
        </p>
      </div>

      <form
        onSubmit={(e) => void handleCreateVoucher(e)}
        className="space-y-2.5 bg-slate-50 p-3.5 rounded-xl border border-slate-200"
      >
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <input
            type="text"
            data-testid="admin-voucher-code-input"
            value={newCode}
            onChange={(e) => setNewCode(e.target.value)}
            placeholder="Mã (VD: UTH2026)"
            className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-mono uppercase"
            required
          />
          <input
            type="number"
            data-testid="admin-voucher-discount-input"
            min={1}
            max={100}
            value={newDiscount}
            onChange={(e) => setNewDiscount(Number(e.target.value))}
            placeholder="% giảm"
            className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-bold"
            required
          />
          <input
            type="number"
            data-testid="admin-voucher-max-uses-input"
            min={1}
            value={newMaxUses}
            onChange={(e) => setNewMaxUses(Number(e.target.value))}
            placeholder="Lượt tối đa"
            className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs"
          />
          <button
            type="submit"
            data-testid="admin-voucher-create-btn"
            disabled={creating}
            className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-teal-800 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Phát hành</span>
          </button>
        </div>
        <input
          type="text"
          data-testid="admin-voucher-desc-input"
          value={newDesc}
          onChange={(e) => setNewDesc(e.target.value)}
          placeholder="Ghi chú chương trình ưu đãi..."
          className="w-full px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs"
        />
      </form>

      {loading ? (
        <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải danh sách mã ưu đãi...</span>
        </div>
      ) : (
        <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
          {vouchers.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">
              Chưa có mã ưu đãi nào.
            </p>
          ) : (
            vouchers.map((v, idx) => (
              <div
                key={v.id}
                className="py-2.5 flex items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-extrabold text-[#008689] bg-teal-50 px-2 py-0.5 rounded border border-teal-200">
                      {v.code}
                    </span>
                    <span className="font-bold text-rose-600">
                      -{v.discount_percent}%
                    </span>
                  </div>
                  <p className="text-[10px] text-slate-500 truncate mt-0.5">
                    Đã dùng {v.used_count}/{v.max_uses} • {v.description}
                  </p>
                </div>
                <button
                  type="button"
                  data-testid={`admin-voucher-delete-${idx}-btn`}
                  onClick={() => void handleDeleteVoucher(v.id)}
                  title="Thu hồi mã ưu đãi"
                  className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-600 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};
