import React, { forwardRef, useState } from 'react';
import { Bot, Check, FileCheck2, Sparkles } from 'lucide-react';

export const SANS_FONT = "'Plus Jakarta Sans', 'Noto Sans', system-ui, sans-serif";
export const MONO_FONT = "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace";

export interface MotionStageLayersProps {
  accentColor: string;
  secondaryColor: string;
  brandLogoUrl?: string;
}

const EQ_BARS = [
  { label: 'Nhận biết', h: 170 },
  { label: 'Thông hiểu', h: 260 },
  { label: 'Vận dụng', h: 295 },
  { label: 'Phân tích', h: 215 },
  { label: 'Tổng hợp', h: 155 },
  { label: 'Sáng tạo', h: 195 },
];

const ORIGAMI_CARDS = ['Mã 101', 'Mã 102', 'Mã 103', 'Mã 104', 'Mã 105'];

const FOREGROUND_BOKEH = [
  { left: '10%', top: '16%', size: 96, rot: 18 },
  { left: '84%', top: '22%', size: 112, rot: -24 },
  { left: '18%', top: '76%', size: 84, rot: 32 },
  { left: '78%', top: '74%', size: 124, rot: -12 },
];

/**
 * 3-Depth Parallax + SVG Directional Blur + 360° Dynamic Light Rig stage
 * hosting the 5-Form "Living Prism" morphing choreography.
 */
export const MotionStageLayers = forwardRef<HTMLDivElement, MotionStageLayersProps>(
  ({ accentColor, secondaryColor, brandLogoUrl }, ref) => {
    const [logoFailed, setLogoFailed] = useState(false);
    const resolvedLogo =
      !logoFailed && brandLogoUrl && brandLogoUrl.trim() ? brandLogoUrl : '/logo.png';

    const primary = accentColor || '#008689';
    const secondary = secondaryColor || '#0EA5E9';

    return (
      <div
        ref={ref}
        data-motion="world-root"
        style={
          {
            position: 'absolute',
            inset: 0,
            perspective: '1600px',
            transformStyle: 'preserve-3d',
            fontFamily: SANS_FONT,
            pointerEvents: 'none',
            '--qg-primary': primary,
            '--qg-secondary': secondary,
            '--qg-rim-deg': '125deg',
            '--qg-shadow-x': '16px',
            '--qg-shadow-y': '24px',
            '--qg-dof-front': '9px',
            '--qg-dof-back': '5px',
          } as React.CSSProperties
        }
      >
        {/* Directional Motion Blur SVG Filter driven by camera whip velocity */}
        <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
          <defs>
            <filter id="qg-dir-blur" x="-15%" y="-15%" width="130%" height="130%">
              <feGaussianBlur data-motion="dir-blur" stdDeviation="0 0" />
            </filter>
          </defs>
        </svg>

        {/* ============ LAYER A: FAR BACKGROUND PARALLAX & DEPTH OF FIELD ============ */}
        <div
          data-motion="parallax-back"
          style={{
            position: 'absolute',
            inset: '-10%',
            filter: 'blur(var(--qg-dof-back))',
            opacity: 0.55,
          }}
        >
          <div
            style={{
              position: 'absolute',
              left: '14%',
              top: '18%',
              width: 340,
              height: 340,
              borderRadius: '50%',
              border: `2px solid ${primary}26`,
            }}
          />
          <div
            style={{
              position: 'absolute',
              right: '12%',
              bottom: '16%',
              width: 420,
              height: 420,
              borderRadius: 68,
              border: `2px solid ${secondary}24`,
              transform: 'rotate(24deg)',
            }}
          />
        </div>

        {/* ============ LAYER B: 6-AXIS CAMERA RIG & DIRECTIONAL BLUR ============ */}
        <div
          data-motion="camera-rig"
          style={{
            position: 'absolute',
            inset: 0,
            transformStyle: 'preserve-3d',
            filter: 'url(#qg-dir-blur)',
          }}
        >
          {/* ------------ FORM 1: LIQUID RIBBON -> 3D ARCHED BOOK ------------ */}
          <div data-motion="form1" style={{ position: 'absolute', inset: 0, transformStyle: 'preserve-3d' }}>
            {/* Flowing SVG Ribbon Curve */}
            <svg
              data-motion="form1-ribbon-svg"
              viewBox="0 0 1920 1080"
              style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
            >
              <defs>
                <linearGradient id="qg-ribbon-grad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor={primary} />
                  <stop offset="50%" stopColor={secondary} />
                  <stop offset="100%" stopColor="#F59E0B" />
                </linearGradient>
              </defs>
              <path
                data-motion="form1-ribbon-path"
                d="M 140 580 C 440 330, 760 780, 1080 480 C 1320 260, 1580 680, 1780 510"
                fill="none"
                stroke="url(#qg-ribbon-grad)"
                strokeWidth="38"
                strokeLinecap="round"
                style={{ opacity: 0.92 }}
              />
              <path
                data-motion="form1-ribbon-core"
                d="M 140 580 C 440 330, 760 780, 1080 480 C 1320 260, 1580 680, 1780 510"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="10"
                strokeLinecap="round"
                style={{ opacity: 0.85 }}
              />
            </svg>

            {/* 3D Glass Book Coiling Out of the Ribbon */}
            <div
              data-motion="form1-book"
              style={{
                position: 'absolute',
                left: 560,
                top: 250,
                width: 800,
                height: 560,
                borderRadius: 34,
                padding: 3,
                background: `conic-gradient(from var(--qg-rim-deg), #FFFFFF, ${primary}, ${secondary}, #FFFFFF)`,
                boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 70px -16px rgba(15, 23, 42, 0.22)`,
                opacity: 0,
                transformStyle: 'preserve-3d',
              }}
            >
              <div
                style={{
                  width: '100%',
                  height: '100%',
                  borderRadius: 31,
                  background: 'linear-gradient(145deg, rgba(255,255,255,0.96), rgba(241,245,249,0.92))',
                  padding: '38px 44px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  overflow: 'hidden',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: 22, fontWeight: 900, color: '#0F172A', letterSpacing: '0.02em' }}>
                    GIÁO TRÌNH GỐC 3D
                  </span>
                  <span
                    style={{
                      padding: '6px 14px',
                      borderRadius: 999,
                      backgroundColor: `${primary}18`,
                      color: primary,
                      fontSize: 15,
                      fontWeight: 800,
                    }}
                  >
                    OCR · RAG
                  </span>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
                  {[
                    { w: '92%', txt: 'Chương 3 · Thuật toán tìm kiếm A*' },
                    { w: '78%', txt: 'Hàm đánh giá f(n) = g(n) + h(n)' },
                    { w: '85%', txt: 'Điều kiện tối ưu chấp nhận được' },
                  ].map((line, i) => (
                    <div
                      key={i}
                      data-motion="book-warp-line"
                      style={{
                        width: line.w,
                        padding: '14px 20px',
                        borderRadius: 14,
                        backgroundColor: i === 1 ? `${primary}14` : '#F8FAFC',
                        borderLeft: `4px solid ${i === 1 ? primary : '#CBD5E1'}`,
                        fontSize: 21,
                        fontWeight: 700,
                        color: i === 1 ? primary : '#334155',
                      }}
                    >
                      {line.txt}
                    </div>
                  ))}
                </div>

                <div style={{ fontFamily: MONO_FONT, fontSize: 15, fontWeight: 700, color: '#64748B' }}>
                  248 TRANG · VECTOR INDEXING
                </div>
              </div>
            </div>
          </div>

          {/* ------------ FORM 2: STRETCHING CAPSULE -> 6-BAR BLOOM EQ -> RADAR RING ------------ */}
          <div
            data-motion="form2"
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Morphing Capsule (stretches 80px -> 1320px) */}
            <div
              data-motion="form2-capsule"
              style={{
                width: 88,
                height: 88,
                borderRadius: 999,
                background: `conic-gradient(from var(--qg-rim-deg), ${primary}, ${secondary}, #10B981, ${primary})`,
                boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 55px -10px ${primary}66`,
              }}
            />

            {/* 6 Elastic Bloom Equalizer Bars */}
            <div
              data-motion="form2-eq-group"
              style={{
                position: 'absolute',
                display: 'flex',
                alignItems: 'flex-end',
                justifyContent: 'center',
                gap: 34,
                height: 360,
                opacity: 0,
              }}
            >
              {EQ_BARS.map((bar, idx) => (
                <div
                  key={bar.label}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}
                >
                  <div
                    data-motion={`eq-bar-${idx}`}
                    style={{
                      width: 82,
                      height: bar.h,
                      borderRadius: 999,
                      transformOrigin: 'bottom center',
                      background: `linear-gradient(180deg, ${idx % 2 === 0 ? primary : secondary}, ${secondary}99)`,
                      border: '2px solid #FFFFFF',
                      boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 40px -12px ${primary}55`,
                    }}
                  />
                  <span style={{ fontSize: 16, fontWeight: 800, color: '#1E293B' }}>{bar.label}</span>
                </div>
              ))}
            </div>

            {/* 360° Circular Radar Ring */}
            <div
              data-motion="form2-radar"
              style={{
                position: 'absolute',
                width: 380,
                height: 380,
                borderRadius: '50%',
                padding: 16,
                background: `conic-gradient(from var(--qg-rim-deg), ${primary}, ${secondary}, #F59E0B, #10B981, ${primary})`,
                boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 75px -15px ${primary}55`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                opacity: 0,
              }}
            >
              <div
                style={{
                  width: '100%',
                  height: '100%',
                  borderRadius: '50%',
                  background: '#F8FAFC',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <span style={{ fontSize: 54, fontWeight: 900, color: '#0F172A' }}>40 Câu</span>
                <span style={{ fontSize: 17, fontWeight: 800, color: primary }}>Cân bằng Bloom</span>
              </div>
            </div>
          </div>

          {/* ------------ FORM 3: LOW-ANGLE 3D CUBE LENS + SPRING GUITAR TETHER ------------ */}
          <div
            data-motion="form3"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Left-Center Translucent 3D Cube Lens with Swinging Front Shutter */}
            <div
              data-motion="form3-cube"
              style={{
                position: 'absolute',
                left: 260,
                top: 300,
                width: 440,
                height: 440,
                borderRadius: 42,
                padding: 4,
                background: `conic-gradient(from var(--qg-rim-deg), #FFFFFF, ${primary}, ${secondary}, #FFFFFF)`,
                boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 80px -16px rgba(15, 23, 42, 0.22)`,
                perspective: 1400,
                transformStyle: 'preserve-3d',
              }}
            >
              <div
                style={{
                  position: 'relative',
                  width: '100%',
                  height: '100%',
                  borderRadius: 38,
                  background: 'linear-gradient(145deg, rgba(255,255,255,0.96), rgba(236,254,255,0.9))',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: 14,
                  padding: 32,
                  overflow: 'hidden',
                }}
              >
                <span style={{ fontFamily: MONO_FONT, fontSize: 15, fontWeight: 800, color: primary }}>
                  CÂU 14 · VẬN DỤNG
                </span>
                <div style={{ fontFamily: MONO_FONT, fontSize: 34, fontWeight: 900, color: '#0F172A', textAlign: 'center' }}>
                  f(n) = g(n) + h(n)
                </div>
                <span
                  style={{
                    padding: '6px 16px',
                    borderRadius: 999,
                    backgroundColor: '#ECFDF5',
                    color: '#059669',
                    fontSize: 15,
                    fontWeight: 800,
                  }}
                >
                  Đáp án B ✓
                </span>

                {/* Mechanical Front Shutter Swinging Open on Left Hinge */}
                <div
                  data-motion="form3-shutter"
                  style={{
                    position: 'absolute',
                    inset: 0,
                    borderRadius: 38,
                    background: `linear-gradient(135deg, ${primary}, ${secondary})`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    transformOrigin: 'left center',
                    backfaceVisibility: 'hidden',
                  }}
                >
                  <Sparkles size={68} color="#FFFFFF" />
                </div>
              </div>
            </div>

            {/* Right-Side Source Target Node Catching Elastic String */}
            <div
              data-motion="form3-target"
              style={{
                position: 'absolute',
                left: 1320,
                top: 345,
                width: 440,
                height: 340,
                borderRadius: 34,
                padding: 3,
                background: `conic-gradient(from var(--qg-rim-deg), #FFFFFF, #10B981, ${primary}, #FFFFFF)`,
                boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 65px -16px rgba(16, 185, 129, 0.26)`,
              }}
            >
              <div
                style={{
                  width: '100%',
                  height: '100%',
                  borderRadius: 31,
                  background: 'rgba(255,255,255,0.95)',
                  padding: '32px 34px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                }}
              >
                <span style={{ fontFamily: MONO_FONT, fontSize: 15, fontWeight: 800, color: '#059669' }}>
                  MINH CHỨNG · TRANG 84
                </span>
                <div style={{ fontSize: 23, fontWeight: 800, color: '#0F172A', lineHeight: 1.45 }}>
                  &ldquo;f(n) = g(n) + h(n) tối ưu khi h(n) chấp nhận được.&rdquo;
                </div>
                <span style={{ fontSize: 16, fontWeight: 800, color: primary }}>
                  98.5% Khớp RAG · 0 Bịa đặt
                </span>
              </div>
            </div>
          </div>

          {/* ------------ FORM 4: 5-LEAF 3D ORIGAMI FAN + MORPHING MERCURY WAVE ------------ */}
          <div
            data-motion="form4"
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {ORIGAMI_CARDS.map((code, idx) => {
              const isFront = idx === 4;
              return (
                <div
                  key={code}
                  data-motion={`origami-${idx}`}
                  style={{
                    position: 'absolute',
                    width: 480,
                    height: 540,
                    borderRadius: 34,
                    padding: 3,
                    background: `conic-gradient(from var(--qg-rim-deg), #FFFFFF, ${idx % 2 === 0 ? primary : secondary}, #FFFFFF)`,
                    boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 60px -16px rgba(15, 23, 42, 0.18)`,
                    transformOrigin: 'bottom center',
                  }}
                >
                  <div
                    style={{
                      width: '100%',
                      height: '100%',
                      borderRadius: 31,
                      background: 'rgba(255,255,255,0.96)',
                      padding: '32px 34px',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: 22, fontWeight: 900, color: '#0F172A' }}>{code}</span>
                      <FileCheck2 size={24} color={primary} />
                    </div>

                    {/* Morphing Abstract Mercury Nodes (Circle -> Elongated Bar -> Emerald Tick) */}
                    {isFront && (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 24, alignItems: 'center' }}>
                        {[0, 1, 2].map((n) => (
                          <div
                            key={n}
                            data-motion={`mercury-node-${n}`}
                            style={{
                              width: 48,
                              height: 48,
                              borderRadius: 999,
                              backgroundColor: `${primary}22`,
                              border: `3px solid ${primary}`,
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                            }}
                          >
                            <span data-motion={`mercury-tick-${n}`} style={{ opacity: 0, display: 'inline-flex' }}>
                              <Check size={24} color="#FFFFFF" strokeWidth={3} />
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    <div
                      style={{
                        padding: '12px 18px',
                        borderRadius: 16,
                        backgroundColor: `${primary}14`,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: 10,
                        fontSize: 16,
                        fontWeight: 800,
                        color: primary,
                      }}
                    >
                      <Bot size={20} />
                      <span data-motion={isFront ? 'origami-status-text' : undefined}>
                        {isFront ? 'Đảo Fisher-Yates · OMR' : 'Sẵn sàng xuất ZIP'}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* ------------ FORM 5: LIQUID GLASS SPHERE -> 360° BACKLIGHT CRYSTAL EMBLEM ------------ */}
          <div
            data-motion="form5"
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 34,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* 360° Rotating Backlight Halo + 3D Crystal Logo */}
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <div
                data-motion="form5-halo"
                style={{
                  position: 'absolute',
                  width: 310,
                  height: 310,
                  borderRadius: '50%',
                  background: `conic-gradient(from var(--qg-rim-deg), transparent, ${primary}66, ${secondary}66, #10B98144, transparent)`,
                  filter: 'blur(24px)',
                }}
              />
              <div
                data-motion="form5-emblem"
                style={{
                  position: 'relative',
                  width: 176,
                  height: 176,
                  borderRadius: 42,
                  padding: 4,
                  background: `conic-gradient(from var(--qg-rim-deg), #FFFFFF, ${primary}, ${secondary}, #FFFFFF)`,
                  boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 75px -16px ${primary}66`,
                }}
              >
                <div
                  style={{
                    width: '100%',
                    height: '100%',
                    borderRadius: 38,
                    background: 'rgba(255,255,255,0.96)',
                    padding: 18,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <img
                    src={resolvedLogo}
                    alt="QuizGen AI"
                    onError={() => setLogoFailed(true)}
                    style={{ width: '100%', height: '100%', objectFit: 'contain', borderRadius: 24 }}
                  />
                </div>
              </div>
            </div>

            {/* Variable-Stretch Kinetic Title + Crisp Tagline */}
            <div
              data-motion="form5-title"
              style={{
                fontSize: 92,
                fontWeight: 900,
                color: '#0F172A',
                letterSpacing: '-0.04em',
                lineHeight: 1.05,
              }}
            >
              QuizGen{' '}
              <span
                style={{
                  background: `linear-gradient(120deg, ${primary}, ${secondary})`,
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                }}
              >
                AI
              </span>
            </div>

            <div
              data-motion="form5-tagline"
              style={{
                fontSize: 34,
                fontWeight: 700,
                color: '#334155',
                letterSpacing: '-0.015em',
                opacity: 0,
              }}
            >
              Từ giáo trình đến bộ đề — Chuẩn từng khung hình.
            </div>
          </div>
        </div>

        {/* ============ LAYER C: FOREGROUND NEAR-LENS PARALLAX & RACK FOCUS ============ */}
        <div
          data-motion="parallax-front"
          style={{
            position: 'absolute',
            inset: '-15%',
            filter: 'blur(var(--qg-dof-front))',
            pointerEvents: 'none',
          }}
        >
          {FOREGROUND_BOKEH.map((shard, idx) => (
            <div
              key={idx}
              style={{
                position: 'absolute',
                left: shard.left,
                top: shard.top,
                width: shard.size,
                height: shard.size,
                borderRadius: idx % 2 === 0 ? '50%' : 24,
                background: `linear-gradient(135deg, ${idx % 2 === 0 ? primary : secondary}28, rgba(255,255,255,0.6))`,
                border: '1.5px solid rgba(255,255,255,0.85)',
                transform: `rotate(${shard.rot}deg)`,
              }}
            />
          ))}
        </div>
      </div>
    );
  }
);

MotionStageLayers.displayName = 'MotionStageLayers';
