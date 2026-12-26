import React from 'react';
import {
  Brain,
  Check,
  CheckCircle2,
  Clock,
  Database,
  FileText,
  Layers,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from 'lucide-react';

export const SANS_FONT = "'Plus Jakarta Sans', 'Noto Sans', system-ui, sans-serif";
export const MONO_FONT = "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace";

export const SceneBadgeView: React.FC<{
  stepLabel: string;
  title: string;
  accent: string;
}> = ({ stepLabel, title, accent }) => (
  <div
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 12,
      padding: '10px 20px',
      borderRadius: 999,
      backgroundColor: 'rgba(11, 22, 40, 0.88)',
      border: `1px solid ${accent}66`,
      boxShadow: `0 0 28px -6px ${accent}55`,
    }}
  >
    <span
      style={{
        fontFamily: MONO_FONT,
        fontSize: 15,
        fontWeight: 800,
        color: '#050B16',
        backgroundColor: accent,
        padding: '4px 12px',
        borderRadius: 999,
        letterSpacing: '0.04em',
      }}
    >
      {stepLabel}
    </span>
    <span style={{ fontSize: 18, fontWeight: 700, color: '#F8FAFC' }}>{title}</span>
  </div>
);

export const GlassShell: React.FC<{
  children: React.ReactNode;
  glowColor: string;
  dataMotion?: string;
  innerPadding?: number | string;
  style?: React.CSSProperties;
}> = ({ children, glowColor, dataMotion, innerPadding = 32, style }) => (
  <div
    data-motion={dataMotion}
    style={{
      position: 'relative',
      borderRadius: 24,
      padding: 1.5,
      background: `conic-gradient(from var(--qg-rim-deg), ${glowColor}AA, rgba(148,163,184,0.22), #22D3EEAA, rgba(148,163,184,0.18), ${glowColor}AA)`,
      boxShadow: `var(--qg-shadow-x) var(--qg-shadow-y) 60px -14px rgba(0, 0, 0, 0.72), 0 0 34px -10px ${glowColor}55`,
      overflow: 'hidden',
      ...style,
    }}
  >
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        borderRadius: 22.5,
        background:
          'linear-gradient(145deg, rgba(16, 30, 55, 0.92) 0%, rgba(8, 16, 33, 0.95) 100%)',
        padding: innerPadding,
        display: 'flex',
        flexDirection: 'column',
        ...((style?.justifyContent && { justifyContent: style.justifyContent }) || {}),
        ...((style?.gap !== undefined && { gap: style.gap }) || {}),
      }}
    >
      {/* Specular top edge */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: '10%',
          right: '10%',
          height: 1.5,
          background:
            'linear-gradient(90deg, transparent, rgba(255,255,255,0.38), transparent)',
          pointerEvents: 'none',
        }}
      />
      {children}
    </div>
  </div>
);

const PIPELINE_STEPS = [
  '1. Upload PDF/DOCX',
  '2. OCR & Tách trang',
  '3. Chunking ngữ nghĩa',
  '4. Vector ChromaDB',
];

const CHUNKS = [
  { id: '#141', page: 'Trang 18', topic: 'Cung cầu & Điểm cân bằng' },
  { id: '#142', page: 'Trang 42', topic: 'Độ co giãn của cầu theo giá' },
  { id: '#143', page: 'Trang 67', topic: 'Thặng dư tiêu dùng & sản xuất' },
];

const QUESTION_TYPES = [
  { name: 'Trắc nghiệm đơn (A-D)', tag: 'MCQ', active: true },
  { name: 'Nhiều đáp án đúng', tag: 'MULTI', active: true },
  { name: 'Đúng / Sai 4 ý (2025)', tag: 'T/F', active: true },
  { name: 'Bài đọc hiểu / Cloze', tag: 'PASSAGE', active: true },
  { name: 'Điền khuyết / Trả lời ngắn', tag: 'SHORT', active: false },
  { name: 'Ghép đôi nối cột A–B', tag: 'MATCH', active: false },
  { name: 'Tự luận + Thang Rubric', tag: 'ESSAY', active: true },
];

export const BLOOM_LEVELS = [
  { label: 'Nhận biết (Remember)', pct: 25, count: '10 câu', color: '#38BDF8', w: '56%' },
  { label: 'Thông hiểu (Understand)', pct: 35, count: '14 câu', color: '#00B8BD', w: '78%' },
  { label: 'Vận dụng (Apply)', pct: 25, count: '10 câu', color: '#818CF8', w: '56%' },
  { label: 'Phân tích (Analyze)', pct: 15, count: '6 câu', color: '#F59E0B', w: '36%' },
];

export const ActsPart1: React.FC<{ resolvedLogo: string; onLogoError: () => void }> = ({
  resolvedLogo,
  onLogoError,
}) => {
  const r = 92;
  const circ = 2 * Math.PI * r;
  let cum = 0;

  return (
    <>
      {/* ================= ACT 0: HOOK & HERO PROMISE ================= */}
      <div data-motion="act0" style={{ position: 'absolute', inset: 0 }}>
        {/* Phase 1: Pain Statement */}
        <div
          data-motion="act0-pain"
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 24,
          }}
        >
          <div style={{ display: 'flex', gap: 18 }}>
            <GlassShell
              glowColor="#F59E0B"
              innerPadding="18px 28px"
              style={{ borderRadius: 18, padding: 1.5 }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '0 4px' }}>
                <FileText size={28} color="#F59E0B" />
                <span style={{ fontSize: 30, fontWeight: 700, color: '#F8FAFC' }}>
                  300 trang PDF giáo trình
                </span>
              </div>
            </GlassShell>

            <GlassShell
              glowColor="#DA1C2D"
              innerPadding="18px 28px"
              style={{ borderRadius: 18, padding: 1.5 }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '0 4px' }}>
                <Clock size={28} color="#DA1C2D" />
                <span style={{ fontSize: 30, fontWeight: 700, color: '#F8FAFC' }}>
                  4–8 giờ soạn &amp; đảo đề?
                </span>
              </div>
            </GlassShell>
          </div>
          <div
            style={{
              fontFamily: MONO_FONT,
              fontSize: 18,
              color: '#94A3B8',
              letterSpacing: '0.08em',
              textTransform: 'uppercase',
            }}
          >
            Đừng làm thủ công nữa...
          </div>
        </div>

        {/* Phase 2: QuizGen AI Hero Reveal */}
        <div
          data-motion="act0-hero"
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 28,
            textAlign: 'center',
            opacity: 0,
          }}
        >
          <div
            data-motion="act0-logo-wrap"
            style={{
              position: 'relative',
              width: 148,
              height: 148,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <div
              data-motion="act0-ring"
              style={{
                position: 'absolute',
                inset: -14,
                borderRadius: 42,
                border: '2px dashed rgba(34, 211, 238, 0.55)',
              }}
            />
            <div
              style={{
                width: 136,
                height: 136,
                borderRadius: 34,
                padding: 8,
                background: 'linear-gradient(135deg, rgba(0,184,189,0.4), rgba(129,140,248,0.32))',
                boxShadow: '0 0 60px rgba(0, 134, 137, 0.72)',
              }}
            >
              <img
                src={resolvedLogo}
                alt="QuizGen AI"
                onError={onLogoError}
                style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: 26 }}
              />
            </div>
          </div>

          <div data-motion="act0-title" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <span
              style={{
                fontFamily: MONO_FONT,
                fontSize: 20,
                fontWeight: 700,
                letterSpacing: '0.24em',
                color: '#22D3EE',
              }}
            >
              QUIZGEN AI · ACADEMIC EXAM STUDIO
            </span>
            <div
              style={{
                fontSize: 68,
                fontWeight: 800,
                lineHeight: 1.18,
                letterSpacing: '-0.025em',
                color: '#F8FAFC',
              }}
            >
              Từ Giáo Trình{' '}
              <span
                style={{
                  background: 'linear-gradient(90deg, #00B8BD, #22D3EE)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                }}
              >
                PDF
              </span>
              <br />
              đến Đề Thi Chuẩn Khảo Thí
            </div>
          </div>

          <div
            data-motion="act0-pill"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 12,
              padding: '14px 30px',
              borderRadius: 999,
              background: 'linear-gradient(90deg, rgba(0,134,137,0.32), rgba(34,211,238,0.2))',
              border: '1px solid rgba(34, 211, 238, 0.5)',
              boxShadow: '0 0 36px rgba(0, 134, 137, 0.35)',
              fontSize: 22,
              fontWeight: 700,
              color: '#F8FAFC',
            }}
          >
            <Sparkles size={22} color="#22D3EE" />
            <span>Chỉ trong 3 phút · Đối soát trang nguồn RAG · Xuất A4 &amp; OMR</span>
          </div>
        </div>
      </div>

      {/* ================= ACT 1: BƯỚC 1 / 5 UPLOAD & VECTOR RAG ================= */}
      <div
        data-motion="act1"
        style={{
          position: 'absolute',
          inset: 0,
          padding: '68px 88px',
          display: 'flex',
          flexDirection: 'column',
          opacity: 0,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <SceneBadgeView
            stepLabel="BƯỚC 1 / 5"
            title="Kho Giáo Trình & Bóc Tách Vector RAG"
            accent="#00B8BD"
          />
          <div
            style={{
              fontFamily: MONO_FONT,
              fontSize: 16,
              color: '#22D3EE',
              padding: '8px 16px',
              borderRadius: 12,
              border: '1px solid rgba(34, 211, 238, 0.3)',
              backgroundColor: 'rgba(6, 18, 36, 0.72)',
            }}
          >
            ChromaDB · Top-K Grounding
          </div>
        </div>

        <div
          style={{
            flex: 1,
            display: 'grid',
            gridTemplateColumns: '1fr 140px 1.1fr',
            alignItems: 'center',
            marginTop: 28,
          }}
        >
          <GlassShell
            dataMotion="act1-upload-card"
            glowColor="#00B8BD"
            style={{ height: 590, gap: 22 }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              <div
                style={{
                  width: 48,
                  height: 48,
                  borderRadius: 14,
                  backgroundColor: 'rgba(0, 134, 137, 0.25)',
                  border: '1px solid rgba(0, 184, 189, 0.45)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <UploadCloud size={26} color="#22D3EE" />
              </div>
              <div>
                <div style={{ fontSize: 24, fontWeight: 800, color: '#F8FAFC' }}>
                  Tải lên Giáo trình Gốc
                </div>
                <div style={{ fontSize: 15, color: '#94A3B8' }}>
                  Hỗ trợ PDF, DOCX, Thư viện Mở &amp; Thẩm định HOD
                </div>
              </div>
            </div>

            <div
              style={{
                flex: 1,
                borderRadius: 18,
                border: '1.5px dashed rgba(0, 184, 189, 0.45)',
                backgroundColor: 'rgba(5, 11, 22, 0.65)',
                padding: 24,
                position: 'relative',
                overflow: 'hidden',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
              }}
            >
              <div
                data-motion="act1-laser"
                style={{
                  position: 'absolute',
                  left: 0,
                  right: 0,
                  top: 24,
                  height: 4,
                  background: 'linear-gradient(90deg, transparent, #22D3EE, transparent)',
                  boxShadow: '0 0 24px 6px rgba(34, 211, 238, 0.65)',
                  opacity: 0,
                  zIndex: 10,
                }}
              />

              <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                <div
                  style={{
                    width: 56,
                    height: 68,
                    borderRadius: 12,
                    background: 'linear-gradient(135deg, #008689, #0E7490)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <FileText size={30} color="#fff" />
                </div>
                <div>
                  <div style={{ fontSize: 20, fontWeight: 700, color: '#fff' }}>
                    GiaoTrinh_KinhTeViMo_UTH.pdf
                  </div>
                  <div style={{ fontFamily: MONO_FONT, fontSize: 14, color: '#22D3EE', marginTop: 4 }}>
                    248 trang · 14.2 MB · OCR tiếng Việt chuẩn
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {[88, 72, 94, 66, 82].map((w, idx) => (
                  <div
                    key={idx}
                    data-motion={`act1-scanline-${idx}`}
                    style={{
                      height: 11,
                      width: `${w}%`,
                      borderRadius: 6,
                      backgroundColor: 'rgba(148, 163, 184, 0.18)',
                    }}
                  />
                ))}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                {PIPELINE_STEPS.map((label, idx) => (
                  <div
                    key={label}
                    data-motion={`act1-step-${idx}`}
                    style={{
                      padding: '10px 14px',
                      borderRadius: 12,
                      backgroundColor: 'rgba(15, 23, 42, 0.72)',
                      border: '1px solid rgba(148, 163, 184, 0.16)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      fontSize: 14,
                      fontWeight: 600,
                      color: '#E2E8F0',
                    }}
                  >
                    <span>{label}</span>
                    <span data-motion={`act1-check-${idx}`} style={{ opacity: 0, display: 'inline-flex' }}>
                      <CheckCircle2 size={16} color="#10B981" />
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </GlassShell>

          <div />

          {/* Right Vector Embeddings Output */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 4 }}>
              <Database size={24} color="#22D3EE" />
              <span style={{ fontSize: 24, fontWeight: 800, color: '#fff' }}>
                Vector Embeddings đã lập chỉ mục
              </span>
            </div>

            {CHUNKS.map((chunk, idx) => (
              <div
                key={chunk.id}
                data-motion={`act1-chunk-${idx}`}
                style={{
                  padding: '20px 24px',
                  borderRadius: 18,
                  background: 'rgba(13, 25, 46, 0.9)',
                  border: '1px solid rgba(0, 184, 189, 0.38)',
                  boxShadow: '0 16px 36px -12px rgba(0, 0, 0, 0.5)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  opacity: 0,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                  <div
                    style={{
                      padding: '8px 12px',
                      borderRadius: 10,
                      backgroundColor: 'rgba(34, 211, 238, 0.15)',
                      color: '#22D3EE',
                      fontFamily: MONO_FONT,
                      fontSize: 15,
                      fontWeight: 700,
                    }}
                  >
                    {chunk.id}
                  </div>
                  <div>
                    <div style={{ fontSize: 19, fontWeight: 700, color: '#fff' }}>{chunk.topic}</div>
                    <div style={{ fontSize: 14, color: '#94A3B8', marginTop: 2 }}>
                      Lưu giữ nguyên số trang nguồn · Sẵn sàng truy hồi RAG
                    </div>
                  </div>
                </div>
                <span
                  style={{
                    fontFamily: MONO_FONT,
                    fontSize: 14,
                    fontWeight: 700,
                    color: '#A7F3D0',
                    backgroundColor: 'rgba(16, 185, 129, 0.16)',
                    padding: '6px 12px',
                    borderRadius: 8,
                  }}
                >
                  {chunk.page}
                </span>
              </div>
            ))}

            <div
              data-motion="act1-hod"
              style={{
                marginTop: 8,
                padding: '16px 22px',
                borderRadius: 16,
                background: 'linear-gradient(90deg, rgba(129,140,248,0.22), rgba(0,134,137,0.22))',
                border: '1px solid rgba(129, 140, 248, 0.45)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                opacity: 0,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <ShieldCheck size={24} color="#818CF8" />
                <span style={{ fontSize: 17, fontWeight: 700, color: '#fff' }}>
                  Thẩm định Trưởng Bộ Môn (HOD) &amp; Chống trùng lặp thông minh
                </span>
              </div>
              <Layers size={20} color="#22D3EE" />
            </div>
          </div>
        </div>
      </div>

      {/* ================= ACT 2: BƯỚC 2 / 5 MA TRẬN BLOOM & 7 DẠNG ĐỀ ================= */}
      <div
        data-motion="act2"
        style={{
          position: 'absolute',
          inset: 0,
          padding: '68px 88px',
          display: 'flex',
          flexDirection: 'column',
          opacity: 0,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <SceneBadgeView
            stepLabel="BƯỚC 2 / 5"
            title="Ma Trận Đề Thi Đa Phần & 4 Cấp Độ Bloom"
            accent="#818CF8"
          />
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              fontFamily: MONO_FONT,
              fontSize: 16,
              color: '#E0E7FF',
              padding: '8px 18px',
              borderRadius: 12,
              backgroundColor: 'rgba(129, 140, 248, 0.16)',
              border: '1px solid rgba(129, 140, 248, 0.4)',
            }}
          >
            <Sparkles size={18} color="#22D3EE" />
            <span>Gemini AI · Chuẩn Bộ GD 2025 &amp; ĐH</span>
          </div>
        </div>

        <div
          style={{
            flex: 1,
            display: 'grid',
            gridTemplateColumns: '0.95fr 1.15fr',
            gap: 36,
            marginTop: 32,
          }}
        >
          <GlassShell dataMotion="act2-left" glowColor="#818CF8" style={{ gap: 16 }}>
            <div>
              <div style={{ fontSize: 24, fontWeight: 800, color: '#fff' }}>
                7 Dạng Câu Hỏi Học Thuật
              </div>
              <div style={{ fontSize: 15, color: '#94A3B8', marginTop: 4 }}>
                Lắp ghép linh hoạt vào Exam Blueprint nhiều phần
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 11, marginTop: 4 }}>
              {QUESTION_TYPES.map((q, idx) => (
                <div
                  key={q.tag}
                  data-motion={`act2-qtype-${idx}`}
                  style={{
                    padding: '12px 18px',
                    borderRadius: 14,
                    backgroundColor: q.active ? 'rgba(0, 184, 189, 0.15)' : 'rgba(15, 23, 42, 0.65)',
                    border: `1px solid ${q.active ? '#00B8BD' : 'rgba(148,163,184,0.16)'}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div
                      style={{
                        width: 24,
                        height: 24,
                        borderRadius: 7,
                        backgroundColor: q.active ? '#00B8BD' : 'transparent',
                        border: `1.5px solid ${q.active ? '#00B8BD' : '#94A3B8'}`,
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      {q.active && <Check size={15} color="#050B16" strokeWidth={3} />}
                    </div>
                    <span
                      style={{
                        fontSize: 17,
                        fontWeight: q.active ? 700 : 500,
                        color: q.active ? '#fff' : '#94A3B8',
                      }}
                    >
                      {q.name}
                    </span>
                  </div>
                  <span
                    style={{
                      fontFamily: MONO_FONT,
                      fontSize: 12,
                      fontWeight: 700,
                      color: q.active ? '#22D3EE' : '#94A3B8',
                      padding: '4px 10px',
                      borderRadius: 8,
                      backgroundColor: 'rgba(5, 11, 22, 0.6)',
                    }}
                  >
                    {q.tag}
                  </span>
                </div>
              ))}
            </div>
          </GlassShell>

          <GlassShell
            dataMotion="act2-right"
            glowColor="#22D3EE"
            style={{ justifyContent: 'space-between' }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <Brain size={26} color="#22D3EE" />
                  <span style={{ fontSize: 24, fontWeight: 800, color: '#fff' }}>
                    Cân Bằng Thang Tư Duy Bloom
                  </span>
                </div>
                <div style={{ fontSize: 15, color: '#94A3B8', marginTop: 4 }}>
                  Tự động kiểm chuẩn sư phạm &amp; cảnh báo lệch phân bố
                </div>
              </div>
              <div
                style={{
                  padding: '10px 18px',
                  borderRadius: 14,
                  backgroundColor: 'rgba(16, 185, 129, 0.16)',
                  border: '1px solid rgba(16, 185, 129, 0.4)',
                  fontFamily: MONO_FONT,
                  fontSize: 16,
                  fontWeight: 700,
                  color: '#A7F3D0',
                }}
              >
                40 câu · 100%
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
              {BLOOM_LEVELS.map((b, idx) => (
                <div key={b.label} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 17 }}>
                    <span style={{ fontWeight: 700, color: '#F1F5F9' }}>{b.label}</span>
                    <span style={{ fontFamily: MONO_FONT, fontWeight: 700, color: b.color }}>
                      {b.pct}% ({b.count})
                    </span>
                  </div>
                  <div
                    style={{
                      height: 14,
                      borderRadius: 999,
                      backgroundColor: 'rgba(15, 23, 42, 0.85)',
                      overflow: 'hidden',
                      border: '1px solid rgba(148,163,184,0.12)',
                    }}
                  >
                    <div
                      data-motion={`act2-bar-${idx}`}
                      style={{
                        height: '100%',
                        width: b.w,
                        transformOrigin: 'left center',
                        borderRadius: 999,
                        background: `linear-gradient(90deg, ${b.color}AA, ${b.color})`,
                        boxShadow: `0 0 18px ${b.color}66`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 32,
                padding: '18px 24px',
                borderRadius: 20,
                backgroundColor: 'rgba(5, 11, 22, 0.65)',
                border: '1px solid rgba(148,163,184,0.14)',
              }}
            >
              <svg width="200" height="200" viewBox="0 0 220 220">
                <circle
                  cx="110"
                  cy="110"
                  r={r}
                  fill="none"
                  stroke="rgba(148,163,184,0.12)"
                  strokeWidth="22"
                />
                {BLOOM_LEVELS.map((b, idx) => {
                  const len = (b.pct / 100) * circ;
                  const offset = -(cum / 100) * circ;
                  cum += b.pct;
                  return (
                    <circle
                      key={b.label}
                      data-motion={`act2-donut-${idx}`}
                      cx="110"
                      cy="110"
                      r={r}
                      fill="none"
                      stroke={b.color}
                      strokeWidth="22"
                      strokeDasharray={`0 ${circ}`}
                      data-target-len={len.toFixed(1)}
                      data-circ={circ.toFixed(1)}
                      strokeDashoffset={offset}
                      transform="rotate(-90 110 110)"
                    />
                  );
                })}
                <text
                  x="110"
                  y="104"
                  textAnchor="middle"
                  fill="#FFFFFF"
                  fontSize="28"
                  fontWeight="800"
                  fontFamily={MONO_FONT}
                >
                  BLOOM
                </text>
                <text
                  x="110"
                  y="130"
                  textAnchor="middle"
                  fill="#22D3EE"
                  fontSize="14"
                  fontWeight="700"
                  fontFamily={MONO_FONT}
                >
                  BALANCED ✓
                </text>
              </svg>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ fontSize: 20, fontWeight: 800, color: '#fff' }}>
                  Đạt chuẩn cấu trúc đề Đại học
                </div>
                <div style={{ fontSize: 15, color: '#94A3B8', lineHeight: 1.55 }}>
                  Tự động phân bổ câu hỏi theo từng chương, kèm Prompt hướng dẫn chi tiết cho từng phần thi.
                </div>
              </div>
            </div>
          </GlassShell>
        </div>
      </div>
    </>
  );
};
