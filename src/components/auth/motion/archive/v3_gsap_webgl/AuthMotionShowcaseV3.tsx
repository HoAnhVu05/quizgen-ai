import React, { useEffect, useRef } from 'react';
import gsap from 'gsap';
import { MotionStageLayers } from './MotionStageLayers';
import {
  MasterMotionState,
  TOTAL_DURATION_SEC,
  buildMasterTimeline,
  createInitialMotionState,
} from './buildMasterTimeline';
import { renderVfxFrame } from './vfxCanvas';
import { AuroraRenderer, createAuroraRenderer } from './webglAurora';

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

/**
 * GPU-accelerated GSAP + WebGL Aurora Shader + Additive Particle VFX Showcase.
 * Zero React re-renders during playback: all 60/120fps choreography is driven
 * directly via GSAP timeline, WebGL uniforms, and Canvas2D additive layers.
 */
export const AuthMotionShowcaseV3: React.FC<AuthMotionShowcaseProps> = ({
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  brandLogoUrl,
  isActive,
  isPaused,
  onComplete,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const scaleWrapRef = useRef<HTMLDivElement | null>(null);
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const vfxCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const progressFillRef = useRef<HTMLDivElement | null>(null);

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

  const renderFrameAtCurrentTime = (tl: gsap.core.Timeline | null) => {
    const timeSec = tl ? tl.time() : 0;
    const state = motionStateRef.current;

    if (auroraRef.current) {
      auroraRef.current.render({
        timeSec,
        primaryHex: state.primaryHex,
        secondaryHex: state.secondaryHex,
        baseHex: state.baseHex,
        shockwave: state.shockwave,
        shockOriginX: state.shockOriginX,
        shockOriginY: state.shockOriginY,
        warp: state.warp,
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
            warp: state.warp,
          });
        }
      } catch {
        // Ignore in headless/jsdom environments without 2D canvas
      }
    }

    if (progressFillRef.current) {
      const pct = Math.min(1, Math.max(0, timeSec / TOTAL_DURATION_SEC));
      progressFillRef.current.style.transform = `scaleX(${pct})`;
    }
  };

  // Keep 1920x1080 DOM stage smoothly scaled to container width via direct style transform
  useEffect(() => {
    const container = containerRef.current;
    const scaleWrap = scaleWrapRef.current;
    if (!container || !scaleWrap) return;

    const applyScale = (w: number) => {
      const s = w > 0 ? w / LOGICAL_WIDTH : 0.35;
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
  }, []);

  // Initialize WebGL Aurora renderer + GSAP 3D Master Timeline
  useEffect(() => {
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
  }, [accentColor, secondaryColor]);

  // Reset & restart cleanly when entering Tab 1
  useEffect(() => {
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
  }, [isActive, accentColor, secondaryColor]);

  // Pause / resume cleanly preserving exact frame & shader state
  useEffect(() => {
    const tl = timelineRef.current;
    if (!tl || !isActive) return;
    if (isPaused) {
      tl.pause();
      renderFrameAtCurrentTime(tl);
    } else if (!completedRef.current) {
      tl.play();
    }
  }, [isPaused, isActive]);

  // Unified GPU render loop synced directly to GSAP master clock
  useEffect(() => {
    if (!isActive || isPaused) return;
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
  }, [isActive, isPaused]);

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full overflow-hidden select-none bg-[#030712]"
    >
      {/* Layer 0: GPU WebGL Plasma Aurora Shader (960x540 upscaled smoothly) */}
      <canvas
        ref={glCanvasRef}
        width={960}
        height={540}
        className="absolute inset-0 w-full h-full pointer-events-none"
        style={{ zIndex: 1 }}
      />

      {/* Layer 1: High-DPI Additive Particle & Beam VFX Canvas */}
      <canvas
        ref={vfxCanvasRef}
        width={1280}
        height={720}
        className="absolute inset-0 w-full h-full pointer-events-none"
        style={{ zIndex: 2 }}
      />

      {/* Layer 2: Continuous 3D Match-Cut DOM Stage */}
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

      {/* Layer 3: Ultra-thin Neon Cinema Progress Rail (GPU scaleX transform) */}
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
            boxShadow: '0 0 10px rgba(34, 211, 238, 0.85)',
          }}
        />
      </div>
    </div>
  );
};
