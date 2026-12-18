import React, { useEffect, useState } from 'react';
import { Loader2, Save, ShieldCheck, Sliders, AlertTriangle, ExternalLink, Package } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../utils/systemConfig';
import { PlanItem } from './adminTypes';

type ExtendedModerationPolicy = UploadPolicyConfig['moderation'] & {
  max_ocr_pages_per_doc?: number;
  confirm_ocr_threshold_pages?: number;
  ocr_max_seconds_per_doc?: number;
  pending_ocr_confirm_limit?: number;
  nsfw_guard_enabled?: boolean;
  nsfw_onnx_threshold_pct?: number;
  ai_moderation_enabled?: boolean;
  worker_dispatch_enabled?: boolean;
  worker_lease_ttl_seconds?: number;
  worker_max_attempts?: number;
  worker_auto_retry_on_fail?: boolean;
};

type ExtendedUploadPolicy = Omit<UploadPolicyConfig, 'moderation'> & {
  moderation: ExtendedModerationPolicy;
};

const EXTENDED_MODERATION_DEFAULTS = {
  max_ocr_pages_per_doc: 300,
  confirm_ocr_threshold_pages: 10,
  ocr_max_seconds_per_doc: 1800,
  pending_ocr_confirm_limit: 3,
  nsfw_guard_enabled: true,
  nsfw_onnx_threshold_pct: 35,
  ai_moderation_enabled: true,
};

type NumericModerationField =
  | 'max_pdf_pages'
  | 'max_quarantined_files'
  | 'simhash_threshold_pct'
  | 'shingle_threshold_pct'
  | 'strike_points_low'
  | 'strike_points_high'
  | 'strike_points_critical'
  | 'cooldown_strike_points'
  | 'cooldown_minutes'
  | 'lock_strike_points'
  | 'lock_hours'
  | 'max_ocr_pages_per_doc'
  | 'confirm_ocr_threshold_pages'
  | 'ocr_max_seconds_per_doc'
  | 'pending_ocr_confirm_limit'
  | 'nsfw_onnx_threshold_pct';

function mergeModerationWithDefaults(raw?: Partial<ExtendedModerationPolicy>): ExtendedModerationPolicy {
  return {
    ...DEFAULT_UPLOAD_POLICY.moderation,
    ...EXTENDED_MODERATION_DEFAULTS,
    ...(raw || {}),
    nsfw_guard_enabled: raw?.nsfw_guard_enabled !== false,
    ai_moderation_enabled: raw?.ai_moderation_enabled !== false,
  };
}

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
  const [policy, setPolicy] = useState<ExtendedUploadPolicy>(() => {
    const base = initialPolicy || getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY;
    return {
      tiers: base.tiers,
      moderation: mergeModerationWithDefaults(base.moderation as Partial<ExtendedModerationPolicy>),
    };
  });
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; isError?: boolean } | null>(null);

  useEffect(() => {
    if (initialPolicy) {
      setPolicy({
        tiers: initialPolicy.tiers,
        moderation: mergeModerationWithDefaults(initialPolicy.moderation as Partial<ExtendedModerationPolicy>),
      });
      setDrafts({});
    }
  }, [initialPolicy]);

  useEffect(() => {
    const handleCfgSync = (ev: Event) => {
      const detail = (ev as CustomEvent<SystemOperationalConfig>)?.detail;
      if (!detail?.upload_policy) return;
      setPolicy((prev) => ({
        tiers: detail.upload_policy!.tiers || prev.tiers,
        moderation: mergeModerationWithDefaults({
          ...prev.moderation,
          ...(detail.upload_policy!.moderation as Partial<ExtendedModerationPolicy>),
        }),
      }));
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, handleCfgSync);
    return () => window.removeEventListener(SYSTEM_CONFIG_EVENT, handleCfgSync);
  }, []);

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
          moderation: mergeModerationWithDefaults({
            ...prev.moderation,
            ...(cfg.upload_policy!.moderation as Partial<ExtendedModerationPolicy>),
          }),
        }));
      }
    });
    return () => {
      active = false;
    };
  }, [initialPolicy]);

  const getDraftValue = (field: NumericModerationField, committedVal: number): string => {
    const dk = `mod:${field}`;
    return Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : String(committedVal);
  };

  const handleDraftChange = (field: NumericModerationField, val: string) => {
    if (val === '' || /^\d+$/.test(val)) {
      setDrafts((prev) => ({ ...prev, [`mod:${field}`]: val }));
    }
  };

  const getModDefault = (field: NumericModerationField): number => {
    if (field in EXTENDED_MODERATION_DEFAULTS) {
      return Number(EXTENDED_MODERATION_DEFAULTS[field as keyof typeof EXTENDED_MODERATION_DEFAULTS]);
    }
    return Number(DEFAULT_UPLOAD_POLICY.moderation[field]);
  };

  const commitModField = (field: NumericModerationField, min: number, max: number) => {
    const dk = `mod:${field}`;
    const rawCurrent = policy.moderation[field];
    const current = typeof rawCurrent === 'number' ? rawCurrent : getModDefault(field);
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

  const buildCommittedPolicy = (): ExtendedUploadPolicy => {
    const cachedMod = (getCachedSystemConfig().upload_policy?.moderation || {}) as Partial<ExtendedModerationPolicy>;
    const dm = policy.moderation;
    const modBounds: Record<NumericModerationField, [number, number]> = {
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
      max_ocr_pages_per_doc: [10, 2000],
      confirm_ocr_threshold_pages: [1, 200],
      ocr_max_seconds_per_doc: [120, 7200],
      pending_ocr_confirm_limit: [1, 20],
      nsfw_onnx_threshold_pct: [15, 90],
    };
    const nextMod: ExtendedModerationPolicy = mergeModerationWithDefaults({
      ...cachedMod,
      ...dm,
    });
    (Object.keys(modBounds) as NumericModerationField[]).forEach((field) => {
      const [mn, mx] = modBounds[field];
      const dk = `mod:${field}`;
      const rawFallback = dm[field];
      const fallback = typeof rawFallback === 'number' ? rawFallback : getModDefault(field);
      nextMod[field] = clampInt(
        Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : fallback,
        mn,
        mx,
        fallback
      );
    });
    nextMod.nsfw_guard_enabled = dm.nsfw_guard_enabled !== false;
    nextMod.ai_moderation_enabled = dm.ai_moderation_enabled !== false;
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

    const ownedModerationPayload = {
      max_pdf_pages: committed.moderation.max_pdf_pages,
      max_quarantined_files: committed.moderation.max_quarantined_files,
      simhash_threshold_pct: committed.moderation.simhash_threshold_pct,
      shingle_threshold_pct: committed.moderation.shingle_threshold_pct,
      strike_points_low: committed.moderation.strike_points_low,
      strike_points_high: committed.moderation.strike_points_high,
      strike_points_critical: committed.moderation.strike_points_critical,
      cooldown_strike_points: committed.moderation.cooldown_strike_points,
      cooldown_minutes: committed.moderation.cooldown_minutes,
      lock_strike_points: committed.moderation.lock_strike_points,
      lock_hours: committed.moderation.lock_hours,
      max_ocr_pages_per_doc: committed.moderation.max_ocr_pages_per_doc,
      confirm_ocr_threshold_pages: committed.moderation.confirm_ocr_threshold_pages,
      ocr_max_seconds_per_doc: committed.moderation.ocr_max_seconds_per_doc,
      pending_ocr_confirm_limit: committed.moderation.pending_ocr_confirm_limit,
      nsfw_guard_enabled: committed.moderation.nsfw_guard_enabled,
      nsfw_onnx_threshold_pct: committed.moderation.nsfw_onnx_threshold_pct,
      ai_moderation_enabled: committed.moderation.ai_moderation_enabled,
    };

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          upload_policy: {
            moderation: ownedModerationPayload,
          },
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

        {/* Nhóm 4: Hạn mức OCR & Hộp thoại Xác nhận Scan */}
        <div className="p-4 rounded-2xl bg-sky-50/50 border border-sky-200/80 space-y-3">
          <div>
            <div className="text-xs font-extrabold text-sky-950">
              Hạn mức OCR &amp; Hộp thoại Xác nhận Scan
            </div>
            <p className="text-[11px] text-slate-600 mt-0.5">
              Giới hạn tài nguyên OCR trên server và ngưỡng trang scan để hỏi xác nhận trước khi xử lý tài liệu ảnh nặng.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div>
              <label htmlFor="admin-policy-max-ocr-pages-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Trang phải OCR tối đa / giáo trình
              </label>
              <input
                id="admin-policy-max-ocr-pages-input"
                type="number"
                min={10}
                max={2000}
                data-testid="admin-policy-max-ocr-pages-input"
                value={getDraftValue(
                  'max_ocr_pages_per_doc',
                  policy.moderation.max_ocr_pages_per_doc ?? EXTENDED_MODERATION_DEFAULTS.max_ocr_pages_per_doc
                )}
                onChange={(e) => handleDraftChange('max_ocr_pages_per_doc', e.target.value)}
                onBlur={() => commitModField('max_ocr_pages_per_doc', 10, 2000)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">Giới hạn 10 – 2000 trang (mặc định 300)</span>
            </div>
            <div>
              <label htmlFor="admin-policy-confirm-ocr-threshold-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Ngưỡng trang scan hỏi xác nhận
              </label>
              <input
                id="admin-policy-confirm-ocr-threshold-input"
                type="number"
                min={1}
                max={200}
                data-testid="admin-policy-confirm-ocr-threshold-input"
                value={getDraftValue(
                  'confirm_ocr_threshold_pages',
                  policy.moderation.confirm_ocr_threshold_pages ?? EXTENDED_MODERATION_DEFAULTS.confirm_ocr_threshold_pages
                )}
                onChange={(e) => handleDraftChange('confirm_ocr_threshold_pages', e.target.value)}
                onBlur={() => commitModField('confirm_ocr_threshold_pages', 1, 200)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">Giới hạn 1 – 200 trang (mặc định 10)</span>
            </div>
            <div>
              <label htmlFor="admin-policy-ocr-max-seconds-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Thời gian OCR tối đa (giây)
              </label>
              <input
                id="admin-policy-ocr-max-seconds-input"
                type="number"
                min={120}
                max={7200}
                data-testid="admin-policy-ocr-max-seconds-input"
                value={getDraftValue(
                  'ocr_max_seconds_per_doc',
                  policy.moderation.ocr_max_seconds_per_doc ?? EXTENDED_MODERATION_DEFAULTS.ocr_max_seconds_per_doc
                )}
                onChange={(e) => handleDraftChange('ocr_max_seconds_per_doc', e.target.value)}
                onBlur={() => commitModField('ocr_max_seconds_per_doc', 120, 7200)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">120 – 7200 giây (mặc định 1800s)</span>
            </div>
            <div>
              <label htmlFor="admin-policy-pending-ocr-limit-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Số file chờ xác nhận OCR tối đa
              </label>
              <input
                id="admin-policy-pending-ocr-limit-input"
                type="number"
                min={1}
                max={20}
                data-testid="admin-policy-pending-ocr-limit-input"
                value={getDraftValue(
                  'pending_ocr_confirm_limit',
                  policy.moderation.pending_ocr_confirm_limit ?? EXTENDED_MODERATION_DEFAULTS.pending_ocr_confirm_limit
                )}
                onChange={(e) => handleDraftChange('pending_ocr_confirm_limit', e.target.value)}
                onBlur={() => commitModField('pending_ocr_confirm_limit', 1, 20)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-sky-200 bg-white text-xs font-bold text-slate-900"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">1 – 20 file / người dùng (mặc định 3)</span>
            </div>
          </div>
        </div>

        {/* Nhóm 5: Kiểm duyệt Ảnh 18+ & AI Ngữ cảnh */}
        <div className="p-4 rounded-2xl bg-rose-50/40 border border-rose-200/80 space-y-3">
          <div>
            <div className="text-xs font-extrabold text-rose-950">
              Kiểm duyệt Ảnh 18+ &amp; AI Ngữ cảnh
            </div>
            <p className="text-[11px] text-slate-600 mt-0.5">
              Cấu hình bộ lọc ảnh nhúng nhạy cảm (NudeNet ONNX kết hợp Gemini Vision) và hậu kiểm ngữ cảnh văn bản AI.
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-start">
            <label className="flex items-start gap-2.5 p-3 rounded-xl bg-white border border-rose-200/80 cursor-pointer">
              <input
                type="checkbox"
                data-testid="admin-policy-nsfw-guard-checkbox"
                checked={policy.moderation.nsfw_guard_enabled !== false}
                onChange={(e) =>
                  setPolicy((prev) => ({
                    ...prev,
                    moderation: { ...prev.moderation, nsfw_guard_enabled: e.target.checked },
                  }))
                }
                className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
              />
              <span className="text-xs leading-snug">
                <strong className="block text-slate-800">Bật quét ảnh nhúng 18+ (NudeNet ONNX + Gemini Vision)</strong>
                <span className="text-[10px] text-slate-500">Chặn ảnh đồi trụy nhúng trong PDF/DOCX trước khi lập chỉ mục RAG</span>
              </span>
            </label>

            <div className="p-3 rounded-xl bg-white border border-rose-200/80">
              <label htmlFor="admin-policy-nsfw-onnx-threshold-input" className="block text-[11px] text-slate-700 font-bold mb-1">
                Ngưỡng nghi ngờ ONNX (%) gửi Gemini
              </label>
              <input
                id="admin-policy-nsfw-onnx-threshold-input"
                type="number"
                min={15}
                max={90}
                data-testid="admin-policy-nsfw-onnx-threshold-input"
                disabled={policy.moderation.nsfw_guard_enabled === false}
                value={getDraftValue(
                  'nsfw_onnx_threshold_pct',
                  policy.moderation.nsfw_onnx_threshold_pct ?? EXTENDED_MODERATION_DEFAULTS.nsfw_onnx_threshold_pct
                )}
                onChange={(e) => handleDraftChange('nsfw_onnx_threshold_pct', e.target.value)}
                onBlur={() => commitModField('nsfw_onnx_threshold_pct', 15, 90)}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900 disabled:opacity-50"
              />
              <span className="text-[10px] text-slate-500 mt-0.5 block">15% – 90% (mặc định 35%)</span>
            </div>

            <label className="flex items-start gap-2.5 p-3 rounded-xl bg-white border border-rose-200/80 cursor-pointer">
              <input
                type="checkbox"
                data-testid="admin-policy-ai-moderation-checkbox"
                checked={policy.moderation.ai_moderation_enabled !== false}
                onChange={(e) =>
                  setPolicy((prev) => ({
                    ...prev,
                    moderation: { ...prev.moderation, ai_moderation_enabled: e.target.checked },
                  }))
                }
                className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
              />
              <span className="text-xs leading-snug">
                <strong className="block text-slate-800">Bật hậu kiểm ngữ cảnh AI (Gemini)</strong>
                <span className="text-[10px] text-slate-500">Phân biệt ảnh y khoa/giải phẫu hợp lệ với nội dung vi phạm thực sự</span>
              </span>
            </label>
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
                Tối đa <strong>{p.max_upload_mb ?? (p.code === 'FREE' ? 15 : p.code === 'ENTERPRISE' ? 80 : 50)}MB/tệp</strong> •{' '}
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
