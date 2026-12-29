import { useCallback, useEffect, useState } from 'react';
import type { LegalPageKey } from './legalContent';

export function resolveLegalPageFromPath(pathname: string): LegalPageKey | null {
  const normalized = (pathname || '').trim().toLowerCase().replace(/\/+$/, '');
  if (normalized === '/terms') return 'terms';
  if (normalized === '/privacy') return 'privacy';
  if (normalized === '/refund') return 'refund';
  return null;
}

export function navigateToLegalPage(page: LegalPageKey): void {
  if (typeof window === 'undefined') return;
  const target = `/${page}`;
  if (window.location.pathname !== target) {
    window.history.pushState({}, '', target);
  }
  window.dispatchEvent(new PopStateEvent('popstate'));
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

export function usePublicLegalRoute() {
  const [legalPage, setLegalPage] = useState<LegalPageKey | null>(() =>
    typeof window !== 'undefined' ? resolveLegalPageFromPath(window.location.pathname) : null
  );

  useEffect(() => {
    const syncRoute = () => setLegalPage(resolveLegalPageFromPath(window.location.pathname));
    window.addEventListener('popstate', syncRoute);
    return () => window.removeEventListener('popstate', syncRoute);
  }, []);

  const selectLegalPage = useCallback((page: LegalPageKey) => {
    navigateToLegalPage(page);
    setLegalPage(page);
  }, []);

  const closeLegalPage = useCallback(() => {
    if (typeof window !== 'undefined') {
      window.history.pushState({}, '', '/');
      window.dispatchEvent(new PopStateEvent('popstate'));
      window.scrollTo({ top: 0 });
    }
    setLegalPage(null);
  }, []);

  return { legalPage, selectLegalPage, closeLegalPage };
}
