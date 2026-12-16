import React, { useEffect, useMemo, useState } from 'react';
import { Loader2, Save, ShieldCheck, Sliders, AlertTriangle } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  UploadPolicyConfig,
  UploadTierPolicy,
} from '../../utils/systemConfig';
import { PlanItem } from './adminTypes';

export interface AdminUploadPolicyPanelProps {
  initialPolicy?: UploadPolicyConfig;
  actorEmail?: string;
  onSaved?: (nextPolicy: UploadPolicyConfig) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

interface DynamicTierCard {
  tierKey: string;
  domSlug: string;
  label: string;
  planCode: string;
  planId?: string;
  priceVnd?: number;
  isActive?: boolean;
}

const DEFAULT_PAID_TIER: UploadTierPolicy = DEFAULT_UPLOAD_POLICY.tiers.pro;

function clampInt(raw: string | number, min: number, max: number, fallback: number): number {
  const num = typeof raw === 'number' ? raw : parseInt(String(raw).trim(), 10);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

function canonicalTierKeyForPlan(code: string): { tierKey: string; domSlug: string } {
  const upper = (code || '').trim().toUpperCase();
  if (upper === 'FREE') return { tierKey: 'free', domSlug: 'free' };
  if (upper === 'PRO' || upper === 'PRO_MONTH' || upper === 'STANDARD') {
    return { tierKey: 'pro', domSlug: 'pro' };
  }
  if (upper === 'ENTERPRISE') return { tierKey: 'enterprise', domSlug: 'enterprise' };
  return {
    tierKey: upper,
    domSlug: upper.toLowerCase().replace(/[^a-z0-9_-]/g, '-'),
  };
}

export const AdminUploadPolicyPanel: React.FC<AdminUploadPolicyPanelProps> = ({
  initialPolicy,
  actorEmail,
  onSaved,
  onShowToast,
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
      setPlans(loadedPlans);

      if (cfg?.upload_policy) {
        setPolicy((prev) => {
          const mergedTiers: UploadPolicyConfig['tiers'] = {
            ...cfg.upload_policy!.tiers,
          };
          for (const p of loadedPlans) {
            const { tierKey } = canonicalTierKeyForPlan(p.code);
            if (!mergedTiers[tierKey]) {
              mergedTiers[tierKey] = {
                max_mb: p.max_upload_mb ?? (p.price_vnd >= 500000 ? 100 : DEFAULT_PAID_TIER.max_mb),
                max_docs: p.max_documents ?? DEFAULT_PAID_TIER.max_docs,
                burst_2m: p.upload_burst_2m ?? DEFAULT_PAID_TIER.burst_2m,
                hourly: p.upload_hourly ?? DEFAULT_PAID_TIER.hourly,
              };
            } else if (tierKey !== 'free' && tierKey !== 'pro' && tierKey !== 'enterprise') {
              mergedTiers[tierKey] = {
                max_mb: p.max_upload_mb ?? mergedTiers[tierKey].max_mb,
                max_docs: p.max_documents ?? mergedTiers[tierKey].max_docs,
                burst_2m: p.upload_burst_2m ?? mergedTiers[tierKey].burst_2m,
                hourly: p.upload_hourly ?? mergedTiers[tierKey].hourly,
              };
            }
          }
          return {
            tiers: mergedTiers,
            moderation: cfg.upload_policy!.moderation || prev.moderation,
          };
        });
      }
    });
    return () => {
      active = false;
    };
  }, [initialPolicy]);

  const tierCards = useMemo<DynamicTierCard[]>(() => {
    const cards: DynamicTierCard[] = [];
    const seenKeys = new Set<string>();

    const sortedPlans = [...plans].sort((a, b) => Number(a.price_vnd || 0) - Number(b.price_vnd || 0));
    for (const p of sortedPlans) {
      const { tierKey, domSlug } = canonicalTierKeyForPlan(p.code);
      if (seenKeys.has(tierKey)) continue;
      seenKeys.add(tierKey);
      cards.push({
        tierKey,
        domSlug,
        label:
          tierKey === 'free'
            ? 'Gói Miễn Phí (Free)'
            : tierKey === 'pro'
            ? `Gói ${p.name || 'PRO'} (${p.code})`
            : tierKey === 'enterprise'
            ? 'Gói Enterprise / Bộ môn'
            : `${p.name} (${p.code})`,
        planCode: p.code,
        planId: p.id,
        priceVnd: p.price_vnd,
        isActive: p.is_active,
      });
    }

    const fallbackOrder: Array<{ key: string; label: string; code: string }> = [
      { key: 'free', label: 'Gói Miễn Phí (Free)', code: 'FREE' },
      { key: 'pro', label: 'Gói PRO', code: 'PRO_MONTH' },
      { key: 'enterprise', label: 'Gói Enterprise / Bộ môn', code: 'ENTERPRISE' },
    ];
    for (const fb of fallbackOrder) {
      if (!seenKeys.has(fb.key)) {
        seenKeys.add(fb.key);
        cards.push({
          tierKey: fb.key,
          domSlug: fb.key,
          label: fb.label,
          planCode: fb.code,
        });
      }
    }
    return cards;
  }, [plans]);

  const getTierValues = (tierKey: string): UploadTierPolicy => {
    const t = policy.tiers[tierKey];
    if (t) return t;
    if (tierKey === 'free') return DEFAULT_UPLOAD_POLICY.tiers.free;
    if (tierKey === 'enterprise' || tierKey.includes('ENTERPRISE')) return DEFAULT_UPLOAD_POLICY.tiers.enterprise;
    return DEFAULT_PAID_TIER;
  };

  const getDraftValue = (draftKey: string, committedVal: number): string =>
    Object.prototype.hasOwnProperty.call(drafts, draftKey) ? drafts[draftKey] : String(committedVal);

  const handleDraftChange = (draftKey: string, val: string) => {
    if (val === '' || /^\d+$/.test(val)) {
      setDrafts((prev) => ({ ...prev, [draftKey]: val }));
    }
  };

  const commitTierField = (
    tierKey: string,
    field: keyof UploadTierPolicy,
    min: number,
    max: number
  ) => {
    const draftKey = `tier:${tierKey}:${field}`;
    const current = getTierValues(tierKey)[field];
    const nextVal = clampInt(
      Object.prototype.hasOwnProperty.call(drafts, draftKey) ? drafts[draftKey] : current,
      min,
      max,
      current
    );
    setPolicy((prev) => ({
      ...prev,
      tiers: {
        ...prev.tiers,
        [tierKey]: {
          ...getTierValues(tierKey),
          [field]: nextVal,
        },
      },
    }));
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[draftKey];
      return next;
    });
  };

  const commitModField = (
    field: keyof UploadPolicyConfig['moderation'],
    min: number,
    max: number
  ) => {
    const draftKey = `mod:${field}`;
    const current = policy.moderation[field];
    const nextVal = clampInt(
      Object.prototype.hasOwnProperty.call(drafts, draftKey) ? drafts[draftKey] : current,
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
      delete next[draftKey];
      return next;
    });
  };

  const buildCommittedPolicy = (): UploadPolicyConfig => {
    const committedTiers: UploadPolicyConfig['tiers'] = {
      free: { ...getTierValues('free') },
      pro: { ...getTierValues('pro') },
      enterprise: { ...getTierValues('enterprise') },
    };
    const allKeys = new Set<string>([
      ...Object.keys(policy.tiers),
      ...tierCards.map((c) => c.tierKey),
    ]);
    const fieldBounds: Record<keyof UploadTierPolicy, [number, number]> = {
      max_mb: [1, 500],
      max_docs: [1, 999999],
      burst_2m: [1, 200],
      hourly: [1, 2000],
    };
    for (const tk of allKeys) {
      const base = getTierValues(tk);
      const nextTier: UploadTierPolicy = { ...base };
      (Object.keys(fieldBounds) as Array<keyof UploadTierPolicy>).forEach((field) => {
        const [mn, mx] = fieldBounds[field];
        const dk = `tier:${tk}:${field}`;
        nextTier[field] = clampInt(
          Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : base[field],
          mn,
          mx,
          base[field]
        );
      });
      committedTiers[tk] = nextTier;
    }

    const dm = policy.moderation;
    const modBounds: Record<keyof UploadPolicyConfig['moderation'], [number, number]> = {
      max_pdf_pages: [50, 10000],
      max_quarantined_files: [1, 100],
      simhash_threshold_pct: [50, 99],
      shingle_threshold_pct: [50, 99],
      cooldown_strike_points: [1, 20],
      cooldown_minutes: [1, 1440],
      lock_strike_points: [2, 30],
      lock_hours: [1, 720],
    };
    const nextMod = { ...dm };
    (Object.keys(modBounds) as Array<keyof UploadPolicyConfig['moderation']>).forEach((field) => {
      const [mn, mx] = modBounds[field];
      const dk = `mod:${field}`;
      nextMod[field] = clampInt(
        Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : dm[field],
        mn,
        mx,
        dm[field]
      );
    });

    return { tiers: committedTiers, moderation: nextMod };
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

      // Đồng bộ ngược các gói tương ứng sang bảng payments.plans nếu có planId
      const planUpdates = plans.map((plan) => {
        const { tierKey } = canonicalTierKeyForPlan(plan.code);
        const tierVals = committed.tiers[tierKey];
        if (!tierVals) return Promise.resolve();
        return apiClient
          .fetch(`${API_BASE}/payment/plans/${encodeURIComponent(plan.id)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              max_documents: tierVals.max_docs,
              max_upload_mb: tierVals.max_mb,
              upload_burst_2m: tierVals.burst_2m,
              upload_hourly: tierVals.hourly,
            }),
          })
          .catch(() => null);
      });
      await Promise.allSettled(planUpdates);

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
      const okMsg = 'Đã lưu & đồng bộ Chính sách Upload (cho mọi gói động) và Ngưỡng Kiểm duyệt toàn hệ thống.';
      setFeedback({ text: okMsg, isError: false });
      onShowToast?.('success', 'Đã lưu chính sách Upload', okMsg);
    } catch {
      const netErr = 'Không thể kết nối máy chủ để lưu chính sách.';
      setFeedback({ text: netErr, isError: true });
      onShowToast?.('error', 'Lỗi kết nối', netErr);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-3xl p-6 shadow-2xs space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#008689]" />
            <span>Chính sách Hạn mức Gói Upload ({tierCards.length} gói) &amp; Ngưỡng Kiểm duyệt</span>
          </h4>
          <p className="text-xs text-slate-500 mt-0.5">
            Tự động đồng bộ với danh sách gói từ Tài chính &amp; Token AI (bao gồm gói tạo mới) và áp dụng 100% ở cổng tải tài liệu.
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

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {tierCards.map((card) => {
          const t = getTierValues(card.tierKey);
          return (
            <div key={card.tierKey} className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold text-slate-800 truncate" title={card.label}>
                  {card.label}
                </span>
                {card.isActive === false && (
                  <span className="px-1.5 py-0.5 rounded bg-slate-200 text-slate-600 text-[10px] font-bold shrink-0">
                    Đang ẩn
                  </span>
                )}
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa MB / tệp</span>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    data-testid={`admin-policy-${card.domSlug}-max-mb-input`}
                    value={getDraftValue(`tier:${card.tierKey}:max_mb`, t.max_mb)}
                    onChange={(e) => handleDraftChange(`tier:${card.tierKey}:max_mb`, e.target.value)}
                    onBlur={() => commitTierField(card.tierKey, 'max_mb', 1, 500)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Số giáo trình</span>
                  <input
                    type="number"
                    min={1}
                    max={999999}
                    data-testid={`admin-policy-${card.domSlug}-max-docs-input`}
                    value={getDraftValue(`tier:${card.tierKey}:max_docs`, t.max_docs)}
                    onChange={(e) => handleDraftChange(`tier:${card.tierKey}:max_docs`, e.target.value)}
                    onBlur={() => commitTierField(card.tierKey, 'max_docs', 1, 999999)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa / 2 phút</span>
                  <input
                    type="number"
                    min={1}
                    max={200}
                    data-testid={`admin-policy-${card.domSlug}-burst-input`}
                    value={getDraftValue(`tier:${card.tierKey}:burst_2m`, t.burst_2m)}
                    onChange={(e) => handleDraftChange(`tier:${card.tierKey}:burst_2m`, e.target.value)}
                    onBlur={() => commitTierField(card.tierKey, 'burst_2m', 1, 200)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa / 1 giờ</span>
                  <input
                    type="number"
                    min={1}
                    max={2000}
                    data-testid={`admin-policy-${card.domSlug}-hourly-input`}
                    value={getDraftValue(`tier:${card.tierKey}:hourly`, t.hourly)}
                    onChange={(e) => handleDraftChange(`tier:${card.tierKey}:hourly`, e.target.value)}
                    onBlur={() => commitTierField(card.tierKey, 'hourly', 1, 2000)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Trần trang PDF</span>
          <input
            type="number"
            min={50}
            max={10000}
            data-testid="admin-policy-max-pdf-pages-input"
            value={getDraftValue('mod:max_pdf_pages', policy.moderation.max_pdf_pages)}
            onChange={(e) => handleDraftChange('mod:max_pdf_pages', e.target.value)}
            onBlur={() => commitModField('max_pdf_pages', 50, 10000)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Cách ly tối đa</span>
          <input
            type="number"
            min={1}
            max={100}
            data-testid="admin-policy-max-quarantine-input"
            value={getDraftValue('mod:max_quarantined_files', policy.moderation.max_quarantined_files)}
            onChange={(e) => handleDraftChange('mod:max_quarantined_files', e.target.value)}
            onBlur={() => commitModField('max_quarantined_files', 1, 100)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Ngưỡng SimHash (%)</span>
          <input
            type="number"
            min={50}
            max={99}
            data-testid="admin-policy-simhash-pct-input"
            value={getDraftValue('mod:simhash_threshold_pct', policy.moderation.simhash_threshold_pct)}
            onChange={(e) => handleDraftChange('mod:simhash_threshold_pct', e.target.value)}
            onBlur={() => commitModField('simhash_threshold_pct', 50, 99)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Ngưỡng Shingle (%)</span>
          <input
            type="number"
            min={50}
            max={99}
            data-testid="admin-policy-shingle-pct-input"
            value={getDraftValue('mod:shingle_threshold_pct', policy.moderation.shingle_threshold_pct)}
            onChange={(e) => handleDraftChange('mod:shingle_threshold_pct', e.target.value)}
            onBlur={() => commitModField('shingle_threshold_pct', 50, 99)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Điểm phạt Cooldown</span>
          <input
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-cooldown-pts-input"
            value={getDraftValue('mod:cooldown_strike_points', policy.moderation.cooldown_strike_points)}
            onChange={(e) => handleDraftChange('mod:cooldown_strike_points', e.target.value)}
            onBlur={() => commitModField('cooldown_strike_points', 1, 20)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Thời gian Cooldown (phút)</span>
          <input
            type="number"
            min={1}
            max={1440}
            data-testid="admin-policy-cooldown-mins-input"
            value={getDraftValue('mod:cooldown_minutes', policy.moderation.cooldown_minutes)}
            onChange={(e) => handleDraftChange('mod:cooldown_minutes', e.target.value)}
            onBlur={() => commitModField('cooldown_minutes', 1, 1440)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Điểm phạt Khóa TK</span>
          <input
            type="number"
            min={2}
            max={30}
            data-testid="admin-policy-lock-pts-input"
            value={getDraftValue('mod:lock_strike_points', policy.moderation.lock_strike_points)}
            onChange={(e) => handleDraftChange('mod:lock_strike_points', e.target.value)}
            onBlur={() => commitModField('lock_strike_points', 2, 30)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Thời gian Khóa TK (giờ)</span>
          <input
            type="number"
            min={1}
            max={720}
            data-testid="admin-policy-lock-hrs-input"
            value={getDraftValue('mod:lock_hours', policy.moderation.lock_hours)}
            onChange={(e) => handleDraftChange('mod:lock_hours', e.target.value)}
            onBlur={() => commitModField('lock_hours', 1, 720)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
      </div>
    </div>
  );
};
