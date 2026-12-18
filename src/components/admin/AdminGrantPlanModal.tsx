import React, { useEffect, useState } from 'react';
import { X, Crown, Calendar, Sparkles, Check } from 'lucide-react';
import { UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { PlanItem } from './adminTypes';

export interface GrantPlanPayload {
  userId: string;
  userEmail: string;
  planTier: string;
  durationDays: number; // 0 means permanent
  customQuotaExams: number; // -1 means unlimited
  customQuotaStorageMb: number;
  reason?: string;
}

export interface AdminGrantPlanModalProps {
  user: UserProfile;
  isOpen: boolean;
  onClose: () => void;
  onGrantPlan: (payload: GrantPlanPayload) => Promise<void>;
}

interface GrantPlanOption {
  id: string;
  name: string;
  desc: string;
  color: string;
  activeColor: string;
  defaultExams: number;
  defaultStorage: number;
  defaultDuration: string;
  isActive?: boolean;
}

const DEFAULT_FALLBACK_PLAN_OPTIONS: GrantPlanOption[] = [
  {
    id: 'FREE',
    name: 'Gói Trải Nghiệm (Free)',
    desc: '3 giáo trình (≤ 15MB/tệp), 50 câu hỏi AI & 2 đề thi/tháng',
    color: 'border-slate-200 bg-slate-50 text-slate-700',
    activeColor: 'border-slate-400 bg-slate-100 ring-2 ring-slate-400',
    defaultExams: 2,
    defaultStorage: 100,
    defaultDuration: '30d',
  },
  {
    id: 'PRO_MONTH',
    name: 'Gói PRO Giảng Viên (1 Tháng)',
    desc: 'Giáo trình không giới hạn (≤ 50MB/tệp), 1.000 câu/tháng, 4 mức tư duy Bloom',
    color: 'border-teal-200 bg-teal-50 text-[#008689]',
    activeColor: 'border-[#008689] bg-teal-50/80 ring-2 ring-[#008689]',
    defaultExams: 100,
    defaultStorage: 2048,
    defaultDuration: '30d',
  },
  {
    id: 'PRO_YEAR',
    name: 'Gói PRO Giảng Viên (1 Năm)',
    desc: 'Đầy đủ đặc quyền PRO (≤ 50MB/tệp), RAG chuyên sâu, thời hạn trọn 365 ngày',
    color: 'border-indigo-200 bg-indigo-50 text-indigo-700',
    activeColor: 'border-indigo-500 bg-indigo-50/80 ring-2 ring-indigo-500',
    defaultExams: 500,
    defaultStorage: 5120,
    defaultDuration: '365d',
  },
  {
    id: 'ENTERPRISE',
    name: 'Gói Bộ Môn / Viện (Enterprise)',
    desc: 'Tải tệp lớn (≤ 80MB/tệp), không giới hạn câu hỏi & đề thi, ngân hàng dùng chung',
    color: 'border-amber-200 bg-amber-50 text-amber-900',
    activeColor: 'border-amber-500 bg-amber-50/80 ring-2 ring-amber-500',
    defaultExams: -1,
    defaultStorage: 10240,
    defaultDuration: '365d',
  },
];

function getDefaultMbForCode(code: string): number {
  if (code === 'FREE') return 15;
  if (code === 'ENTERPRISE') return 80;
  return 50;
}

function getStyleForPlanCode(code: string): { color: string; activeColor: string } {
  if (code === 'FREE') {
    return {
      color: 'border-slate-200 bg-slate-50 text-slate-700',
      activeColor: 'border-slate-400 bg-slate-100 ring-2 ring-slate-400',
    };
  }
  if (code === 'PRO_YEAR') {
    return {
      color: 'border-indigo-200 bg-indigo-50 text-indigo-700',
      activeColor: 'border-indigo-500 bg-indigo-50/80 ring-2 ring-indigo-500',
    };
  }
  if (code === 'ENTERPRISE') {
    return {
      color: 'border-amber-200 bg-amber-50 text-amber-900',
      activeColor: 'border-amber-500 bg-amber-50/80 ring-2 ring-amber-500',
    };
  }
  if (code === 'PRO_MONTH' || code === 'PRO') {
    return {
      color: 'border-teal-200 bg-teal-50 text-[#008689]',
      activeColor: 'border-[#008689] bg-teal-50/80 ring-2 ring-[#008689]',
    };
  }
  return {
    color: 'border-violet-200 bg-violet-50 text-violet-800',
    activeColor: 'border-violet-500 bg-violet-50/80 ring-2 ring-violet-500',
  };
}

function mapLivePlanToOption(p: PlanItem): GrantPlanOption {
  const code = String(p.code || '').trim().toUpperCase();
  const maxMb = Number(p.max_upload_mb) > 0 ? Number(p.max_upload_mb) : getDefaultMbForCode(code);
  const docsLabel = p.max_documents >= 999999 ? 'Giáo trình không giới hạn' : `${p.max_documents} giáo trình`;
  const examsLabel = p.max_exams_month >= 999999 ? 'Không giới hạn đề thi' : `${p.max_exams_month} đề thi/tháng`;
  const qLabel =
    p.max_questions_month >= 999999
      ? 'Không giới hạn câu hỏi'
      : `${Number(p.max_questions_month || 0).toLocaleString('vi-VN')} câu/tháng`;
  const { color, activeColor } = getStyleForPlanCode(code);
  const dur =
    code === 'FREE' || p.duration_days === 0
      ? 'permanent'
      : p.duration_days >= 365
      ? '365d'
      : p.duration_days >= 90
      ? '90d'
      : p.duration_days <= 7
      ? '7d'
      : '30d';
  const defaultStorage =
    code === 'FREE' ? 100 : code === 'ENTERPRISE' ? 10240 : code === 'PRO_YEAR' ? 5120 : 2048;

  return {
    id: code,
    name: p.name || code,
    desc: `${docsLabel} (≤ ${maxMb}MB/tệp) • ${qLabel} • ${examsLabel}`,
    color,
    activeColor,
    defaultExams: p.max_exams_month >= 999999 ? -1 : p.max_exams_month,
    defaultStorage,
    defaultDuration: dur,
    isActive: p.is_active !== false,
  };
}

export const AdminGrantPlanModal: React.FC<AdminGrantPlanModalProps> = ({
  user,
  isOpen,
  onClose,
  onGrantPlan,
}) => {
  const getInitialPlan = (tier?: string) => {
    const raw = (tier || '').trim().toUpperCase();
    if (!raw) return 'PRO_MONTH';
    if (raw === 'PRO') return 'PRO_MONTH';
    return raw;
  };

  const [selectedPlan, setSelectedPlan] = useState<string>(getInitialPlan(user.planTier));
  const [durationOption, setDurationOption] = useState<string>('30d');
  const [customQuotaExams, setCustomQuotaExams] = useState<number>(100);
  const [customQuotaStorageMb, setCustomQuotaStorageMb] = useState<number>(2048);
  const [reason, setReason] = useState<string>('Đặc quyền Ban Giám hiệu / Quản trị viên cấp');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [planOptions, setPlanOptions] = useState<GrantPlanOption[]>(DEFAULT_FALLBACK_PLAN_OPTIONS);
  const [loadingPlans, setLoadingPlans] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setSelectedPlan(getInitialPlan(user.planTier));
    let active = true;
    setLoadingPlans(true);
    void apiClient
      .fetch(`${API_BASE}/payment/plans?include_all=true`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active) return;
        const rawPlans: PlanItem[] = Array.isArray(data?.plans)
          ? data.plans
          : Array.isArray(data)
          ? data
          : [];
        if (rawPlans.length > 0) {
          const mapped = rawPlans
            .filter((p) => Boolean(p?.code))
            .map(mapLivePlanToOption);
          if (mapped.length > 0) {
            setPlanOptions(mapped);
          }
        }
      })
      .catch(() => {
        // Fallback cleanly to default 4 plans when offline
      })
      .finally(() => {
        if (active) setLoadingPlans(false);
      });
    return () => {
      active = false;
    };
  }, [isOpen, user.id, user.planTier]);

  if (!isOpen) return null;

  const handleSelectPlan = (planId: string) => {
    setSelectedPlan(planId);
    const matched = planOptions.find((p) => p.id === planId);
    if (matched) {
      setCustomQuotaExams(matched.defaultExams);
      setCustomQuotaStorageMb(matched.defaultStorage);
      if (planId === 'FREE') {
        setDurationOption('permanent');
      } else if (matched.defaultDuration) {
        setDurationOption(matched.defaultDuration);
      }
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      let days = 30;
      if (selectedPlan === 'FREE' || durationOption === 'permanent') days = 0;
      else if (durationOption === '7d') days = 7;
      else if (durationOption === '30d') days = 30;
      else if (durationOption === '90d') days = 90;
      else if (durationOption === '365d') days = 365;

      await onGrantPlan({
        userId: user.id,
        userEmail: user.email,
        planTier: selectedPlan,
        durationDays: days,
        customQuotaExams,
        customQuotaStorageMb,
        reason: reason.trim(),
      });
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      data-testid="admin-grant-plan-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150"
    >
      <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="bg-gradient-to-r from-amber-50 via-teal-50 to-emerald-50 px-6 py-5 border-b border-slate-200/80 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-amber-500 text-white flex items-center justify-center shadow-xs">
              <Crown className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Cấp &amp; Tùy Biến Gói Dịch Vụ
              </h3>
              <p className="text-xs text-slate-600">
                Áp dụng đặc quyền cho: <span className="font-semibold text-slate-800">{user.fullName || user.email}</span>
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-grant-plan-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-white/80 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Content Form */}
        <form onSubmit={(e) => void handleSubmit(e)} className="p-6 space-y-5 overflow-y-auto flex-1">
          {/* User Profile Mini Bar */}
          <div className="bg-slate-50 border border-slate-200/70 rounded-2xl p-3.5 flex items-center justify-between text-xs">
            <div>
              <div className="font-bold text-slate-800">{user.fullName || 'Giảng viên'}</div>
              <div className="text-slate-500 font-mono text-[11px]">{user.email}</div>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-slate-500 uppercase font-semibold">Gói hiện tại</span>
              <div className="font-bold text-[#008689] uppercase tracking-wide">
                {user.planTier || 'FREE'}
              </div>
            </div>
          </div>

          {/* 1. Chọn Gói */}
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Crown className="w-3.5 h-3.5 text-amber-500" />
                <span>1. Chọn Cấp Gói Dịch Vụ</span>
              </label>
              {loadingPlans && (
                <span className="text-[10px] font-semibold text-slate-400">Đang đồng bộ gói cước...</span>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {planOptions.map((opt) => (
                <div
                  key={opt.id}
                  role="button"
                  data-testid={`admin-grant-plan-tier-${opt.id}-card`}
                  onClick={() => handleSelectPlan(opt.id)}
                  className={`p-3 rounded-2xl border cursor-pointer transition-all ${
                    selectedPlan === opt.id ? opt.activeColor : `${opt.color} hover:bg-white`
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-bold text-xs truncate">
                      {opt.name}
                      {opt.isActive === false ? ' (Tạm dừng)' : ''}
                    </span>
                    {selectedPlan === opt.id && <Check className="w-4 h-4 text-emerald-600 shrink-0" />}
                  </div>
                  <p className="text-[11px] text-slate-600 mt-1 leading-snug">{opt.desc}</p>
                </div>
              ))}
            </div>
          </div>

          {/* 2. Thời hạn hiệu lực */}
          <div className="space-y-2">
            <label className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5 text-sky-600" />
              <span>2. Thời Hạn Hiệu Lực</span>
            </label>
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
              {[
                { id: '7d', label: '7 ngày' },
                { id: '30d', label: '30 ngày' },
                { id: '90d', label: '90 ngày' },
                { id: '365d', label: '1 năm' },
                { id: 'permanent', label: 'Vĩnh viễn' },
              ].map((dur) => (
                <button
                  type="button"
                  key={dur.id}
                  data-testid={`admin-grant-plan-dur-${dur.id}-btn`}
                  onClick={() => setDurationOption(dur.id)}
                  className={`py-2 px-1 text-xs font-semibold rounded-xl border transition-all text-center ${
                    durationOption === dur.id
                      ? 'bg-[#008689] text-white border-[#008689] shadow-xs'
                      : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  {dur.label}
                </button>
              ))}
            </div>
          </div>

          {/* 3. Tùy biến Quota (Số đề thi & Dung lượng) */}
          <div className="space-y-2">
            <label className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-purple-600" />
              <span>3. Tùy Biến Quota Đặc Quyền (Override)</span>
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3">
                <span className="text-[11px] font-semibold text-slate-600 block mb-1">
                  Số đề thi AI/tháng (-1 = Không giới hạn):
                </span>
                <input
                  type="number"
                  data-testid="admin-grant-plan-quota-exams-input"
                  value={customQuotaExams}
                  onChange={(e) => setCustomQuotaExams(parseInt(e.target.value, 10) || 0)}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-1.5 text-sm font-bold text-slate-800 outline-none focus:border-[#008689]"
                />
              </div>

              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3">
                <span className="text-[11px] font-semibold text-slate-600 block mb-1">
                  Dung lượng giáo trình RAG (MB):
                </span>
                <input
                  type="number"
                  data-testid="admin-grant-plan-quota-storage-input"
                  value={customQuotaStorageMb}
                  onChange={(e) => setCustomQuotaStorageMb(parseInt(e.target.value, 10) || 0)}
                  className="w-full bg-white border border-slate-200 rounded-xl px-3 py-1.5 text-sm font-bold text-slate-800 outline-none focus:border-[#008689]"
                />
              </div>
            </div>
          </div>

          {/* 4. Lý do cấp gói */}
          <div className="space-y-1.5">
            <label className="text-xs font-bold uppercase tracking-wider text-slate-700">
              4. Ghi Chú / Lý Do Cấp Gói (Lưu Nhật Ký Kiểm Toán)
            </label>
            <input
              type="text"
              data-testid="admin-grant-plan-reason-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="VD: Cấp gói cho Chủ nhiệm đề tài NCKH cấp Bộ..."
              className="w-full bg-white border border-slate-200 rounded-xl px-3.5 py-2 text-xs text-slate-800 outline-none focus:border-[#008689]"
            />
          </div>

          {/* Footer Actions */}
          <div className="pt-2 flex items-center justify-end gap-3 border-t border-slate-100">
            <button
              type="button"
              data-testid="admin-grant-plan-cancel-btn"
              onClick={onClose}
              disabled={isSubmitting}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100 transition-colors"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="admin-grant-plan-submit-btn"
              disabled={isSubmitting}
              className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-md shadow-teal-700/20 transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
            >
              <Crown className="w-4 h-4" />
              <span>{isSubmitting ? 'Đang cập nhật...' : 'Xác Nhận Cấp Gói'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
