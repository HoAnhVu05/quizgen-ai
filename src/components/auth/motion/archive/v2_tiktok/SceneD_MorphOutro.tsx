import React, { useState } from 'react';
import { Bot, FileCheck2, ShieldCheck, Users } from 'lucide-react';
import {
  MONO_FONT,
  MOTION_FPS,
  SANS_FONT,
  interpolate,
  spring,
} from './motionEngine';
import { OrbLineReveal, SpotlightBackdrop } from './MotionFx';

export interface SceneDProps {
  frame: number;
  accentColor: string;
  secondaryColor: string;
  brandLogoUrl?: string;
}

const FEATURE_PILLS = [
  { icon: ShieldCheck, text: 'Đối soát RAG Trang Gốc', color: '#22D3EE', delay: 62 },
  { icon: FileCheck2, text: '8 Mã Đề · A4 OMR · QTI', color: '#34D399', delay: 76 },
  { icon: Bot, text: 'Quanta AI · 1.590+ Nút UI', color: '#818CF8', delay: 90 },
  { icon: Users, text: 'Q-Group · LiveKit Huddle', color: '#F59E0B', delay: 104 },
];

/**
 * Morph Split Brand Typography ("Quiz [3D Logo] Gen AI") transitioning into
 * a Glowing Orb Sweep Beam Reveal and final domain CTA lockup.
 */
export const SceneD_MorphOutro: React.FC<SceneDProps> = ({
  frame,
  accentColor,
  secondaryColor,
  brandLogoUrl,
}) => {
  const [logoFailed, setLogoFailed] = useState(false);
  const resolvedLogo =
    !logoFailed && brandLogoUrl && brandLogoUrl.trim() ? brandLogoUrl : '/logo.jpg';

  // Phase 1 (0..190): Split Morph Typography
  const splitSpring = spring({
    frame: Math.max(0, frame - 12),
    fps: MOTION_FPS,
    config: { damping: 14, stiffness: 120 },
  });
  const logoPop = spring({
    frame: Math.max(0, frame - 22),
    fps: MOTION_FPS,
    config: { damping: 12, stiffness: 150 },
  });
  const phase1Out = interpolate(frame, [160, 190], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Phase 2 (178..375): Glowing Orb Sweep Reveal + CTA Lockup
  const phase2In = interpolate(frame, [178, 202], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const ctaSpring = spring({
    frame: Math.max(0, frame - 270),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 140 },
  });

  const logoSlotWidth = interpolate(splitSpring, [0, 1], [0, 188]);
  const logoRotateY = interpolate(frame, [20, 180], [-22, 18], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: SANS_FONT }}>
      <SpotlightBackdrop
        frame={frame}
        baseColor="#030712"
        primaryGlow={frame >= 180 ? accentColor || '#00B8BD' : '#0EA5E9'}
        secondaryGlow={secondaryColor || '#6366F1'}
        glowX={50}
        glowY={50}
      />

      {/* PHASE 1: Morph Split Logo Typography */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          opacity: phase1Out,
          transform: `scale(${interpolate(phase1Out, [0, 1], [0.92, 1])})`,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 44,
          }}
        >
          {/* "Quiz [3D Logo] Gen AI" */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              perspective: 1200,
            }}
          >
            <span
              style={{
                fontSize: 128,
                fontWeight: 800,
                color: '#FFFFFF',
                letterSpacing: '-0.04em',
                textShadow: '0 10px 40px rgba(0, 0, 0, 0.5)',
              }}
            >
              Quiz
            </span>

            <div
              style={{
                width: logoSlotWidth,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                overflow: 'visible',
              }}
            >
              <div
                style={{
                  width: 148,
                  height: 148,
                  borderRadius: 36,
                  padding: 8,
                  flexShrink: 0,
                  background: `linear-gradient(135deg, ${accentColor || '#00B8BD'}DD, ${secondaryColor || '#0EA5E9'}BB, #818CF8CC)`,
                  boxShadow: `0 24px 64px ${accentColor || '#00B8BD'}A6, inset 0 2px 6px rgba(255, 255, 255, 0.6)`,
                  opacity: interpolate(logoPop, [0, 0.3], [0, 1], { extrapolateRight: 'clamp' }),
                  transform: `scale(${interpolate(logoPop, [0, 1], [0.3, 1])}) rotateY(${logoRotateY}deg)`,
                }}
              >
                <img
                  src={resolvedLogo}
                  alt="QuizGen AI Logo"
                  onError={() => setLogoFailed(true)}
                  style={{
                    width: '100%',
                    height: '100%',
                    borderRadius: 28,
                    objectFit: 'cover',
                  }}
                />
              </div>
            </div>

            <span
              style={{
                fontSize: 128,
                fontWeight: 800,
                background: 'linear-gradient(90deg, #22D3EE, #818CF8)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                letterSpacing: '-0.04em',
              }}
            >
              Gen AI
            </span>
          </div>

          {/* 4 Staggered Glass Feature Pills */}
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'center',
              gap: 16,
              maxWidth: 1320,
            }}
          >
            {FEATURE_PILLS.map((pill) => {
              const Icon = pill.icon;
              const p = spring({
                frame: Math.max(0, frame - pill.delay),
                fps: MOTION_FPS,
                config: { damping: 15, stiffness: 160 },
              });
              return (
                <div
                  key={pill.text}
                  style={{
                    opacity: interpolate(p, [0, 1], [0, 1]),
                    transform: `translateY(${interpolate(p, [0, 1], [24, 0])}px)`,
                    padding: '14px 24px',
                    borderRadius: 999,
                    backgroundColor: 'rgba(11, 22, 42, 0.84)',
                    border: `1.5px solid ${pill.color}66`,
                    boxShadow: `0 12px 32px -10px ${pill.color}55`,
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 12,
                    fontSize: 20,
                    fontWeight: 700,
                    color: '#F8FAFC',
                  }}
                >
                  <Icon size={22} color={pill.color} />
                  <span>{pill.text}</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* PHASE 2: Glowing Cyan Orb Sweep Reveal + Brand CTA */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          opacity: phase2In,
        }}
      >
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 44,
          }}
        >
          <OrbLineReveal
            frame={frame}
            text="Từ giáo trình PDF đến đề thi A4 & phiếu OMR — chỉ trong 3 phút."
            subtext="Nền tảng Khảo thí & Khởi tạo Đề thi Học thuật ứng dụng AI + RAG"
            startFrame={188}
            durationFrames={74}
            accentColor="#22D3EE"
          />

          <div
            style={{
              opacity: interpolate(ctaSpring, [0, 1], [0, 1]),
              transform: `translateY(${interpolate(ctaSpring, [0, 1], [24, 0])}px) scale(${interpolate(
                ctaSpring,
                [0, 1],
                [0.92, 1]
              )})`,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 18,
              padding: '16px 34px',
              borderRadius: 999,
              background: `linear-gradient(90deg, ${accentColor || '#008689'}4D, rgba(14, 165, 233, 0.25))`,
              border: '1.5px solid rgba(34, 211, 238, 0.65)',
              boxShadow: '0 0 48px rgba(0, 184, 189, 0.45)',
            }}
          >
            <img
              src={resolvedLogo}
              alt="QuizGen AI"
              onError={() => setLogoFailed(true)}
              style={{ width: 42, height: 42, borderRadius: 12, objectFit: 'cover' }}
            />
            <span style={{ fontSize: 26, fontWeight: 800, color: '#FFFFFF' }}>
              QuizGen AI
            </span>
            <span
              style={{
                fontFamily: MONO_FONT,
                fontSize: 18,
                fontWeight: 600,
                color: '#7DD3FC',
                paddingLeft: 14,
                borderLeft: '1px solid rgba(255,255,255,0.2)',
              }}
            >
              quizgenai.hoanhvu.id.vn →
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
