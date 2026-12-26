import React, { useEffect, useRef, useState } from 'react';
import { Alignment, Fit, Layout, RuntimeLoader, useRive } from '@rive-app/react-canvas';
import riveWasmUrl from '@rive-app/canvas/rive.wasm?url';

RuntimeLoader.setWasmUrl(riveWasmUrl);

export interface StudioRivePlayerProps {
  src: string;
  accentColor?: string;
  secondaryColor?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
  onError: () => void;
}

const DEFAULT_RIVE_CYCLE_MS = 20000;

/**
 * Interactive Rive (.riv) runtime player with self-hosted WASM asset,
 * pointer/hover state-machine support, and play/pause auto-advance control.
 */
export const StudioRivePlayer: React.FC<StudioRivePlayerProps> = ({
  src,
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  isActive,
  isPaused,
  onComplete,
  onError,
}) => {
  const progressRef = useRef<HTMLDivElement | null>(null);
  const elapsedRef = useRef(0);
  const completedRef = useRef(false);
  const [hasLoaded, setHasLoaded] = useState(false);

  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  const { RiveComponent, rive } = useRive({
    src,
    autoplay: true,
    layout: new Layout({
      fit: Fit.Cover,
      alignment: Alignment.Center,
    }),
    onLoad: () => {
      setHasLoaded(true);
    },
    onLoadError: () => {
      onError();
    },
  });

  useEffect(() => {
    if (!rive) return;
    if (isActive && !isPaused) {
      rive.play();
    } else {
      rive.pause();
    }
  }, [rive, isActive, isPaused]);

  useEffect(() => {
    if (isActive) {
      elapsedRef.current = 0;
      completedRef.current = false;
      if (progressRef.current) {
        progressRef.current.style.transform = 'scaleX(0)';
      }
      if (rive) {
        rive.reset();
        if (!isPaused) rive.play();
      }
    }
  }, [isActive]);

  // Smooth cycle timer for interactive Rive state machines so the showcase advances cleanly
  useEffect(() => {
    if (!isActive || isPaused || !hasLoaded || completedRef.current) return;
    if (typeof window === 'undefined' || typeof window.requestAnimationFrame === 'undefined') {
      return;
    }

    let last = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      const delta = Math.min(Math.max(0, now - last), 80);
      last = now;
      elapsedRef.current += delta;

      if (progressRef.current) {
        const pct = Math.min(1, elapsedRef.current / DEFAULT_RIVE_CYCLE_MS);
        progressRef.current.style.transform = `scaleX(${pct})`;
      }

      if (elapsedRef.current >= DEFAULT_RIVE_CYCLE_MS) {
        if (!completedRef.current) {
          completedRef.current = true;
          window.setTimeout(() => onCompleteRef.current(), 0);
        }
        return;
      }
      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [isActive, isPaused, hasLoaded]);

  return (
    <div className="relative w-full h-full overflow-hidden bg-[#F8FAFC] select-none">
      <RiveComponent className="w-full h-full" />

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
