import { API_BASE } from '../services/apiClient';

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
  const next: SystemOperationalConfig = {
    allow_registration:
      typeof cfg.allow_registration === 'boolean' ? cfg.allow_registration : current.allow_registration,
    default_ai_model: cfg.default_ai_model || current.default_ai_model,
    max_upload_mb:
      typeof cfg.max_upload_mb === 'number' && [15, 25, 50, 100].includes(cfg.max_upload_mb)
        ? cfg.max_upload_mb
        : current.max_upload_mb,
    peak_exam_mode:
      typeof cfg.peak_exam_mode === 'boolean' ? cfg.peak_exam_mode : current.peak_exam_mode,
    feature_flags: {
      ...current.feature_flags,
      ...(cfg.feature_flags || {}),
    },
    updated_at: cfg.updated_at ?? current.updated_at,
    updated_by: cfg.updated_by ?? current.updated_by,
  };

  try {
    localStorage.setItem('quizgen_cfg_allow_reg', String(next.allow_registration));
    localStorage.setItem('quizgen_cfg_ai_model', next.default_ai_model);
    localStorage.setItem('quizgen_cfg_max_upload_mb', String(next.max_upload_mb));
    localStorage.setItem('quizgen_cfg_peak_mode', String(next.peak_exam_mode));
    localStorage.setItem('quizgen_cfg_feature_flags', JSON.stringify(next.feature_flags));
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
