import React from 'react';
import { ArrowUp, Check, ChevronDown, Sparkles } from 'lucide-react';
import {
  CubicBezierSpec,
  MONO_FONT,
  MOTION_FPS,
  SANS_FONT,
  interpolate,
  spring,
} from './motionEngine';
import {
  CometBezierTrail,
  EditorialCaption,
  GlowingCursor,
  SpotlightBackdrop,
} from './MotionFx';

export interface SceneAProps {
  frame: number;
  accentColor: string;
  secondaryColor: string;
}

const PROMPT_STRING =
  'Tạo bộ đề thi Kinh tế Vi mô chuẩn Bloom từ giáo trình PDF, kèm phiếu OMR';

const COMET_CURVES: ReadonlyArray<{ bezier: CubicBezierSpec; color: string; start: number; fade: number }> = [
  {
    bezier: { x0: 540, y0: 140, cx1: 420, cy1: 270, cx2: 490, cy2: 440, x1: 620, y1: 518 },
    color: '#F59E0B',
    start: 10,
    fade: 122,
  },
  {
    bezier: { x0: 1190, y0: 110, cx1: 980, cy1: 210, cx2: 880, cy2: 380, x1: 820, y1: 514 },
    color: '#22D3EE',
    start: 18,
    fade: 130,
  },
  {
    bezier: { x0: 1510, y0: 210, cx1: 1290, cy1: 250, cx2: 1130, cy2: 390, x1: 1040, y1: 518 },
    color: '#FB7185',
    start: 26,
    fade: 138,
  },
];

const MODE_OPTIONS = [
  {
    name: 'QuizGen Pro 2.5',
    badge: 'RAG',
    badgeColor: '#22D3EE',
    desc: 'Đối soát trích dẫn trang nguồn ChromaDB · 0 bịa đặt',
    selected: true,
  },
  {
    name: 'Exam Blueprint 7 Dạng',
    badge: 'Bloom',
    badgeColor: '#34D399',
    desc: 'Trắc nghiệm, Đúng/Sai 2025, Đọc hiểu, Tự luận Rubric',
    selected: false,
  },
  {
    name: 'Quanta AI Copilot',
    badge: 'Agent',
    badgeColor: '#818CF8',
    desc: 'Bàn tay ảo tự thao tác 1.590+ phần tử UI & Q-Group',
    selected: false,
  },
];

export const SceneA_CometPrompt: React.FC<SceneAProps> = ({
  frame,
  accentColor,
  secondaryColor,
}) => {
  const greetSpring = spring({
    frame,
    fps: MOTION_FPS,
    config: { damping: 16, stiffness: 140 },
  });

  const barSpring = spring({
    frame: Math.max(0, frame - 12),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 130 },
  });

  // Top-edge specular flash right as the 3 comets hit the AI Prompt Bar
  const barImpactGlow = interpolate(
    frame,
    [60, 74, 86, 120],
    [0, 1, 0.9, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // Typewriter prompt (frames 42..154)
  const chars = Math.floor(
    interpolate(frame, [42, 154], [0, PROMPT_STRING.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );
  const typedText = PROMPT_STRING.slice(0, chars);

  // Model selector dropdown pops open (frames 138..244)
  const dropdownOpen = spring({
    frame: Math.max(0, frame - 138),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 155 },
  });
  const dropdownClose = interpolate(frame, [236, 254], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const dropdownOpacity =
    interpolate(dropdownOpen, [0, 0.35], [0, 1], { extrapolateRight: 'clamp' }) *
    dropdownClose;

  // Cursor picks Option 1 around frame 192
  const optionConfirmFlash = interpolate(
    frame,
    [188, 194, 214],
    [0, 1, 0.25],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // Send button clicked at frame 258
  const sentPulse = spring({
    frame: Math.max(0, frame - 258),
    fps: MOTION_FPS,
    config: { damping: 12, stiffness: 200 },
  });

  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: SANS_FONT }}>
      <SpotlightBackdrop
        frame={frame}
        baseColor="#030712"
        primaryGlow="#0EA5E9"
        secondaryGlow={accentColor || '#008689'}
        glowX={50}
        glowY={68}
      />

      {/* 3 Glowing Bezier Comet Trails arcing into the AI Prompt Bar */}
      <svg
        width="1920"
        height="1080"
        viewBox="0 0 1920 1080"
        style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 12 }}
      >
        {COMET_CURVES.map((c, idx) => (
          <CometBezierTrail
            key={idx}
            frame={frame}
            bezier={c.bezier}
            color={c.color}
            startFrame={c.start}
            durationFrames={58}
            fadeOutFrame={c.fade}
          />
        ))}
      </svg>

      {/* Center Stage */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          zIndex: 15,
        }}
      >
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 28,
            position: 'relative',
          }}
        >
          {/* Greeting Title */}
          <div
            style={{
              opacity: interpolate(greetSpring, [0, 1], [0, 1]) * (1 - dropdownOpacity * 0.72),
              transform: `translateY(${interpolate(greetSpring, [0, 1], [24, 0])}px)`,
              display: 'flex',
              alignItems: 'center',
              gap: 16,
            }}
          >
            <Sparkles size={40} color="#F59E0B" />
            <span
              style={{
                fontSize: 56,
                fontWeight: 800,
                color: '#FFFFFF',
                letterSpacing: '-0.025em',
              }}
            >
              Chào thầy cô!
            </span>
          </div>

          {/* Floating AI Model Selector Dropdown */}
          {frame >= 136 && dropdownOpacity > 0.01 && (
            <div
              style={{
                position: 'absolute',
                bottom: 186,
                right: 76,
                width: 560,
                padding: 16,
                borderRadius: 22,
                background:
                  'linear-gradient(155deg, rgba(10, 22, 44, 0.96), rgba(6, 14, 30, 0.98))',
                border: '1.5px solid rgba(56, 189, 248, 0.45)',
                boxShadow:
                  '0 30px 70px rgba(0, 0, 0, 0.8), 0 0 42px rgba(14, 165, 233, 0.3)',
                backdropFilter: 'blur(20px)',
                opacity: dropdownOpacity,
                transform: `translateY(${interpolate(dropdownOpen, [0, 1], [24, 0])}px) scale(${interpolate(
                  dropdownOpen,
                  [0, 1],
                  [0.92, 1]
                )})`,
                display: 'flex',
                flexDirection: 'column',
                gap: 8,
                zIndex: 30,
              }}
            >
              {MODE_OPTIONS.map((opt) => (
                <div
                  key={opt.name}
                  style={{
                    padding: '14px 16px',
                    borderRadius: 14,
                    backgroundColor: opt.selected
                      ? `rgba(34, 211, 238, ${0.14 + optionConfirmFlash * 0.14})`
                      : 'transparent',
                    border: opt.selected
                      ? '1px solid rgba(34, 211, 238, 0.55)'
                      : '1px solid transparent',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 12,
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <span style={{ fontSize: 19, fontWeight: 700, color: '#FFFFFF' }}>
                        {opt.name}
                      </span>
                      <span
                        style={{
                          fontFamily: MONO_FONT,
                          fontSize: 12,
                          fontWeight: 700,
                          color: opt.badgeColor,
                          backgroundColor: `${opt.badgeColor}22`,
                          padding: '3px 9px',
                          borderRadius: 999,
                        }}
                      >
                        {opt.badge}
                      </span>
                    </div>
                    <div style={{ fontSize: 14, color: '#94A3B8', marginTop: 3 }}>
                      {opt.desc}
                    </div>
                  </div>
                  {opt.selected && <Check size={20} color="#22D3EE" strokeWidth={3} />}
                </div>
              ))}
            </div>
          )}

          {/* Sleek Dark Glass AI Prompt Bar */}
          <div
            style={{
              position: 'relative',
              width: 1120,
              minHeight: 168,
              borderRadius: 28,
              padding: '26px 30px 20px',
              background:
                'linear-gradient(145deg, rgba(15, 28, 52, 0.88), rgba(7, 15, 30, 0.95))',
              border: `1.5px solid rgba(56, 189, 248, ${0.36 + barImpactGlow * 0.45})`,
              boxShadow: `0 32px 80px -16px rgba(0, 0, 0, 0.85), 0 0 ${60 + barImpactGlow * 36}px -14px rgba(0, 184, 189, ${0.42 + barImpactGlow * 0.35})`,
              backdropFilter: 'blur(20px)',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
              gap: 20,
              overflow: 'hidden',
              opacity: interpolate(barSpring, [0, 1], [0, 1]),
              transform: `translateY(${interpolate(barSpring, [0, 1], [28, 0])}px) scale(${
                frame >= 258
                  ? interpolate(sentPulse, [0, 0.4, 1], [1, 0.985, 1])
                  : 1
              })`,
            }}
          >
            {/* Top specular impact sheen */}
            <div
              style={{
                position: 'absolute',
                top: 0,
                left: '6%',
                right: '6%',
                height: 2,
                background: `linear-gradient(90deg, transparent, ${secondaryColor || '#22D3EE'}, #FFFFFF, ${accentColor || '#00B8BD'}, transparent)`,
                opacity: 0.28 + barImpactGlow * 0.72,
                pointerEvents: 'none',
              }}
            />

            {/* Prompt Text */}
            <div
              style={{
                fontSize: 28,
                fontWeight: 500,
                color: '#F8FAFC',
                lineHeight: 1.45,
                minHeight: 44,
              }}
            >
              {typedText || (
                <span style={{ color: '#64748B' }}>
                  Hôm nay thầy cô muốn soạn đề môn nào?
                </span>
              )}
              {frame < 258 && (
                <span
                  style={{
                    display: 'inline-block',
                    width: 3,
                    height: 30,
                    backgroundColor: '#22D3EE',
                    marginLeft: 4,
                    verticalAlign: 'middle',
                    opacity: Math.floor(frame / 14) % 2 === 0 ? 1 : 0,
                  }}
                />
              )}
            </div>

            {/* Bottom Prompt Toolbar */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
              }}
            >
              <div
                style={{
                  fontFamily: MONO_FONT,
                  fontSize: 15,
                  color: '#38BDF8',
                  padding: '6px 14px',
                  borderRadius: 10,
                  backgroundColor: 'rgba(14, 165, 233, 0.14)',
                  border: '1px solid rgba(56, 189, 248, 0.3)',
                }}
              >
                + Đính kèm GiaoTrinh_KinhTeViMo.pdf
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                <div
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 8,
                    fontSize: 17,
                    fontWeight: 600,
                    color: '#7DD3FC',
                  }}
                >
                  <span>QuizGen Pro 2.5</span>
                  <ChevronDown size={18} />
                </div>

                {/* Glowing Send Button */}
                <div
                  style={{
                    width: 54,
                    height: 54,
                    borderRadius: 16,
                    background:
                      frame >= 258
                        ? 'linear-gradient(135deg, #10B981, #00B8BD)'
                        : `linear-gradient(135deg, ${accentColor || '#00B8BD'}, #0EA5E9)`,
                    boxShadow: '0 0 28px rgba(34, 211, 238, 0.65)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transform: `scale(${
                      frame >= 258
                        ? interpolate(sentPulse, [0, 0.4, 1], [0.85, 1.14, 1])
                        : 1
                    })`,
                  }}
                >
                  <ArrowUp size={26} color="#FFFFFF" strokeWidth={2.8} />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <EditorialCaption
        frame={frame}
        text="Một câu lệnh — Khởi tạo toàn bộ đề thi chuẩn học thuật"
        accentColor="#22D3EE"
        enterFrame={38}
      />

      <GlowingCursor
        frame={frame}
        points={[
          { frame: 160, x: 1060, y: 690 },
          { frame: 188, x: 1210, y: 278 },
          { frame: 250, x: 1463, y: 622 },
        ]}
        clickFrames={[192, 258]}
        accentColor="#22D3EE"
        fadeOutFrame={276}
      />
    </div>
  );
};
