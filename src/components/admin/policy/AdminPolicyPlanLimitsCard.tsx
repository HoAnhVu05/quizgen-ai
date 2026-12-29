import React from 'react';
import { ExternalLink, Package } from 'lucide-react';
import { PlanItem } from '../adminTypes';

export interface AdminPolicyPlanLimitsCardProps {
  plans: PlanItem[];
  onOpenPaymentsPlans?: () => void;
}

export const AdminPolicyPlanLimitsCard: React.FC<AdminPolicyPlanLimitsCardProps> = ({
  plans,
  onOpenPaymentsPlans,
}) => (
  <div className="bg-white border border-slate-200 rounded-3xl p-5 shadow-sm space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <Package className="w-4 h-4 text-[#008689]" />
        <div>
          <h5 className="text-xs font-extrabold text-slate-900">
            Hạn mức Upload theo Gói cước (đồng bộ 1 nguồn từ Tài chính &amp; Token AI)
          </h5>
          <p className="text-[11px] text-slate-500">
            Số giáo trình tối đa, MB/tệp và giới hạn tốc độ tải được cấu hình trực tiếp trên từng Gói cước để tránh trùng lặp.
          </p>
        </div>
      </div>
      {onOpenPaymentsPlans && (
        <button
          type="button"
          data-testid="admin-policy-goto-payments-btn"
          onClick={onOpenPaymentsPlans}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-xs font-bold cursor-pointer transition-colors"
        >
          <span>Chỉnh hạn mức ở Tài chính &amp; Gói cước</span>
          <ExternalLink className="w-3.5 h-3.5" />
        </button>
      )}
    </div>

    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
      {plans.map((p) => (
        <div key={p.id} className="px-3.5 py-2.5 rounded-2xl bg-slate-50 border border-slate-200/80 flex flex-col gap-1">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-slate-800 truncate" title={`${p.name} (${p.code})`}>
              {p.name}
            </span>
            <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-mono font-bold text-slate-600 shrink-0">
              {p.code}
            </span>
          </div>
          <div className="text-[11px] text-slate-600 tabular-nums">
            Tối đa <strong>{p.max_upload_mb ?? (p.code === 'FREE' ? 15 : p.code === 'ENTERPRISE' ? 80 : 50)}MB/tệp</strong> •{' '}
            <strong>{p.max_documents >= 999999 ? 'Không giới hạn' : `${p.max_documents} file`}</strong> •{' '}
            {p.upload_burst_2m ?? (p.code === 'FREE' ? 3 : p.code === 'ENTERPRISE' ? 15 : 5)}/2p •{' '}
            {p.upload_hourly ?? (p.code === 'FREE' ? 10 : p.code === 'ENTERPRISE' ? 100 : 25)}/1h
          </div>
        </div>
      ))}
    </div>
  </div>
);
