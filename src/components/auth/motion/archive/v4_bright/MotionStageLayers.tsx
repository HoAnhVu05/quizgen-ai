import React, { forwardRef, useState } from 'react';
import {
  Bot,
  CheckCircle2,
  FileCheck2,
  FileText,
  Layers,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';

export const SANS_FONT = "'Plus Jakarta Sans', 'Noto Sans', system-ui, sans-serif";
export const MONO_FONT = "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace";

export interface MotionStageLayersProps {
  accentColor: string;
  secondaryColor: string;
  brandLogoUrl?: string;
}

const RAG_CHUNKS = [
  { tag: 'Trang 82', title: 'Khái niệm Heuristic h(n)', score: '96.2%' },
  { tag: 'Trang 84', title: 'Công thức f(n) = g(n) + h(n)', score: '98.5%', highlight: true },
  { tag: 'Trang 86', title: 'Ứng dụng bài toán 8-Puzzle', score: '95.8%' },
];

const BLOOM_LEVELS = [
  { label: 'Nhận biết', pct: 25, width: '78%' },
  { label: 'Thông hiểu', pct: 30, width: '92%' },
  { label: 'Vận dụng', pct: 30, width: '92%' },
  { label: 'Phân tích', pct: 15, width: '58%' },
];

const QUESTION_OPTIONS = [
  { key: 'A', text: 'f(n) = g(n) - h(n)', correct: false },
  { key: 'B', text: 'f(n) = g(n) + h(n)', correct: true },
  { key: 'C', text: 'f(n) = h(n) / g(n)', correct: false },
  { key: 'D', text: 'f(n) = max(g(n), h(n))', correct: false },
];

const EXAM_CODES = [
  { code: '104', rot: -11, x: -72, y: 24 },
  { code: '103', rot: -7, x: -46, y: 15 },
  { code: '102', rot: -3.5, x: -22, y: 7 },
  { code: '101', rot: 0, x: 0, y: 0 },
];

const OMR_ROWS = [
  { q: '01', ansBefore: 1, ansAfter: 3 },
  { q: '02', ansBefore: 0, ansAfter: 0 },
  { q: '03', ansBefore: 2, ansAfter: 1 },
  { q: '04', ansBefore: 3, ansAfter: 2 },
  { q: '05', ansBefore: 1, ansAfter: 1 },
];

/**
 * Unified 1920x1080 Daylight Prismatic Glass 3D stage hosting 4 smart Match-Cut Acts.
 * Zero interactive buttons/links inside so Quanta UI map checks remain clean.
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
        data-motion="camera-rig"
        style={
          {
            position: 'absolute',
            inset: 0,
            perspective: '1700px',
            transformStyle: 'preserve-3d',
            fontFamily: SANS_FONT,
            pointerEvents: 'none',
            '--qg-primary': primary,
            '--qg-secondary': secondary,
          } as React.CSSProperties
        }
      >
        <div
          data-motion="fx-layer"
          style={{
            position: 'absolute',
            inset: 0,
            transformStyle: 'preserve-3d',
          }}
        >
          {/* ================= HỒI I: OCR SỬA FONT 0 TOKEN & BÓC TÁCH RAG ================= */}
          <div
            data-motion="act1"
            style={{
              position: 'absolute',
              inset: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Left 3D Tilted Scanned Textbook Page */}
            <div
              data-motion="pdf-book"
              style={{
                position: 'absolute',
                left: 150,
                top: 195,
                width: 740,
                height: 590,
                borderRadius: 28,
                background: 'linear-gradient(155deg, rgba(255,255,255,0.96), rgba(248,250,252,0.92))',
                border: '1.5px solid #FFFFFF',
                boxShadow: `0 30px 70px -18px rgba(15, 23, 42, 0.16), 0 0 42px -12px ${primary}28`,
                padding: '32px 36px',
                display: 'flex',
                flexDirection: 'column',
                gap: 24,
                overflow: 'hidden',
                transform: 'rotateY(-12deg) rotateX(6deg)',
              }}
            >
              {/* Book Header */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <div
                    style={{
                      width: 42,
                      height: 42,
                      borderRadius: 12,
                      backgroundColor: `${primary}16`,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <FileText size={22} color={primary} />
                  </div>
                  <div>
                    <div style={{ fontSize: 18, fontWeight: 800, color: '#0F172A' }}>
                      GIÁO TRÌNH TRÍ TUỆ NHÂN TẠO.PDF
                    </div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: '#64748B' }}>
                      Trang 84 · Bản scan bảng mã cũ
                    </div>
                  </div>
                </div>

                {/* Stacked Bad -> Repaired Status Badge */}
                <div style={{ position: 'relative', height: 34, minWidth: 220 }}>
                  <div
                    data-motion="pdf-badge-bad"
                    style={{
                      position: 'absolute',
                      right: 0,
                      top: 0,
                      padding: '6px 14px',
                      borderRadius: 999,
                      backgroundColor: '#FFF1F2',
                      border: '1px solid #FECDD3',
                      color: '#E11D48',
                      fontSize: 13.5,
                      fontWeight: 700,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    Scan Lỗi Font (.VnTime)
                  </div>
                  <div
                    data-motion="pdf-badge-good"
                    style={{
                      position: 'absolute',
                      right: 0,
                      top: 0,
                      padding: '6px 14px',
                      borderRadius: 999,
                      backgroundColor: '#ECFDF5',
                      border: '1px solid #A7F3D0',
                      color: '#059669',
                      fontSize: 13.5,
                      fontWeight: 800,
                      whiteSpace: 'nowrap',
                      opacity: 0,
                    }}
                  >
                    Sửa Font · 0 Token AI ✓
                  </div>
                </div>
              </div>

              {/* Dual-Wiped Text Body (Corrupt TCVN3 <-> Clean Unicode + KaTeX) */}
              <div
                style={{
                  position: 'relative',
                  flex: 1,
                  borderRadius: 20,
                  backgroundColor: '#F8FAFC',
                  border: '1px solid #E2E8F0',
                  padding: '28px 30px',
                  overflow: 'hidden',
                }}
              >
                {/* Layer A: Broken legacy font */}
                <div
                  data-motion="pdf-corrupt-layer"
                  style={{
                    position: 'absolute',
                    inset: '28px 30px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 20,
                    backgroundColor: '#FEFCE8',
                    padding: 16,
                    borderRadius: 14,
                    clipPath: 'inset(0% 0 0 0)',
                  }}
                >
                  <div style={{ fontSize: 25, fontWeight: 700, color: '#854D0E', fontFamily: MONO_FONT }}>
                    Ch­¬ng 3: ThuËt to¸n t×m kiÕm A*
                  </div>
                  <div
                    style={{
                      padding: '16px 20px',
                      borderRadius: 12,
                      backgroundColor: '#FEF08A88',
                      fontFamily: MONO_FONT,
                      fontSize: 22,
                      color: '#713F12',
                    }}
                  >
                    Hµm ®¸nh gi¸: f(n) = g(n) + h(n) [lçi m·]
                  </div>
                  <div style={{ fontSize: 19, color: '#78716C', lineHeight: 1.6, fontFamily: MONO_FONT }}>
                    &ldquo;ThuËt to¸n A* lu«n tèi ­u khi hµm ­íc l­îng h(n) chÊp nhËn ®­îc.&rdquo;
                  </div>
                </div>

                {/* Layer B: Repaired crisp Unicode + KaTeX */}
                <div
                  data-motion="pdf-clean-layer"
                  style={{
                    position: 'absolute',
                    inset: '28px 30px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 20,
                    padding: 16,
                    borderRadius: 14,
                    clipPath: 'inset(0 0 100% 0)',
                  }}
                >
                  <div style={{ fontSize: 27, fontWeight: 800, color: '#0F172A' }}>
                    Chương 3: Thuật toán tìm kiếm A*
                  </div>
                  <div
                    style={{
                      padding: '16px 22px',
                      borderRadius: 14,
                      backgroundColor: `${primary}14`,
                      borderLeft: `5px solid ${primary}`,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                    }}
                  >
                    <span style={{ fontFamily: MONO_FONT, fontSize: 24, fontWeight: 800, color: primary }}>
                      f(n) = g(n) + h(n)
                    </span>
                    <span
                      style={{
                        fontSize: 13,
                        fontWeight: 700,
                        color: primary,
                        backgroundColor: '#FFFFFF',
                        padding: '4px 10px',
                        borderRadius: 8,
                      }}
                    >
                      Chuẩn KaTeX
                    </span>
                  </div>
                  <div style={{ fontSize: 20, fontWeight: 600, color: '#334155', lineHeight: 1.6 }}>
                    &ldquo;f(n) = g(n) + h(n) luôn tối ưu khi hàm ước lượng h(n) chấp nhận được.&rdquo;
                  </div>
                </div>

                {/* Prismatic Laser Bar */}
                <div
                  data-motion="pdf-laser-bar"
                  style={{
                    position: 'absolute',
                    left: 0,
                    right: 0,
                    top: '0%',
                    height: 6,
                    background: `linear-gradient(90deg, transparent, ${primary}, #0EA5E9, #10B981, transparent)`,
                    boxShadow: `0 0 24px 4px ${primary}88`,
                    opacity: 0,
                    zIndex: 10,
                  }}
                />
              </div>
            </div>

            {/* Right 3 Floating Vector RAG Chunk Cards */}
            <div
              style={{
                position: 'absolute',
                left: 1135,
                top: 235,
                width: 630,
                display: 'flex',
                flexDirection: 'column',
                gap: 36,
              }}
            >
              {RAG_CHUNKS.map((chunk, idx) => (
                <div
                  key={chunk.tag}
                  data-motion={`chunk-card-${idx}`}
                  style={{
                    height: 144,
                    borderRadius: 22,
                    padding: '22px 26px',
                    background: 'linear-gradient(145deg, rgba(255,255,255,0.95), rgba(248,250,252,0.9))',
                    border: chunk.highlight ? `2px solid ${primary}` : '1.5px solid #FFFFFF',
                    boxShadow: chunk.highlight
                      ? `0 22px 48px -12px ${primary}45, 0 0 0 4px ${primary}14`
                      : '0 18px 40px -14px rgba(15, 23, 42, 0.12)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    opacity: 0,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span
                      style={{
                        fontFamily: MONO_FONT,
                        fontSize: 13.5,
                        fontWeight: 800,
                        color: chunk.highlight ? '#FFFFFF' : primary,
                        backgroundColor: chunk.highlight ? primary : `${primary}18`,
                        padding: '4px 12px',
                        borderRadius: 999,
                      }}
                    >
                      {chunk.tag} · Vector RAG
                    </span>
                    <span style={{ fontFamily: MONO_FONT, fontSize: 14, fontWeight: 700, color: '#059669' }}>
                      Khớp {chunk.score}
                    </span>
                  </div>
                  <div style={{ fontSize: 23, fontWeight: 800, color: '#0F172A' }}>{chunk.title}</div>
                </div>
              ))}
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
                alignItems: 'center',
                gap: 12,
                fontSize: 26,
                fontWeight: 700,
                color: '#1E293B',
              }}
            >
              <Sparkles size={24} color={primary} />
              <span>Khôi phục giáo trình scan lỗi font &amp; lập chỉ mục RAG — 0 Token AI</span>
            </div>
          </div>

          {/* ================= HỒI II: ĐỐI SOÁT 2 CHIỀU & CÂN BẰNG BLOOM ================= */}
          <div
            data-motion="act2"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Top Bloom Equilibrium Meter */}
            <div
              data-motion="bloom-header"
              style={{
                position: 'absolute',
                left: 140,
                right: 140,
                top: 68,
                height: 118,
                borderRadius: 24,
                background: 'rgba(255,255,255,0.9)',
                border: '1.5px solid #FFFFFF',
                boxShadow: '0 16px 40px -14px rgba(15, 23, 42, 0.1)',
                padding: '18px 28px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 28,
              }}
            >
              <div style={{ flexShrink: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 800, color: primary, letterSpacing: '0.06em' }}>
                  MA TRẬN ĐỘ KHÓ BLOOM
                </div>
                <div style={{ fontSize: 22, fontWeight: 800, color: '#0F172A', marginTop: 2 }}>
                  Cân bằng 4 cấp độ
                </div>
              </div>

              <div style={{ flex: 1, display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 18 }}>
                {BLOOM_LEVELS.map((lvl, idx) => (
                  <div key={lvl.label} style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 14, fontWeight: 700 }}>
                      <span style={{ color: '#334155' }}>{lvl.label}</span>
                      <span style={{ color: primary }}>{lvl.pct}%</span>
                    </div>
                    <div style={{ height: 10, borderRadius: 999, backgroundColor: '#E2E8F0', overflow: 'hidden' }}>
                      <div
                        data-motion={`bloom-fill-${idx}`}
                        style={{
                          width: lvl.width,
                          height: '100%',
                          borderRadius: 999,
                          transformOrigin: 'left center',
                          background: `linear-gradient(90deg, ${primary}, ${secondary})`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div
                style={{
                  padding: '10px 18px',
                  borderRadius: 16,
                  backgroundColor: `${primary}14`,
                  border: `1px solid ${primary}35`,
                  fontFamily: MONO_FONT,
                  fontSize: 19,
                  fontWeight: 800,
                  color: primary,
                  flexShrink: 0,
                }}
              >
                <span data-motion="bloom-counter">01</span> / 40 Câu
              </div>
            </div>

            {/* Left Column: Source Textbook Page 84 */}
            <div
              data-motion="ev-source-card"
              style={{
                position: 'absolute',
                left: 140,
                top: 245,
                width: 650,
                height: 525,
                borderRadius: 28,
                background: 'linear-gradient(155deg, rgba(255,255,255,0.95), rgba(248,250,252,0.92))',
                border: `2px solid ${primary}55`,
                boxShadow: '0 28px 60px -18px rgba(15, 23, 42, 0.14)',
                padding: '32px 34px',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span
                  style={{
                    fontFamily: MONO_FONT,
                    fontSize: 14,
                    fontWeight: 800,
                    color: '#FFFFFF',
                    backgroundColor: primary,
                    padding: '6px 14px',
                    borderRadius: 999,
                  }}
                >
                  GIÁO TRÌNH GỐC · TRANG 84
                </span>
                <span style={{ fontSize: 14, fontWeight: 700, color: '#059669' }}>
                  ChromaDB Vector ✓
                </span>
              </div>

              <div style={{ fontSize: 18, color: '#64748B', lineHeight: 1.6 }}>
                &hellip;Trong các thuật toán tìm kiếm có thông tin, việc kết hợp chi phí đường đi thực tế g(n) cùng hàm heuristic h(n) quyết định tính tối ưu của nghiệm:
              </div>

              <div
                data-motion="ev-highlight"
                style={{
                  position: 'relative',
                  padding: '22px 24px',
                  borderRadius: 18,
                  backgroundColor: '#ECFDF5',
                  border: '2px solid #10B981',
                  fontSize: 21,
                  fontWeight: 700,
                  color: '#065F46',
                  lineHeight: 1.55,
                }}
              >
                &ldquo;f(n) = g(n) + h(n) luôn tối ưu khi hàm ước lượng h(n) chấp nhận được.&rdquo;
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 15, fontWeight: 700, color: '#475569' }}>
                <ShieldCheck size={20} color="#10B981" />
                <span>Trích xuất nguyên văn · Đảm bảo 0% bịa đặt</span>
              </div>
            </div>

            {/* Right Column: Generated Question + Answer B */}
            <div
              data-motion="ev-question-card"
              style={{
                position: 'absolute',
                left: 1015,
                top: 235,
                width: 765,
                height: 550,
                borderRadius: 28,
                background: 'linear-gradient(145deg, rgba(255,255,255,0.97), rgba(248,250,252,0.94))',
                border: '1.5px solid #FFFFFF',
                boxShadow: `0 30px 70px -18px rgba(15, 23, 42, 0.16), 0 0 40px -14px ${primary}30`,
                padding: '32px 36px',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span
                  style={{
                    fontFamily: MONO_FONT,
                    fontSize: 14,
                    fontWeight: 800,
                    color: primary,
                    backgroundColor: `${primary}15`,
                    padding: '6px 14px',
                    borderRadius: 999,
                  }}
                >
                  CÂU 14 · VẬN DỤNG
                </span>

                <div
                  data-motion="ev-stamp"
                  style={{
                    padding: '7px 16px',
                    borderRadius: 999,
                    backgroundColor: '#ECFDF5',
                    border: '1.5px solid #10B981',
                    color: '#047857',
                    fontSize: 14.5,
                    fontWeight: 800,
                    opacity: 0,
                  }}
                >
                  Đối soát RAG 98.5% · 0% Bịa đặt ✓
                </div>
              </div>

              <div style={{ fontSize: 25, fontWeight: 800, color: '#0F172A', lineHeight: 1.4 }}>
                Thuật toán tìm kiếm A* sử dụng hàm đánh giá tối ưu nào sau đây?
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {QUESTION_OPTIONS.map((opt) => (
                  <div
                    key={opt.key}
                    data-motion={opt.correct ? 'ev-answer-b' : undefined}
                    style={{
                      padding: '14px 20px',
                      borderRadius: 14,
                      backgroundColor: '#F8FAFC',
                      border: '1.5px solid #E2E8F0',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      fontSize: 20,
                      fontWeight: opt.correct ? 800 : 600,
                      color: '#1E293B',
                    }}
                  >
                    <span>
                      <strong style={{ marginRight: 10 }}>{opt.key}.</strong>
                      <span style={{ fontFamily: MONO_FONT }}>{opt.text}</span>
                    </span>
                    {opt.correct && (
                      <span data-motion="ev-answer-check" style={{ opacity: 0, display: 'inline-flex', alignItems: 'center', gap: 6, color: '#059669', fontSize: 15 }}>
                        <CheckCircle2 size={20} /> Khớp nguồn
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div
              data-motion="cap-2"
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 58,
                display: 'flex',
                justifyContent: 'center',
                alignItems: 'center',
                gap: 12,
                fontSize: 26,
                fontWeight: 700,
                color: '#1E293B',
              }}
            >
              <ShieldCheck size={24} color="#10B981" />
              <span>Đối soát minh chứng 2 chiều — Nói không với AI bịa đặt</span>
            </div>
          </div>

          {/* ================= HỒI III: ĐẢO 8 MÃ ĐỀ, TÔ OMR & BÀN TAY QUANTA ================= */}
          <div
            data-motion="act3"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              transformStyle: 'preserve-3d',
            }}
          >
            {/* Left Fanned 3D Exam Deck */}
            <div
              data-motion="deck-wrap"
              style={{
                position: 'absolute',
                left: 160,
                top: 165,
                width: 720,
                height: 600,
                perspective: 1600,
              }}
            >
              {EXAM_CODES.map((card, idx) => {
                const isFront = card.code === '101';
                return (
                  <div
                    key={card.code}
                    data-motion={`exam-card-${idx}`}
                    style={{
                      position: 'absolute',
                      left: 55,
                      top: 30,
                      width: 610,
                      height: 530,
                      borderRadius: 28,
                      background: isFront
                        ? 'linear-gradient(155deg, #FFFFFF 0%, #F8FAFC 100%)'
                        : 'linear-gradient(155deg, rgba(255,255,255,0.92), rgba(241,245,249,0.9))',
                      border: isFront ? `2px solid ${primary}` : '1.5px solid #CBD5E1',
                      boxShadow: isFront
                        ? `0 28px 65px -16px rgba(15,23,42,0.18), 0 0 32px -10px ${primary}35`
                        : '0 20px 45px -16px rgba(15,23,42,0.12)',
                      padding: '28px 32px',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      transformOrigin: 'bottom left',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <Layers size={20} color={primary} />
                        <span style={{ fontSize: 20, fontWeight: 800, color: '#0F172A' }}>
                          MÃ ĐỀ {card.code}
                        </span>
                      </div>
                      <span
                        style={{
                          fontFamily: MONO_FONT,
                          fontSize: 13,
                          fontWeight: 800,
                          color: primary,
                          backgroundColor: `${primary}15`,
                          padding: '5px 12px',
                          borderRadius: 999,
                        }}
                      >
                        Fisher-Yates 8 Mã
                      </span>
                    </div>

                    {isFront && (
                      <>
                        <div style={{ fontSize: 21, fontWeight: 700, color: '#1E293B' }}>
                          Câu 1: Hàm đánh giá của thuật toán A* là gì?
                        </div>

                        <div style={{ position: 'relative', height: 292 }}>
                          {QUESTION_OPTIONS.map((opt, rIdx) => (
                            <div
                              key={opt.key}
                              data-motion={`shuffle-row-${rIdx}`}
                              style={{
                                position: 'absolute',
                                left: 0,
                                right: 0,
                                top: rIdx * 74,
                                height: 60,
                                borderRadius: 14,
                                padding: '0 18px',
                                backgroundColor: opt.correct ? '#ECFDF5' : '#F8FAFC',
                                border: opt.correct ? '2px solid #10B981' : '1.5px solid #E2E8F0',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'space-between',
                                fontSize: 19,
                                fontWeight: opt.correct ? 800 : 600,
                                color: opt.correct ? '#065F46' : '#334155',
                              }}
                            >
                              <span style={{ fontFamily: MONO_FONT }}>{opt.text}</span>
                              {opt.correct && (
                                <span style={{ fontSize: 13.5, fontWeight: 800, color: '#059669' }}>
                                  Đáp án đúng ✓
                                </span>
                              )}
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Right Column: Live OMR Bubble Sheet + Quanta Approval */}
            <div
              data-motion="omr-card"
              style={{
                position: 'absolute',
                left: 1055,
                top: 175,
                width: 695,
                borderRadius: 26,
                background: 'rgba(255,255,255,0.95)',
                border: '1.5px solid #FFFFFF',
                boxShadow: '0 26px 60px -16px rgba(15, 23, 42, 0.14)',
                padding: '28px 32px',
                display: 'flex',
                flexDirection: 'column',
                gap: 20,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <FileCheck2 size={22} color={primary} />
                  <span style={{ fontSize: 20, fontWeight: 800, color: '#0F172A' }}>
                    PHIẾU TÔ OMR · ĐỒNG BỘ MÃ 101
                  </span>
                </div>
                <span style={{ fontFamily: MONO_FONT, fontSize: 15, fontWeight: 700, color: '#64748B', letterSpacing: 6 }}>
                  ABCD
                </span>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                {OMR_ROWS.map((row, rowIdx) => (
                  <div
                    key={row.q}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '8px 16px',
                      borderRadius: 12,
                      backgroundColor: '#F8FAFC',
                    }}
                  >
                    <span style={{ fontFamily: MONO_FONT, fontSize: 17, fontWeight: 800, color: '#334155' }}>
                      Câu {row.q}
                    </span>
                    <div style={{ display: 'flex', gap: 16 }}>
                      {[0, 1, 2, 3].map((optIdx) => {
                        const isBefore = optIdx === row.ansBefore;
                        const isAfter = optIdx === row.ansAfter;
                        const role =
                          rowIdx === 0 && isBefore
                            ? 'omr-shift-old'
                            : rowIdx === 0 && isAfter
                            ? 'omr-shift-new'
                            : isAfter
                            ? 'omr-fixed-dot'
                            : undefined;
                        return (
                          <div
                            key={optIdx}
                            data-motion={role}
                            style={{
                              width: 26,
                              height: 26,
                              borderRadius: '50%',
                              border: `2px solid ${isBefore ? primary : '#CBD5E1'}`,
                              backgroundColor: isBefore ? primary : '#FFFFFF',
                            }}
                          />
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingTop: 6 }}>
                <div style={{ display: 'flex', gap: 10 }}>
                  {['DOCX', 'PDF A4', 'QTI 2.1'].map((fmt) => (
                    <span
                      key={fmt}
                      data-motion="format-pill"
                      style={{
                        fontFamily: MONO_FONT,
                        fontSize: 14,
                        fontWeight: 800,
                        color: primary,
                        backgroundColor: `${primary}14`,
                        border: `1px solid ${primary}35`,
                        padding: '6px 14px',
                        borderRadius: 10,
                      }}
                    >
                      {fmt}
                    </span>
                  ))}
                </div>
                <span style={{ fontSize: 14.5, fontWeight: 700, color: '#64748B' }}>
                  Sẵn sàng in ấn hàng loạt
                </span>
              </div>
            </div>

            {/* Bottom-Right Quanta AI + Q-Group Approval Card */}
            <div
              data-motion="quanta-toast"
              style={{
                position: 'absolute',
                left: 1055,
                top: 725,
                width: 695,
                height: 100,
                borderRadius: 22,
                background: 'rgba(255,255,255,0.95)',
                border: '1.5px solid #FFFFFF',
                boxShadow: '0 20px 45px -14px rgba(15, 23, 42, 0.14)',
                padding: '0 26px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 16,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                <div
                  style={{
                    width: 48,
                    height: 48,
                    borderRadius: 14,
                    background: `linear-gradient(135deg, ${primary}, ${secondary})`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: '#FFFFFF',
                  }}
                >
                  <Bot size={26} />
                </div>
                <div>
                  <div style={{ fontSize: 17.5, fontWeight: 800, color: '#0F172A' }}>
                    Bàn tay ảo Quanta AI
                  </div>
                  <div style={{ fontSize: 14, fontWeight: 600, color: '#64748B' }}>
                    Phê duyệt trực tuyến qua hội nhóm Q-Group
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <div data-motion="qgroup-avatars" style={{ display: 'flex', opacity: 0 }}>
                  {['AV', 'VT'].map((ini, idx) => (
                    <div
                      key={ini}
                      style={{
                        width: 34,
                        height: 34,
                        borderRadius: '50%',
                        backgroundColor: idx === 0 ? primary : '#059669',
                        color: '#FFFFFF',
                        fontSize: 12,
                        fontWeight: 800,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        border: '2px solid #FFFFFF',
                        marginLeft: idx === 0 ? 0 : -10,
                      }}
                    >
                      {ini}
                    </div>
                  ))}
                </div>

                <div
                  data-motion="qgroup-chip"
                  style={{
                    padding: '10px 18px',
                    borderRadius: 999,
                    backgroundColor: `${primary}18`,
                    border: `1.5px solid ${primary}55`,
                    color: primary,
                    fontSize: 15.5,
                    fontWeight: 800,
                    whiteSpace: 'nowrap',
                  }}
                >
                  Gửi duyệt Q-Group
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
                alignItems: 'center',
                gap: 12,
                fontSize: 26,
                fontWeight: 700,
                color: '#1E293B',
              }}
            >
              <Users size={24} color={primary} />
              <span>Trộn mã đề chống nhìn bài, đồng bộ OMR &amp; duyệt Q-Group tức thì</span>
            </div>
          </div>

          {/* ================= HỒI IV: KẾT TINH THƯƠNG HIỆU SÁNG ================= */}
          <div
            data-motion="act4"
            style={{
              position: 'absolute',
              inset: 0,
              opacity: 0,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 36,
            }}
          >
            {/* 3D Frosted Prism Emblem + Brand Name */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 30, perspective: 1200 }}>
              <div
                data-motion="prism-logo-card"
                style={{
                  position: 'relative',
                  width: 146,
                  height: 146,
                  borderRadius: 36,
                  padding: 16,
                  overflow: 'hidden',
                  background: 'linear-gradient(145deg, rgba(255,255,255,0.98), rgba(241,245,249,0.92))',
                  border: '2px solid #FFFFFF',
                  boxShadow: `0 28px 65px -16px ${primary}55, 0 0 0 6px ${primary}14`,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <div
                  data-motion="prism-glare"
                  style={{
                    position: 'absolute',
                    top: '-25%',
                    bottom: '-25%',
                    width: '45%',
                    left: '-65%',
                    background:
                      'linear-gradient(110deg, transparent 20%, rgba(255,255,255,0.85) 50%, transparent 80%)',
                    zIndex: 5,
                  }}
                />
                <img
                  src={resolvedLogo}
                  alt="QuizGen AI"
                  onError={() => setLogoFailed(true)}
                  style={{ width: '100%', height: '100%', objectFit: 'contain', borderRadius: 22 }}
                />
              </div>

              <div data-motion="finale-title" style={{ overflow: 'hidden' }}>
                <div
                  style={{
                    fontSize: 96,
                    fontWeight: 900,
                    letterSpacing: '-0.04em',
                    lineHeight: 1.05,
                    color: '#0F172A',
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
              </div>
            </div>

            {/* Clean Slogan + Horizon Beam */}
            <div
              style={{
                width: 1160,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 18,
              }}
            >
              <div
                data-motion="finale-slogan"
                style={{
                  fontSize: 38,
                  fontWeight: 800,
                  color: '#1E293B',
                  textAlign: 'center',
                  letterSpacing: '-0.02em',
                  clipPath: 'inset(0 100% 0 0)',
                }}
              >
                Từ giáo trình scan đến bộ đề chuẩn khảo thí — Chỉ trong 3 phút.
              </div>

              <div style={{ width: '100%', height: 5, backgroundColor: '#E2E8F0', borderRadius: 999, overflow: 'hidden' }}>
                <div
                  data-motion="finale-beam"
                  style={{
                    width: '0%',
                    height: '100%',
                    borderRadius: 999,
                    background: `linear-gradient(90deg, ${primary}, ${secondary}, #10B981)`,
                  }}
                />
              </div>
            </div>

            {/* 3 Clean Metric Pills */}
            <div style={{ display: 'flex', gap: 18 }}>
              {[
                '0 Token Sửa Font',
                '98.5% Minh chứng RAG',
                '8 Mã Đề & OMR',
              ].map((txt) => (
                <div
                  key={txt}
                  data-motion="finale-pill"
                  style={{
                    padding: '13px 26px',
                    borderRadius: 999,
                    background: 'rgba(255,255,255,0.92)',
                    border: `1.5px solid ${primary}35`,
                    boxShadow: '0 14px 32px -12px rgba(15, 23, 42, 0.12)',
                    fontSize: 20,
                    fontWeight: 800,
                    color: '#0F172A',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 10,
                  }}
                >
                  <CheckCircle2 size={20} color="#10B981" />
                  <span>{txt}</span>
                </div>
              ))}
            </div>
          </div>

          {/* ================= SHARED FLOATING CURSOR (HIGH CONTRAST FOR DAYLIGHT) ================= */}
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
                border: '2.5px solid #10B981',
                boxShadow: '0 0 18px rgba(16, 185, 129, 0.55)',
                opacity: 0,
              }}
            />
            <svg width="34" height="34" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 3L19.5 11.2L12.6 13.4L9.8 20.2L4 3Z"
                fill="#0F172A"
                stroke="#FFFFFF"
                strokeWidth="2"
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
