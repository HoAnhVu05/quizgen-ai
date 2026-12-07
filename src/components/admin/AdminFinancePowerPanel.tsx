import React, { useEffect, useState } from 'react';
import {
  Receipt,
  Ticket,
  Plus,
  Trash2,
  Download,
  Loader2,
} from 'lucide-react';
import writeXlsxFile from 'write-excel-file/browser';
import apiClient, { API_BASE } from '../../services/apiClient';
import { buildSheetDataFromRecords } from '../../utils/paymentExcelHelper';

export interface AdminFinancePowerPanelProps {
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminFinancePowerPanel: React.FC<AdminFinancePowerPanelProps> = ({
  actorEmail,
  onShowToast,
}) => {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState<number>(currentYear);
  const [vatRate, setVatRate] = useState<number>(8);
  const [vatReport, setVatReport] = useState<any>(null);
  const [vouchers, setVouchers] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  const [newCode, setNewCode] = useState('');
  const [newDiscount, setNewDiscount] = useState(20);
  const [newMaxUses, setNewMaxUses] = useState(50);
  const [newDesc, setNewDesc] = useState('Ưu đãi giảng viên học kỳ mới');
  const [creating, setCreating] = useState(false);

  const loadFinancePower = async (y = year, rate = vatRate) => {
    setLoading(true);
    try {
      const [vRes, cRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/admin/finance/vat-report?year=${y}&vat_rate=${rate}`),
        apiClient.fetch(`${API_BASE}/admin/finance/vouchers`),
      ]);
      if (vRes.ok) setVatReport(await vRes.json());
      if (cRes.ok) {
        const cJson = await cRes.json();
        setVouchers(cJson.vouchers || []);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadFinancePower(year, vatRate);
  }, [year, vatRate]);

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
        onShowToast?.('success', 'Đã phát hành Voucher', `Mã ${json.code} (-${newDiscount}%) đã sẵn sàng sử dụng.`);
        setNewCode('');
        await loadFinancePower(year, vatRate);
      } else {
        onShowToast?.('error', 'Không thể tạo mã', json.detail || 'Mã không hợp lệ.');
      }
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteVoucher = async (id: string) => {
    const res = await apiClient.fetch(`${API_BASE}/admin/finance/vouchers/${encodeURIComponent(id)}`, { method: 'DELETE' });
    if (res.ok) {
      onShowToast?.('info', 'Đã thu hồi Voucher', 'Mã giảm giá đã được xóa.');
      await loadFinancePower(year, vatRate);
    }
  };

  const handleExportVatExcel = () => {
    if (!vatReport?.months) return;
    const rows: Array<Record<string, string | number>> = vatReport.months.map((m: any) => ({
      Tháng: m.label,
      'Số đơn hoàn tất': Number(m.ordersCount || 0),
      'Doanh thu gộp (VNĐ)': Number(m.grossVnd || 0),
      'Doanh thu trước thuế (VNĐ)': Number(m.netVnd || 0),
      [`Thuế VAT ${vatRate}% (VNĐ)`]: Number(m.vatVnd || 0),
    }));
    void writeXlsxFile(buildSheetDataFromRecords(rows), {
      sheet: `BaoCao_VAT_${year}`,
    }).toFile(`QuizGen_BaoCao_VAT_12Thang_${year}.xlsx`);
  };

  const months = vatReport?.months || [];
  const maxGross = Math.max(1, ...months.map((m: any) => Number(m.grossVnd || 0)));

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
      {/* Left 2 cols: 12-Month VAT Report */}
      <div className="xl:col-span-2 bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Receipt className="w-4 h-4 text-[#008689]" />
              <span>Báo cáo Doanh thu &amp; Khấu trừ Thuế VAT 12 Tháng</span>
            </h3>
            <p className="text-xs text-slate-500">Tổng hợp doanh thu gộp, doanh thu thuần và nghĩa vụ thuế VAT theo năm</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              data-testid="admin-vat-year-select"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
            >
              {[currentYear - 1, currentYear, currentYear + 1].map((y) => (
                <option key={y} value={y}>Năm {y}</option>
              ))}
            </select>
            <select
              data-testid="admin-vat-rate-select"
              value={vatRate}
              onChange={(e) => setVatRate(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
            >
              <option value={0}>VAT 0% (Miễn thuế GD)</option>
              <option value={8}>VAT 8%</option>
              <option value={10}>VAT 10%</option>
            </select>
            <button
              type="button"
              data-testid="admin-vat-export-btn"
              onClick={handleExportVatExcel}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 text-xs font-bold cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Xuất bảng kê VAT</span>
            </button>
          </div>
        </div>

        {loading ? (
          <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
            <span>Đang tính toán doanh thu 12 tháng...</span>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-3">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
                <span className="text-[11px] text-slate-500 block">Tổng doanh thu gộp ({year})</span>
                <strong className="text-base font-extrabold text-slate-900">
                  {(vatReport?.totalGrossVnd || 0).toLocaleString('vi-VN')}đ
                </strong>
              </div>
              <div className="p-3 rounded-xl bg-teal-50/70 border border-teal-200">
                <span className="text-[11px] text-teal-700 block">Doanh thu trước thuế</span>
                <strong className="text-base font-extrabold text-[#008689]">
                  {(vatReport?.totalNetVnd || 0).toLocaleString('vi-VN')}đ
                </strong>
              </div>
              <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200">
                <span className="text-[11px] text-amber-800 block">Thuế VAT ({vatRate}%)</span>
                <strong className="text-base font-extrabold text-amber-900">
                  {(vatReport?.totalVatVnd || 0).toLocaleString('vi-VN')}đ
                </strong>
              </div>
            </div>

            {/* 12-Month Visual Bar Chart */}
            <div className="pt-2">
              <div className="grid grid-cols-12 gap-2 items-end h-28 px-2 border-b border-slate-200 pb-2">
                {months.map((m: any) => {
                  const pct = m.grossVnd > 0 ? Math.max(10, Math.round((m.grossVnd / maxGross) * 100)) : 4;
                  return (
                    <div key={m.month} className="flex flex-col items-center justify-end h-full gap-1 group">
                      <div
                        title={`${m.label}: ${m.grossVnd.toLocaleString('vi-VN')}đ (VAT: ${m.vatVnd.toLocaleString('vi-VN')}đ)`}
                        className={`w-full rounded-t-md transition-all ${m.grossVnd > 0 ? 'bg-[#008689] group-hover:bg-teal-700' : 'bg-slate-200'}`}
                        style={{ height: `${pct}%` }}
                      />
                      <span className="text-[10px] font-mono text-slate-500">T{m.month}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </div>

      {/* Right 1 col: Vouchers Manager */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs space-y-4">
        <div className="border-b border-slate-100 pb-3">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Ticket className="w-4 h-4 text-amber-500" />
            <span>Quản lý Mã ưu đãi / Voucher</span>
          </h3>
          <p className="text-xs text-slate-500">Tạo mã giảm giá nâng cấp gói PRO cho giảng viên</p>
        </div>

        <form onSubmit={handleCreateVoucher} className="space-y-2.5 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
          <div className="grid grid-cols-2 gap-2">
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
          </div>
          <div className="grid grid-cols-2 gap-2">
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

        <div className="divide-y divide-slate-100 max-h-56 overflow-y-auto">
          {vouchers.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-400">Chưa có mã ưu đãi nào.</p>
          ) : (
            vouchers.map((v, idx) => (
              <div key={v.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-extrabold text-[#008689] bg-teal-50 px-2 py-0.5 rounded border border-teal-200">
                      {v.code}
                    </span>
                    <span className="font-bold text-rose-600">-{v.discount_percent}%</span>
                  </div>
                  <p className="text-[10px] text-slate-500 truncate mt-0.5">
                    Đã dùng {v.used_count}/{v.max_uses} • {v.description}
                  </p>
                </div>
                <button
                  type="button"
                  data-testid={`admin-voucher-delete-${idx}-btn`}
                  onClick={() => handleDeleteVoucher(v.id)}
                  className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-600 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
