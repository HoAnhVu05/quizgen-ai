import React, { Suspense, useEffect, useRef, useState } from 'react';
import gsap from 'gsap';
import { MotionStageLayers } from './motion/MotionStageLayers';
import {
  MasterMotionState,
  TOTAL_DURATION_SEC,
  buildMasterTimeline,
  createInitialMotionState,
} from './motion/buildMasterTimeline';
import {
  StudioAssetMatch,
  detectShowcaseStudioAsset,
  parseDroppedStudioFile,
} from './motion/studioAssetDetector';
import { renderVfxFrame } from './motion/vfxCanvas';
import { AuroraRenderer, createAuroraRenderer } from './motion/webglAurora';

const LazyStudioLottiePlayer = React.lazy(() =>
  import('./motion/StudioLottiePlayer').then((m) => ({ default: m.StudioLottiePlayer }))
);

const LazyStudioRivePlayer = React.lazy(() =>
  import('./motion/StudioRivePlayer').then((m) => ({ default: m.StudioRivePlayer }))
);

export interface AuthMotionShowcaseProps {
  accentColor?: string;
  secondaryColor?: string;
  brandLogoUrl?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
}

const LOGICAL_WIDTH = 1920;
const LOGICAL_HEIGHT = 1080;

function isLocalPreviewHost(): boolean {
  if (typeof window === 'undefined') return false;
  const host = window.location?.hostname || '';
  return host === 'localhost' || host === '127.0.0.1';
}

/**
 * Unified Showcase Host supporting:
 * 1) Studio Rive (.riv) or Jitter/AE Lottie (.json) via lazy runtime players
 *    (auto-detected from `/showcase/intro.riv` / `/showcase/intro-lottie.json`
 *    or tested via local drag-and-drop preview).
 * 2) GPU WebGL + Additive/Prismatic VFX + 6-Axis GSAP "Living Prism" fallback.
 */
export const AuthMotionShowcase: React.FC<AuthMotionShowcaseProps> = ({
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  brandLogoUrl,
  isActive,
  isPaused,
  onComplete,
}) => {
  const [studioAsset, setStudioAsset] = useState<StudioAssetMatch | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const scaleWrapRef = useRef<HTMLDivElement | null>(null);
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const vfxCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const progressFillRef = useRef<HTMLDivElement | null>(null);
  const studioObjectUrlRef = useRef<string | null>(null);

  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  const isActiveRef = useRef(isActive);
  isActiveRef.current = isActive;

  const isPausedRef = useRef(isPaused);
  isPausedRef.current = isPaused;

  const completedRef = useRef(false);
  const auroraRef = useRef<AuroraRenderer | null>(null);
  const motionStateRef = useRef<MasterMotionState>(
    createInitialMotionState(accentColor, secondaryColor)
  );
  const timelineRef = useRef<gsap.core.Timeline | null>(null);
  const baseScaleRef = useRef(0.35);

  const replaceStudioAsset = (next: StudioAssetMatch | null) => {
    if (studioObjectUrlRef.current && (!next || next.type !== 'rive' || next.objectUrl !== studioObjectUrlRef.current)) {
      URL.revokeObjectURL(studioObjectUrlRef.current);
      studioObjectUrlRef.current = null;
    }
    if (next && next.type === 'rive' && next.objectUrl) {
      studioObjectUrlRef.current = next.objectUrl;
    }
    setStudioAsset(next);
  };

  // Auto-detect optional `/showcase/intro.riv` or `/showcase/intro-lottie.json`
  useEffect(() => {
    if (typeof fetch !== 'function') return;
    const ac = typeof AbortController !== 'undefined' ? new AbortController() : undefined;

    void detectShowcaseStudioAsset(ac?.signal).then((match) => {
      if (match) replaceStudioAsset(match);
    });

    return () => {
      ac?.abort();
      if (studioObjectUrlRef.current) {
        URL.revokeObjectURL(studioObjectUrlRef.current);
        studioObjectUrlRef.current = null;
      }
    };
  }, []);

  const renderFrameAtCurrentTime = (tl: gsap.core.Timeline | null) => {
    const timeSec = tl ? tl.time() : 0;
    const state = motionStateRef.current;

    if (auroraRef.current) {
      auroraRef.current.render({
        timeSec,
        primaryHex: state.primaryHex,
        secondaryHex: state.secondaryHex,
        baseHex: state.baseHex,
        lightX: state.lightX,
        lightY: state.lightY,
        rayIntensity: state.rayIntensity,
        caustic: state.caustic,
        shockwave: state.shockwave,
        shockOriginX: state.shockOriginX,
        shockOriginY: state.shockOriginY,
        warp: state.warp,
        chroma: state.chroma,
      });
    }

    const vfxCanvas = vfxCanvasRef.current;
    if (vfxCanvas) {
      try {
        const ctx = vfxCanvas.getContext('2d');
        if (ctx) {
          renderVfxFrame(ctx, vfxCanvas.width, vfxCanvas.height, timeSec, {
            primaryHex: state.primaryHex,
            secondaryHex: state.secondaryHex,
            lightX: state.lightX,
            lightY: state.lightY,
            warp: state.warp,
          });
        }
      } catch {
        // Ignore in headless/jsdom environments without 2D canvas
      }
    }

    const root = stageRef.current;
    if (root) {
      const shadowX = ((0.5 - state.lightX) * 58).toFixed(1);
      const shadowY = ((0.5 - state.lightY) * 58).toFixed(1);
      root.style.setProperty('--qg-shadow-x', `${shadowX}px`);
      root.style.setProperty('--qg-shadow-y', `${shadowY}px`);
      root.style.setProperty('--qg-rim-deg', `${state.lightDeg.toFixed(1)}deg`);
      root.style.setProperty('--qg-dof-front', `${state.dofFront.toFixed(1)}px`);
      root.style.setProperty('--qg-dof-back', `${state.dofBack.toFixed(1)}px`);

      const dirBlur = root.querySelector('[data-motion="dir-blur"]');
      if (dirBlur) {
        dirBlur.setAttribute('stdDeviation', `${state.blurX.toFixed(1)} ${state.blurY.toFixed(1)}`);
      }

      const camRig = root.querySelector<HTMLElement>('[data-motion="camera-rig"]');
      const pBack = root.querySelector<HTMLElement>('[data-motion="parallax-back"]');
      const pFront = root.querySelector<HTMLElement>('[data-motion="parallax-front"]');
      if (camRig) {
        const camX = Number(gsap.getProperty(camRig, 'x')) || 0;
        const camY = Number(gsap.getProperty(camRig, 'y')) || 0;
        if (pBack) pBack.style.transform = `translate(${(camX * 0.22).toFixed(1)}px, ${(camY * 0.22).toFixed(1)}px)`;
        if (pFront) pFront.style.transform = `translate(${(camX * 2.1).toFixed(1)}px, ${(camY * 2.1).toFixed(1)}px)`;
      }
    }

    if (scaleWrapRef.current) {
      const steadicamX = Math.sin(timeSec * 1.15) * 4;
      const steadicamY = Math.cos(timeSec * 0.85) * 3;
      const shakeX = state.shakeAmp * Math.sin(timeSec * 58);
      const shakeY = state.shakeAmp * Math.cos(timeSec * 49);
      const scale = baseScaleRef.current;
      scaleWrapRef.current.style.transform = `translate(${((steadicamX + shakeX) * scale).toFixed(2)}px, ${((steadicamY + shakeY) * scale).toFixed(2)}px) scale(${scale})`;
    }

    if (progressFillRef.current) {
      const pct = Math.min(1, Math.max(0, timeSec / TOTAL_DURATION_SEC));
      progressFillRef.current.style.transform = `scaleX(${pct})`;
    }
  };

  useEffect(() => {
    if (studioAsset) return;
    const container = containerRef.current;
    const scaleWrap = scaleWrapRef.current;
    if (!container || !scaleWrap) return;

    const applyScale = (w: number) => {
      const s = w > 0 ? w / LOGICAL_WIDTH : 0.35;
      baseScaleRef.current = s;
      scaleWrap.style.transform = `scale(${s})`;
    };

    applyScale(container.clientWidth);
    if (typeof ResizeObserver === 'undefined') return;

    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width ?? container.clientWidth;
      applyScale(w);
    });
    ro.observe(container);
    return () => ro.disconnect();
  }, [studioAsset]);

  useEffect(() => {
    if (studioAsset) return;
    const glCanvas = glCanvasRef.current;
    const stageEl = stageRef.current;
    if (!glCanvas || !stageEl) return;

    auroraRef.current = createAuroraRenderer(glCanvas);
    motionStateRef.current = createInitialMotionState(accentColor, secondaryColor);
    completedRef.current = false;

    const { context, timeline } = buildMasterTimeline(
      stageEl,
      motionStateRef.current,
      accentColor,
      secondaryColor,
      () => {
        if (!completedRef.current) {
          completedRef.current = true;
          window.setTimeout(() => onCompleteRef.current(), 0);
        }
      }
    );
    timelineRef.current = timeline;
    timeline.seek(0);
    renderFrameAtCurrentTime(timeline);

    if (isActiveRef.current && !isPausedRef.current) {
      timeline.play(0);
    }

    return () => {
      timeline.kill();
      context.revert();
      timelineRef.current = null;
      if (auroraRef.current) {
        auroraRef.current.dispose();
        auroraRef.current = null;
      }
    };
  }, [accentColor, secondaryColor, studioAsset]);

  useEffect(() => {
    if (studioAsset) return;
    const tl = timelineRef.current;
    if (!tl) return;
    if (isActive) {
      completedRef.current = false;
      motionStateRef.current = createInitialMotionState(accentColor, secondaryColor);
      tl.pause(0);
      tl.seek(0);
      renderFrameAtCurrentTime(tl);
      if (!isPausedRef.current) {
        tl.play(0);
      }
    } else {
      tl.pause();
    }
  }, [isActive, accentColor, secondaryColor, studioAsset]);

  useEffect(() => {
    if (studioAsset) return;
    const tl = timelineRef.current;
    if (!tl || !isActive) return;
    if (isPaused) {
      tl.pause();
      renderFrameAtCurrentTime(tl);
    } else if (!completedRef.current) {
      tl.play();
    }
  }, [isPaused, isActive, studioAsset]);

  useEffect(() => {
    if (studioAsset || !isActive || isPaused) return;
    if (typeof window === 'undefined' || typeof window.requestAnimationFrame === 'undefined') {
      return;
    }

    let rafId = 0;
    const loop = () => {
      renderFrameAtCurrentTime(timelineRef.current);
      if (isActiveRef.current && !isPausedRef.current && !completedRef.current) {
        rafId = window.requestAnimationFrame(loop);
      }
    };

    rafId = window.requestAnimationFrame(loop);
    return () => window.cancelAnimationFrame(rafId);
  }, [isActive, isPaused, studioAsset]);

  const localDropEnabled = isLocalPreviewHost();

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    if (!localDropEnabled) return;
    e.preventDefault();
    setIsDragOver(true);
  };

  const handleDragLeave = () => {
    if (!localDropEnabled) return;
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    if (!localDropEnabled) return;
    e.preventDefault();
    setIsDragOver(false);
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    void parseDroppedStudioFile(file)
      .then((match) => {
        if (match) replaceStudioAsset(match);
      })
      .catch(() => {});
  };

  return (
    <div
      ref={containerRef}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className="relative w-full h-full overflow-hidden select-none bg-[#050B16]"
    >
      {studioAsset ? (
        <Suspense fallback={<div className="w-full h-full bg-[#F8FAFC]" />}>
          {studioAsset.type === 'rive' ? (
            <LazyStudioRivePlayer
              src={studioAsset.src}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
              isActive={isActive}
              isPaused={isPaused}
              onComplete={onComplete}
              onError={() => replaceStudioAsset(null)}
            />
          ) : (
            <LazyStudioLottiePlayer
              animationData={studioAsset.animationData}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
              isActive={isActive}
              isPaused={isPaused}
              onComplete={onComplete}
              onError={() => replaceStudioAsset(null)}
            />
          )}
        </Suspense>
      ) : (
        <>
          <canvas
            ref={glCanvasRef}
            width={960}
            height={540}
            className="absolute inset-0 w-full h-full pointer-events-none"
            style={{ zIndex: 1 }}
          />

          <canvas
            ref={vfxCanvasRef}
            width={1280}
            height={720}
            className="absolute inset-0 w-full h-full pointer-events-none"
            style={{ zIndex: 2 }}
          />

          <div
            ref={scaleWrapRef}
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              width: LOGICAL_WIDTH,
              height: LOGICAL_HEIGHT,
              transformOrigin: 'top left',
              transform: 'scale(0.35)',
              zIndex: 3,
              pointerEvents: 'none',
            }}
          >
            <MotionStageLayers
              ref={stageRef}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
              brandLogoUrl={brandLogoUrl}
            />
          </div>

          <div
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              bottom: 0,
              height: 3,
              backgroundColor: 'rgba(255, 255, 255, 0.1)',
              zIndex: 15,
              pointerEvents: 'none',
            }}
          >
            <div
              ref={progressFillRef}
              style={{
                width: '100%',
                height: '100%',
                transformOrigin: 'left center',
                transform: 'scaleX(0)',
                background: `linear-gradient(90deg, ${accentColor}, #22D3EE, #F59E0B)`,
                boxShadow: '0 0 10px rgba(34, 211, 238, 0.8)',
              }}
            />
          </div>
        </>
      )}

      {isDragOver && localDropEnabled && (
        <div className="absolute inset-0 z-30 flex items-center justify-center bg-white/85 backdrop-blur-xs border-2 border-dashed border-teal-500 text-slate-800 text-xs sm:text-sm font-bold pointer-events-none">
          Thả file .riv hoặc .json (Jitter / Lottie / Rive) để xem thử trực tiếp
        </div>
      )}
    </div>
  );
};
