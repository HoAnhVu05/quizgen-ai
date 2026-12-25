import React from 'react';
import {
  ArrowUp,
  Atom,
  BookOpen,
  Bot,
  CheckCircle2,
  Compass,
  Cpu,
  Download,
  FileSpreadsheet,
  FileText,
  Headphones,
  MessageSquare,
  Printer,
  Scissors,
  ShieldCheck,
  Shuffle,
  Sparkles,
  Users,
} from 'lucide-react';
import { GlassShell, MONO_FONT, SceneBadgeView } from './ActsPart1';

const STUDIO_TOOLS = [
  { icon: Scissors, label: 'PDF Snipper Cắt Ảnh Gốc', color: '#22D3EE' },
  { icon: Compass, label: 'GeoGebra & Desmos Đồ Thị', color: '#818CF8' },
  { icon: Atom, label: 'MolView Phân Tử Hóa Học', color: '#10B981' },
  { icon: Cpu, label: 'Draw.io & Mạch Điện Tử', color: '#F59E0B' },
];

const OMR_ROWS = [
  { q: '01', ans: 0 },
  { q: '02', ans: 2 },
  { q: '03', ans: 1 },
  { q: '04', ans: 3 },
  { q: '05', ans: 1 },
  { q: '06', ans: 0 },
];

export const ActsPart2: React.FC<{ resolvedLogo: string; onLogoError: () => void }> = ({
  resolvedLogo,
  onLogoError,
}) => (
  <>
    {/* ================= ACT 3: BƯỚC 3 / 5 ĐỐI SOÁT 2 CHIỀU & STUDIO VẼ HÌNH ================= */}
    <div
      data-motion="act3"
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
          stepLabel="BƯỚC 3 / 5"
          title="Đối Soát Minh Chứng RAG 2 Chiều & Studio Vẽ Hình"
          accent="#F59E0B"
        />
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '8px 18px',
            borderRadius: 12,
            backgroundColor: 'rgba(16, 185, 129, 0.14)',
            border: '1px solid rgba(16, 185, 129, 0.4)',
            color: '#A7F3D0',
            fontSize: 16,
            fontWeight: 700,
          }}
        >
          <ShieldCheck size={19} color="#10B981" />
          <span>100% Bám Sát Giáo Trình · Chống AI Bịa Đặt</span>
        </div>
      </div>

      <div
        style={{
          flex: 1,
          display: 'grid',
          gridTemplateColumns: '1.1fr 1fr',
          gap: 34,
          marginTop: 28,
        }}
      >
        <GlassShell
          dataMotion="act3-left"
          glowColor="#F59E0B"
          style={{ justifyContent: 'space-between' }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span
                style={{
                  fontFamily: MONO_FONT,
                  fontSize: 14,
                  fontWeight: 700,
                  padding: '5px 12px',
                  borderRadius: 8,
                  backgroundColor: 'rgba(245, 158, 11, 0.2)',
                  color: '#FCD34D',
                }}
              >
                CÂU 12 · VẬN DỤNG
              </span>
              <span style={{ fontSize: 14, color: '#22D3EE', fontWeight: 600 }}>
                Nguồn: Chương 2 · Trang 42
              </span>
            </div>

            <div
              data-motion="act3-approve-badge"
              style={{
                padding: '6px 14px',
                borderRadius: 999,
                backgroundColor: 'rgba(245, 158, 11, 0.16)',
                border: '1px solid #F59E0B',
                color: '#FDE68A',
                fontSize: 14,
                fontWeight: 700,
              }}
            >
              Chờ đối soát
            </div>
          </div>

          <div style={{ marginTop: 12 }}>
            <div style={{ fontSize: 21, fontWeight: 700, color: '#fff', lineHeight: 1.5 }}>
              Khi giá hàng hóa X tăng 10% làm lượng cầu giảm 15%, hệ số co giãn của cầu theo giá{' '}
              <span
                style={{
                  fontFamily: MONO_FONT,
                  padding: '2px 10px',
                  borderRadius: 8,
                  backgroundColor: 'rgba(34, 211, 238, 0.15)',
                  color: '#22D3EE',
                }}
              >
                E_d = Δ%Q / Δ%P
              </span>{' '}
              bằng bao nhiêu?
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginTop: 22 }}>
              {[
                { key: 'A', text: '-1.5 (Cầu co giãn)', correct: true },
                { key: 'B', text: '-0.67 (Kém co giãn)', correct: false },
                { key: 'C', text: '-1.0 (Co giãn đơn vị)', correct: false },
                { key: 'D', text: '1.5 (Cầu tăng theo giá)', correct: false },
              ].map((opt) => (
                <div
                  key={opt.key}
                  style={{
                    padding: '14px 16px',
                    borderRadius: 14,
                    backgroundColor: opt.correct
                      ? 'rgba(16, 185, 129, 0.16)'
                      : 'rgba(15, 23, 42, 0.72)',
                    border: `1px solid ${opt.correct ? '#10B981' : 'rgba(148,163,184,0.16)'}`,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 10,
                    fontSize: 16,
                    fontWeight: opt.correct ? 700 : 500,
                    color: opt.correct ? '#ECFDF5' : '#CBD5E1',
                  }}
                >
                  <span
                    style={{
                      fontFamily: MONO_FONT,
                      width: 26,
                      height: 26,
                      borderRadius: 7,
                      backgroundColor: opt.correct ? '#10B981' : 'rgba(148,163,184,0.18)',
                      color: opt.correct ? '#050B16' : '#fff',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontSize: 14,
                      fontWeight: 800,
                    }}
                  >
                    {opt.key}
                  </span>
                  <span>{opt.text}</span>
                </div>
              ))}
            </div>
          </div>

          <div
            style={{
              marginTop: 14,
              paddingTop: 14,
              borderTop: '1px solid rgba(148,163,184,0.14)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
            }}
          >
            <div style={{ fontFamily: MONO_FONT, fontSize: 14, color: '#94A3B8' }}>
              Phím tắt: [A] Duyệt · [E] Sửa · [R] Từ chối
            </div>
            <div
              data-motion="act3-approve-btn"
              style={{
                padding: '10px 20px',
                borderRadius: 12,
                background: 'linear-gradient(90deg, #008689, #10B981)',
                color: '#fff',
                fontSize: 16,
                fontWeight: 800,
                display: 'flex',
                alignItems: 'center',
                gap: 8,
              }}
            >
              <CheckCircle2 size={18} />
              <span>Duyệt câu hỏi</span>
            </div>
          </div>
        </GlassShell>

        <GlassShell dataMotion="act3-right" glowColor="#22D3EE" style={{ gap: 18 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <BookOpen size={24} color="#22D3EE" />
              <span style={{ fontSize: 22, fontWeight: 800, color: '#fff' }}>
                Minh Chứng Sách Gốc (RAG)
              </span>
            </div>
            <span
              style={{
                fontFamily: MONO_FONT,
                fontSize: 14,
                fontWeight: 700,
                color: '#22D3EE',
                padding: '5px 12px',
                borderRadius: 8,
                backgroundColor: 'rgba(34, 211, 238, 0.14)',
              }}
            >
              Trang 42 / 248
            </span>
          </div>

          <div
            style={{
              flex: 1,
              borderRadius: 18,
              padding: 24,
              backgroundColor: 'rgba(5, 11, 22, 0.72)',
              border: '1px solid rgba(148,163,184,0.16)',
              display: 'flex',
              flexDirection: 'column',
              gap: 14,
            }}
          >
            <div style={{ fontSize: 14, color: '#94A3B8', lineHeight: 1.6 }}>
              2.3. Độ co giãn của cầu theo giá phản ánh mức độ nhạy cảm của người tiêu dùng trước biến động giá cả thị trường.
            </div>
            <div
              data-motion="act3-proof-box"
              style={{
                padding: '16px 18px',
                borderRadius: 14,
                background: 'linear-gradient(90deg, rgba(245, 158, 11, 0.12), rgba(0, 184, 189, 0.1))',
                borderLeft: '4px solid #F59E0B',
                fontSize: 17,
                fontWeight: 600,
                color: '#FEF3C7',
                lineHeight: 1.6,
              }}
            >
              “Độ co giãn của cầu theo giá được xác định bằng tỷ lệ phần trăm thay đổi lượng cầu chia cho phần trăm thay đổi giá: E_d = Δ%Q / Δ%P. Khi |E_d| &gt; 1, cầu được xem là co giãn.”
            </div>
            <div style={{ fontSize: 14, color: '#94A3B8', lineHeight: 1.6 }}>
              Ví dụ minh họa 2.4: Giá tăng 10% khiến lượng cầu giảm 15% ⇒ E_d = -15% / 10% = -1.5.
            </div>
            <div
              style={{
                marginTop: 'auto',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '10px 14px',
                borderRadius: 12,
                backgroundColor: 'rgba(0, 134, 137, 0.16)',
                border: '1px solid rgba(0, 184, 189, 0.3)',
                fontSize: 14,
                fontWeight: 700,
                color: '#22D3EE',
              }}
            >
              <span>Độ khớp Vector Cosine: 98.4%</span>
              <span>Chính xác theo giáo trình ✓</span>
            </div>
          </div>
        </GlassShell>
      </div>

      <div
        style={{
          marginTop: 22,
          display: 'grid',
          gridTemplateColumns: 'repeat(4, 1fr)',
          gap: 16,
        }}
      >
        {STUDIO_TOOLS.map((tool, idx) => {
          const Icon = tool.icon;
          return (
            <div
              key={tool.label}
              data-motion={`act3-tool-${idx}`}
              style={{
                padding: '14px 18px',
                borderRadius: 16,
                backgroundColor: 'rgba(11, 22, 40, 0.9)',
                border: `1px solid ${tool.color}44`,
                display: 'flex',
                alignItems: 'center',
                gap: 12,
                fontSize: 15,
                fontWeight: 700,
                color: '#F8FAFC',
                opacity: 0,
              }}
            >
              <Icon size={20} color={tool.color} />
              <span>{tool.label}</span>
            </div>
          );
        })}
      </div>
    </div>

    {/* ================= ACT 4: BƯỚC 4 / 5 ISOMETRIC 8 MÃ ĐỀ & OMR ================= */}
    <div
      data-motion="act4"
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
          stepLabel="BƯỚC 4 / 5"
          title="Đảo 8 Mã Đề Fisher-Yates & Xuất A4 · OMR · QTI 2.1"
          accent="#22D3EE"
        />
        <div
          style={{
            fontFamily: MONO_FONT,
            fontSize: 16,
            color: '#22D3EE',
            padding: '8px 18px',
            borderRadius: 12,
            backgroundColor: 'rgba(34, 211, 238, 0.14)',
            border: '1px solid rgba(34, 211, 238, 0.3)',
          }}
        >
          Word · PDF A4 + OMR · QTI 2.1 (Canvas/Moodle)
        </div>
      </div>

      <div
        style={{
          flex: 1,
          display: 'grid',
          gridTemplateColumns: '1.25fr 0.9fr',
          gap: 38,
          marginTop: 28,
          alignItems: 'center',
        }}
      >
        {/* Left: 3D Isometric Exploded Exam Stack */}
        <div
          style={{
            position: 'relative',
            height: 620,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            perspective: 1400,
          }}
        >
          {/* Layer 3 (Bottom): Formats */}
          <div
            data-motion="act4-iso-bottom"
            style={{
              position: 'absolute',
              width: 520,
              height: 290,
              borderRadius: 24,
              background: 'linear-gradient(135deg, rgba(15, 23, 42, 0.96), rgba(30, 41, 59, 0.92))',
              border: '1.5px solid rgba(129, 140, 248, 0.55)',
              boxShadow: '0 30px 70px rgba(0,0,0,0.65)',
              padding: 26,
              transform: 'translateY(14px) rotateX(48deg) rotateZ(-22deg)',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'flex-end',
            }}
          >
            <div style={{ display: 'flex', gap: 12 }}>
              {[
                { label: 'Word .DOCX', color: '#38BDF8' },
                { label: 'PDF A4 + OMR', color: '#10B981' },
                { label: 'QTI 2.1 XML', color: '#F59E0B' },
              ].map((fmt) => (
                <div
                  key={fmt.label}
                  style={{
                    flex: 1,
                    padding: '12px 10px',
                    borderRadius: 12,
                    backgroundColor: `${fmt.color}22`,
                    border: `1px solid ${fmt.color}88`,
                    color: '#fff',
                    fontFamily: MONO_FONT,
                    fontSize: 15,
                    fontWeight: 700,
                    textAlign: 'center',
                  }}
                >
                  {fmt.label}
                </div>
              ))}
            </div>
          </div>

          {/* Layer 2 (Middle): Dynamic OMR Answer Sheet */}
          <div
            data-motion="act4-iso-mid"
            style={{
              position: 'absolute',
              width: 520,
              height: 290,
              borderRadius: 24,
              background: 'linear-gradient(135deg, rgba(248, 250, 252, 0.98), rgba(226, 232, 240, 0.95))',
              border: '2px solid #00B8BD',
              boxShadow: '0 30px 70px rgba(0,0,0,0.55)',
              padding: 24,
              transform: 'rotateX(48deg) rotateZ(-22deg)',
              display: 'flex',
              flexDirection: 'column',
              gap: 12,
              color: '#0F172A',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: 18, fontWeight: 800, color: '#006D70' }}>
                PHIẾU TRẢ LỜI TRẮC NGHIỆM OMR
              </span>
              <span
                style={{
                  fontFamily: MONO_FONT,
                  fontSize: 13,
                  fontWeight: 700,
                  padding: '4px 10px',
                  borderRadius: 8,
                  backgroundColor: '#CCFBF1',
                  color: '#0F766E',
                }}
              >
                MÃ ĐỀ: 104
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px 24px', marginTop: 4 }}>
              {OMR_ROWS.map((row, rIdx) => (
                <div key={row.q} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <span style={{ fontFamily: MONO_FONT, fontSize: 14, fontWeight: 700, width: 24 }}>
                    {row.q}
                  </span>
                  {['A', 'B', 'C', 'D'].map((letter, cIdx) => {
                    const isKey = row.ans === cIdx;
                    return (
                      <div
                        key={letter}
                        data-motion={isKey ? `act4-omr-fill-${rIdx}` : undefined}
                        style={{
                          width: 24,
                          height: 24,
                          borderRadius: '50%',
                          border: '1.5px solid #94A3B8',
                          color: '#475569',
                          fontSize: 11,
                          fontWeight: 800,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                        }}
                      >
                        {letter}
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>

          {/* Layer 1 (Top): 8 Shuffled Exam Codes */}
          <div
            data-motion="act4-iso-top"
            style={{
              position: 'absolute',
              width: 520,
              height: 245,
              borderRadius: 24,
              background: 'linear-gradient(135deg, #0D192E 0%, #0B3A42 100%)',
              border: '2px solid #22D3EE',
              boxShadow: '0 30px 70px rgba(0,0,0,0.72), 0 0 40px rgba(0, 134, 137, 0.35)',
              padding: 26,
              transform: 'translateY(-14px) rotateX(48deg) rotateZ(-22deg)',
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <Shuffle size={22} color="#22D3EE" />
              <span style={{ fontSize: 20, fontWeight: 800, color: '#fff' }}>
                Đảo 8 Mã Đề Chuẩn Fisher-Yates
              </span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 10 }}>
              {['101', '102', '103', '104', '105', '106', '107', '108'].map((code, idx) => (
                <div
                  key={code}
                  style={{
                    padding: '10px 8px',
                    borderRadius: 12,
                    backgroundColor: idx === 3 ? 'rgba(34, 211, 238, 0.25)' : 'rgba(15, 23, 42, 0.72)',
                    border: `1px solid ${idx === 3 ? '#22D3EE' : 'rgba(148,163,184,0.22)'}`,
                    fontFamily: MONO_FONT,
                    fontSize: 16,
                    fontWeight: 700,
                    color: '#fff',
                    textAlign: 'center',
                  }}
                >
                  Đề {code}
                </div>
              ))}
            </div>
          </div>

          {[
            { text: '8 Mã đề đảo tự động', top: 62, color: '#22D3EE' },
            { text: 'Phiếu tô OMR & Đáp án', top: 295, color: '#00B8BD' },
            { text: 'Đóng gói Word · PDF · QTI', top: 530, color: '#818CF8' },
          ].map((label, idx) => (
            <div
              key={label.text}
              data-motion={`act4-callout-${idx}`}
              style={{
                position: 'absolute',
                right: -12,
                top: label.top,
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                opacity: 0,
              }}
            >
              <div style={{ width: 42, height: 2, backgroundColor: label.color }} />
              <span
                style={{
                  fontSize: 15,
                  fontWeight: 700,
                  color: '#fff',
                  padding: '6px 14px',
                  borderRadius: 10,
                  backgroundColor: 'rgba(11, 22, 40, 0.9)',
                  border: `1px solid ${label.color}66`,
                }}
              >
                {label.text}
              </span>
            </div>
          ))}
        </div>

        <GlassShell dataMotion="act4-export-card" glowColor="#00B8BD" style={{ gap: 22 }}>
          <div>
            <div style={{ fontSize: 25, fontWeight: 800, color: '#fff' }}>
              Đóng Gói &amp; Xuất Bản 1-Click
            </div>
            <div style={{ fontSize: 15, color: '#94A3B8', marginTop: 4 }}>
              Sẵn sàng in ấn phòng thi hoặc nhập thẳng lên Canvas / Moodle
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {[
              { icon: Printer, text: 'Khổ A4 chuẩn Quốc gia + Kèm phiếu tô OMR' },
              { icon: FileText, text: 'File Word (.docx) giữ nguyên công thức Toán' },
              { icon: FileSpreadsheet, text: 'Bảng đáp án Excel/PDF cho cả 8 mã đề' },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.text}
                  style={{
                    padding: '14px 16px',
                    borderRadius: 14,
                    backgroundColor: 'rgba(5, 11, 22, 0.65)',
                    border: '1px solid rgba(148,163,184,0.16)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                    fontSize: 16,
                    fontWeight: 600,
                    color: '#E2E8F0',
                  }}
                >
                  <Icon size={20} color="#22D3EE" />
                  <span>{item.text}</span>
                </div>
              );
            })}
          </div>

          <div
            data-motion="act4-export-btn"
            style={{
              marginTop: 8,
              padding: '18px 24px',
              borderRadius: 16,
              background: 'linear-gradient(90deg, #008689, #22D3EE)',
              color: '#fff',
              fontSize: 20,
              fontWeight: 800,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 12,
              boxShadow: '0 12px 32px rgba(0, 134, 137, 0.45)',
            }}
          >
            <Download size={22} />
            <span data-motion="act4-export-label">Xuất Bộ Đề Thi Ngay</span>
          </div>
        </GlassShell>
      </div>
    </div>

    {/* ================= ACT 5: BƯỚC 5 / 5 QUANTA AI & Q-GROUP + OUTRO ================= */}
    <div
      data-motion="act5"
      style={{
        position: 'absolute',
        inset: 0,
        padding: '68px 88px',
        display: 'flex',
        flexDirection: 'column',
        opacity: 0,
      }}
    >
      <div data-motion="act5-workspace" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <SceneBadgeView
            stepLabel="BƯỚC 5 / 5"
            title="Trợ Lý Quanta AI Copilot & Cộng Tác Q-Group Huddle"
            accent="#00B8BD"
          />
          <div
            style={{
              fontFamily: MONO_FONT,
              fontSize: 16,
              color: '#22D3EE',
              padding: '8px 18px',
              borderRadius: 12,
              backgroundColor: 'rgba(0, 184, 189, 0.14)',
              border: '1px solid rgba(0, 184, 189, 0.35)',
            }}
          >
            118 Vùng · 1.590+ Phần Tử UI Định Danh
          </div>
        </div>

        <div
          style={{
            marginTop: 52,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 32,
          }}
        >
          <GlassShell
            dataMotion="act5-prompt"
            glowColor="#22D3EE"
            innerPadding="22px 26px"
            style={{ width: 1180, borderRadius: 24 }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 18 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 16, flex: 1 }}>
                <div
                  style={{
                    width: 50,
                    height: 50,
                    borderRadius: 16,
                    background: 'linear-gradient(135deg, #008689, #818CF8)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  <Bot size={28} color="#fff" />
                </div>
                <div style={{ fontSize: 24, fontWeight: 600, color: '#fff' }}>
                  <span data-motion="act5-typed" />
                  <span
                    data-motion="act5-caret"
                    style={{
                      display: 'inline-block',
                      width: 3,
                      height: 26,
                      backgroundColor: '#22D3EE',
                      marginLeft: 4,
                      verticalAlign: 'middle',
                    }}
                  />
                </div>
              </div>

              <div
                data-motion="act5-send"
                style={{
                  width: 52,
                  height: 52,
                  borderRadius: 16,
                  background: 'linear-gradient(135deg, #00B8BD, #22D3EE)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  boxShadow: '0 0 28px rgba(34, 211, 238, 0.45)',
                }}
              >
                <ArrowUp size={26} color="#050B16" strokeWidth={2.5} />
              </div>
            </div>
          </GlassShell>

          <div style={{ width: 1180, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 28 }}>
            <GlassShell dataMotion="act5-quanta-card" glowColor="#00B8BD" style={{ gap: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <Sparkles size={24} color="#22D3EE" />
                <span style={{ fontSize: 21, fontWeight: 800, color: '#fff' }}>
                  Bàn Tay Ảo Quanta Tự Thao Tác
                </span>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {[
                  '1. Mở Bước 2 → Chọn Chương 3 (20 câu)',
                  '2. Điền ma trận Bloom & kích hoạt AI sinh đề',
                  '3. Đính kèm bộ đề vào kênh Q-Group Bộ môn',
                ].map((step, i) => (
                  <div
                    key={step}
                    data-motion={`act5-qstep-${i}`}
                    style={{
                      padding: '12px 16px',
                      borderRadius: 12,
                      backgroundColor: 'rgba(15, 23, 42, 0.65)',
                      border: '1px solid rgba(148,163,184,0.16)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      fontSize: 16,
                      fontWeight: 600,
                      color: '#CBD5E1',
                    }}
                  >
                    <span>{step}</span>
                    <span data-motion={`act5-qcheck-${i}`} style={{ opacity: 0, display: 'inline-flex' }}>
                      <CheckCircle2 size={18} color="#10B981" />
                    </span>
                  </div>
                ))}
              </div>
            </GlassShell>

            <GlassShell dataMotion="act5-qgroup-card" glowColor="#818CF8" style={{ gap: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <Users size={24} color="#818CF8" />
                  <span style={{ fontSize: 21, fontWeight: 800, color: '#fff' }}>
                    Q-Group Huddle &amp; Diễn Đàn
                  </span>
                </div>
                <span
                  style={{
                    fontFamily: MONO_FONT,
                    fontSize: 13,
                    fontWeight: 700,
                    color: '#A7F3D0',
                    backgroundColor: 'rgba(16, 185, 129, 0.18)',
                    padding: '4px 10px',
                    borderRadius: 999,
                  }}
                >
                  ● LiveKit Audio
                </span>
              </div>

              <div
                style={{
                  padding: '16px 18px',
                  borderRadius: 16,
                  backgroundColor: 'rgba(5, 11, 22, 0.7)',
                  border: '1px solid rgba(129, 140, 248, 0.32)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                  <Headphones size={22} color="#22D3EE" />
                  <div>
                    <div style={{ fontSize: 16, fontWeight: 700, color: '#fff' }}>
                      Họp Bộ môn Kinh tế Vi mô (4 GV)
                    </div>
                    <div style={{ fontSize: 13, color: '#94A3B8' }}>
                      Chia sẻ giáo trình &amp; Tóm tắt hội thoại AI
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 4, height: 28 }}>
                  {[0, 1, 2, 3, 4].map((bar) => (
                    <div
                      key={bar}
                      data-motion={`act5-wave-${bar}`}
                      style={{
                        width: 4,
                        height: 18,
                        borderRadius: 4,
                        backgroundColor: '#22D3EE',
                      }}
                    />
                  ))}
                </div>
              </div>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  padding: '12px 16px',
                  borderRadius: 12,
                  backgroundColor: 'rgba(129, 140, 248, 0.14)',
                  fontSize: 15,
                  fontWeight: 600,
                  color: '#E0E7FF',
                }}
              >
                <MessageSquare size={18} color="#818CF8" />
                <span>Diễn đàn Học thuật · Chia sẻ học liệu &amp; Đề thi mẫu</span>
              </div>
            </GlassShell>
          </div>
        </div>
      </div>

      {/* Final Brand Lockup Overlay */}
      <div
        data-motion="act5-outro"
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 20,
          opacity: 0,
          zIndex: 20,
        }}
      >
        <div
          style={{
            width: 124,
            height: 124,
            borderRadius: 30,
            padding: 7,
            background: 'linear-gradient(135deg, rgba(0,184,189,0.45), rgba(129,140,248,0.35))',
            boxShadow: '0 0 56px rgba(0, 134, 137, 0.65)',
          }}
        >
          <img
            src={resolvedLogo}
            alt="QuizGen AI"
            onError={onLogoError}
            style={{ width: '100%', height: '100%', borderRadius: 24, objectFit: 'cover' }}
          />
        </div>
        <div style={{ fontSize: 52, fontWeight: 800, color: '#fff', letterSpacing: '-0.02em' }}>
          QuizGen AI
        </div>
        <div
          style={{
            fontFamily: MONO_FONT,
            fontSize: 18,
            color: '#22D3EE',
            padding: '10px 26px',
            borderRadius: 999,
            border: '1px solid rgba(34, 211, 238, 0.45)',
            backgroundColor: 'rgba(11, 22, 40, 0.88)',
          }}
        >
          Đăng nhập để bắt đầu · quizgenai.hoanhvu.id.vn →
        </div>
      </div>
    </div>
  </>
);
