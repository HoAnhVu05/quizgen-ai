import React, { useEffect, useState } from 'react';
import { Download, Loader2, Receipt } from 'lucide-react';
import writeXlsxFile from 'write-excel-file/browser';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { buildSheetDataFromRecords } from '../../../utils/paymentExcelHelper';

export interface AdminVatReportPanelProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminVatReportPanel: React.FC<AdminVatReportPanelProps> = ({
  onShowToast,
}) => {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState<number>(currentYear);
  const [vatRate, setVatRate] = useState<number>(8);
  const [vatReport, setVatReport] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  const loadVatReport = async (y = year, rate = vatRate) => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/finance/vat-report?year=${y}&vat_rate=${rate}`
      );
      if (res.ok) {
        setVatReport(await res.json());
      }
    } catch (err) {
      console.warn('[ADMIN VAT] Lỗi tải báo cáo VAT:', err);
      onShowToast?.('error', 'Lỗi tải báo cáo VAT', 'Không thể lấy dữ liệu thuế VAT 12 tháng.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadVatReport(year, vatRate);
  }, [year, vatRate]);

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
    <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Receipt className="w-4 h-4 text-[#008689]" />
            <span>Báo cáo Doanh thu &amp; Khấu trừ Thuế VAT 12 Tháng</span>
          </h3>
          <p className="text-xs text-slate-500">
            Tổng hợp doanh thu gộp, doanh thu thuần và nghĩa vụ thuế VAT theo năm từ PostgreSQL
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            data-testid="admin-vat-year-select"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="px-2.5 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
          >
            {[currentYear - 1, currentYear, currentYear + 1].map((y) => (
              <option key={y} value={y}>
                Năm {y}
              </option>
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
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="text-[11px] text-slate-500 block">
                Tổng doanh thu gộp ({year})
              </span>
              <strong className="text-base font-extrabold text-slate-900 tabular-nums">
                {(vatReport?.totalGrossVnd || 0).toLocaleString('vi-VN')}đ
              </strong>
            </div>
            <div className="p-3.5 rounded-xl bg-teal-50/70 border border-teal-200">
              <span className="text-[11px] text-teal-700 block">Doanh thu trước thuế</span>
              <strong className="text-base font-extrabold text-[#008689] tabular-nums">
                {(vatReport?.totalNetVnd || 0).toLocaleString('vi-VN')}đ
              </strong>
            </div>
            <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200">
              <span className="text-[11px] text-amber-800 block">Thuế VAT ({vatRate}%)</span>
              <strong className="text-base font-extrabold text-amber-900 tabular-nums">
                {(vatReport?.totalVatVnd || 0).toLocaleString('vi-VN')}đ
              </strong>
            </div>
          </div>

          <div className="pt-2">
            <div className="grid grid-cols-12 gap-2 items-end h-36 px-2 border-b border-slate-200 pb-2">
              {months.map((m: any) => {
                const pct =
                  m.grossVnd > 0 ? Math.max(10, Math.round((m.grossVnd / maxGross) * 100)) : 4;
                return (
                  <div
                    key={m.month}
                    className="flex flex-col items-center justify-end h-full gap-1 group"
                  >
                    <div
                      title={`${m.label}: ${Number(m.grossVnd || 0).toLocaleString('vi-VN')}đ (VAT: ${Number(m.vatVnd || 0).toLocaleString('vi-VN')}đ)`}
                      className={`w-full rounded-t-md transition-all ${
                        m.grossVnd > 0
                          ? 'bg-[#008689] group-hover:bg-teal-700'
                          : 'bg-slate-200'
                      }`}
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
  );
};
