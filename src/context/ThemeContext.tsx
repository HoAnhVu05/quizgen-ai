import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { SystemThemeId, ThemeConfig, SYSTEM_THEMES } from '../types/theme';
import { apiClient, API_BASE } from '../services/apiClient';
import { DEFAULT_SHOWCASE_SLIDES, ShowcaseSlideConfig } from '../data/defaultShowcaseSlides';
import { hydrateUserPreferencesFromServer, pushUserPreferencesToServer } from '../utils/userPreferencesSync';
import { hydrateNotificationPrefsFromServer } from '../utils/notificationPrefs';
import { QuantaDOMOperator } from '../services/quantaDOMOperator';

interface ThemeContextValue {
  currentTheme: ThemeConfig;
  activeThemeId: SystemThemeId;
  setTheme: (themeId: SystemThemeId, actorEmail?: string) => Promise<boolean>;
  showParticles: boolean;
  toggleParticles: () => void;
  isLoadingTheme: boolean;
  themeLastUpdated: string | null;
  themeUpdatedBy: string | null;
  brandLogoUrl: string;
  quantaLogoUrl: string;
  quantaLogoSize: number;
  updateBrandingLogos: (
    payload: { brandLogoUrl?: string; quantaLogoUrl?: string; quantaLogoSize?: number },
    actorEmail?: string
  ) => Promise<boolean>;
  showcaseSlides: ShowcaseSlideConfig[];
  updateShowcaseSlides: (slides: ShowcaseSlideConfig[], actorEmail?: string) => Promise<boolean>;
}

const STORAGE_THEME_KEY = 'quizgen_system_theme';
const STORAGE_PARTICLES_KEY = 'quizgen_show_particles';
const STORAGE_BRAND_LOGO_KEY = 'quizgen_brand_logo_url';
const STORAGE_QUANTA_LOGO_KEY = 'quizgen_quanta_logo_url';
const STORAGE_QUANTA_SIZE_KEY = 'quizgen_quanta_logo_size';
const STORAGE_SHOWCASE_SLIDES_KEY = 'quizgen_auth_showcase_slides';
const DEFAULT_BRAND_LOGO = '/logo.png';
const DEFAULT_QUANTA_SIZE = 72;

const ThemeContext = createContext<ThemeContextValue | null>(null);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Read initial theme from localStorage or fallback to 'default'
  const [activeThemeId, setActiveThemeId] = useState<SystemThemeId>(() => {
    try {
      const cached = localStorage.getItem(STORAGE_THEME_KEY);
      if (cached && cached in SYSTEM_THEMES) {
        return cached as SystemThemeId;
      }
    } catch {
      // ignore
    }
    return 'default';
  });

  const [showParticles, setShowParticles] = useState<boolean>(() => {
    try {
      const cached = localStorage.getItem(STORAGE_PARTICLES_KEY);
      return cached !== 'false'; // Default to true
    } catch {
      return true;
    }
  });

  const [brandLogoUrl, setBrandLogoUrl] = useState<string>(() => {
    try {
      const cached = localStorage.getItem(STORAGE_BRAND_LOGO_KEY);
      return cached && cached.trim() ? cached : DEFAULT_BRAND_LOGO;
    } catch {
      return DEFAULT_BRAND_LOGO;
    }
  });

  const [quantaLogoUrl, setQuantaLogoUrl] = useState<string>(() => {
    try {
      return localStorage.getItem(STORAGE_QUANTA_LOGO_KEY) || '';
    } catch {
      return '';
    }
  });

  const [quantaLogoSize, setQuantaLogoSize] = useState<number>(() => {
    try {
      const raw = Number(localStorage.getItem(STORAGE_QUANTA_SIZE_KEY));
      return Number.isFinite(raw) && raw >= 32 && raw <= 112 ? raw : DEFAULT_QUANTA_SIZE;
    } catch {
      return DEFAULT_QUANTA_SIZE;
    }
  });

  const [showcaseSlides, setShowcaseSlides] = useState<ShowcaseSlideConfig[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_SHOWCASE_SLIDES_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) return parsed;
      }
    } catch {}
    return DEFAULT_SHOWCASE_SLIDES;
  });

  const [isLoadingTheme, setIsLoadingTheme] = useState<boolean>(false);
  const [themeLastUpdated, setThemeLastUpdated] = useState<string | null>(null);
  const [themeUpdatedBy, setThemeUpdatedBy] = useState<string | null>(null);

  const currentTheme = SYSTEM_THEMES[activeThemeId] || SYSTEM_THEMES.default;

  // Apply CSS variables and data-theme to root element
  useEffect(() => {
    try {
      const root = document.documentElement;
      root.setAttribute('data-theme', activeThemeId);
      root.style.setProperty('--theme-primary', currentTheme.colors.primary);
      root.style.setProperty('--theme-accent', currentTheme.colors.accent);
      root.style.setProperty('--theme-glow', currentTheme.colors.glowColor);
    } catch {
      // ignore
    }
  }, [activeThemeId, currentTheme]);

  // Sync browser tab favicon & apple-touch-icon dynamically with brandLogoUrl
  useEffect(() => {
    try {
      const targetIcon = brandLogoUrl && brandLogoUrl !== DEFAULT_BRAND_LOGO ? brandLogoUrl : '/favicon.png';
      const iconLink = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
      if (iconLink) {
        iconLink.href = targetIcon;
      }
      const touchLink = document.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]');
      if (touchLink) {
        touchLink.href = brandLogoUrl && brandLogoUrl !== DEFAULT_BRAND_LOGO ? brandLogoUrl : '/apple-touch-icon.png';
      }
    } catch {
      // ignore
    }
  }, [brandLogoUrl]);

  // Apply theme change locally & persist
  const applyThemeLocally = useCallback((themeId: SystemThemeId, updatedBy?: string, updatedAt?: string) => {
    if (themeId in SYSTEM_THEMES) {
      setActiveThemeId(themeId);
      try {
        localStorage.setItem(STORAGE_THEME_KEY, themeId);
      } catch {
        // ignore
      }
      if (updatedBy) setThemeUpdatedBy(updatedBy);
      if (updatedAt) setThemeLastUpdated(updatedAt);
    }
  }, []);

  const applyBrandingLocally = useCallback((nextBrand?: string, nextQuanta?: string, nextQuantaSize?: number) => {
    if (typeof nextBrand === 'string') {
      const resolved = nextBrand.trim() || DEFAULT_BRAND_LOGO;
      setBrandLogoUrl(resolved);
      try {
        if (nextBrand.trim()) {
          localStorage.setItem(STORAGE_BRAND_LOGO_KEY, resolved);
        } else {
          localStorage.removeItem(STORAGE_BRAND_LOGO_KEY);
        }
      } catch {}
    }
    if (typeof nextQuanta === 'string') {
      const resolvedQ = nextQuanta.trim();
      setQuantaLogoUrl(resolvedQ);
      try {
        if (resolvedQ) {
          localStorage.setItem(STORAGE_QUANTA_LOGO_KEY, resolvedQ);
        } else {
          localStorage.removeItem(STORAGE_QUANTA_LOGO_KEY);
        }
      } catch {}
    }
    if (typeof nextQuantaSize === 'number' && Number.isFinite(nextQuantaSize)) {
      const clamped = Math.max(32, Math.min(112, Math.round(nextQuantaSize)));
      setQuantaLogoSize(clamped);
      try {
        localStorage.setItem(STORAGE_QUANTA_SIZE_KEY, String(clamped));
      } catch {}
    }
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new CustomEvent('quizgen:branding-updated'));
    }
  }, []);

  const applyShowcaseLocally = useCallback((slides: ShowcaseSlideConfig[] | null | undefined) => {
    const next = Array.isArray(slides) && slides.length > 0 ? slides : DEFAULT_SHOWCASE_SLIDES;
    setShowcaseSlides(next);
    try {
      if (Array.isArray(slides) && slides.length > 0) {
        localStorage.setItem(STORAGE_SHOWCASE_SLIDES_KEY, JSON.stringify(slides));
      } else {
        localStorage.removeItem(STORAGE_SHOWCASE_SLIDES_KEY);
      }
    } catch {}
  }, []);

  // ─── 1. REAL-TIME BROADCAST ENGINE (< 10ms cross-tab sync) ───────────────
  useEffect(() => {
    let channel: BroadcastChannel | null = null;
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        channel = new BroadcastChannel('quizgen_theme_channel');
        channel.onmessage = (event) => {
          if (event.data && event.data.type === 'THEME_CHANGED' && event.data.themeId) {
            applyThemeLocally(event.data.themeId, event.data.updatedBy, event.data.updatedAt);
          } else if (event.data && event.data.type === 'BRANDING_CHANGED') {
            applyBrandingLocally(event.data.brandLogoUrl, event.data.quantaLogoUrl, event.data.quantaLogoSize);
          } else if (event.data && event.data.type === 'SHOWCASE_CHANGED') {
            applyShowcaseLocally(event.data.slides);
          }
        };
      }
    } catch {
      // BroadcastChannel fallback to StorageEvent
    }

    const handleStorageEvent = (e: StorageEvent) => {
      if (e.key === STORAGE_THEME_KEY && e.newValue && e.newValue in SYSTEM_THEMES) {
        applyThemeLocally(e.newValue as SystemThemeId);
      } else if (e.key === STORAGE_BRAND_LOGO_KEY) {
        setBrandLogoUrl(e.newValue || DEFAULT_BRAND_LOGO);
      } else if (e.key === STORAGE_QUANTA_LOGO_KEY) {
        setQuantaLogoUrl(e.newValue || '');
      } else if (e.key === STORAGE_QUANTA_SIZE_KEY) {
        const parsed = Number(e.newValue);
        if (Number.isFinite(parsed) && parsed >= 32 && parsed <= 112) {
          setQuantaLogoSize(parsed);
        }
      } else if (e.key === STORAGE_SHOWCASE_SLIDES_KEY) {
        try {
          const parsed = e.newValue ? JSON.parse(e.newValue) : null;
          applyShowcaseLocally(Array.isArray(parsed) ? parsed : null);
        } catch {
          applyShowcaseLocally(null);
        }
      }
    };
    window.addEventListener('storage', handleStorageEvent);

    return () => {
      if (channel) channel.close();
      window.removeEventListener('storage', handleStorageEvent);
    };
  }, [applyThemeLocally, applyBrandingLocally, applyShowcaseLocally]);

  const isFetchingThemeRef = useRef(false);

  // ─── 2. FETCH LATEST THEME FROM BACKEND ON MOUNT & PERIODIC HEARTBEAT ─────
  const fetchCurrentThemeFromBackend = useCallback(async () => {
    if (isFetchingThemeRef.current) return;
    isFetchingThemeRef.current = true;
    try {
      const res = await apiClient.fetch(`${API_BASE}/theme/current`);
      if (res && res.ok) {
        const data = await res.json();
        if (data && data.activeTheme && data.activeTheme in SYSTEM_THEMES) {
          applyThemeLocally(data.activeTheme, data.updatedBy, data.updatedAt);
        }
        if (data && typeof data.brandLogoUrl === 'string') {
          applyBrandingLocally(data.brandLogoUrl, undefined, undefined);
        }
        if (data && typeof data.quantaLogoUrl === 'string') {
          applyBrandingLocally(undefined, data.quantaLogoUrl, undefined);
        }
        if (data && typeof data.quantaLogoSize === 'number') {
          applyBrandingLocally(undefined, undefined, data.quantaLogoSize);
        }
        if (data && 'showcaseSlides' in data) {
          applyShowcaseLocally(Array.isArray(data.showcaseSlides) ? data.showcaseSlides : null);
        }
      }
    } catch {
      // Fallback silently to cached theme
    } finally {
      isFetchingThemeRef.current = false;
    }
  }, [applyThemeLocally, applyBrandingLocally, applyShowcaseLocally]);

  useEffect(() => {
    void fetchCurrentThemeFromBackend();

    // Heartbeat mỗi 60s khi tab đang hiển thị (tránh dồn request khi qua Tunnel)
    const interval = setInterval(() => {
      if (document.visibilityState === 'visible') {
        void fetchCurrentThemeFromBackend();
      }
    }, 60000);
    return () => clearInterval(interval);
  }, [fetchCurrentThemeFromBackend]);

  // ─── 3. ADMIN ACTION: ACTIVATE THEME GLOBALLY ─────────────────────────────
  const setTheme = useCallback(async (themeId: SystemThemeId, actorEmail?: string): Promise<boolean> => {
    if (!(themeId in SYSTEM_THEMES)) return false;

    setIsLoadingTheme(true);
    const cleanActor = actorEmail || 'quizgen.ai.team@gmail.com';

    // 1. Instantly apply locally
    const nowIso = new Date().toISOString();
    applyThemeLocally(themeId, cleanActor, nowIso);

    // 2. Broadcast immediately to all open tabs/windows (< 5ms)
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        const channel = new BroadcastChannel('quizgen_theme_channel');
        channel.postMessage({
          type: 'THEME_CHANGED',
          themeId: themeId,
          updatedBy: cleanActor,
          updatedAt: nowIso
        });
        channel.close();
      }
    } catch {
      // ignore
    }

    // 3. Persist to Backend CSDL admin.db
    let success = true;
    try {
      const payload = { theme_id: themeId, actor_email: cleanActor };
      const res = await apiClient.fetch(`${API_BASE}/theme/current`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (res && res.ok) {
        const data = await res.json();
        if (data.updatedAt) setThemeLastUpdated(data.updatedAt);
      } else {
        success = false;
      }
    } catch (err) {
      console.warn('[THEME] Backend persist error:', err);
      // Keep optimistic local theme update active
    } finally {
      setIsLoadingTheme(false);
    }

    return success;
  }, [applyThemeLocally]);

  const updateBrandingLogos = useCallback(
    async (
      payload: { brandLogoUrl?: string; quantaLogoUrl?: string; quantaLogoSize?: number },
      actorEmail?: string
    ): Promise<boolean> => {
      const cleanActor = actorEmail || 'quizgen.ai.team@gmail.com';
      applyBrandingLocally(payload.brandLogoUrl, payload.quantaLogoUrl, payload.quantaLogoSize);

      try {
        if (typeof BroadcastChannel !== 'undefined') {
          const channel = new BroadcastChannel('quizgen_theme_channel');
          channel.postMessage({
            type: 'BRANDING_CHANGED',
            brandLogoUrl: payload.brandLogoUrl,
            quantaLogoUrl: payload.quantaLogoUrl,
            quantaLogoSize: payload.quantaLogoSize,
          });
          channel.close();
        }
      } catch {}

      try {
        const res = await apiClient.fetch(`${API_BASE}/theme/branding`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            brand_logo_url: payload.brandLogoUrl,
            quanta_logo_url: payload.quantaLogoUrl,
            quanta_logo_size: payload.quantaLogoSize,
            actor_email: cleanActor,
          }),
        });
        return Boolean(res && res.ok);
      } catch {
        return false;
      }
    },
    [applyBrandingLocally]
  );

  const updateShowcaseSlides = useCallback(
    async (slides: ShowcaseSlideConfig[], actorEmail?: string): Promise<boolean> => {
      const cleanActor = actorEmail || 'quizgen.ai.team@gmail.com';
      const normalized = slides.length > 0 ? slides : null;
      applyShowcaseLocally(normalized);

      try {
        if (typeof BroadcastChannel !== 'undefined') {
          const channel = new BroadcastChannel('quizgen_theme_channel');
          channel.postMessage({
            type: 'SHOWCASE_CHANGED',
            slides: normalized,
          });
          channel.close();
        }
      } catch {}

      try {
        const res = await apiClient.fetch(`${API_BASE}/theme/showcase`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            slides: slides,
            actor_email: cleanActor,
          }),
        });
        return Boolean(res && res.ok);
      } catch {
        return false;
      }
    },
    [applyShowcaseLocally]
  );

  // Toggle ambient particles
  const toggleParticles = useCallback(() => {
    setShowParticles((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(STORAGE_PARTICLES_KEY, String(next));
      } catch {
        // ignore
      }
      pushUserPreferencesToServer({ showParticles: next });
      return next;
    });
  }, []);

  const hasHydratedPrefsRef = useRef<boolean>(false);

  useEffect(() => {
    let active = true;
    const tryHydratePreferences = async () => {
      if (hasHydratedPrefsRef.current || !apiClient.getAccessToken()) return;
      hasHydratedPrefsRef.current = true;
      const prefs = await hydrateUserPreferencesFromServer();
      if (!active || !prefs) return;
      if (typeof prefs.showParticles === 'boolean') {
        setShowParticles(prefs.showParticles);
        try {
          localStorage.setItem(STORAGE_PARTICLES_KEY, String(prefs.showParticles));
        } catch {}
      }
      if (typeof prefs.visualMode === 'boolean') {
        QuantaDOMOperator.setVisualMode(prefs.visualMode, { fromHydration: true });
      }
      if (prefs.mutedGroups || prefs.pinnedGroups) {
        hydrateNotificationPrefsFromServer(prefs.mutedGroups, prefs.pinnedGroups);
      }
    };

    const handleTokensUpdated = () => {
      void tryHydratePreferences();
    };
    const handleAuthCleared = () => {
      hasHydratedPrefsRef.current = false;
    };

    void tryHydratePreferences();
    window.addEventListener('quizgen:auth-tokens-updated', handleTokensUpdated);
    window.addEventListener('quizgen:auth-cleared', handleAuthCleared);
    window.addEventListener('quizgen:auth-expired', handleAuthCleared);
    window.addEventListener('quizgen:auth-revoked', handleAuthCleared);
    return () => {
      active = false;
      window.removeEventListener('quizgen:auth-tokens-updated', handleTokensUpdated);
      window.removeEventListener('quizgen:auth-cleared', handleAuthCleared);
      window.removeEventListener('quizgen:auth-expired', handleAuthCleared);
      window.removeEventListener('quizgen:auth-revoked', handleAuthCleared);
    };
  }, []);

  useEffect(() => {
    const handleQuantaParticles = (e: Event) => {
      const detail = (e as CustomEvent)?.detail;
      setShowParticles((prev) => {
        const next = typeof detail?.enabled === 'boolean' ? detail.enabled : !prev;
        try {
          localStorage.setItem(STORAGE_PARTICLES_KEY, String(next));
        } catch {}
        if (!detail?.fromHydration) {
          pushUserPreferencesToServer({ showParticles: next });
        }
        return next;
      });
    };
    window.addEventListener('quanta:set-particles', handleQuantaParticles);
    window.addEventListener('quanta:toggle-particles', handleQuantaParticles);
    return () => {
      window.removeEventListener('quanta:set-particles', handleQuantaParticles);
      window.removeEventListener('quanta:toggle-particles', handleQuantaParticles);
    };
  }, []);

  return (
    <ThemeContext.Provider
      value={{
        currentTheme,
        activeThemeId,
        setTheme,
        showParticles,
        toggleParticles,
        isLoadingTheme,
        themeLastUpdated,
        themeUpdatedBy,
        brandLogoUrl,
        quantaLogoUrl,
        quantaLogoSize,
        updateBrandingLogos,
        showcaseSlides,
        updateShowcaseSlides,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = (): ThemeContextValue => {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};
