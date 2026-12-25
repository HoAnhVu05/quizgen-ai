import React, { useEffect, useRef, useState } from 'react';
import {
  MOTION_FPS,
  SCENE_WINDOWS,
  STAGE_HEIGHT,
  STAGE_WIDTH,
  TOTAL_FRAMES,
  TRANSITION_FRAMES,
  interpolate,
} from './motionEngine';
import { SceneA_CometPrompt } from './SceneA_CometPrompt';
import { SceneB_IsometricLayers } from './SceneB_IsometricLayers';
import { SceneC_LiveBuilder } from './SceneC_LiveBuilder';
import { SceneD_MorphOutro } from './SceneD_MorphOutro';

export interface AuthMotionShowcaseProps {
  accentColor?: string;
  secondaryColor?: string;
  brandLogoUrl?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
}

interface SceneLayerState {
  visible: boolean;
  localFrame: number;
  opacity: number;
  scale: number;
}

function getSceneLayerState(
  frame: number,
  start: number,
  end: number,
  hasFadeIn: boolean,
  hasFadeOut: boolean
): SceneLayerState {
  if (frame < start || frame > end) {
    return { visible: false, localFrame: 0, opacity: 0, scale: 1 };
  }

  const inAlpha = hasFadeIn
    ? interpolate(frame, [start, start + TRANSITION_FRAMES], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 1;

  const outAlpha = hasFadeOut
    ? interpolate(frame, [end - TRANSITION_FRAMES, end], [1, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 1;

  const opacity = inAlpha * outAlpha;
  const scale = hasFadeIn && inAlpha < 1 ? 1.03 - 0.03 * inAlpha : 1;

  return {
    visible: opacity > 0.005,
    localFrame: frame - start,
    opacity,
    scale,
  };
}

/**
 * Cinema-grade 60fps React + SVG + CSS-3D product showcase for the Login screen.
 * Scales a crisp 1920x1080 virtual stage uniformly via ResizeObserver and plays
 * 4 overlapping motion scenes (~21s) before advancing the showcase carousel.
 */
export const AuthMotionShowcaseV2: React.FC<AuthMotionShowcaseProps> = ({
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  brandLogoUrl,
  isActive,
  isPaused,
  onComplete,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const frameRef = useRef(0);
  const completedRef = useRef(false);
  const [frame, setFrame] = useState(0);
  const [stageScale, setStageScale] = useState(0.35);

  // Measure container width and keep 1920x1080 virtual canvas scaled cleanly
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const updateScale = (width: number) => {
      if (width > 0) {
        setStageScale(width / STAGE_WIDTH);
      }
    };

    updateScale(el.clientWidth);

    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? el.clientWidth;
      updateScale(width);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Reset timeline on entering Tab 1
  useEffect(() => {
    if (isActive) {
      frameRef.current = 0;
      completedRef.current = false;
      setFrame(0);
    }
  }, [isActive]);

  // 60fps requestAnimationFrame timeline driver
  useEffect(() => {
    if (!isActive || isPaused || completedRef.current) return;
    if (typeof window === 'undefined' || typeof window.requestAnimationFrame === 'undefined') {
      return;
    }

    let lastTime = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      const deltaMs = Math.min(Math.max(0, now - lastTime), 50);
      lastTime = now;

      const nextFrame = frameRef.current + (deltaMs / 1000) * MOTION_FPS;
      if (nextFrame >= TOTAL_FRAMES) {
        frameRef.current = TOTAL_FRAMES;
        setFrame(TOTAL_FRAMES);
        if (!completedRef.current) {
          completedRef.current = true;
          window.setTimeout(onComplete, 0);
        }
        return;
      }

      frameRef.current = nextFrame;
      setFrame(nextFrame);
      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [isActive, isPaused, onComplete]);

  const progressPct = Math.min(100, Math.max(0, (frame / TOTAL_FRAMES) * 100));

  const stateA = getSceneLayerState(
    frame,
    SCENE_WINDOWS.sceneA.start,
    SCENE_WINDOWS.sceneA.end,
    false,
    true
  );
  const stateB = getSceneLayerState(
    frame,
    SCENE_WINDOWS.sceneB.start,
    SCENE_WINDOWS.sceneB.end,
    true,
    true
  );
  const stateC = getSceneLayerState(
    frame,
    SCENE_WINDOWS.sceneC.start,
    SCENE_WINDOWS.sceneC.end,
    true,
    true
  );
  const stateD = getSceneLayerState(
    frame,
    SCENE_WINDOWS.sceneD.start,
    SCENE_WINDOWS.sceneD.end,
    true,
    false
  );

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full overflow-hidden select-none bg-[#030712]"
    >
      {/* Scaled 1920x1080 Cinema Stage */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          width: STAGE_WIDTH,
          height: STAGE_HEIGHT,
          transformOrigin: 'top left',
          transform: `scale(${stageScale})`,
          overflow: 'hidden',
        }}
      >
        {stateA.visible && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              opacity: stateA.opacity,
            }}
          >
            <SceneA_CometPrompt
              frame={stateA.localFrame}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
            />
          </div>
        )}

        {stateB.visible && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              opacity: stateB.opacity,
              transform: `scale(${stateB.scale})`,
            }}
          >
            <SceneB_IsometricLayers
              frame={stateB.localFrame}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
            />
          </div>
        )}

        {stateC.visible && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              opacity: stateC.opacity,
              transform: `scale(${stateC.scale})`,
            }}
          >
            <SceneC_LiveBuilder
              frame={stateC.localFrame}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
            />
          </div>
        )}

        {stateD.visible && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              opacity: stateD.opacity,
              transform: `scale(${stateD.scale})`,
            }}
          >
            <SceneD_MorphOutro
              frame={stateD.localFrame}
              accentColor={accentColor}
              secondaryColor={secondaryColor}
              brandLogoUrl={brandLogoUrl}
            />
          </div>
        )}
      </div>

      {/* Ultra-thin glowing bottom cinema progress rail */}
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
          style={{
            height: '100%',
            width: `${progressPct}%`,
            background: `linear-gradient(90deg, ${accentColor}, #22D3EE, #F59E0B)`,
            boxShadow: '0 0 10px rgba(34, 211, 238, 0.85)',
          }}
        />
      </div>
    </div>
  );
};
