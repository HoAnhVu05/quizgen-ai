import { useEffect, useMemo, useState } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../../utils/systemConfig';
import { PlanItem } from '../adminTypes';

export type ExtendedModerationPolicy = UploadPolicyConfig['moderation'] & {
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

export type ExtendedUploadPolicy = Omit<UploadPolicyConfig, 'moderation'> & {
  moderation: ExtendedModerationPolicy;
};

export type NumericModerationField =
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

export interface PolicyFeedback {
  text: string;
  isError?: boolean;
}

export const EXTENDED_MODERATION_DEFAULTS = {
  max_ocr_pages_per_doc: 300,
  confirm_ocr_threshold_pages: 10,
  ocr_max_seconds_per_doc: 1800,
  pending_ocr_confirm_limit: 3,
  nsfw_guard_enabled: true,
  nsfw_onnx_threshold_pct: 35,
  ai_moderation_enabled: true,
};

export const MOD_BOUNDS: Record<NumericModerationField, [number, number]> = {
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

export function getModDefault(field: NumericModerationField): number {
  if (field in EXTENDED_MODERATION_DEFAULTS) {
    return Number(EXTENDED_MODERATION_DEFAULTS[field as keyof typeof EXTENDED_MODERATION_DEFAULTS]);
  }
  return Number(DEFAULT_UPLOAD_POLICY.moderation[field]);
}

export function mergeModerationWithDefaults(
  raw?: Partial<ExtendedModerationPolicy>
): ExtendedModerationPolicy {
  return {
    ...DEFAULT_UPLOAD_POLICY.moderation,
    ...EXTENDED_MODERATION_DEFAULTS,
    ...(raw || {}),
    nsfw_guard_enabled: raw?.nsfw_guard_enabled !== false,
    ai_moderation_enabled: raw?.ai_moderation_enabled !== false,
  };
}

export function clampInt(raw: string | number, min: number, max: number, fallback: number): number {
  const num = typeof raw === 'number' ? raw : parseInt(String(raw).trim(), 10);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

export function commitModerationDrafts(
  current: ExtendedModerationPolicy,
  drafts: Record<string, string>,
  baseMod?: Partial<ExtendedModerationPolicy>
): ExtendedModerationPolicy {
  const nextMod = mergeModerationWithDefaults({ ...(baseMod || {}), ...current });
  (Object.keys(MOD_BOUNDS) as NumericModerationField[]).forEach((field) => {
    const [min, max] = MOD_BOUNDS[field];
    const dk = `mod:${field}`;
    const rawFallback = current[field];
    const fallback = typeof rawFallback === 'number' ? rawFallback : getModDefault(field);
    nextMod[field] = clampInt(
      Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : fallback,
      min,
      max,
      fallback
    );
  });
  nextMod.nsfw_guard_enabled = current.nsfw_guard_enabled !== false;
  nextMod.ai_moderation_enabled = current.ai_moderation_enabled !== false;
  return nextMod;
}

export function validateModerationPolicy(mod: ExtendedModerationPolicy): string | null {
  if (mod.lock_strike_points < mod.cooldown_strike_points) {
    return 'Điểm phạt Khóa TK phải lớn hơn hoặc bằng Điểm phạt Cooldown.';
  }
  return null;
}

export function hasUnsavedPolicyChanges(
  saved: ExtendedModerationPolicy,
  current: ExtendedModerationPolicy,
  drafts: Record<string, string>
): boolean {
  if (Boolean(saved.nsfw_guard_enabled !== false) !== Boolean(current.nsfw_guard_enabled !== false)) {
    return true;
  }
  if (Boolean(saved.ai_moderation_enabled !== false) !== Boolean(current.ai_moderation_enabled !== false)) {
    return true;
  }
  return (Object.keys(MOD_BOUNDS) as NumericModerationField[]).some((field) => {
    const savedVal = typeof saved[field] === 'number' ? saved[field] : getModDefault(field);
    const dk = `mod:${field}`;
    if (Object.prototype.hasOwnProperty.call(drafts, dk)) {
      return drafts[dk] === '' || drafts[dk] !== String(savedVal);
    }
    const currentVal = typeof current[field] === 'number' ? current[field] : getModDefault(field);
    return currentVal !== savedVal;
  });
}

function toExtendedPolicy(base: UploadPolicyConfig): ExtendedUploadPolicy {
  return {
    tiers: base.tiers,
    moderation: mergeModerationWithDefaults(base.moderation as Partial<ExtendedModerationPolicy>),
  };
}

export interface UseUploadPolicyOptions {
  initialPolicy?: UploadPolicyConfig;
  actorEmail?: string;
  onSaved?: (nextPolicy: UploadPolicyConfig) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useUploadPolicy({
  initialPolicy,
  actorEmail,
  onSaved,
  onShowToast,
}: UseUploadPolicyOptions) {
  const [policy, setPolicy] = useState<ExtendedUploadPolicy>(() =>
    toExtendedPolicy(initialPolicy || getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY)
  );
  const [savedPolicy, setSavedPolicy] = useState<ExtendedUploadPolicy>(() =>
    toExtendedPolicy(initialPolicy || getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY)
  );
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<PolicyFeedback | null>(null);

  useEffect(() => {
    if (!initialPolicy) return;
    const next = toExtendedPolicy(initialPolicy);
    setPolicy(next);
    setSavedPolicy(next);
    setDrafts({});
  }, [initialPolicy]);

  useEffect(() => {
    const handleCfgSync = (ev: Event) => {
      const detail = (ev as CustomEvent<SystemOperationalConfig>)?.detail;
      if (!detail?.upload_policy) return;
      const incoming = detail.upload_policy;
      setSavedPolicy((prev) => ({
        tiers: incoming.tiers || prev.tiers,
        moderation: mergeModerationWithDefaults({
          ...prev.moderation,
          ...(incoming.moderation as Partial<ExtendedModerationPolicy>),
        }),
      }));
      setPolicy((prev) => ({
        tiers: incoming.tiers || prev.tiers,
        moderation: mergeModerationWithDefaults({
          ...prev.moderation,
          ...(incoming.moderation as Partial<ExtendedModerationPolicy>),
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
        const synced = (prev: ExtendedUploadPolicy) => ({
          tiers: cfg.upload_policy!.tiers || prev.tiers,
          moderation: mergeModerationWithDefaults({
            ...prev.moderation,
            ...(cfg.upload_policy!.moderation as Partial<ExtendedModerationPolicy>),
          }),
        });
        setSavedPolicy(synced);
        setPolicy(synced);
      }
    });
    return () => {
      active = false;
    };
  }, [initialPolicy]);

  const isDirty = useMemo(
    () => hasUnsavedPolicyChanges(savedPolicy.moderation, policy.moderation, drafts),
    [savedPolicy.moderation, policy.moderation, drafts]
  );

  const getDraftValue = (field: NumericModerationField, committedVal: number): string => {
    const dk = `mod:${field}`;
    return Object.prototype.hasOwnProperty.call(drafts, dk) ? drafts[dk] : String(committedVal);
  };

  const handleDraftChange = (field: NumericModerationField, val: string) => {
    if (val === '' || /^\d+$/.test(val)) {
      setDrafts((prev) => ({ ...prev, [`mod:${field}`]: val }));
    }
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
    setPolicy((prev) => ({ ...prev, moderation: { ...prev.moderation, [field]: nextVal } }));
    setDrafts((prev) => {
      const next = { ...prev };
      delete next[dk];
      return next;
    });
  };

  const setModerationFlag = (field: 'nsfw_guard_enabled' | 'ai_moderation_enabled', checked: boolean) => {
    setPolicy((prev) => ({ ...prev, moderation: { ...prev.moderation, [field]: checked } }));
  };

  const handleResetDrafts = () => {
    setPolicy(savedPolicy);
    setDrafts({});
    setFeedback(null);
  };

  const handleSave = async () => {
    const cachedMod = (getCachedSystemConfig().upload_policy?.moderation || {}) as Partial<ExtendedModerationPolicy>;
    const committed: ExtendedUploadPolicy = {
      tiers: policy.tiers,
      moderation: commitModerationDrafts(policy.moderation, drafts, cachedMod),
    };
    const validationError = validateModerationPolicy(committed.moderation);
    if (validationError) {
      setFeedback({ text: validationError, isError: true });
      onShowToast?.('error', 'Cấu hình ngưỡng chưa hợp lệ', validationError);
      return;
    }

    setSaving(true);
    setFeedback(null);
    setPolicy(committed);
    setDrafts({});

    const m = committed.moderation;
    const ownedModerationPayload = {
      max_pdf_pages: m.max_pdf_pages,
      max_quarantined_files: m.max_quarantined_files,
      simhash_threshold_pct: m.simhash_threshold_pct,
      shingle_threshold_pct: m.shingle_threshold_pct,
      strike_points_low: m.strike_points_low,
      strike_points_high: m.strike_points_high,
      strike_points_critical: m.strike_points_critical,
      cooldown_strike_points: m.cooldown_strike_points,
      cooldown_minutes: m.cooldown_minutes,
      lock_strike_points: m.lock_strike_points,
      lock_hours: m.lock_hours,
      max_ocr_pages_per_doc: m.max_ocr_pages_per_doc,
      confirm_ocr_threshold_pages: m.confirm_ocr_threshold_pages,
      ocr_max_seconds_per_doc: m.ocr_max_seconds_per_doc,
      pending_ocr_confirm_limit: m.pending_ocr_confirm_limit,
      nsfw_guard_enabled: m.nsfw_guard_enabled,
      nsfw_onnx_threshold_pct: m.nsfw_onnx_threshold_pct,
      ai_moderation_enabled: m.ai_moderation_enabled,
    };

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          upload_policy: { moderation: ownedModerationPayload },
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
        if (synced.upload_policy) finalPolicy = toExtendedPolicy(synced.upload_policy);
      } else {
        broadcastSystemConfig({ upload_policy: committed });
      }
      setPolicy(finalPolicy);
      setSavedPolicy(finalPolicy);
      onSaved?.(finalPolicy);
      const okMsg = 'Đã lưu & áp dụng ngay quy tắc Cộng điểm Strike, Cooldown, Khóa TK và Ngưỡng kiểm duyệt toàn hệ thống.';
      setFeedback({ text: okMsg, isError: false });
      onShowToast?.('success', 'Đã lưu chính sách Bảo vệ', okMsg);
    } catch (err) {
      const detail = err instanceof Error ? err.message : '';
      const netErr = detail ? `Không thể kết nối máy chủ: ${detail}` : 'Không thể kết nối máy chủ để lưu chính sách.';
      setFeedback({ text: netErr, isError: true });
      onShowToast?.('error', 'Lỗi kết nối', netErr);
    } finally {
      setSaving(false);
    }
  };

  return {
    policy,
    plans,
    saving,
    feedback,
    isDirty,
    getDraftValue,
    handleDraftChange,
    commitModField,
    setModerationFlag,
    handleResetDrafts,
    handleSave,
  };
}
