import React, { useEffect, useRef, useState } from 'react';
import { useTheme } from '../../context/ThemeContext';

const INTRO_STORAGE_KEY = 'qg_auth_intro_done';
const ENTER_MS = 890;
const PEAK_MIN_MS = 1550;
const EXIT_MS = 800;

export function shouldShowAuthBloomIntro(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) return false;
    return sessionStorage.getItem(INTRO_STORAGE_KEY) !== '1';
  } catch {
    return false;
  }
}

interface AuthBloomIntroProps {
  isTargetReady: boolean;
  onFinish: () => void;
}

const INTRO_STYLES = `
@keyframes qgBloomEnter {
  0% { opacity: 0; transform: scale(0.74); filter: blur(10px); }
  100% { opacity: 1; transform: scale(1.02); filter: blur(0px); }
}
@keyframes qgBloomExit {
  0% { opacity: 1; transform: scale(1.02); filter: blur(0px); }
  100% { opacity: 0; transform: scale(1.18); filter: blur(14px); }
}
@keyframes qgOverlayFade {
  0% { opacity: 1; }
  100% { opacity: 0; }
}
@keyframes qgGlassShimmer {
  0% { transform: translateX(-140%) skewX(-18deg); opacity: 0; }
  35% { opacity: 0.78; }
  100% { transform: translateX(180%) skewX(-18deg); opacity: 0; }
}
@keyframes qgOrbitSpin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}
@keyframes qgOrbitSpinRev {
  0% { transform: rotate(360deg); }
  100% { transform: rotate(0deg); }
}
`;

export const AuthBloomIntro: React.FC<AuthBloomIntroProps> = ({ isTargetReady, onFinish }) => {
  const { brandLogoUrl, currentTheme } = useTheme();
  const [logoSrc, setLogoSrc] = useState<string>(() => (brandLogoUrl || '/favicon.png').trim() || '/favicon.png');
  const [phase, setPhase] = useState<'enter' | 'peak' | 'exit'>('enter');
  const [minPeakDone, setMinPeakDone] = useState(false);
  const finishedRef = useRef(false);

  useEffect(() => {
    setLogoSrc((brandLogoUrl || '/favicon.png').trim() || '/favicon.png');
  }, [brandLogoUrl]);

  const finishOnce = () => {
    if (finishedRef.current) return;
    finishedRef.current = true;
    try {
      sessionStorage.setItem(INTRO_STORAGE_KEY, '1');
    } catch {
      // ignore storage errors in restricted contexts
    }
    onFinish();
  };

  useEffect(() => {
    const enterTimer = window.setTimeout(() => setPhase((p) => (p === 'enter' ? 'peak' : p)), ENTER_MS);
    const peakTimer = window.setTimeout(() => setMinPeakDone(true), PEAK_MIN_MS);
    const onSkip = () => finishOnce();
    window.addEventListener('pointerdown', onSkip, { once: true });
    window.addEventListener('keydown', onSkip, { once: true });
    return () => {
      window.clearTimeout(enterTimer);
      window.clearTimeout(peakTimer);
      window.removeEventListener('pointerdown', onSkip);
      window.removeEventListener('keydown', onSkip);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (minPeakDone && isTargetReady && phase !== 'exit') {
      setPhase('exit');
    }
  }, [minPeakDone, isTargetReady, phase]);

  useEffect(() => {
    if (phase !== 'exit') return;
    const exitTimer = window.setTimeout(finishOnce, EXIT_MS);
    return () => window.clearTimeout(exitTimer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [phase]);

  const colors = currentTheme.colors;
  const cssVars = {
    '--intro-primary': colors.primary,
    '--intro-secondary': colors.secondary,
    '--intro-accent': colors.accent,
    '--intro-glow': colors.glowColor,
  } as React.CSSProperties;

  const contentAnim =
    phase === 'exit'
      ? `qgBloomExit ${EXIT_MS}ms cubic-bezier(0.22, 1, 0.36, 1) forwards`
      : `qgBloomEnter ${ENTER_MS}ms cubic-bezier(0.16, 1, 0.3, 1) forwards`;

  return (
    <div
      data-auth-bloom-intro="active"
      aria-hidden="true"
      style={{
        ...cssVars,
        animation: phase === 'exit' ? `qgOverlayFade ${EXIT_MS}ms ease-out forwards` : undefined,
      }}
      className="fixed inset-0 z-[220] flex flex-col items-center justify-center overflow-hidden bg-[#f3f7f8] select-none pointer-events-auto"
    >
      <style>{INTRO_STYLES}</style>
      <div
        className="pointer-events-none absolute w-[460px] h-[460px] rounded-full blur-3xl opacity-55"
        style={{ background: 'radial-gradient(circle, var(--intro-glow) 0%, transparent 68%)' }}
      />
      <div
        className="pointer-events-none absolute w-[320px] h-[320px] rounded-full blur-3xl opacity-35 translate-x-24 -translate-y-20"
        style={{ background: 'radial-gradient(circle, var(--intro-accent) 0%, transparent 70%)' }}
      />
      <div style={{ animation: contentAnim }} className="relative flex flex-col items-center gap-5 px-6 text-center">
        <div className="relative flex items-center justify-center w-36 h-36">
          <div
            className="absolute inset-0 rounded-full border border-dashed opacity-35"
            style={{ borderColor: 'var(--intro-primary)', animation: 'qgOrbitSpin 9s linear infinite' }}
          >
            <span
              className="absolute -top-1 left-1/2 w-2 h-2 rounded-full -translate-x-1/2"
              style={{ background: 'var(--intro-accent)', boxShadow: '0 0 10px var(--intro-accent)' }}
            />
          </div>
          <div
            className="absolute inset-3 rounded-full border opacity-25"
            style={{ borderColor: 'var(--intro-secondary)', animation: 'qgOrbitSpinRev 6.5s linear infinite' }}
          />
          <div className="relative w-24 h-24 rounded-[26px] bg-white/92 backdrop-blur-md border border-white flex items-center justify-center overflow-hidden shadow-[0_18px_40px_-12px_var(--intro-glow),0_10px_28px_-10px_rgba(15,23,42,0.16)]">
            <img
              src={logoSrc}
              alt="QuizGen AI"
              onError={() => setLogoSrc('/favicon.png')}
              className="w-16 h-16 rounded-2xl object-contain"
            />
            {phase === 'peak' && (
              <span
                className="pointer-events-none absolute inset-y-0 left-0 w-10 bg-gradient-to-r from-transparent via-white/85 to-transparent"
                style={{ animation: 'qgGlassShimmer 680ms ease-out forwards' }}
              />
            )}
          </div>
        </div>
        <div className="space-y-1.5">
          <div
            className="text-3xl sm:text-4xl font-extrabold tracking-tight bg-clip-text text-transparent"
            style={{ backgroundImage: 'linear-gradient(120deg, var(--intro-primary), var(--intro-secondary), var(--intro-accent))' }}
          >
            QuizGen AI
          </div>
          <div className="text-xs sm:text-sm font-medium text-slate-600">
            Cổng Khảo thí &amp; Ngân hàng Đề thi Học thuật
          </div>
        </div>
      </div>
    </div>
  );
};
