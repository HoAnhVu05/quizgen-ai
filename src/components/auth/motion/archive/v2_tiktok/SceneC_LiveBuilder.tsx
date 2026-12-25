import React from 'react';
import { Check, Layers, Palette } from 'lucide-react';
import {
  MONO_FONT,
  MOTION_FPS,
  SANS_FONT,
  interpolate,
  spring,
} from './motionEngine';
import { EditorialCaption, GlowingCursor, SpotlightBackdrop } from './MotionFx';

export interface SceneCProps {
  frame: number;
  accentColor: string;
  secondaryColor: string;
}

const LEFT_LAYERS = [
  { label: '1. Giáo trình PDF', activateAt: 25 },
  { label: '2. Ma trận Bloom', activateAt: 65 },
  { label: '3. Đối soát RAG', activateAt: 105 },
  { label: '4. Phiếu tô OMR', activateAt: 145 },
];

const BLOOM_BARS = [
  { label: 'Nhận biết', height: 96, delay: 38 },
  { label: 'Thông hiểu', height: 156, delay: 56 },
  { label: 'Vận dụng', height: 124, delay: 74 },
  { label: 'Phân tích', height: 84, delay: 92 },
];

/**
 * 3-Column Dark Studio + Crisp Bright Centerpiece Exam Builder with live
 * interactive cursor clicking seasonal theme swatches.
 */
export const SceneC_LiveBuilder: React.FC<SceneCProps> = ({
  frame,
  accentColor,
  secondaryColor,
}) => {
  const swatches = [
    { name: 'Theme Hiện Tại', primary: accentColor || '#008689', badge: secondaryColor || '#0D9488' },
    { name: 'Xuân Đinh Mùi', primary: '#B82025', badge: '#E11D48' },
    { name: 'Mùa Đông UTH', primary: '#2563A6', badge: '#0284C7' },
    { name: 'Mùa Thu', primary: '#B85C38', badge: '#EA580C' },
    { name: 'Quanta Indigo', primary: '#4F46E5', badge: '#6366F1' },
  ];

  const activeThemeIdx = frame >= 220 ? 2 : frame >= 120 ? 1 : 0;
  const activeSwatch = swatches[activeThemeIdx];

  const cardSpring = spring({
    frame: Math.max(0, frame - 6),
    fps: MOTION_FPS,
    config: { damping: 16, stiffness: 130 },
  });
  const leftPanelSpring = spring({
    frame: Math.max(0, frame - 18),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 140 },
  });
  const rightPanelSpring = spring({
    frame: Math.max(0, frame - 24),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 140 },
  });
  const statBadgeSpring = spring({
    frame: Math.max(0, frame - 52),
    fps: MOTION_FPS,
    config: { damping: 12, stiffness: 160 },
  });

  const subtleFloat = Math.sin(frame * 0.04) * 4;

  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: SANS_FONT }}>
      <SpotlightBackdrop
        frame={frame}
        baseColor="#0B0705"
        primaryGlow={activeSwatch.primary}
        secondaryGlow="#EA580C"
        glowX={50}
        glowY={50}
      />

      {/* Main 3-Column Stage */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          padding: '0 80px 44px',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 32,
            width: '100%',
            maxWidth: 1740,
          }}
        >
          {/* LEFT FLOATING DARK INSPECTOR */}
          <div
            style={{
              width: 320,
              padding: 24,
              borderRadius: 24,
              background:
                'linear-gradient(155deg, rgba(28, 22, 18, 0.9), rgba(16, 12, 10, 0.94))',
              border: '1.5px solid rgba(255, 255, 255, 0.14)',
              boxShadow: '0 28px 60px rgba(0, 0, 0, 0.72)',
              backdropFilter: 'blur(18px)',
              display: 'flex',
              flexDirection: 'column',
              gap: 14,
              opacity: interpolate(leftPanelSpring, [0, 1], [0, 1]),
              transform: `translateX(${interpolate(leftPanelSpring, [0, 1], [-48, 0])}px) translateY(${subtleFloat}px)`,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
              <Layers size={18} color="#F59E0B" />
              <span
                style={{
                  fontSize: 16,
                  fontWeight: 700,
                  color: '#E7E5E4',
                  letterSpacing: '0.02em',
                }}
              >
                Lớp học thuật
              </span>
            </div>

            {LEFT_LAYERS.map((item) => {
              const active = frame >= item.activateAt;
              return (
                <div
                  key={item.label}
                  style={{
                    padding: '13px 16px',
                    borderRadius: 14,
                    backgroundColor: active
                      ? `${activeSwatch.primary}30`
                      : 'rgba(255, 255, 255, 0.04)',
                    border: `1px solid ${
                      active ? `${activeSwatch.primary}AA` : 'rgba(255, 255, 255, 0.08)'
                    }`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    color: active ? '#FFFFFF' : '#A8A29E',
                    fontSize: 16,
                    fontWeight: active ? 700 : 500,
                    transition: 'background-color 350ms ease, border-color 350ms ease',
                  }}
                >
                  <span>{item.label}</span>
                  {active && <Check size={17} color="#34D399" strokeWidth={3} />}
                </div>
              );
            })}
          </div>

          {/* CENTERPIECE: CRISP BRIGHT ACADEMIC EXAM CARD */}
          <div
            style={{
              width: 960,
              height: 550,
              borderRadius: 30,
              background: 'linear-gradient(145deg, #FFFFFF 0%, #F8FAFC 60%, #F1F5F9 100%)',
              boxShadow: `0 40px 100px rgba(0, 0, 0, 0.78), 0 0 80px -20px ${activeSwatch.primary}66`,
              padding: '44px 48px',
              position: 'relative',
              overflow: 'hidden',
              display: 'grid',
              gridTemplateColumns: '1.05fr 1fr',
              gap: 36,
              alignItems: 'center',
              opacity: interpolate(cardSpring, [0, 1], [0, 1]),
              transform: `scale(${interpolate(cardSpring, [0, 1], [0.9, 1])})`,
              transition: 'box-shadow 400ms ease',
            }}
          >
            <div
              style={{
                position: 'absolute',
                top: -120,
                right: -100,
                width: 420,
                height: 420,
                borderRadius: '50%',
                background: `radial-gradient(circle, ${activeSwatch.primary}26 0%, transparent 70%)`,
                pointerEvents: 'none',
              }}
            />

            {/* Left Half of Bright Card */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18, zIndex: 5 }}>
              <div
                style={{
                  display: 'inline-flex',
                  alignSelf: 'flex-start',
                  padding: '6px 14px',
                  borderRadius: 999,
                  backgroundColor: `${activeSwatch.primary}18`,
                  color: activeSwatch.primary,
                  fontSize: 15,
                  fontWeight: 800,
                  transition: 'all 350ms ease',
                }}
              >
                Khảo thí Đại học · QuizGen AI
              </div>

              <div
                style={{
                  fontSize: 52,
                  fontWeight: 800,
                  color: '#0F172A',
                  lineHeight: 1.12,
                  letterSpacing: '-0.03em',
                }}
              >
                Soạn đề{' '}
                <span style={{ color: activeSwatch.primary, transition: 'color 350ms ease' }}>
                  vượt kỳ vọng
                </span>
              </div>

              <div style={{ fontSize: 18, color: '#475569', lineHeight: 1.55 }}>
                Tự động sinh 7 dạng câu hỏi chuẩn Bloom, đối soát trang nguồn RAG &amp; xuất 8 mã đề A4 kèm phiếu OMR.
              </div>

              <div
                style={{
                  marginTop: 8,
                  alignSelf: 'flex-start',
                  padding: '16px 26px',
                  borderRadius: 20,
                  background: `linear-gradient(135deg, ${activeSwatch.primary}, ${activeSwatch.badge})`,
                  color: '#FFFFFF',
                  boxShadow: `0 18px 36px -10px ${activeSwatch.primary}99`,
                  transform: `scale(${interpolate(statBadgeSpring, [0, 1], [0.7, 1])})`,
                  opacity: interpolate(statBadgeSpring, [0, 0.4], [0, 1], { extrapolateRight: 'clamp' }),
                  transition: 'background 350ms ease, box-shadow 350ms ease',
                }}
              >
                <div style={{ fontSize: 36, fontWeight: 800, lineHeight: 1 }}>
                  +85%
                </div>
                <div style={{ fontSize: 14, fontWeight: 600, opacity: 0.92, marginTop: 4 }}>
                  Nhanh hơn soạn thủ công
                </div>
              </div>
            </div>

            {/* Right Half of Bright Card: Live Animated Bloom Bar Chart */}
            <div
              style={{
                backgroundColor: '#FFFFFF',
                borderRadius: 22,
                padding: '26px 24px',
                border: '1px solid #E2E8F0',
                boxShadow: '0 16px 40px -16px rgba(15, 23, 42, 0.14)',
                display: 'flex',
                flexDirection: 'column',
                gap: 18,
                zIndex: 5,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: 18, fontWeight: 800, color: '#0F172A' }}>
                  Phân bổ Ma trận Bloom
                </span>
                <span
                  style={{
                    fontFamily: MONO_FONT,
                    fontSize: 13,
                    fontWeight: 700,
                    color: activeSwatch.primary,
                    backgroundColor: `${activeSwatch.primary}15`,
                    padding: '4px 10px',
                    borderRadius: 8,
                    transition: 'all 350ms ease',
                  }}
                >
                  40 CÂU ✓
                </span>
              </div>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-end',
                  justifyContent: 'space-between',
                  gap: 16,
                  height: 210,
                  paddingTop: 18,
                }}
              >
                {BLOOM_BARS.map((b) => {
                  const barP = spring({
                    frame: Math.max(0, frame - b.delay),
                    fps: MOTION_FPS,
                    config: { damping: 14, stiffness: 120 },
                  });
                  return (
                    <div
                      key={b.label}
                      style={{
                        flex: 1,
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        gap: 10,
                      }}
                    >
                      <div
                        style={{
                          width: '100%',
                          height: Math.max(4, b.height * barP),
                          borderRadius: '12px 12px 6px 6px',
                          background: `linear-gradient(180deg, ${activeSwatch.primary}, ${activeSwatch.badge}CC)`,
                          boxShadow: `0 10px 24px -8px ${activeSwatch.primary}88`,
                          transition: 'background 350ms ease, box-shadow 350ms ease',
                        }}
                      />
                      <span style={{ fontSize: 12.5, fontWeight: 700, color: '#475569' }}>
                        {b.label}
                      </span>
                    </div>
                  );
                })}
              </div>

              <div
                style={{
                  padding: '10px 14px',
                  borderRadius: 12,
                  backgroundColor: '#F8FAFC',
                  border: '1px solid #E2E8F0',
                  display: 'flex',
                  justifyContent: 'space-between',
                  fontFamily: MONO_FONT,
                  fontSize: 13,
                  fontWeight: 700,
                  color: '#334155',
                }}
              >
                <span>Trang 42 RAG ✓</span>
                <span style={{ color: activeSwatch.primary, transition: 'color 350ms ease' }}>
                  8 Mã đề · OMR
                </span>
              </div>
            </div>
          </div>

          {/* RIGHT FLOATING DARK INSPECTORS */}
          <div
            style={{
              width: 310,
              display: 'flex',
              flexDirection: 'column',
              gap: 20,
              opacity: interpolate(rightPanelSpring, [0, 1], [0, 1]),
              transform: `translateX(${interpolate(rightPanelSpring, [0, 1], [48, 0])}px) translateY(${-subtleFloat}px)`,
            }}
          >
            {/* Theme Color Swatches Box */}
            <div
              style={{
                padding: 22,
                borderRadius: 22,
                background:
                  'linear-gradient(155deg, rgba(28, 22, 18, 0.9), rgba(16, 12, 10, 0.94))',
                border: '1.5px solid rgba(255, 255, 255, 0.14)',
                boxShadow: '0 24px 55px rgba(0, 0, 0, 0.7)',
                display: 'flex',
                flexDirection: 'column',
                gap: 14,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <Palette size={18} color="#F59E0B" />
                <span style={{ fontSize: 16, fontWeight: 700, color: '#E7E5E4' }}>
                  Bảng màu 7 Theme
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                {swatches.map((s, idx) => {
                  const isActive = idx === activeThemeIdx;
                  return (
                    <div
                      key={s.name}
                      style={{
                        width: 40,
                        height: 40,
                        borderRadius: '50%',
                        backgroundColor: s.primary,
                        border: isActive ? '3px solid #FFFFFF' : '2px solid rgba(255,255,255,0.2)',
                        boxShadow: isActive ? `0 0 20px ${s.primary}` : 'none',
                        transform: isActive ? 'scale(1.16)' : 'scale(1)',
                        transition: 'transform 260ms ease, box-shadow 260ms ease',
                      }}
                    />
                  );
                })}
              </div>
              <div style={{ fontSize: 13.5, fontWeight: 600, color: '#A8A29E' }}>
                Đang áp dụng: <span style={{ color: '#FFFFFF' }}>{activeSwatch.name}</span>
              </div>
            </div>

            {/* Format / Formula Box */}
            <div
              style={{
                padding: 22,
                borderRadius: 22,
                background:
                  'linear-gradient(155deg, rgba(28, 22, 18, 0.9), rgba(16, 12, 10, 0.94))',
                border: '1.5px solid rgba(255, 255, 255, 0.14)',
                boxShadow: '0 24px 55px rgba(0, 0, 0, 0.7)',
                display: 'flex',
                flexDirection: 'column',
                gap: 12,
              }}
            >
              <div style={{ fontSize: 14, fontWeight: 700, color: '#A8A29E' }}>
                Công thức &amp; Xuất bản
              </div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 12 }}>
                <span style={{ fontSize: 40, fontWeight: 800, color: '#FFFFFF' }}>Aa</span>
                <span style={{ fontFamily: MONO_FONT, fontSize: 17, fontWeight: 700, color: '#22D3EE' }}>
                  LaTeX · KaTeX
                </span>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                {['DOCX', 'A4 OMR', 'QTI 2.1'].map((fmt) => (
                  <span
                    key={fmt}
                    style={{
                      fontFamily: MONO_FONT,
                      fontSize: 12,
                      fontWeight: 700,
                      color: '#FDE68A',
                      backgroundColor: 'rgba(245, 158, 11, 0.16)',
                      border: '1px solid rgba(245, 158, 11, 0.35)',
                      padding: '5px 10px',
                      borderRadius: 8,
                    }}
                  >
                    {fmt}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      <EditorialCaption
        frame={frame}
        text="QuizGen AI đang thiết kế bộ đề chuẩn khảo thí cho bạn"
        accentColor="#F59E0B"
        enterFrame={22}
      />

      <GlowingCursor
        frame={frame}
        points={[
          { frame: 92, x: 1320, y: 520 },
          { frame: 118, x: 1571, y: 389 },
          { frame: 196, x: 1571, y: 389 },
          { frame: 218, x: 1623, y: 389 },
        ]}
        clickFrames={[120, 220]}
        accentColor={activeSwatch.primary}
        fadeOutFrame={265}
      />
    </div>
  );
};
