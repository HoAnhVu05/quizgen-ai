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
  cooldown_strike_points: number;
  cooldown_minutes: number;
  lock_strike_points: number;
  lock_hours: number;
}

export interface UploadPolicyConfig {
  tiers: {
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
    free: { max_mb: 15, max_docs: 3, burst_2m: 3, hourly: 10 },
    pro: { max_mb: 50, max_docs: 999999, burst_2m: 5, hourly: 25 },
    enterprise: { max_mb: 100, max_docs: 999999, burst_2m: 15, hourly: 100 },
  },
  moderation: {
    max_pdf_pages: 2000,
    max_quarantined_files: 10,
    simhash_threshold_pct: 85,
    shingle_threshold_pct: 75,
    cooldown_strike_points: 3,
    cooldown_minutes: 30,
    lock_strike_points: 5,
    lock_hours: 24,
  },
};

export const DEFAULT_SYSTEM_CONFIG: SystemOperationalConfig = {
  allow_registration: true,
  default_ai_model: 'gemini-2.5-flash',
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
  const pickTier = (key: 'free' | 'pro' | 'enterprise'): UploadTierPolicy => {
    const src = raw?.tiers?.[key];
    const d = def.tiers[key];
    return {
      max_mb: Number(src?.max_mb) > 0 ? Number(src.max_mb) : d.max_mb,
      max_docs: Number(src?.max_docs) > 0 ? Number(src.max_docs) : d.max_docs,
      burst_2m: Number(src?.burst_2m) > 0 ? Number(src.burst_2m) : d.burst_2m,
      hourly: Number(src?.hourly) > 0 ? Number(src.hourly) : d.hourly,
    };
  };
  const m = raw?.moderation;
  const dm = def.moderation;
  return {
    tiers: {
      free: pickTier('free'),
      pro: pickTier('pro'),
      enterprise: pickTier('enterprise'),
    },
    moderation: {
      max_pdf_pages: Number(m?.max_pdf_pages) > 0 ? Number(m.max_pdf_pages) : dm.max_pdf_pages,
      max_quarantined_files: Number(m?.max_quarantined_files) > 0 ? Number(m.max_quarantined_files) : dm.max_quarantined_files,
      simhash_threshold_pct: Number(m?.simhash_threshold_pct) > 0 ? Number(m.simhash_threshold_pct) : dm.simhash_threshold_pct,
      shingle_threshold_pct: Number(m?.shingle_threshold_pct) > 0 ? Number(m.shingle_threshold_pct) : dm.shingle_threshold_pct,
      cooldown_strike_points: Number(m?.cooldown_strike_points) > 0 ? Number(m.cooldown_strike_points) : dm.cooldown_strike_points,
      cooldown_minutes: Number(m?.cooldown_minutes) > 0 ? Number(m.cooldown_minutes) : dm.cooldown_minutes,
      lock_strike_points: Number(m?.lock_strike_points) > 0 ? Number(m.lock_strike_points) : dm.lock_strike_points,
      lock_hours: Number(m?.lock_hours) > 0 ? Number(m.lock_hours) : dm.lock_hours,
    },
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
    if ([15, 25, 50, 100].includes(storedMb)) maxUploadMb = storedMb;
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
      typeof cfg.max_upload_mb === 'number' && [15, 25, 50, 100].includes(cfg.max_upload_mb)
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
