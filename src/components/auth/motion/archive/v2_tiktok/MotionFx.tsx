import React from 'react';
import {
  CubicBezierSpec,
  MONO_FONT,
  MOTION_FPS,
  SANS_FONT,
  cubicToSvgD,
  easeInOutCubic,
  easeOutCubic,
  interpolate,
  sampleCubicBezier,
  spring,
} from './motionEngine';

interface SpotlightBackdropProps {
  frame: number;
  baseColor?: string;
  primaryGlow: string;
  secondaryGlow: string;
  glowX?: number;
  glowY?: number;
}

const BOKEH_MOTES = [
  { x: 16, y: 24, r: 90, speedX: 0.014, speedY: 0.011, phase: 0.4, opacity: 0.09 },
  { x: 84, y: 22, r: 120, speedX: 0.012, speedY: 0.015, phase: 1.8, opacity: 0.08 },
  { x: 26, y: 78, r: 110, speedX: 0.016, speedY: 0.01, phase: 3.1, opacity: 0.07 },
  { x: 76, y: 74, r: 95, speedX: 0.011, speedY: 0.017, phase: 4.5, opacity: 0.08 },
  { x: 52, y: 18, r: 75, speedX: 0.018, speedY: 0.013, phase: 2.3, opacity: 0.06 },
  { x: 48, y: 86, r: 130, speedX: 0.013, speedY: 0.012, phase: 5.2, opacity: 0.07 },
];

/**
 * Rich atmospheric dark backdrop with breathing spotlight, architectural dot grid,
 * drifting bokeh depth motes, and edge vignette.
 */
export const SpotlightBackdrop: React.FC<SpotlightBackdropProps> = ({
  frame,
  baseColor = '#040812',
  primaryGlow,
  secondaryGlow,
  glowX = 50,
  glowY = 58,
}) => {
  const breathe = 1 + 0.055 * Math.sin(frame * 0.035);
  const shiftX = Math.sin(frame * 0.02) * 3.5;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        backgroundColor: baseColor,
        overflow: 'hidden',
        fontFamily: SANS_FONT,
      }}
    >
      {/* Main breathing atmospheric spotlight */}
      <div
        style={{
          position: 'absolute',
          inset: '-25%',
          background: `radial-gradient(ellipse 68% 58% at ${glowX + shiftX}% ${glowY}%, ${primaryGlow}4C 0%, ${secondaryGlow}22 42%, transparent 74%)`,
          transform: `scale(${breathe})`,
        }}
      />

      {/* Counter-glow corner wash */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `radial-gradient(circle at ${100 - glowX}% 16%, ${secondaryGlow}24 0%, transparent 46%)`,
        }}
      />

      {/* Slow drifting ambient bokeh depth motes */}
      {BOKEH_MOTES.map((mote, i) => {
        const dx = Math.sin(frame * mote.speedX + mote.phase) * 28;
        const dy = Math.cos(frame * mote.speedY + mote.phase) * 20;
        const color = i % 2 === 0 ? primaryGlow : secondaryGlow;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: `${mote.x}%`,
              top: `${mote.y}%`,
              width: mote.r * 2,
              height: mote.r * 2,
              borderRadius: '50%',
              background: `radial-gradient(circle, ${color} 0%, transparent 72%)`,
              opacity: mote.opacity,
              transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px))`,
              pointerEvents: 'none',
            }}
          />
        );
      })}

      {/* Ultra-subtle architectural dot matrix */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage:
            'radial-gradient(rgba(255, 255, 255, 0.075) 1px, transparent 1px)',
          backgroundSize: '44px 44px',
          maskImage:
            'radial-gradient(ellipse 75% 70% at 50% 50%, black 22%, transparent 90%)',
          WebkitMaskImage:
            'radial-gradient(ellipse 75% 70% at 50% 50%, black 22%, transparent 90%)',
        }}
      />

      {/* Soft cinematic vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 85% 85% at 50% 50%, transparent 52%, rgba(0, 0, 0, 0.74) 100%)',
          pointerEvents: 'none',
        }}
      />
    </div>
  );
};

interface CometBezierTrailProps {
  frame: number;
  bezier: CubicBezierSpec;
  color: string;
  startFrame: number;
  durationFrames: number;
  fadeOutFrame?: number;
}

/**
 * 3-layer luminous curved Bezier comet beam with leading light orb and impact flare.
 */
export const CometBezierTrail: React.FC<CometBezierTrailProps> = ({
  frame,
  bezier,
  color,
  startFrame,
  durationFrames,
  fadeOutFrame,
}) => {
  const rawProgress = interpolate(
    frame,
    [startFrame, startFrame + durationFrames],
    [0, 1],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  if (rawProgress <= 0) return null;

  const progress = easeOutCubic(rawProgress);
  const d = cubicToSvgD(bezier);
  const sampled = sampleCubicBezier(bezier);
  const headPoint = sampled.getPointAtProgress(progress);
  const dashOffset = sampled.totalLength * (1 - progress);

  const fadeOut = fadeOutFrame
    ? interpolate(frame, [fadeOutFrame, fadeOutFrame + 24], [1, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 1;

  const appearOpacity = interpolate(rawProgress, [0, 0.08], [0, 1], {
    extrapolateRight: 'clamp',
  });

  const opacity = appearOpacity * fadeOut;
  if (opacity <= 0.01) return null;

  // Impact flare ring when the comet touches the prompt bar edge
  const impactStart = startFrame + Math.round(durationFrames * 0.88);
  const impactProg = interpolate(frame, [impactStart, impactStart + 26], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <g style={{ opacity }}>
      {/* Outer wide bloom */}
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={18}
        strokeLinecap="round"
        strokeDasharray={sampled.totalLength}
        strokeDashoffset={dashOffset}
        style={{ opacity: 0.26, filter: 'blur(11px)' }}
      />
      {/* Mid neon glow */}
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={6}
        strokeLinecap="round"
        strokeDasharray={sampled.totalLength}
        strokeDashoffset={dashOffset}
        style={{ opacity: 0.78, filter: 'blur(2px)' }}
      />
      {/* White-hot core */}
      <path
        d={d}
        fill="none"
        stroke="#FFFFFF"
        strokeWidth={2.5}
        strokeLinecap="round"
        strokeDasharray={sampled.totalLength}
        strokeDashoffset={dashOffset}
        style={{ opacity: 0.94 }}
      />
      {/* Bright leading comet orb */}
      <circle
        cx={headPoint.x}
        cy={headPoint.y}
        r={24}
        fill={color}
        style={{ opacity: 0.45, filter: 'blur(10px)' }}
      />
      <circle
        cx={headPoint.x}
        cy={headPoint.y}
        r={9}
        fill="#FFFFFF"
        style={{ filter: `drop-shadow(0 0 12px ${color})` }}
      />
      {/* Luminous impact ripple */}
      {impactProg > 0 && impactProg < 1 && (
        <circle
          cx={bezier.x1}
          cy={bezier.y1}
          r={10 + impactProg * 42}
          fill="none"
          stroke={color}
          strokeWidth={3 * (1 - impactProg)}
          style={{ opacity: (1 - impactProg) * 0.85 }}
        />
      )}
    </g>
  );
};

interface OrbLineRevealProps {
  frame: number;
  text: string;
  subtext?: string;
  startFrame: number;
  durationFrames?: number;
  accentColor?: string;
}

/**
 * Glowing orb sweeping left-to-right across a frosted light beam to reveal headline text.
 */
export const OrbLineReveal: React.FC<OrbLineRevealProps> = ({
  frame,
  text,
  subtext,
  startFrame,
  durationFrames = 64,
  accentColor = '#22D3EE',
}) => {
  const rawProgress = interpolate(
    frame,
    [startFrame, startFrame + durationFrames],
    [0, 1],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  const progress = easeInOutCubic(rawProgress);
  const revealPct = progress * 100;
  const orbOpacity = interpolate(
    rawProgress,
    [0, 0.06, 0.9, 1],
    [0, 1, 1, 0.35],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  return (
    <div
      style={{
        position: 'relative',
        width: 1220,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 18,
      }}
    >
      <div
        style={{
          fontSize: 40,
          fontWeight: 700,
          color: '#FFFFFF',
          textAlign: 'center',
          letterSpacing: '-0.02em',
          lineHeight: 1.32,
          clipPath: `inset(0 ${100 - revealPct}% 0 0)`,
          textShadow: `0 0 28px ${accentColor}55`,
        }}
      >
        {text}
      </div>

      {/* Luminous Progress Beam + Leading Orb */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          height: 16,
          display: 'flex',
          alignItems: 'center',
        }}
      >
        <div
          style={{
            width: `${revealPct}%`,
            height: 6,
            borderRadius: 999,
            background: `linear-gradient(90deg, transparent 0%, ${accentColor}AA 45%, #FFFFFF 100%)`,
            boxShadow: `0 0 24px ${accentColor}`,
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: `${revealPct}%`,
            transform: 'translateX(-50%)',
            width: 24,
            height: 24,
            borderRadius: '50%',
            backgroundColor: '#FFFFFF',
            boxShadow: `0 0 18px 6px ${accentColor}, 0 0 42px 12px ${accentColor}88`,
            opacity: orbOpacity,
          }}
        />
      </div>

      {subtext && (
        <div
          style={{
            fontFamily: MONO_FONT,
            fontSize: 18,
            fontWeight: 600,
            color: '#94A3B8',
            opacity: interpolate(rawProgress, [0.45, 0.95], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
          }}
        >
          {subtext}
        </div>
      )}
    </div>
  );
};

interface EditorialCaptionProps {
  frame: number;
  text: string;
  accentColor?: string;
  enterFrame?: number;
}

/** Clean bottom cinema caption inspired by editorial SaaS motion design. */
export const EditorialCaption: React.FC<EditorialCaptionProps> = ({
  frame,
  text,
  accentColor = '#F59E0B',
  enterFrame = 16,
}) => {
  const p = spring({
    frame: Math.max(0, frame - enterFrame),
    fps: MOTION_FPS,
    config: { damping: 18, stiffness: 140 },
  });

  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 58,
        display: 'flex',
        justifyContent: 'center',
        zIndex: 40,
        opacity: interpolate(p, [0, 1], [0, 1]),
        transform: `translateY(${interpolate(p, [0, 1], [16, 0])}px)`,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 12,
          fontFamily: SANS_FONT,
          fontSize: 26,
          fontWeight: 600,
          color: '#E2E8F0',
          letterSpacing: '-0.01em',
          textShadow: '0 4px 20px rgba(0, 0, 0, 0.75)',
        }}
      >
        <span style={{ color: accentColor, fontSize: 28 }}>✦</span>
        <span>{text}</span>
      </div>
    </div>
  );
};

interface GlowingCursorProps {
  frame: number;
  points: Array<{ frame: number; x: number; y: number }>;
  clickFrames?: number[];
  accentColor?: string;
  fadeOutFrame?: number;
}

/** Smooth eased cursor orb with click press feedback and expanding neon ripple. */
export const GlowingCursor: React.FC<GlowingCursorProps> = ({
  frame,
  points,
  clickFrames = [],
  accentColor = '#22D3EE',
  fadeOutFrame,
}) => {
  if (points.length === 0) return null;
  if (frame < points[0].frame - 4) return null;

  let x = points[0].x;
  let y = points[0].y;
  if (points.length > 1) {
    if (frame <= points[0].frame) {
      x = points[0].x;
      y = points[0].y;
    } else if (frame >= points[points.length - 1].frame) {
      x = points[points.length - 1].x;
      y = points[points.length - 1].y;
    } else {
      for (let i = 0; i < points.length - 1; i++) {
        const a = points[i];
        const b = points[i + 1];
        if (frame >= a.frame && frame <= b.frame) {
          const span = b.frame - a.frame || 1;
          const t = easeInOutCubic((frame - a.frame) / span);
          x = a.x + t * (b.x - a.x);
          y = a.y + t * (b.y - a.y);
          break;
        }
      }
    }
  }

  const fadeIn = interpolate(frame, [points[0].frame, points[0].frame + 12], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = fadeOutFrame
    ? interpolate(frame, [fadeOutFrame, fadeOutFrame + 14], [1, 0], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 1;
  const opacity = fadeIn * fadeOut;
  if (opacity <= 0.01) return null;

  let scale = 1;
  let activeRipple = 0;
  for (const cf of clickFrames) {
    if (frame >= cf - 3 && frame <= cf + 20) {
      if (frame <= cf + 5) {
        scale = interpolate(frame, [cf - 3, cf, cf + 5], [1, 0.76, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
      }
      activeRipple = interpolate(frame, [cf, cf + 20], [0.01, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
    }
  }

  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        pointerEvents: 'none',
        opacity,
        zIndex: 45,
        transform: `translate(-6px, -4px) scale(${scale})`,
      }}
    >
      {activeRipple > 0 && activeRipple < 1 && (
        <div
          style={{
            position: 'absolute',
            left: -18,
            top: -18,
            width: 48,
            height: 48,
            borderRadius: '50%',
            border: `2.5px solid ${accentColor}`,
            boxShadow: `0 0 18px ${accentColor}`,
            transform: `scale(${0.45 + activeRipple * 1.45})`,
            opacity: 1 - activeRipple,
          }}
        />
      )}
      <svg width="34" height="34" viewBox="0 0 24 24" fill="none">
        <path
          d="M4 3L19.5 11.2L12.6 13.4L9.8 20.2L4 3Z"
          fill="#FFFFFF"
          stroke="#008689"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
};
