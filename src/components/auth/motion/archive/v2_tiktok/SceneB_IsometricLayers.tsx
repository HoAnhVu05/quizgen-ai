import React from 'react';
import {
  MONO_FONT,
  MOTION_FPS,
  SANS_FONT,
  interpolate,
  spring,
} from './motionEngine';
import { EditorialCaption, SpotlightBackdrop } from './MotionFx';

export interface SceneBProps {
  frame: number;
  accentColor: string;
  secondaryColor: string;
}

const LAYERS = [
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
    id: 'pdf',
    calloutTitle: 'Giáo trình PDF Gốc',
    calloutSub: 'OCR 0 Token · ChromaDB Vector',
    accent: '#E2E8F0',
    yOffset: 195,
    calloutTop: 665,
    bg: 'linear-gradient(135deg, #F8FAFC 0%, #E2E8F0 100%)',
    border: 'rgba(255, 255, 255, 0.9)',
  },
] as const;

/**
 * 4-layer 3D Isometric Exploded Exam Stack with animated camera orbit,
 * subtle PDF scanner sheen, and editorial callout leader lines.
 */
export const SceneB_IsometricLayers: React.FC<SceneBProps> = ({
  frame,
  accentColor,
}) => {
  const explodeBase = spring({
    frame: Math.max(0, frame - 14),
    fps: MOTION_FPS,
    config: { damping: 15, stiffness: 95, mass: 1.05 },
  });

  // Gentle 3D camera orbit so the stack feels genuinely volumetric
  const orbitZ = interpolate(frame, [0, 300], [-30, -22], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const orbitX = interpolate(frame, [0, 300], [56, 51], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const scanX = ((frame * 2.2) % 240) - 80;

  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: SANS_FONT }}>
      <SpotlightBackdrop
        frame={frame}
        baseColor="#0B0705"
        primaryGlow="#EA580C"
        secondaryGlow={accentColor || '#008689'}
        glowX={44}
        glowY={50}
      />

      {/* 3D Isometric Stack Area (Left-Center) */}
      <div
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
        }}
      >
        {/* Bottom-to-top painter's order */}
        {[...LAYERS].reverse().map((layer, revIdx) => {
          const idx = LAYERS.length - 1 - revIdx;
          const layerExplode = spring({
            frame: Math.max(0, frame - (10 + revIdx * 5)),
            fps: MOTION_FPS,
            config: { damping: 15, stiffness: 98, mass: 1.02 },
          });
          const yPos = interpolate(layerExplode, [0, 1], [0, layer.yOffset]);
          const floatWave = Math.sin(frame * 0.045 + idx * 0.9) * 5;

          return (
            <div
              key={layer.id}
              style={{
                position: 'absolute',
                width: 620,
                height: 330,
                borderRadius: 24,
                background: layer.bg,
                border: `2px solid ${layer.border}`,
                boxShadow:
                  '0 34px 70px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.28)',
                transform: `translateY(${yPos + floatWave}px) rotateX(${orbitX}deg) rotateZ(${orbitZ}deg)`,
                padding: 28,
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                overflow: 'hidden',
              }}
            >
              {layer.id === 'pdf' && (
                <>
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      background:
                        'linear-gradient(110deg, transparent 36%, rgba(0, 184, 189, 0.24) 50%, transparent 64%)',
                      transform: `translateX(${scanX}%)`,
                      pointerEvents: 'none',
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
                    {[
                      { label: 'Nhận biết', h: 72, c: '#38BDF8' },
                      { label: 'Thông hiểu', h: 118, c: '#00B8BD' },
                      { label: 'Vận dụng', h: 94, c: '#FB923C' },
                      { label: 'Phân tích', h: 64, c: '#F59E0B' },
                    ].map((bar) => (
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
                          style={{
                            width: '100%',
                            height: Math.max(4, bar.h * explodeBase),
                            borderRadius: '10px 10px 4px 4px',
                            background: `linear-gradient(180deg, ${bar.c}, ${bar.c}55)`,
                            boxShadow: `0 0 22px ${bar.c}55`,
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
          );
        })}
      </div>

      {/* Right Callout Leader Lines & Labels */}
      {LAYERS.map((layer, idx) => {
        const lineSpring = spring({
          frame: Math.max(0, frame - (48 + idx * 14)),
          fps: MOTION_FPS,
          config: { damping: 16, stiffness: 150 },
        });
        const lineW = interpolate(lineSpring, [0, 1], [0, 180]);

        return (
          <div
            key={layer.id}
            style={{
              position: 'absolute',
              left: 1040,
              top: layer.calloutTop,
              display: 'flex',
              alignItems: 'center',
              gap: 18,
              opacity: interpolate(lineSpring, [0, 0.3], [0, 1], { extrapolateRight: 'clamp' }),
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
              style={{
                width: lineW,
                height: 2,
                background: `linear-gradient(90deg, ${layer.accent}, rgba(255,255,255,0.28))`,
              }}
            />
            <div>
              <div style={{ fontSize: 27, fontWeight: 800, color: '#FFFFFF', lineHeight: 1.2 }}>
                {layer.calloutTitle}
              </div>
              <div style={{ fontSize: 16, fontWeight: 500, color: '#A8A29E', marginTop: 4 }}>
                {layer.calloutSub}
              </div>
            </div>
          </div>
        );
      })}

      <EditorialCaption
        frame={frame}
        text="Từng lớp đề thi chuẩn học thuật, QuizGen AI tự lo"
        accentColor="#F59E0B"
        enterFrame={36}
      />
    </div>
  );
};
