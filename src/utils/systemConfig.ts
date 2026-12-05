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

export interface SystemOperationalConfig {
  allow_registration: boolean;
  default_ai_model: string;
  max_upload_mb: number;
  peak_exam_mode: boolean;
  feature_flags: SystemFeatureFlags;
  updated_at?: string | null;
  updated_by?: string | null;
}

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
};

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

  try {
    if (localStorage.getItem('quizgen_cfg_allow_reg') !== null) {
      allowReg = localStorage.getItem('quizgen_cfg_allow_reg') !== 'false';
    }
    const storedModel = localStorage.getItem('quizgen_cfg_ai_model');
    if (storedModel) aiModel = storedModel;
    const storedMb = parseInt(localStorage.getItem('quizgen_cfg_max_upload_mb') || '', 10);
    if ([15, 25, 50, 100].includes(storedMb)) maxUploadMb = storedMb;
    peakMode = localStorage.getItem('quizgen_cfg_peak_mode') === 'true';
  } catch {
    // ignore storage errors
  }

  return {
    allow_registration: allowReg,
    default_ai_model: aiModel,
    max_upload_mb: maxUploadMb,
    peak_exam_mode: peakMode,
    feature_flags: flags,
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
    updated_at: cfg.updated_at ? sanitizeStorageText(cfg.updated_at, 64) : current.updated_at,
    updated_by: cfg.updated_by ? sanitizeStorageText(cfg.updated_by, 120) : current.updated_by,
  };

  try {
    localStorage.setItem('quizgen_cfg_allow_reg', next.allow_registration ? 'true' : 'false');
    localStorage.setItem('quizgen_cfg_ai_model', normalizedModel);
    localStorage.setItem('quizgen_cfg_max_upload_mb', String(Number(next.max_upload_mb)));
    localStorage.setItem('quizgen_cfg_peak_mode', next.peak_exam_mode ? 'true' : 'false');
    localStorage.setItem('quizgen_cfg_feature_flags', safeSerializeForStorage(safeFeatureFlags));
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
