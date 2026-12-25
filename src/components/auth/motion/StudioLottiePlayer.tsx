import React, { useEffect, useRef } from 'react';
import type { AnimationItem } from 'lottie-web';

export interface StudioLottiePlayerProps {
  animationData: Record<string, unknown>;
  accentColor?: string;
  secondaryColor?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
  onError: () => void;
}

/**
 * Lazy-loaded vector Lottie player for After Effects / Jitter JSON exports.
 * Syncs natively with Tab 1 Play/Pause state and emits single-shot onComplete.
 */
export const StudioLottiePlayer: React.FC<StudioLottiePlayerProps> = ({
  animationData,
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  isActive,
  isPaused,
  onComplete,
  onError,
}) => {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const progressRef = useRef<HTMLDivElement | null>(null);
  const animRef = useRef<AnimationItem | null>(null);
  const completedRef = useRef(false);

  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;

  const isActiveRef = useRef(isActive);
  isActiveRef.current = isActive;

  const isPausedRef = useRef(isPaused);
  isPausedRef.current = isPaused;

  useEffect(() => {
    const container = hostRef.current;
    if (!container) return;

    let cancelled = false;

    const mount = async () => {
      try {
        const mod = await import('lottie-web/build/player/lottie_light');
        const lottie = mod.default;
        if (cancelled || !hostRef.current) return;

        container.innerHTML = '';
        completedRef.current = false;

        const anim = lottie.loadAnimation({
          container,
          renderer: 'svg',
          loop: false,
          autoplay: false,
          animationData,
          rendererSettings: {
            preserveAspectRatio: 'xMidYMid slice',
          },
        });
        animRef.current = anim;

        anim.addEventListener('enterFrame', (ev) => {
          if (!progressRef.current || !ev.totalTime) return;
          const pct = Math.min(1, Math.max(0, ev.currentTime / ev.totalTime));
          progressRef.current.style.transform = `scaleX(${pct})`;
        });

        anim.addEventListener('complete', () => {
          if (!completedRef.current) {
            completedRef.current = true;
            window.setTimeout(() => onCompleteRef.current(), 0);
          }
        });

        anim.addEventListener('data_failed', () => {
          onErrorRef.current();
        });

        if (isActiveRef.current && !isPausedRef.current) {
          anim.goToAndPlay(0, true);
        }
      } catch {
        if (!cancelled) onErrorRef.current();
      }
    };

    void mount();

    return () => {
      cancelled = true;
      if (animRef.current) {
        animRef.current.destroy();
        animRef.current = null;
      }
    };
  }, [animationData]);

  useEffect(() => {
    const anim = animRef.current;
    if (!anim) return;
    if (isActive) {
      completedRef.current = false;
      if (isPaused) {
        anim.goToAndStop(0, true);
      } else {
        anim.goToAndPlay(0, true);
      }
    } else {
      anim.pause();
    }
  }, [isActive]);

  useEffect(() => {
    const anim = animRef.current;
    if (!anim || !isActive) return;
    if (isPaused) {
      anim.pause();
    } else if (!completedRef.current) {
      anim.play();
    }
  }, [isPaused, isActive]);

  return (
    <div className="relative w-full h-full overflow-hidden bg-[#F8FAFC] select-none">
      <div ref={hostRef} className="w-full h-full" />

      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          bottom: 0,
          height: 3,
          backgroundColor: 'rgba(15, 23, 42, 0.08)',
          zIndex: 15,
          pointerEvents: 'none',
        }}
      >
        <div
          ref={progressRef}
          style={{
            width: '100%',
            height: '100%',
            transformOrigin: 'left center',
            transform: 'scaleX(0)',
            background: `linear-gradient(90deg, ${accentColor}, ${secondaryColor}, #10B981)`,
          }}
        />
      </div>
    </div>
  );
};
