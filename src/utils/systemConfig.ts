import { API_BASE } from '../services/apiClient';
import { safeSerializeForStorage, sanitizeStorageText } from './securitySanitizer';
import { normalizeAllowlistedAscii } from './safeStorageValue';

export interface SystemFeatureFlags {
  forum_enabled: boolean;
  qgroup_enabled: boolean;
  payments_enabled: boolean;
  ai_copilot_enabled: boolean;
  qti_export_enabled: boolean;
}

export interface UploadTierPolicy {
  max_mb: number;
  max_docs: number;
  burst_2m: number;
  hourly: number;
}

export interface UploadModerationPolicy {
  max_pdf_pages: number;
  max_quarantined_files: number;
  simhash_threshold_pct: number;
  shingle_threshold_pct: number;
  strike_points_low: number;
  strike_points_high: number;
  strike_points_critical: number;
  cooldown_strike_points: number;
  cooldown_minutes: number;
  lock_strike_points: number;
  lock_hours: number;
  max_ocr_pages_per_doc: number;
  confirm_ocr_threshold_pages: number;
  ocr_max_seconds_per_doc: number;
  pending_ocr_confirm_limit: number;
  nsfw_guard_enabled: boolean;
  nsfw_onnx_threshold_pct: number;
  ai_moderation_enabled: boolean;
  worker_dispatch_enabled: boolean;
  worker_lease_ttl_seconds: number;
  worker_max_attempts: number;
  worker_auto_retry_on_fail: boolean;
}

export interface UploadPolicyConfig {
  tiers: Record<string, UploadTierPolicy> & {
    free: UploadTierPolicy;
    pro: UploadTierPolicy;
    enterprise: UploadTierPolicy;
  };
  moderation: UploadModerationPolicy;
}

export interface SystemOperationalConfig {
  allow_registration: boolean;
  default_ai_model: string;
  max_upload_mb: number;
  peak_exam_mode: boolean;
  feature_flags: SystemFeatureFlags;
  upload_policy?: UploadPolicyConfig;
  updated_at?: string | null;
  updated_by?: string | null;
}

export const DEFAULT_UPLOAD_POLICY: UploadPolicyConfig = {
  tiers: {
    free: { max_mb: 15, max_docs: 3, burst_2m: 2, hourly: 8 },
    pro: { max_mb: 50, max_docs: 999999, burst_2m: 3, hourly: 15 },
    enterprise: { max_mb: 80, max_docs: 999999, burst_2m: 5, hourly: 30 },
  },
  moderation: {
    max_pdf_pages: 2000,
    max_quarantined_files: 10,
    simhash_threshold_pct: 85,
    shingle_threshold_pct: 75,
    strike_points_low: 1,
    strike_points_high: 3,
    strike_points_critical: 5,
    cooldown_strike_points: 3,
    cooldown_minutes: 30,
    lock_strike_points: 5,
    lock_hours: 24,
    max_ocr_pages_per_doc: 300,
    confirm_ocr_threshold_pages: 10,
    ocr_max_seconds_per_doc: 1800,
    pending_ocr_confirm_limit: 3,
    nsfw_guard_enabled: true,
    nsfw_onnx_threshold_pct: 35,
    ai_moderation_enabled: true,
    worker_dispatch_enabled: true,
    worker_lease_ttl_seconds: 300,
    worker_max_attempts: 3,
    worker_auto_retry_on_fail: true,
  },
};

export const DEFAULT_SYSTEM_CONFIG: SystemOperationalConfig = {
  allow_registration: true,
  default_ai_model: 'gemini-3-flash-preview',
  max_upload_mb: 50,
  peak_exam_mode: false,
  feature_flags: {
    forum_enabled: true,
    qgroup_enabled: true,
    payments_enabled: true,
    ai_copilot_enabled: true,
    qti_export_enabled: true,
  },
  upload_policy: DEFAULT_UPLOAD_POLICY,
};

function normalizeUploadPolicy(raw: any): UploadPolicyConfig {
  const def = DEFAULT_UPLOAD_POLICY;
  const pickPosNum = (val: unknown, fallback: number): number => {
    const n = Number(val);
    return Number.isFinite(n) && n > 0 ? n : fallback;
  };
  const pickBool = (val: unknown, fallback: boolean): boolean =>
    typeof val === 'boolean' ? val : fallback;
  const pickTier = (key: string, fallback: UploadTierPolicy): UploadTierPolicy => {
    const src = raw?.tiers?.[key];
    return {
      max_mb: pickPosNum(src?.max_mb, fallback.max_mb),
      max_docs: pickPosNum(src?.max_docs, fallback.max_docs),
      burst_2m: pickPosNum(src?.burst_2m, fallback.burst_2m),
      hourly: pickPosNum(src?.hourly, fallback.hourly),
    };
  };
  const tiers: UploadPolicyConfig['tiers'] = {
    free: pickTier('free', def.tiers.free),
    pro: pickTier('pro', def.tiers.pro),
    enterprise: pickTier('enterprise', def.tiers.enterprise),
  };
  if (raw?.tiers && typeof raw.tiers === 'object') {
    for (const key of Object.keys(raw.tiers)) {
      if (key === 'free' || key === 'pro' || key === 'enterprise') continue;
      if (!/^[A-Za-z0-9_-]{2,40}$/.test(key)) continue;
      const fallback = key.toUpperCase().includes('ENTERPRISE') ? def.tiers.enterprise : def.tiers.pro;
      tiers[key] = pickTier(key, fallback);
    }
  }
  const m = raw?.moderation;
  const dm = def.moderation;
  return {
    tiers,
    moderation: {
      max_pdf_pages: pickPosNum(m?.max_pdf_pages, dm.max_pdf_pages),
      max_quarantined_files: pickPosNum(m?.max_quarantined_files, dm.max_quarantined_files),
      simhash_threshold_pct: pickPosNum(m?.simhash_threshold_pct, dm.simhash_threshold_pct),
      shingle_threshold_pct: pickPosNum(m?.shingle_threshold_pct, dm.shingle_threshold_pct),
      strike_points_low: pickPosNum(m?.strike_points_low, dm.strike_points_low),
      strike_points_high: pickPosNum(m?.strike_points_high, dm.strike_points_high),
      strike_points_critical: pickPosNum(m?.strike_points_critical, dm.strike_points_critical),
      cooldown_strike_points: pickPosNum(m?.cooldown_strike_points, dm.cooldown_strike_points),
      cooldown_minutes: pickPosNum(m?.cooldown_minutes, dm.cooldown_minutes),
      lock_strike_points: pickPosNum(m?.lock_strike_points, dm.lock_strike_points),
      lock_hours: pickPosNum(m?.lock_hours, dm.lock_hours),
      max_ocr_pages_per_doc: pickPosNum(m?.max_ocr_pages_per_doc, dm.max_ocr_pages_per_doc),
      confirm_ocr_threshold_pages: pickPosNum(m?.confirm_ocr_threshold_pages, dm.confirm_ocr_threshold_pages),
      ocr_max_seconds_per_doc: pickPosNum(m?.ocr_max_seconds_per_doc, dm.ocr_max_seconds_per_doc),
      pending_ocr_confirm_limit: pickPosNum(m?.pending_ocr_confirm_limit, dm.pending_ocr_confirm_limit),
      nsfw_guard_enabled: pickBool(m?.nsfw_guard_enabled, dm.nsfw_guard_enabled),
      nsfw_onnx_threshold_pct: pickPosNum(m?.nsfw_onnx_threshold_pct, dm.nsfw_onnx_threshold_pct),
      ai_moderation_enabled: pickBool(m?.ai_moderation_enabled, dm.ai_moderation_enabled),
      worker_dispatch_enabled: pickBool(m?.worker_dispatch_enabled, dm.worker_dispatch_enabled),
      worker_lease_ttl_seconds: pickPosNum(m?.worker_lease_ttl_seconds, dm.worker_lease_ttl_seconds),
      worker_max_attempts: pickPosNum(m?.worker_max_attempts, dm.worker_max_attempts),
      worker_auto_retry_on_fail: pickBool(m?.worker_auto_retry_on_fail, dm.worker_auto_retry_on_fail),
    },
  };
}

export function resolveUploadTierPolicy(
  policy: UploadPolicyConfig | undefined,
  planCode?: string | null,
  planQuotas?: {
    max_documents?: number;
    max_upload_mb?: number;
    upload_burst_2m?: number;
    upload_hourly?: number;
  } | null,
  isExemptRole = false
): UploadTierPolicy {
  const safePolicy = policy || DEFAULT_UPLOAD_POLICY;
  if (isExemptRole) {
    return { ...safePolicy.tiers.enterprise, max_docs: 999999 };
  }
  const codeUpper = String(planCode || 'FREE').trim().toUpperCase();
  const baseKey =
    codeUpper === 'FREE'
      ? 'free'
      : codeUpper === 'ENTERPRISE'
      ? 'enterprise'
      : codeUpper === 'PRO' || codeUpper === 'PRO_MONTH' || codeUpper === 'PRO_YEAR' || codeUpper === 'STANDARD'
      ? 'pro'
      : '';
  const directTier = safePolicy.tiers[codeUpper] || safePolicy.tiers[codeUpper.toLowerCase()];
  const baseTier = directTier || (baseKey ? safePolicy.tiers[baseKey] : safePolicy.tiers.pro);
  return {
    max_mb:
      typeof planQuotas?.max_upload_mb === 'number' && planQuotas.max_upload_mb > 0
        ? planQuotas.max_upload_mb
        : directTier?.max_mb ?? baseTier.max_mb,
    max_docs:
      typeof planQuotas?.max_documents === 'number' && planQuotas.max_documents > 0
        ? planQuotas.max_documents
        : directTier?.max_docs ?? baseTier.max_docs,
    burst_2m:
      typeof planQuotas?.upload_burst_2m === 'number' && planQuotas.upload_burst_2m > 0
        ? planQuotas.upload_burst_2m
        : directTier?.burst_2m ?? baseTier.burst_2m,
    hourly:
      typeof planQuotas?.upload_hourly === 'number' && planQuotas.upload_hourly > 0
        ? planQuotas.upload_hourly
        : directTier?.hourly ?? baseTier.hourly,
  };
}

export const SYSTEM_CONFIG_EVENT = 'quizgen:system-config-updated';

export function getCachedSystemConfig(): SystemOperationalConfig {
  let flags = { ...DEFAULT_SYSTEM_CONFIG.feature_flags };
  try {
    const rawFlags = localStorage.getItem('quizgen_cfg_feature_flags');
    if (rawFlags) {
      const parsed = JSON.parse(rawFlags);
      if (parsed && typeof parsed === 'object') {
        flags = {
          forum_enabled: parsed.forum_enabled !== false,
          qgroup_enabled: parsed.qgroup_enabled !== false,
          payments_enabled: parsed.payments_enabled !== false,
          ai_copilot_enabled: parsed.ai_copilot_enabled !== false,
          qti_export_enabled: parsed.qti_export_enabled !== false,
        };
      }
    }
  } catch {
    // ignore JSON errors
  }

  let allowReg = DEFAULT_SYSTEM_CONFIG.allow_registration;
  let aiModel = DEFAULT_SYSTEM_CONFIG.default_ai_model;
  let maxUploadMb = DEFAULT_SYSTEM_CONFIG.max_upload_mb;
  let peakMode = DEFAULT_SYSTEM_CONFIG.peak_exam_mode;

  let uploadPolicy: UploadPolicyConfig = DEFAULT_UPLOAD_POLICY;

  try {
    if (localStorage.getItem('quizgen_cfg_allow_reg') !== null) {
      allowReg = localStorage.getItem('quizgen_cfg_allow_reg') !== 'false';
    }
    const storedModel = localStorage.getItem('quizgen_cfg_ai_model');
    if (storedModel) aiModel = storedModel;
    const storedMb = parseInt(localStorage.getItem('quizgen_cfg_max_upload_mb') || '', 10);
    if (Number.isFinite(storedMb) && storedMb >= 1 && storedMb <= 500) maxUploadMb = storedMb;
    peakMode = localStorage.getItem('quizgen_cfg_peak_mode') === 'true';
    const storedPolicy = localStorage.getItem('quizgen_cfg_upload_policy');
    if (storedPolicy) {
      uploadPolicy = normalizeUploadPolicy(JSON.parse(storedPolicy));
    }
  } catch {
    // ignore storage errors
  }

  return {
    allow_registration: allowReg,
    default_ai_model: aiModel,
    max_upload_mb: maxUploadMb,
    peak_exam_mode: peakMode,
    feature_flags: flags,
    upload_policy: uploadPolicy,
  };
}

export function broadcastSystemConfig(cfg: Partial<SystemOperationalConfig>): SystemOperationalConfig {
  const current = getCachedSystemConfig();
  const safeFeatureFlags: SystemFeatureFlags = {
    forum_enabled: Boolean(cfg.feature_flags?.forum_enabled ?? current.feature_flags.forum_enabled),
    qgroup_enabled: Boolean(cfg.feature_flags?.qgroup_enabled ?? current.feature_flags.qgroup_enabled),
    payments_enabled: Boolean(cfg.feature_flags?.payments_enabled ?? current.feature_flags.payments_enabled),
    ai_copilot_enabled: Boolean(cfg.feature_flags?.ai_copilot_enabled ?? current.feature_flags.ai_copilot_enabled),
    qti_export_enabled: Boolean(cfg.feature_flags?.qti_export_enabled ?? current.feature_flags.qti_export_enabled),
  };

  const normalizedModel =
    normalizeAllowlistedAscii(cfg.default_ai_model || current.default_ai_model, 80) ||
    'gemini-2.5-flash';
  const uploadPolicy = normalizeUploadPolicy(cfg.upload_policy || current.upload_policy);
  const next: SystemOperationalConfig = {
    allow_registration: Boolean(
      typeof cfg.allow_registration === 'boolean' ? cfg.allow_registration : current.allow_registration
    ),
    default_ai_model: normalizedModel,
    max_upload_mb:
      typeof cfg.max_upload_mb === 'number' && cfg.max_upload_mb >= 1 && cfg.max_upload_mb <= 500
        ? cfg.max_upload_mb
        : current.max_upload_mb,
    peak_exam_mode: Boolean(
      typeof cfg.peak_exam_mode === 'boolean' ? cfg.peak_exam_mode : current.peak_exam_mode
    ),
    feature_flags: safeFeatureFlags,
    upload_policy: uploadPolicy,
    updated_at: cfg.updated_at ? sanitizeStorageText(cfg.updated_at, 64) : current.updated_at,
    updated_by: cfg.updated_by ? sanitizeStorageText(cfg.updated_by, 120) : current.updated_by,
  };

  try {
    localStorage.setItem('quizgen_cfg_allow_reg', next.allow_registration ? 'true' : 'false');
    localStorage.setItem('quizgen_cfg_ai_model', normalizedModel);
    localStorage.setItem('quizgen_cfg_max_upload_mb', String(Number(next.max_upload_mb)));
    localStorage.setItem('quizgen_cfg_peak_mode', next.peak_exam_mode ? 'true' : 'false');
    localStorage.setItem('quizgen_cfg_feature_flags', safeSerializeForStorage(safeFeatureFlags));
    localStorage.setItem('quizgen_cfg_upload_policy', safeSerializeForStorage(uploadPolicy));
  } catch {
    // ignore storage errors
  }

  try {
    window.dispatchEvent(new CustomEvent<SystemOperationalConfig>(SYSTEM_CONFIG_EVENT, { detail: next }));
  } catch {
    // ignore event errors
  }

  return next;
}

export async function fetchPublicSystemConfig(): Promise<SystemOperationalConfig> {
  try {
    const res = await fetch(`${API_BASE}/admin/system-config`);
    if (res.ok) {
      const data = await res.json();
      if (data?.config) {
        return broadcastSystemConfig(data.config);
      }
    }
  } catch {
    // fallback to local cache when offline
  }
  return getCachedSystemConfig();
}
