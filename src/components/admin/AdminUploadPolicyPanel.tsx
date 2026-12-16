import React, { useEffect, useState } from 'react';
import { Loader2, Save, ShieldCheck, Sliders, AlertTriangle, ExternalLink, Package } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  UploadPolicyConfig,
} from '../../utils/systemConfig';
import { PlanItem } from './adminTypes';

export interface AdminUploadPolicyPanelProps {
  initialPolicy?: UploadPolicyConfig;
  actorEmail?: string;
  onSaved?: (nextPolicy: UploadPolicyConfig) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onOpenPaymentsPlans?: () => void;
}

function clampInt(raw: string | number, min: number, max: number, fallback: number): number {
  const num = typeof raw === 'number' ? raw : parseInt(String(raw).trim(), 10);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

export const AdminUploadPolicyPanel: React.FC<AdminUploadPolicyPanelProps> = ({
  initialPolicy,
  actorEmail,
  onSaved,
  onShowToast,
  onOpenPaymentsPlans,
}) => {
  const [policy, setPolicy] = useState<UploadPolicyConfig>(
    () => initialPolicy || getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY
  );
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; isError?: boolean } | null>(null);

  useEffect(() => {
    if (initialPolicy) {
      setPolicy(initialPolicy);
      setDrafts({});
    }
  }, [initialPolicy]);

  useEffect(() => {
    let active = true;
    void Promise.all([
      initialPolicy ? Promise.resolve(null) : fetchPublicSystemConfig(),
      apiClient
        .fetch(`${API_BASE}/payment/plans?include_all=true`)
        .then((r) => (r.ok ? r.json() : null))
        .catch(() => null),
    ]).then(([cfg, plansRes]) => {
      if (!active) return;
      const loadedPlans: PlanItem[] = Array.isArray(plansRes?.plans)
        ? plansRes.plans
        : Array.isArray(plansRes)
        ? plansRes
        : [];
      setPlans([...loadedPlans].sort((a, b) => Number(a.price_vnd || 0) - Number(b.price_vnd || 0)));

      if (cfg?.upload_policy) {
        setPolicy((prev) => ({
          tiers: cfg.upload_policy!.tiers || prev.tiers,
          moderation: {
            ...DEFAULT_UPLOAD_POLICY.moderation,
            ...(cfg.upload_policy!.moderation || prev.moderation),
          },
        }));
      }
    });
    return () => {
      active = false;
    };
  }, [initialPolicy]);

  const getDraftValue = (field: keyof UploadPolicyConfig['moderation'], committedVal: number): string => {
    const dk = `mod:${field}`;
    return Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : String(committedVal);
  };

  const handleDraftChange = (field: keyof UploadPolicyConfig['moderation'], val: string) => {
    if (val === '' || /^\d+$/.test(val)) {
      setDrafts((prev) => ({ ...prev, [`mod:${field}`]: val }));
    }
  };

  const commitModField = (
    field: keyof UploadPolicyConfig['moderation'],
    min: number,
    max: number
  ) => {
    const dk = `mod:${field}`;
    const current = policy.moderation[field] ?? DEFAULT_UPLOAD_POLICY.moderation[field];
    const nextVal = clampInt(
      Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : current,
      min,
      max,
      current
    );
    setPolicy((prev) => ({
      ...prev,
      moderation: {
        ...prev.moderation,
        [field]: nextVal,
      },
    }));
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[dk];
      return next;
    });
  };

  const buildCommittedPolicy = (): UploadPolicyConfig => {
    const dm = policy.moderation;
    const modBounds: Record<keyof UploadPolicyConfig['moderation'], [number, number]> = {
      max_pdf_pages: [50, 10000],
      max_quarantined_files: [1, 100],
      simhash_threshold_pct: [50, 99],
      shingle_threshold_pct: [50, 99],
      strike_points_low: [1, 20],
      strike_points_high: [1, 20],
      strike_points_critical: [1, 20],
      cooldown_strike_points: [1, 20],
      cooldown_minutes: [1, 1440],
      lock_strike_points: [2, 30],
      lock_hours: [1, 720],
    };
    const nextMod = { ...DEFAULT_UPLOAD_POLICY.moderation, ...dm };
    (Object.keys(modBounds) as Array<keyof UploadPolicyConfig['moderation']>).forEach((field) => {
      const [mn, mx] = modBounds[field];
      const dk = `mod:${field}`;
      const fallback = dm[field] ?? DEFAULT_UPLOAD_POLICY.moderation[field];
      nextMod[field] = clampInt(
        Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : fallback,
        mn,
        mx,
        fallback
      );
    });
    return { tiers: policy.tiers, moderation: nextMod };
  };

  const handleSave = async () => {
    const committed = buildCommittedPolicy();
    if (committed.moderation.lock_strike_points < committed.moderation.cooldown_strike_points) {
      const msg = 'Điểm phạt Khóa TK phải lớn hơn hoặc bằng Điểm phạt Cooldown.';
      setFeedback({ text: msg, isError: true });
      onShowToast?.('error', 'Cấu hình ngưỡng chưa hợp lệ', msg);
      return;
    }

    setSaving(true);
    setFeedback(null);
    setPolicy(committed);
    setDrafts({});

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          upload_policy: committed,
          actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const errMsg = data?.detail || 'Không thể lưu cấu hình.';
        setFeedback({ text: `Lỗi: ${errMsg}`, isError: true });
        onShowToast?.('error', 'Lỗi lưu chính sách', errMsg);
        return;
      }

      let finalPolicy = committed;
      if (data?.config) {
        const synced = broadcastSystemConfig(data.config);
        if (synced.upload_policy) {
          finalPolicy = synced.upload_policy;
          setPolicy(synced.upload_policy);
        }
      } else {
        broadcastSystemConfig({ upload_policy: committed });
      }

      onSaved?.(finalPolicy);
      const okMsg = 'Đã lưu & áp dụng ngay quy tắc Cộng điểm Strike, Cooldown, Khóa TK và Ngưỡng kiểm duyệt toàn hệ thống.';
      setFeedback({ text: okMsg, isError: false });
      onShowToast?.('success', 'Đã lưu chính sách Bảo vệ', okMsg);
    } catch {
      const netErr = 'Không thể kết nối máy chủ để lưu chính sách.';
      setFeedback({ text: netErr, isError: true });
      onShowToast?.('error', 'Lỗi kết nối', netErr);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200 rounded-3xl p-6 shadow-2xs space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#008689]" />
              <span>Quy tắc Cộng điểm Strike &amp; Ngưỡng Kiểm duyệt Bảo vệ Tài nguyên</span>
            </h4>
            <p className="text-xs text-slate-500 mt-0.5">
              Cấu hình trực tiếp số điểm Strike cộng thêm cho từng mức vi phạm, ngưỡng Cooldown/Khóa tài khoản và độ nhạy lọc rác.
            </p>
          </div>

          <button
            type="button"
            data-testid="admin-upload-policy-save-btn"
            disabled={saving}
            onClick={() => void handleSave()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-60"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu &amp; Áp dụng Chính sách</span>
          </button>
        </div>

        {feedback && (
          <div
            className={`px-3.5 py-2.5 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
              feedback.isError
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-teal-50 border-teal-200 text-teal-800'
            }`}
          >
            {feedback.isError ? (
              <AlertTriangle className="w-4 h-4 shrink-0" />
            ) : (
              <ShieldCheck className="w-4 h-4 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
        )}

        {/* Nhóm 1: Điểm cộng Strike cho từng loại vi phạm */}
        <div className="p-4 rounded-2xl bg-amber-50/50 border border-amber-200/80 space-y-3">
          <div className="text-xs font-extrabold text-amber-900">
            Mức cộng điểm Strike 24h theo phân loại vi phạm (tự động cộng khi bị chặn tải lên)
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label htmlFor="admin-policy-strike-low-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Vi phạm Nhẹ (+Strike / lần)
              </label>
              <input
                id="admin-policy-strike-low-input"
                type="number"
                min={1}
                max={20}
                data-testid="admin-policy-strike-low-input"
                value={getDraftValue('strike_points_low', policy.moderation.strike_points_low ?? 1)}
                onChange={(e) => handleDraftChange('strike_points_low', e.target.value)}
                onBlur={() => commitModField('strike_points_low', 1, 20)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">Tài liệu lạc đề, rác nhẹ, sai cấu trúc</span>
            </div>
            <div>
              <label htmlFor="admin-policy-strike-high-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Vi phạm Nặng (+Strike / lần)
              </label>
              <input
                id="admin-policy-strike-high-input"
                type="number"
                min={1}
                max={20}
                data-testid="admin-policy-strike-high-input"
                value={getDraftValue('strike_points_high', policy.moderation.strike_points_high ?? 3)}
                onChange={(e) => handleDraftChange('strike_points_high', e.target.value)}
                onBlur={() => commitModField('strike_points_high', 1, 20)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">18+/NSFW, spam, né hash lặp lại</span>
            </div>
            <div>
              <label htmlFor="admin-policy-strike-critical-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Phá hoại hệ thống (+Strike / lần)
              </label>
              <input
                id="admin-policy-strike-critical-input"
                type="number"
                min={1}
                max={20}
                data-testid="admin-policy-strike-critical-input"
                value={getDraftValue('strike_points_critical', policy.moderation.strike_points_critical ?? 5)}
                onChange={(e) => handleDraftChange('strike_points_critical', e.target.value)}
                onBlur={() => commitModField('strike_points_critical', 1, 20)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-amber-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">ZIP-bomb, bom trang PDF &gt; trần</span>
            </div>
          </div>
        </div>

        {/* Nhóm 2 & 3: Ngưỡng Cooldown/Khóa & Kiểm duyệt tài nguyên */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
          <div>
            <label htmlFor="admin-policy-cooldown-pts-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Điểm phạt Cooldown
            </label>
            <input
              id="admin-policy-cooldown-pts-input"
              type="number"
              min={1}
              max={20}
              data-testid="admin-policy-cooldown-pts-input"
              value={getDraftValue('cooldown_strike_points', policy.moderation.cooldown_strike_points)}
              onChange={(e) => handleDraftChange('cooldown_strike_points', e.target.value)}
              onBlur={() => commitModField('cooldown_strike_points', 1, 20)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-cooldown-mins-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Thời gian Cooldown (phút)
            </label>
            <input
              id="admin-policy-cooldown-mins-input"
              type="number"
              min={1}
              max={1440}
              data-testid="admin-policy-cooldown-mins-input"
              value={getDraftValue('cooldown_minutes', policy.moderation.cooldown_minutes)}
              onChange={(e) => handleDraftChange('cooldown_minutes', e.target.value)}
              onBlur={() => commitModField('cooldown_minutes', 1, 1440)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-lock-pts-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Điểm phạt Khóa TK
            </label>
            <input
              id="admin-policy-lock-pts-input"
              type="number"
              min={2}
              max={30}
              data-testid="admin-policy-lock-pts-input"
              value={getDraftValue('lock_strike_points', policy.moderation.lock_strike_points)}
              onChange={(e) => handleDraftChange('lock_strike_points', e.target.value)}
              onBlur={() => commitModField('lock_strike_points', 2, 30)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-lock-hrs-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Thời gian Khóa TK (giờ)
            </label>
            <input
              id="admin-policy-lock-hrs-input"
              type="number"
              min={1}
              max={720}
              data-testid="admin-policy-lock-hrs-input"
              value={getDraftValue('lock_hours', policy.moderation.lock_hours)}
              onChange={(e) => handleDraftChange('lock_hours', e.target.value)}
              onBlur={() => commitModField('lock_hours', 1, 720)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-max-pdf-pages-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Trần trang PDF
            </label>
            <input
              id="admin-policy-max-pdf-pages-input"
              type="number"
              min={50}
              max={10000}
              data-testid="admin-policy-max-pdf-pages-input"
              value={getDraftValue('max_pdf_pages', policy.moderation.max_pdf_pages)}
              onChange={(e) => handleDraftChange('max_pdf_pages', e.target.value)}
              onBlur={() => commitModField('max_pdf_pages', 50, 10000)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-max-quarantine-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Cách ly tối đa
            </label>
            <input
              id="admin-policy-max-quarantine-input"
              type="number"
              min={1}
              max={100}
              data-testid="admin-policy-max-quarantine-input"
              value={getDraftValue('max_quarantined_files', policy.moderation.max_quarantined_files)}
              onChange={(e) => handleDraftChange('max_quarantined_files', e.target.value)}
              onBlur={() => commitModField('max_quarantined_files', 1, 100)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-simhash-pct-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Ngưỡng SimHash (%)
            </label>
            <input
              id="admin-policy-simhash-pct-input"
              type="number"
              min={50}
              max={99}
              data-testid="admin-policy-simhash-pct-input"
              value={getDraftValue('simhash_threshold_pct', policy.moderation.simhash_threshold_pct)}
              onChange={(e) => handleDraftChange('simhash_threshold_pct', e.target.value)}
              onBlur={() => commitModField('simhash_threshold_pct', 50, 99)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="admin-policy-shingle-pct-input" className="block text-[11px] text-slate-600 font-semibold mb-1">
              Ngưỡng Shingle (%)
            </label>
            <input
              id="admin-policy-shingle-pct-input"
              type="number"
              min={50}
              max={99}
              data-testid="admin-policy-shingle-pct-input"
              value={getDraftValue('shingle_threshold_pct', policy.moderation.shingle_threshold_pct)}
              onChange={(e) => handleDraftChange('shingle_threshold_pct', e.target.value)}
              onBlur={() => commitModField('shingle_threshold_pct', 50, 99)}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
            />
          </div>
        </div>
      </div>

      {/* Bảng tham chiếu một nguồn duy nhất từ Tài chính & Token AI -> Gói cước */}
      <div className="bg-white border border-slate-200 rounded-3xl p-5 shadow-2xs space-y-3">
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
                Tối đa <strong>{p.max_upload_mb ?? (p.code === 'FREE' ? 15 : p.code === 'ENTERPRISE' ? 100 : 50)}MB/tệp</strong> •{' '}
                <strong>{p.max_documents >= 999999 ? 'Không giới hạn' : `${p.max_documents} file`}</strong> •{' '}
                {p.upload_burst_2m ?? (p.code === 'FREE' ? 3 : p.code === 'ENTERPRISE' ? 15 : 5)}/2p •{' '}
                {p.upload_hourly ?? (p.code === 'FREE' ? 10 : p.code === 'ENTERPRISE' ? 100 : 25)}/1h
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
