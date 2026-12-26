import React, { useEffect, useState } from 'react';
import {
  Bot,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Layers,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';

export interface AuthMotionShowcaseProps {
  accentColor?: string;
  secondaryColor?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
}

const SCENE_DURATION_MS = 5000;
const SCENE_COUNT = 5;
const TOTAL_DURATION_MS = SCENE_DURATION_MS * SCENE_COUNT;

const SCENE_LABELS = [
  'Số hóa & RAG',
  'Ma trận Bloom',
  'Đối soát nguồn',
  'Trộn mã & OMR',
  'Quanta AI',
];

const BLOOM_BARS = [
  { label: 'Nhận biết', pct: 25, count: '10 câu' },
  { label: 'Thông hiểu', pct: 30, count: '12 câu' },
  { label: 'Vận dụng', pct: 30, count: '12 câu' },
  { label: 'Phân tích', pct: 15, count: '6 câu' },
];

const OMR_ROWS = [
  { q: '01', ans: 1 },
  { q: '02', ans: 0 },
  { q: '03', ans: 3 },
  { q: '04', ans: 2 },
  { q: '05', ans: 1 },
];

/**
 * Lightweight (~10 KB) React + SVG motion showcase for the Login screen.
 * Automatically adapts colors to the active Admin seasonal theme and runs
 * 5 animated scenes (25s total) before advancing to the next showcase tab.
 */
export const AuthMotionShowcaseV1: React.FC<AuthMotionShowcaseProps> = ({
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  isActive,
  isPaused,
  onComplete,
}) => {
  const [elapsedMs, setElapsedMs] = useState(0);

  // Reset timeline whenever user enters Tab 1
  useEffect(() => {
    if (isActive) {
      setElapsedMs(0);
    }
  }, [isActive]);

  // Smooth progress tick while active and not paused
  useEffect(() => {
    if (!isActive || isPaused) return;
    let lastTime = performance.now();
    let rafId = 0;
    let completed = false;

    const tick = (now: number) => {
      const delta = Math.min(now - lastTime, 120);
      lastTime = now;
      setElapsedMs((prev) => {
        const next = prev + delta;
        if (next >= TOTAL_DURATION_MS) {
          if (!completed) {
            completed = true;
            window.setTimeout(onComplete, 0);
          }
          return TOTAL_DURATION_MS;
        }
        return next;
      });
      if (!completed) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [isActive, isPaused, onComplete]);

  const sceneIndex = Math.min(SCENE_COUNT - 1, Math.floor(elapsedMs / SCENE_DURATION_MS));
  const sceneProgress = Math.min(
    1,
    (elapsedMs - sceneIndex * SCENE_DURATION_MS) / SCENE_DURATION_MS
  );
  const playState = isPaused || !isActive ? 'paused' : 'running';

  return (
    <div
      className="relative w-full h-full overflow-hidden select-none text-white"
      style={{
        background: `radial-gradient(circle at 18% 20%, ${accentColor}48 0%, #071121 54%, #040914 100%)`,
      }}
    >
      {/* Inline keyframes scoped with qg-motion-* prefix */}
      <style>{`
        @keyframes qg-motion-scan {
          0%, 100% { transform: translateY(0%); opacity: 0.35; }
          50% { transform: translateY(420%); opacity: 0.95; }
        }
        @keyframes qg-motion-float {
          0%, 100% { transform: translateY(0px); }
          50% { transform: translateY(-6px); }
        }
        @keyframes qg-motion-pulse-ring {
          0% { transform: scale(0.82); opacity: 0.75; }
          100% { transform: scale(1.45); opacity: 0; }
        }
        @keyframes qg-motion-dash {
          to { stroke-dashoffset: -36; }
        }
        @keyframes qg-motion-enter {
          from { opacity: 0; transform: translateY(10px) scale(0.97); }
          to { opacity: 1; transform: translateY(0) scale(1); }
        }
        @keyframes qg-motion-bar {
          from { transform: scaleX(0); }
          to { transform: scaleX(1); }
        }
        @keyframes qg-motion-orbit {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>

      {/* Subtle animated SVG perspective grid & seasonal ambient glow */}
      <svg
        viewBox="0 0 640 360"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 w-full h-full pointer-events-none"
        aria-hidden="true"
      >
        <defs>
          <pattern id="qg-motion-grid" width="32" height="32" patternUnits="userSpaceOnUse">
            <path
              d="M 32 0 L 0 0 0 32"
              fill="none"
              stroke="rgba(255,255,255,0.06)"
              strokeWidth="0.8"
            />
          </pattern>
          <radialGradient id="qg-motion-orb-a" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={accentColor} stopOpacity="0.45" />
            <stop offset="100%" stopColor={accentColor} stopOpacity="0" />
          </radialGradient>
          <radialGradient id="qg-motion-orb-b" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={secondaryColor} stopOpacity="0.35" />
            <stop offset="100%" stopColor={secondaryColor} stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect width="640" height="360" fill="url(#qg-motion-grid)" />
        <circle cx="520" cy="70" r="150" fill="url(#qg-motion-orb-a)" />
        <circle cx="110" cy="300" r="140" fill="url(#qg-motion-orb-b)" />
      </svg>

      {/* Main animated stage */}
      <div className="relative z-10 w-full h-full flex items-center justify-center px-4 sm:px-6 pt-3 pb-9">
        {/* SCENE 0: PDF Upload + OCR Scan + Vector RAG */}
        {sceneIndex === 0 && (
          <div
            key="scene-0"
            className="w-full max-w-[460px] flex items-center justify-between gap-3 sm:gap-5"
            style={{ animation: 'qg-motion-enter 450ms cubic-bezier(0.22,1,0.36,1) both' }}
          >
            {/* PDF Card with laser scan */}
            <div
              className="relative w-[42%] rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3 shadow-lg overflow-hidden"
              style={{
                animation: 'qg-motion-float 3.2s ease-in-out infinite',
                animationPlayState: playState,
              }}
            >
              <div className="flex items-center gap-2 mb-2.5">
                <div
                  className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
                  style={{ backgroundColor: `${accentColor}40`, border: `1px solid ${accentColor}` }}
                >
                  <FileText className="w-4 h-4 text-white" />
                </div>
                <div className="min-w-0">
                  <div className="text-[10px] font-bold truncate">Giao_trinh_AI.pdf</div>
                  <div className="text-[9px] text-white/60">186 trang · OCR</div>
                </div>
              </div>
              <div className="space-y-1.5">
                <div className="h-1.5 rounded-full bg-white/25 w-11/12" />
                <div className="h-1.5 rounded-full bg-white/15 w-9/12" />
                <div className="h-1.5 rounded-full bg-white/20 w-full" />
                <div className="h-1.5 rounded-full bg-white/15 w-7/12" />
              </div>
              {/* Laser scanner line */}
              <div
                className="absolute left-0 right-0 top-3 h-5 pointer-events-none"
                style={{
                  background: `linear-gradient(180deg, transparent, ${secondaryColor}90, transparent)`,
                  animation: 'qg-motion-scan 2.2s ease-in-out infinite',
                  animationPlayState: playState,
                }}
              />
            </div>

            {/* Animated SVG vector flow arrows */}
            <svg viewBox="0 0 88 80" className="w-16 sm:w-20 h-16 shrink-0" aria-hidden="true">
              <path
                d="M4 20 C 32 20, 52 40, 82 40"
                fill="none"
                stroke={secondaryColor}
                strokeWidth="2"
                strokeDasharray="6 6"
                style={{
                  animation: 'qg-motion-dash 1.2s linear infinite',
                  animationPlayState: playState,
                }}
              />
              <path
                d="M4 40 L 82 40"
                fill="none"
                stroke={accentColor}
                strokeWidth="2.2"
                strokeDasharray="6 6"
                style={{
                  animation: 'qg-motion-dash 1s linear infinite',
                  animationPlayState: playState,
                }}
              />
              <path
                d="M4 60 C 32 60, 52 40, 82 40"
                fill="none"
                stroke={secondaryColor}
                strokeWidth="2"
                strokeDasharray="6 6"
                style={{
                  animation: 'qg-motion-dash 1.4s linear infinite',
                  animationPlayState: playState,
                }}
              />
              <circle cx="82" cy="40" r="4" fill="#ffffff" />
            </svg>

            {/* Vector DB / Chunks card */}
            <div className="w-[42%] rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3 shadow-lg space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold tracking-wide uppercase text-white/85">
                  ChromaDB RAG
                </span>
                <span
                  className="text-[9px] font-bold px-1.5 py-0.5 rounded-full"
                  style={{ backgroundColor: `${accentColor}45`, color: '#fff' }}
                >
                  0 Token OCR
                </span>
              </div>
              {['Chunk #12 · Khái niệm', 'Chunk #48 · Thuật toán', 'Chunk #91 · Ví dụ'].map(
                (chunk, i) => (
                  <div
                    key={chunk}
                    className="flex items-center justify-between px-2 py-1 rounded-md bg-white/10 border border-white/10 text-[9px]"
                    style={{
                      animation: `qg-motion-enter 400ms ease-out ${i * 180}ms both`,
                    }}
                  >
                    <span className="truncate">{chunk}</span>
                    <span
                      className="w-1.5 h-1.5 rounded-full shrink-0"
                      style={{ backgroundColor: i % 2 === 0 ? secondaryColor : '#34d399' }}
                    />
                  </div>
                )
              )}
            </div>
          </div>
        )}

        {/* SCENE 1: Bloom Matrix Configuration */}
        {sceneIndex === 1 && (
          <div
            key="scene-1"
            className="w-full max-w-[430px] rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3.5 sm:p-4 shadow-xl space-y-2.5"
            style={{ animation: 'qg-motion-enter 450ms cubic-bezier(0.22,1,0.36,1) both' }}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4" style={{ color: secondaryColor }} />
                <span className="text-xs font-extrabold tracking-wide">
                  Ma Trận Độ Khó Bloom
                </span>
              </div>
              <span
                className="text-[10px] font-bold px-2 py-0.5 rounded-full border border-white/20"
                style={{ backgroundColor: `${accentColor}50` }}
              >
                40 câu · 60 phút
              </span>
            </div>

            <div className="space-y-2">
              {BLOOM_BARS.map((bar, idx) => (
                <div key={bar.label} className="space-y-1">
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="text-white/85 font-medium">{bar.label}</span>
                    <span className="text-white/70 font-semibold">
                      {bar.count} ({bar.pct}%)
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                    <div
                      className="h-full rounded-full origin-left"
                      style={{
                        width: `${bar.pct * 2.8}%`,
                        background: `linear-gradient(90deg, ${accentColor}, ${secondaryColor})`,
                        animation: `qg-motion-bar 700ms cubic-bezier(0.22,1,0.36,1) ${idx * 120}ms both`,
                        animationPlayState: playState,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SCENE 2: Two-way Source Evidence Verification */}
        {sceneIndex === 2 && (
          <div
            key="scene-2"
            className="w-full max-w-[465px] grid grid-cols-11 items-center gap-2"
            style={{ animation: 'qg-motion-enter 450ms cubic-bezier(0.22,1,0.36,1) both' }}
          >
            {/* Generated Question */}
            <div className="col-span-5 rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3 space-y-1.5">
              <div className="flex items-center justify-between text-[9px] text-white/70 font-bold">
                <span>CÂU 14 · VẬN DỤNG</span>
                <span className="text-emerald-300">LaTeX</span>
              </div>
              <div className="text-[10px] font-semibold leading-snug text-white/95">
                Hàm đánh giá của thuật toán A* là gì?
              </div>
              <div className="space-y-1 pt-0.5">
                <div className="px-2 py-1 rounded bg-white/5 text-[9px] text-white/65">
                  A. f(n) = g(n) - h(n)
                </div>
                <div className="px-2 py-1 rounded bg-emerald-500/25 border border-emerald-400/60 text-[9px] font-bold text-emerald-100 flex items-center justify-between">
                  <span>B. f(n) = g(n) + h(n)</span>
                  <CheckCircle2 className="w-3 h-3 text-emerald-300 shrink-0" />
                </div>
              </div>
            </div>

            {/* Pulse connector */}
            <div className="col-span-1 flex items-center justify-center">
              <svg viewBox="0 0 32 32" className="w-7 h-7" aria-hidden="true">
                <line
                  x1="2"
                  y1="16"
                  x2="30"
                  y2="16"
                  stroke={secondaryColor}
                  strokeWidth="2.5"
                  strokeDasharray="4 4"
                  style={{
                    animation: 'qg-motion-dash 1s linear infinite',
                    animationPlayState: playState,
                  }}
                />
                <circle cx="16" cy="16" r="4" fill="#34d399" />
              </svg>
            </div>

            {/* Source Evidence */}
            <div className="col-span-5 rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[9px] font-bold text-white/80">MINH CHỨNG GỐC</span>
                <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/25 text-emerald-200">
                  Trang 84
                </span>
              </div>
              <div
                className="p-2 rounded-lg text-[9px] leading-relaxed border"
                style={{
                  backgroundColor: `${accentColor}28`,
                  borderColor: `${secondaryColor}70`,
                }}
              >
                &ldquo;Thuật toán tìm kiếm A* kết hợp chi phí thực g(n) và ước lượng heuristic h(n)
                qua công thức f(n) = g(n) + h(n).&rdquo;
              </div>
              <div className="flex items-center gap-1 text-[9px] text-emerald-300 font-semibold">
                <ShieldCheck className="w-3 h-3" />
                <span>Khớp 100% giáo trình</span>
              </div>
            </div>
          </div>
        )}

        {/* SCENE 3: Shuffle 8 Exam Codes & OMR Sheet */}
        {sceneIndex === 3 && (
          <div
            key="scene-3"
            className="w-full max-w-[450px] flex items-center justify-center gap-4 sm:gap-6"
            style={{ animation: 'qg-motion-enter 450ms cubic-bezier(0.22,1,0.36,1) both' }}
          >
            {/* Fanned Exam Codes */}
            <div className="relative w-36 sm:w-40 h-32 flex items-center justify-center">
              {['Mã 101', 'Mã 102', 'Mã 103', 'Mã 104'].map((code, idx) => (
                <div
                  key={code}
                  className="absolute w-24 sm:w-28 h-28 rounded-xl bg-white/12 backdrop-blur-md border border-white/20 p-2.5 shadow-lg flex flex-col justify-between"
                  style={{
                    transform: `translate(${(idx - 1.5) * 14}px, ${(idx - 1.5) * 4}px) rotate(${
                      (idx - 1.5) * 6
                    }deg)`,
                    backgroundColor: idx === 3 ? `${accentColor}55` : 'rgba(255,255,255,0.1)',
                    transition: 'transform 500ms ease',
                  }}
                >
                  <div className="flex items-center justify-between text-[9px] font-extrabold">
                    <span>{code}</span>
                    <Layers className="w-3 h-3 opacity-80" />
                  </div>
                  <div className="space-y-1">
                    <div className="h-1 rounded bg-white/35 w-full" />
                    <div className="h-1 rounded bg-white/25 w-4/5" />
                    <div className="h-1 rounded bg-white/30 w-11/12" />
                  </div>
                  <div className="text-[8px] font-bold text-white/75">Đảo đề tự động</div>
                </div>
              ))}
            </div>

            {/* Mini OMR Bubble Sheet + Export Pills */}
            <div className="w-44 sm:w-48 rounded-xl bg-white/10 backdrop-blur-md border border-white/15 p-3 space-y-2 shadow-lg">
              <div className="flex items-center justify-between text-[9px] font-bold text-white/85">
                <span className="inline-flex items-center gap-1">
                  <FileSpreadsheet className="w-3 h-3" style={{ color: secondaryColor }} />
                  PHIẾU TÔ OMR
                </span>
                <span className="text-white/60">A B C D</span>
              </div>
              <div className="space-y-1">
                {OMR_ROWS.map((row, rIdx) => (
                  <div key={row.q} className="flex items-center justify-between text-[9px]">
                    <span className="text-white/65 font-mono">{row.q}</span>
                    <div className="flex items-center gap-1.5">
                      {[0, 1, 2, 3].map((opt) => {
                        const filled = opt === row.ans && sceneProgress > rIdx * 0.14;
                        return (
                          <span
                            key={opt}
                            className="w-3 h-3 rounded-full border transition-all duration-300"
                            style={{
                              borderColor: filled ? secondaryColor : 'rgba(255,255,255,0.35)',
                              backgroundColor: filled ? secondaryColor : 'transparent',
                            }}
                          />
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-1 pt-0.5">
                {['DOCX', 'PDF A4', 'OMR', 'ZIP'].map((fmt) => (
                  <span
                    key={fmt}
                    className="px-1.5 py-0.5 rounded text-[8px] font-bold bg-white/12 border border-white/15"
                  >
                    {fmt}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* SCENE 4: Quanta AI Copilot & Q-Group Ecosystem */}
        {sceneIndex === 4 && (
          <div
            key="scene-4"
            className="w-full max-w-[440px] flex flex-col items-center justify-center gap-3"
            style={{ animation: 'qg-motion-enter 450ms cubic-bezier(0.22,1,0.36,1) both' }}
          >
            <div className="relative w-32 h-28 flex items-center justify-center">
              {/* Pulsing rings */}
              <div
                className="absolute w-20 h-20 rounded-full border-2"
                style={{
                  borderColor: `${secondaryColor}90`,
                  animation: 'qg-motion-pulse-ring 2s ease-out infinite',
                  animationPlayState: playState,
                }}
              />
              <div
                className="absolute w-20 h-20 rounded-full border-2"
                style={{
                  borderColor: `${accentColor}90`,
                  animation: 'qg-motion-pulse-ring 2s ease-out 0.9s infinite',
                  animationPlayState: playState,
                }}
              />
              {/* Orbiting badges */}
              <div
                className="absolute w-28 h-28 rounded-full border border-dashed border-white/25"
                style={{
                  animation: 'qg-motion-orbit 14s linear infinite',
                  animationPlayState: playState,
                }}
              >
                <span
                  className="absolute -top-1.5 left-1/2 -translate-x-1/2 w-3 h-3 rounded-full shadow"
                  style={{ backgroundColor: secondaryColor }}
                />
                <span
                  className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-full bg-emerald-400"
                />
              </div>
              {/* Core Quanta Orb */}
              <div
                className="relative w-14 h-14 rounded-2xl flex items-center justify-center shadow-xl border border-white/30"
                style={{
                  background: `linear-gradient(135deg, ${accentColor}, ${secondaryColor})`,
                }}
              >
                <Bot className="w-7 h-7 text-white" />
              </div>
            </div>

            <div className="w-full max-w-[360px] rounded-xl bg-white/10 backdrop-blur-md border border-white/15 px-3 py-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <Users className="w-3.5 h-3.5 shrink-0" style={{ color: secondaryColor }} />
                <span className="text-[10px] font-medium truncate text-white/90">
                  &ldquo;Sinh 40 câu chương 3 + xuất 4 mã đề PDF&rdquo;
                </span>
              </div>
              <span className="text-[9px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/25 text-emerald-200 shrink-0">
                2.4s
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Bottom 5-segment progress rail + subtle scene caption */}
      <div className="absolute left-3 right-11 bottom-2.5 z-10 flex flex-col gap-1">
        <div className="flex items-center justify-between text-[9px] font-semibold text-white/75 px-0.5">
          <span>
            {sceneIndex + 1}/{SCENE_COUNT} · {SCENE_LABELS[sceneIndex]}
          </span>
          <span className="text-white/55">React SVG Motion</span>
        </div>
        <div className="grid grid-cols-5 gap-1">
          {SCENE_LABELS.map((label, idx) => {
            const fillPct =
              idx < sceneIndex ? 100 : idx === sceneIndex ? Math.round(sceneProgress * 100) : 0;
            return (
              <div
                key={label}
                className="h-1 rounded-full bg-white/20 overflow-hidden"
                title={label}
              >
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${fillPct}%`,
                    background: `linear-gradient(90deg, ${accentColor}, ${secondaryColor})`,
                  }}
                />
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
