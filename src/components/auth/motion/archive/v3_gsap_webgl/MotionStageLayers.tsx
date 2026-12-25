import React, { forwardRef, useState } from 'react';
import { ArrowUp, Bot, Check, ChevronDown, FileCheck2, Layers, Palette, ShieldCheck, Sparkles, Users } from 'lucide-react';

export const SANS_FONT = "'Plus Jakarta Sans', 'Noto Sans', system-ui, sans-serif";
export const MONO_FONT = "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace";

export interface MotionStageLayersProps {
  accentColor: string;
  secondaryColor: string;
  brandLogoUrl?: string;
}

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

export const ISO_LAYERS = [
  {
    id: 'pdf',
    calloutTitle: 'Giáo trình PDF Gốc',
    calloutSub: 'OCR 0 Token · ChromaDB Vector',
    accent: '#E2E8F0',
    yOffset: 195,
    calloutTop: 665,
    bg: 'linear-gradient(135deg, #F8FAFC 0%, #E2E8F0 100%)',
    border: 'rgba(255, 255, 255, 0.9)',
  },
  {
    id: 'rag',
    calloutTitle: 'Minh chứng RAG',
    calloutSub: 'Đối chiếu trực tiếp Trang 42',
    accent: '#22D3EE',
    yOffset: 65,
    calloutTop: 515,
    bg: 'linear-gradient(135deg, #0D2234 0%, #0A2E38 100%)',
    border: 'rgba(34, 211, 238, 0.68)',
  },
  {
    id: 'bloom',
    calloutTitle: 'Biểu đồ Bloom',
    calloutSub: '4 cấp độ nhận thức cân bằng',
    accent: '#FB923C',
    yOffset: -65,
    calloutTop: 365,
    bg: 'linear-gradient(135deg, #1E1B2E 0%, #272038 100%)',
    border: 'rgba(251, 146, 60, 0.65)',
  },
  {
    id: 'exam',
    calloutTitle: 'Câu hỏi & 8 Mã đề',
    calloutSub: 'Chuẩn KaTeX · Đảo Fisher-Yates',
    accent: '#F59E0B',
    yOffset: -195,
    calloutTop: 215,
    bg: 'linear-gradient(135deg, #1C1917 0%, #292524 100%)',
    border: 'rgba(245, 158, 11, 0.72)',
  },
] as const;

const STUDIO_STEPS = [
  '1. Giáo trình PDF',
  '2. Ma trận Bloom',
  '3. Đối soát RAG',
  '4. Phiếu tô OMR',
];

const BLOOM_METRICS = [
  { label: 'Nhận biết', height: 96, isoHeight: 72, color: '#38BDF8' },
  { label: 'Thông hiểu', height: 156, isoHeight: 118, color: '#00B8BD' },
  { label: 'Vận dụng', height: 124, isoHeight: 94, color: '#FB923C' },
  { label: 'Phân tích', height: 84, isoHeight: 64, color: '#F59E0B' },
];

const FEATURE_PILLS = [
  { icon: ShieldCheck, text: 'Đối soát RAG Trang Gốc', color: '#22D3EE' },
  { icon: FileCheck2, text: '8 Mã Đề · A4 OMR · QTI', color: '#34D399' },
  { icon: Bot, text: 'Quanta AI · 1.590+ Nút UI', color: '#818CF8' },
  { icon: Users, text: 'Q-Group · LiveKit Huddle', color: '#F59E0B' },
];

/**
 * Unified 1920x1080 3D-perspective DOM stage hosting all 4 continuous Match-Cut Acts
 * driven imperatively by GSAP without React state churn.
 */
export const MotionStageLayers = forwardRef<HTMLDivElement, MotionStageLayersProps>(
  ({ accentColor, secondaryColor, brandLogoUrl }, ref) => {
    const [logoFailed, setLogoFailed] = useState(false);
    const resolvedLogo =
      !logoFailed && brandLogoUrl && brandLogoUrl.trim() ? brandLogoUrl : '/logo.jpg';

    const swatches = [
      { name: 'Theme Hiện Tại', primary: accentColor || '#008689', badge: secondaryColor || '#0D9488' },
      { name: 'Xuân Đinh Mùi', primary: '#B82025', badge: '#E11D48' },
      { name: 'Mùa Đông UTH', primary: '#2563A6', badge: '#0284C7' },
      { name: 'Mùa Thu', primary: '#B85C38', badge: '#EA580C' },
      { name: 'Quanta Indigo', primary: '#4F46E5', badge: '#6366F1' },
    ];

    return (
      <div
        ref={ref}
        data-motion="camera-rig"
        style={{
          position: 'absolute',
          inset: 0,
          perspective: '1600px',
          transformStyle: 'preserve-3d',
          fontFamily: SANS_FONT,
          pointerEvents: 'none',
        }}
      >
        <div
          data-motion="fx-layer"
          style={{
            position: 'absolute',
            inset: 0,
            transformStyle: 'preserve-3d',
          }}
        >
          {/* ================= ACT 1: COMET PROMPT & MODEL UNLOCK ================= */}
          <div
            data-motion="act1"
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'center',
              transformStyle: 'preserve-3d',
            }}
          >
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 28,
                position: 'relative',
                transformStyle: 'preserve-3d',
              }}
            >
              {/* Kinetic Masked Greeting Words */}
              <div
                data-motion="greet-row"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 14,
                }}
              >
                <div data-motion="greet-sparkle" style={{ display: 'inline-flex' }}>
                  <Sparkles size={40} color="#F59E0B" />
                </div>
                <div style={{ display: 'flex', gap: 14 }}>
                  {['Chào', 'thầy', 'cô!'].map((word) => (
                    <span
                      key={word}
                      style={{
                        display: 'inline-block',
                        overflow: 'hidden',
                        lineHeight: 1.15,
                      }}
                    >
                      <span
                        data-motion="greet-word"
                        style={{
                          display: 'inline-block',
                          fontSize: 56,
                          fontWeight: 800,
                          color: '#FFFFFF',
                          letterSpacing: '-0.025em',
                        }}
                      >
                        {word}
                      </span>
                    </span>
                  ))}
                </div>
              </div>

              {/* Unfolding AI Model Selector Dropdown */}
              <div
                data-motion="prompt-dropdown"
                style={{
                  position: 'absolute',
                  bottom: 186,
                  right: 76,
                  width: 560,
                  padding: 16,
                  borderRadius: 22,
                  background:
                    'linear-gradient(155deg, rgba(10, 22, 44, 0.96), rgba(6, 14, 30, 0.98))',
                  border: '1.5px solid rgba(56, 189, 248, 0.48)',
                  boxShadow:
                    '0 30px 70px rgba(0, 0, 0, 0.8), 0 0 42px rgba(14, 165, 233, 0.32)',
                  backdropFilter: 'blur(20px)',
                  transformOrigin: 'bottom center',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 8,
                  zIndex: 30,
                  opacity: 0,
                }}
              >
                {MODE_OPTIONS.map((opt, idx) => (
                  <div
                    key={opt.name}
                    data-motion={`dropdown-opt-${idx}`}
                    style={{
                      padding: '14px 16px',
                      borderRadius: 14,
                      backgroundColor: opt.selected ? 'rgba(34, 211, 238, 0.14)' : 'transparent',
                      border: opt.selected
                        ? '1px solid rgba(34, 211, 238, 0.52)'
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
                      <div style={{ fontSize: 14, color: '#94A3B8', marginTop: 3 }}>{opt.desc}</div>
                    </div>
                    {opt.selected && <Check size={20} color="#22D3EE" strokeWidth={3} />}
                  </div>
                ))}
              </div>

              {/* 3D Transformable Glass AI Prompt Bar */}
              <div
                data-motion="prompt-bar"
                style={{
                  position: 'relative',
                  width: 1120,
                  minHeight: 168,
                  borderRadius: 28,
                  padding: '26px 30px 20px',
                  background:
                    'linear-gradient(145deg, rgba(15, 28, 52, 0.88), rgba(7, 15, 30, 0.95))',
                  border: '1.5px solid rgba(56, 189, 248, 0.38)',
                  boxShadow:
                    '0 32px 80px -16px rgba(0, 0, 0, 0.85), 0 0 60px -14px rgba(0, 184, 189, 0.45)',
                  backdropFilter: 'blur(20px)',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: 20,
                  overflow: 'hidden',
                  transformStyle: 'preserve-3d',
                }}
              >
                {/* Specular Top Edge Impact Flash */}
                <div
                  data-motion="prompt-impact-edge"
                  style={{
                    position: 'absolute',
                    top: 0,
                    left: '4%',
                    right: '4%',
                    height: 3,
                    background: `linear-gradient(90deg, transparent, #F59E0B, #22D3EE, #FFFFFF, #FB7185, transparent)`,
                    opacity: 0.2,
                  }}
                />
                {/* Diagonal Specular Glass Glare Sweep */}
                <div
                  data-motion="prompt-glare"
                  style={{
                    position: 'absolute',
                    top: '-20%',
                    bottom: '-20%',
                    width: '32%',
                    left: '-40%',
                    background:
                      'linear-gradient(105deg, transparent 20%, rgba(255,255,255,0.14) 50%, transparent 80%)',
                  }}
                />

                <div
                  style={{
                    fontSize: 28,
                    fontWeight: 500,
                    color: '#F8FAFC',
                    lineHeight: 1.45,
                    minHeight: 44,
                  }}
                >
                  <span data-motion="prompt-placeholder" style={{ color: '#64748B' }}>
                    Hôm nay thầy cô muốn soạn đề môn nào?
                  </span>
                  <span data-motion="prompt-text" />
                  <span
                    data-motion="prompt-caret"
                    style={{
                      display: 'inline-block',
                      width: 3,
                      height: 30,
                      backgroundColor: '#22D3EE',
                      marginLeft: 4,
                      verticalAlign: 'middle',
                    }}
                  />
                </div>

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

                    <div
                      data-motion="send-btn"
                      style={{
                        width: 54,
                        height: 54,
                        borderRadius: 16,
                        background: `linear-gradient(135deg, ${accentColor || '#00B8BD'}, #0EA5E9)`,
                        boxShadow: '0 0 28px rgba(34, 211, 238, 0.65)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <ArrowUp size={26} color="#FFFFFF" strokeWidth={2.8} />
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div
              data-motion="cap-1"
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 58,
                display: 'flex',
                justifyContent: 'center',
                fontSize: 26,
                fontWeight: 600,
                color: '#E2E8F0',
                gap: 12,
                textShadow: '0 4px 20px rgba(0, 0, 0, 0.75)',
              }}
            >
              <span style={{ color: '#22D3EE', fontSize: 28 }}>✦</span>
              <span>Một câu lệnh — Khởi tạo toàn bộ đề thi chuẩn học thuật</span>
            </div>
          </div>

          {/* ================= ACT 2: 3D ISOMETRIC EXPLODED STACK ================= */}
          <div
            data-motion="act2"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            <div
              data-motion="iso-stack"
              style={{
                position: 'absolute',
                left: 160,
                top: 0,
                bottom: 80,
                width: 960,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                perspective: 1800,
                transformStyle: 'preserve-3d',
              }}
            >
              {ISO_LAYERS.map((layer) => (
                <div
                  key={layer.id}
                  data-motion={`iso-layer-${layer.id}`}
                  style={{
                    position: 'absolute',
                    width: 620,
                    height: 330,
                    borderRadius: 24,
                    background: layer.bg,
                    border: `2px solid ${layer.border}`,
                    boxShadow:
                      '0 34px 70px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.3)',
                    padding: 28,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    overflow: 'hidden',
                  }}
                >
                  {/* Specular Glare */}
                  <div
                    data-motion="iso-glare"
                    style={{
                      position: 'absolute',
                      top: '-25%',
                      bottom: '-25%',
                      width: '30%',
                      left: '-45%',
                      background:
                        'linear-gradient(108deg, transparent 20%, rgba(255,255,255,0.22) 50%, transparent 80%)',
                    }}
                  />

                  {layer.id === 'pdf' && (
                    <>
                      <div
                        data-motion="pdf-scan"
                        style={{
                          position: 'absolute',
                          inset: 0,
                          background:
                            'linear-gradient(110deg, transparent 36%, rgba(0, 184, 189, 0.28) 50%, transparent 64%)',
                          transform: 'translateX(-80%)',
                        }}
                      />
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 22, fontWeight: 800, color: '#0F172A' }}>
                          GIÁO TRÌNH KINH TẾ VI MÔ
                        </span>
                        <span
                          style={{
                            fontFamily: MONO_FONT,
                            fontSize: 14,
                            fontWeight: 700,
                            color: '#006D70',
                            backgroundColor: '#CCFBF1',
                            padding: '5px 12px',
                            borderRadius: 8,
                          }}
                        >
                          248 TRANG · PDF
                        </span>
                      </div>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                        {[92, 78, 86, 64].map((w, i) => (
                          <div
                            key={i}
                            style={{
                              height: 12,
                              width: `${w}%`,
                              borderRadius: 6,
                              backgroundColor: '#CBD5E1',
                            }}
                          />
                        ))}
                      </div>
                    </>
                  )}

                  {layer.id === 'rag' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 21, fontWeight: 800, color: '#22D3EE' }}>
                          TRUY HỒI MINH CHỨNG RAG
                        </span>
                        <span style={{ fontFamily: MONO_FONT, fontSize: 15, color: '#A5F3FC' }}>
                          Cosine 98.5%
                        </span>
                      </div>
                      <div
                        style={{
                          padding: '16px 20px',
                          borderRadius: 14,
                          backgroundColor: 'rgba(34, 211, 238, 0.14)',
                          borderLeft: '4px solid #22D3EE',
                          fontSize: 17,
                          fontWeight: 600,
                          color: '#ECFEFF',
                          lineHeight: 1.5,
                        }}
                      >
                        &ldquo;Trang 42: Độ co giãn của cầu theo giá E_d = (%ΔQ) / (%ΔP)…&rdquo;
                      </div>
                    </>
                  )}

                  {layer.id === 'bloom' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 21, fontWeight: 800, color: '#FDBA74' }}>
                          MA TRẬN 4 MỨC BLOOM
                        </span>
                        <span style={{ fontFamily: MONO_FONT, fontSize: 15, color: '#FED7AA' }}>
                          40 CÂU · CÂN BẰNG
                        </span>
                      </div>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'flex-end',
                          gap: 26,
                          height: 150,
                          paddingTop: 10,
                        }}
                      >
                        {BLOOM_METRICS.map((bar) => (
                          <div
                            key={bar.label}
                            style={{
                              flex: 1,
                              display: 'flex',
                              flexDirection: 'column',
                              alignItems: 'center',
                              gap: 8,
                            }}
                          >
                            <div
                              data-motion="iso-bloom-bar"
                              style={{
                                width: '100%',
                                height: bar.isoHeight,
                                transformOrigin: 'bottom center',
                                borderRadius: '10px 10px 4px 4px',
                                background: `linear-gradient(180deg, ${bar.color}, ${bar.color}55)`,
                                boxShadow: `0 0 22px ${bar.color}55`,
                              }}
                            />
                            <span style={{ fontSize: 13, fontWeight: 700, color: '#E2E8F0' }}>
                              {bar.label}
                            </span>
                          </div>
                        ))}
                      </div>
                    </>
                  )}

                  {layer.id === 'exam' && (
                    <>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontSize: 22, fontWeight: 800, color: '#FEF3C7' }}>
                          ĐỀ THI A4 &amp; PHIẾU OMR
                        </span>
                        <span
                          style={{
                            fontFamily: MONO_FONT,
                            fontSize: 14,
                            fontWeight: 700,
                            color: '#050B16',
                            backgroundColor: '#F59E0B',
                            padding: '5px 12px',
                            borderRadius: 8,
                          }}
                        >
                          8 MÃ ĐỀ ĐẢO
                        </span>
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
                        {['101', '102', '103', '104', '105', '106', '107', '108'].map((code) => (
                          <div
                            key={code}
                            data-motion="iso-code-pill"
                            style={{
                              padding: '10px 0',
                              borderRadius: 10,
                              backgroundColor: 'rgba(245, 158, 11, 0.14)',
                              border: '1px solid rgba(245, 158, 11, 0.45)',
                              fontFamily: MONO_FONT,
                              fontSize: 16,
                              fontWeight: 700,
                              color: '#FDE68A',
                              textAlign: 'center',
                            }}
                          >
                            Mã {code}
                          </div>
                        ))}
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>

            {/* Callout Leader Lines (top to bottom visual ordering) */}
            {[...ISO_LAYERS].reverse().map((layer) => (
              <div
                key={layer.id}
                data-motion="iso-callout"
                style={{
                  position: 'absolute',
                  left: 1040,
                  top: layer.calloutTop,
                  display: 'flex',
                  alignItems: 'center',
                  gap: 18,
                }}
              >
                <div
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: '50%',
                    backgroundColor: layer.accent,
                    boxShadow: `0 0 16px ${layer.accent}`,
                  }}
                />
                <div
                  data-motion="iso-line"
                  style={{
                    width: 180,
                    height: 2,
                    transformOrigin: 'left center',
                    background: `linear-gradient(90deg, ${layer.accent}, rgba(255,255,255,0.28))`,
                  }}
                />
                <div style={{ overflow: 'hidden' }}>
                  <div data-motion="iso-callout-text">
                    <div style={{ fontSize: 27, fontWeight: 800, color: '#FFFFFF', lineHeight: 1.2 }}>
                      {layer.calloutTitle}
                    </div>
                    <div style={{ fontSize: 16, fontWeight: 500, color: '#A8A29E', marginTop: 4 }}>
                      {layer.calloutSub}
                    </div>
                  </div>
                </div>
              </div>
            ))}

            <div
              data-motion="cap-2"
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 58,
                display: 'flex',
                justifyContent: 'center',
                fontSize: 26,
                fontWeight: 600,
                color: '#E2E8F0',
                gap: 12,
                textShadow: '0 4px 20px rgba(0, 0, 0, 0.75)',
              }}
            >
              <span style={{ color: '#F59E0B', fontSize: 28 }}>✦</span>
              <span>Từng lớp đề thi chuẩn học thuật, QuizGen AI tự lo</span>
            </div>
          </div>

          {/* ================= ACT 3: 3-COLUMN LIVE STUDIO & THEME MORPH ================= */}
          <div
            data-motion="act3"
            style={
              {
                position: 'absolute',
                inset: 0,
                display: 'flex',
                justifyContent: 'center',
                alignItems: 'center',
                padding: '0 80px 44px',
                opacity: 0,
                transformStyle: 'preserve-3d',
                '--qg-primary': swatches[0].primary,
                '--qg-badge': swatches[0].badge,
              } as React.CSSProperties
            }
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 32,
                width: '100%',
                maxWidth: 1740,
                perspective: 1800,
                transformStyle: 'preserve-3d',
              }}
            >
              {/* LEFT HINGED DARK INSPECTOR */}
              <div
                data-motion="studio-left"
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
                  transformOrigin: 'right center',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
                  <Layers size={18} color="#F59E0B" />
                  <span style={{ fontSize: 16, fontWeight: 700, color: '#E7E5E4' }}>
                    Lớp học thuật
                  </span>
                </div>

                {STUDIO_STEPS.map((label) => (
                  <div
                    key={label}
                    data-motion="studio-step"
                    style={{
                      padding: '13px 16px',
                      borderRadius: 14,
                      backgroundColor: 'rgba(255, 255, 255, 0.04)',
                      border: '1px solid rgba(255, 255, 255, 0.08)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      color: '#A8A29E',
                      fontSize: 16,
                      fontWeight: 600,
                    }}
                  >
                    <span>{label}</span>
                    <span data-motion="studio-step-check" style={{ opacity: 0, display: 'inline-flex' }}>
                      <Check size={17} color="#34D399" strokeWidth={3} />
                    </span>
                  </div>
                ))}
              </div>

              {/* BRIGHT CENTERPIECE EXAM CARD */}
              <div
                data-motion="studio-card"
                style={{
                  width: 960,
                  height: 550,
                  borderRadius: 30,
                  background: 'linear-gradient(145deg, #FFFFFF 0%, #F8FAFC 60%, #F1F5F9 100%)',
                  boxShadow:
                    '0 40px 100px rgba(0, 0, 0, 0.78), 0 0 80px -20px var(--qg-primary)',
                  padding: '44px 48px',
                  position: 'relative',
                  overflow: 'hidden',
                  display: 'grid',
                  gridTemplateColumns: '1.05fr 1fr',
                  gap: 36,
                  alignItems: 'center',
                }}
              >
                <div
                  data-motion="studio-glare"
                  style={{
                    position: 'absolute',
                    top: '-20%',
                    bottom: '-20%',
                    width: '34%',
                    left: '-42%',
                    background:
                      'linear-gradient(106deg, transparent 20%, rgba(255,255,255,0.65) 50%, transparent 80%)',
                    zIndex: 8,
                  }}
                />
                <div
                  style={{
                    position: 'absolute',
                    top: -120,
                    right: -100,
                    width: 420,
                    height: 420,
                    borderRadius: '50%',
                    background:
                      'radial-gradient(circle, color-mix(in srgb, var(--qg-primary) 20%, transparent) 0%, transparent 70%)',
                  }}
                />

                <div style={{ display: 'flex', flexDirection: 'column', gap: 18, zIndex: 5 }}>
                  <div
                    style={{
                      display: 'inline-flex',
                      alignSelf: 'flex-start',
                      padding: '6px 14px',
                      borderRadius: 999,
                      backgroundColor: 'color-mix(in srgb, var(--qg-primary) 14%, transparent)',
                      color: 'var(--qg-primary)',
                      fontSize: 15,
                      fontWeight: 800,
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
                    <span style={{ display: 'inline-block', overflow: 'hidden', verticalAlign: 'bottom' }}>
                      <span data-motion="studio-headline-word" style={{ display: 'inline-block' }}>
                        Soạn đề&nbsp;
                      </span>
                    </span>
                    <span style={{ display: 'inline-block', overflow: 'hidden', verticalAlign: 'bottom' }}>
                      <span
                        data-motion="studio-headline-word"
                        style={{ display: 'inline-block', color: 'var(--qg-primary)' }}
                      >
                        vượt kỳ vọng
                      </span>
                    </span>
                  </div>

                  <div style={{ fontSize: 18, color: '#475569', lineHeight: 1.55 }}>
                    Tự động sinh 7 dạng câu hỏi chuẩn Bloom, đối soát trang nguồn RAG &amp; xuất 8 mã đề A4 kèm phiếu OMR.
                  </div>

                  <div
                    data-motion="studio-stat"
                    style={{
                      marginTop: 8,
                      alignSelf: 'flex-start',
                      padding: '16px 26px',
                      borderRadius: 20,
                      background: 'linear-gradient(135deg, var(--qg-primary), var(--qg-badge))',
                      color: '#FFFFFF',
                      boxShadow: '0 18px 36px -10px var(--qg-primary)',
                    }}
                  >
                    <div style={{ fontSize: 36, fontWeight: 800, lineHeight: 1 }}>
                      +<span data-motion="stat-counter">85</span>%
                    </div>
                    <div style={{ fontSize: 14, fontWeight: 600, opacity: 0.92, marginTop: 4 }}>
                      Nhanh hơn soạn thủ công
                    </div>
                  </div>
                </div>

                {/* Inner Live Bloom Chart */}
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
                        color: 'var(--qg-primary)',
                        backgroundColor: 'color-mix(in srgb, var(--qg-primary) 12%, transparent)',
                        padding: '4px 10px',
                        borderRadius: 8,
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
                    {BLOOM_METRICS.map((b) => (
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
                          data-motion="studio-bloom-bar"
                          style={{
                            width: '100%',
                            height: b.height,
                            transformOrigin: 'bottom center',
                            borderRadius: '12px 12px 6px 6px',
                            background: 'linear-gradient(180deg, var(--qg-primary), var(--qg-badge))',
                            boxShadow: '0 10px 24px -8px var(--qg-primary)',
                          }}
                        />
                        <span style={{ fontSize: 12.5, fontWeight: 700, color: '#475569' }}>
                          {b.label}
                        </span>
                      </div>
                    ))}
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
                    <span style={{ color: 'var(--qg-primary)' }}>8 Mã đề · OMR</span>
                  </div>
                </div>
              </div>

              {/* RIGHT HINGED DARK INSPECTORS */}
              <div
                data-motion="studio-right"
                style={{
                  width: 310,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 20,
                  transformOrigin: 'left center',
                }}
              >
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
                    {swatches.map((s, idx) => (
                      <div
                        key={s.name}
                        data-motion={`theme-swatch-${idx}`}
                        style={{
                          width: 40,
                          height: 40,
                          borderRadius: '50%',
                          backgroundColor: s.primary,
                          border: idx === 0 ? '3px solid #FFFFFF' : '2px solid rgba(255,255,255,0.2)',
                          boxShadow: idx === 0 ? `0 0 20px ${s.primary}` : 'none',
                          transform: idx === 0 ? 'scale(1.16)' : 'scale(1)',
                        }}
                      />
                    ))}
                  </div>
                  <div style={{ fontSize: 13.5, fontWeight: 600, color: '#A8A29E' }}>
                    Đang áp dụng:{' '}
                    <span data-motion="theme-name" style={{ color: '#FFFFFF' }}>
                      {swatches[0].name}
                    </span>
                  </div>
                </div>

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

            <div
              data-motion="cap-3"
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 58,
                display: 'flex',
                justifyContent: 'center',
                fontSize: 26,
                fontWeight: 600,
                color: '#E2E8F0',
                gap: 12,
                textShadow: '0 4px 20px rgba(0, 0, 0, 0.75)',
              }}
            >
              <span style={{ color: '#F59E0B', fontSize: 28 }}>✦</span>
              <span>QuizGen AI đang thiết kế bộ đề chuẩn khảo thí cho bạn</span>
            </div>
          </div>

          {/* ================= ACT 4: SINGULARITY, MORPH LOGO & ORB REVEAL ================= */}
          <div
            data-motion="act4"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Horizontal Blinding Energy Slit */}
            <div
              data-motion="energy-slit"
              style={{
                position: 'absolute',
                left: '10%',
                right: '10%',
                top: 536,
                height: 8,
                borderRadius: 999,
                background: 'linear-gradient(90deg, transparent, #22D3EE, #FFFFFF, #22D3EE, transparent)',
                boxShadow: '0 0 42px 8px rgba(34, 211, 238, 0.85)',
                opacity: 0,
              }}
            />

            {/* Phase 1: Morph Split "Quiz [3D Logo] Gen AI" */}
            <div
              data-motion="act4-phase1"
              style={{
                position: 'absolute',
                inset: 0,
                display: 'flex',
                justifyContent: 'center',
                alignItems: 'center',
              }}
            >
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 44 }}>
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    perspective: 1200,
                  }}
                >
                  <span
                    data-motion="word-quiz"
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
                    data-motion="logo-slot"
                    style={{
                      width: 0,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      overflow: 'visible',
                    }}
                  >
                    <div
                      data-motion="logo-card"
                      style={{
                        position: 'relative',
                        width: 148,
                        height: 148,
                        borderRadius: 36,
                        padding: 8,
                        flexShrink: 0,
                        overflow: 'hidden',
                        background: `linear-gradient(135deg, ${accentColor || '#00B8BD'}DD, ${secondaryColor || '#0EA5E9'}BB, #818CF8CC)`,
                        boxShadow: `0 24px 64px ${accentColor || '#00B8BD'}A6, inset 0 2px 6px rgba(255, 255, 255, 0.6)`,
                      }}
                    >
                      <div
                        data-motion="logo-glare"
                        style={{
                          position: 'absolute',
                          top: '-20%',
                          bottom: '-20%',
                          width: '45%',
                          left: '-65%',
                          background:
                            'linear-gradient(110deg, transparent 20%, rgba(255,255,255,0.6) 50%, transparent 80%)',
                          zIndex: 5,
                        }}
                      />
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
                    data-motion="word-gen"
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
                    return (
                      <div
                        key={pill.text}
                        data-motion="feature-pill"
                        style={{
                          padding: '14px 24px',
                          borderRadius: 999,
                          backgroundColor: 'rgba(11, 22, 42, 0.86)',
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

            {/* Phase 2: Plasma Orb Sweep Reveal + Brand CTA */}
            <div
              data-motion="act4-phase2"
              style={{
                position: 'absolute',
                inset: 0,
                display: 'flex',
                justifyContent: 'center',
                alignItems: 'center',
                opacity: 0,
              }}
            >
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 44 }}>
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
                    data-motion="orb-headline"
                    style={{
                      fontSize: 40,
                      fontWeight: 700,
                      color: '#FFFFFF',
                      textAlign: 'center',
                      letterSpacing: '-0.02em',
                      lineHeight: 1.32,
                      clipPath: 'inset(0 100% 0 0)',
                      textShadow: '0 0 28px rgba(34, 211, 238, 0.35)',
                    }}
                  >
                    Từ giáo trình PDF đến đề thi A4 &amp; phiếu OMR — chỉ trong 3 phút.
                  </div>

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
                      data-motion="orb-beam"
                      style={{
                        width: '0%',
                        height: 6,
                        borderRadius: 999,
                        background:
                          'linear-gradient(90deg, transparent 0%, rgba(34,211,238,0.72) 45%, #FFFFFF 100%)',
                        boxShadow: '0 0 24px #22D3EE',
                      }}
                    />
                    <div
                      data-motion="orb-head"
                      style={{
                        position: 'absolute',
                        left: '0%',
                        transform: 'translateX(-50%)',
                        width: 24,
                        height: 24,
                        borderRadius: '50%',
                        backgroundColor: '#FFFFFF',
                        boxShadow:
                          '0 0 18px 6px #22D3EE, 0 0 42px 12px rgba(34, 211, 238, 0.55)',
                      }}
                    />
                  </div>

                  <div
                    data-motion="orb-sub"
                    style={{
                      fontFamily: MONO_FONT,
                      fontSize: 18,
                      fontWeight: 600,
                      color: '#94A3B8',
                      opacity: 0,
                    }}
                  >
                    Nền tảng Khảo thí &amp; Khởi tạo Đề thi Học thuật ứng dụng AI + RAG
                  </div>
                </div>

                <div
                  data-motion="final-cta"
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 18,
                    padding: '16px 34px',
                    borderRadius: 999,
                    background: `linear-gradient(90deg, ${accentColor || '#008689'}4D, rgba(14, 165, 233, 0.25))`,
                    border: '1.5px solid rgba(34, 211, 238, 0.65)',
                    boxShadow: '0 0 48px rgba(0, 184, 189, 0.45)',
                    opacity: 0,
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

          {/* ================= SHARED FLOATING CURSOR ================= */}
          <div
            data-motion="cursor"
            style={{
              position: 'absolute',
              left: 0,
              top: 0,
              opacity: 0,
              zIndex: 55,
              transform: 'translate(-6px, -4px)',
            }}
          >
            <div
              data-motion="cursor-ripple"
              style={{
                position: 'absolute',
                left: -18,
                top: -18,
                width: 48,
                height: 48,
                borderRadius: '50%',
                border: '2.5px solid #22D3EE',
                boxShadow: '0 0 18px #22D3EE',
                opacity: 0,
              }}
            />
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
        </div>
      </div>
    );
  }
);

MotionStageLayers.displayName = 'MotionStageLayers';
