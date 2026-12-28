import React from 'react';
import { Edit3, Plus, Sliders, Trash2 } from 'lucide-react';
import { PlanItem } from '../adminTypes';

interface AdminPaymentsPlansTableProps {
  plans: PlanItem[];
  onOpenCreatePlan: () => void;
  setEditingPlan: (plan: PlanItem) => void;
  onRequestDeletePlan: (plan: PlanItem) => void;
}

export const AdminPaymentsPlansTable: React.FC<AdminPaymentsPlansTableProps> = ({
  plans,
  onOpenCreatePlan,
  setEditingPlan,
  onRequestDeletePlan,
}) => (
  <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-sm">
    <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between gap-3">
      <div className="flex items-center gap-2">
        <Sliders className="w-4 h-4 text-[#008689]" />
        <h4 className="font-bold text-slate-900 text-sm">Danh mục gói cước niêm yết</h4>
        <span className="text-[11px] font-semibold text-slate-400">
          ({plans.length})
        </span>
      </div>
      <button
        type="button"
        data-testid="admin-payments-table-add-plan-btn"
        onClick={onOpenCreatePlan}
        title="Thêm gói cước mới"
        className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
      >
        <Plus className="w-4 h-4" />
      </button>
    </div>

    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs text-slate-700">
        <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
          <tr>
            <th className="py-3 px-4">Gói cước</th>
            <th className="py-3 px-4">Đơn giá</th>
            <th className="py-3 px-4">Chu kỳ</th>
            <th className="py-3 px-4">Hạn mức tài nguyên</th>
            <th className="py-3 px-4">Thuê bao</th>
            <th className="py-3 px-4">Trạng thái</th>
            <th className="py-3 pl-4 pr-5 text-right w-24">Thao tác</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100/90">
          {plans.map((p) => (
            <tr key={p.id} data-plan-code={p.code} className="hover:bg-slate-50/70 transition-colors">
              <td className="py-3 px-4">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-900">{p.name}</span>
                  {p.is_popular ? (
                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-100/80 text-amber-800">
                      Phổ biến
                    </span>
                  ) : null}
                </div>
                <div className="text-[10px] font-mono text-slate-400 mt-0.5">{p.code}</div>
              </td>
              <td className="py-3 px-4">
                <span className="font-bold text-slate-900 tabular-nums">
                  {p.price_vnd.toLocaleString('vi-VN')}đ
                </span>
              </td>
              <td className="py-3 px-4 text-slate-600">
                {p.duration_days === 0 ? 'Vĩnh viễn' : `${p.duration_days} ngày`}
              </td>
              <td className="py-3 px-4">
                <div className="font-medium text-slate-700">
                  {p.max_documents >= 999999 ? 'Không giới hạn giáo trình' : `${p.max_documents} giáo trình`}
                  {' '}• ≤ {p.max_upload_mb ?? (p.code === 'FREE' ? 15 : p.code === 'ENTERPRISE' ? 80 : 50)}MB/tệp
                </div>
                <div className="text-[11px] text-slate-400">
                  {p.max_questions_month >= 999999 ? 'Không giới hạn câu hỏi' : `${p.max_questions_month.toLocaleString('vi-VN')} câu/tháng`}
                </div>
                <div className="text-[11px] font-bold text-[#008689] mt-0.5 tabular-nums">
                  {Number(p.token_limit ?? 200000) >= 999_999_999
                    ? 'Vô hạn tokens AI'
                    : `${Number(p.token_limit ?? 200000).toLocaleString('vi-VN')} tokens AI`}
                </div>
              </td>
              <td className="py-3 px-4 font-semibold text-slate-700 tabular-nums">
                {p.subscriber_count ?? 0} TK
              </td>
              <td className="py-3 px-4">
                <span
                  className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${
                    p.is_active ? 'text-emerald-700' : 'text-slate-400'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${p.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                  {p.is_active ? 'Đang mở bán' : 'Tạm dừng'}
                </span>
              </td>
              <td className="py-3 pl-4 pr-5 text-right">
                <div className="inline-flex items-center justify-end gap-0.5">
                  <button
                    type="button"
                    data-testid={`admin-payments-plan-edit-${p.code}-btn`}
                    onClick={() => setEditingPlan(p)}
                    title="Chỉnh sửa gói & đơn giá"
                    className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                  {(p.code || '').toUpperCase() !== 'FREE' && (
                    <button
                      type="button"
                      data-testid={`admin-payments-plan-delete-${p.code}-btn`}
                      onClick={() => onRequestDeletePlan(p)}
                      title="Xóa gói cước"
                      className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  </div>
);
