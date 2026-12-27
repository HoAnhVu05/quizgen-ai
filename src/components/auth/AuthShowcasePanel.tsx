import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  Bot,
  CheckCircle2,
  Database,
  FileCheck2,
  Layers,
  Pause,
  Play,
  PlayCircle,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import {
  DEFAULT_SHOWCASE_SLIDES,
  resolveShowcaseMediaUrl,
  ShowcaseIconKey,
} from '../../data/defaultShowcaseSlides';

const SHOWCASE_ICON_MAP: Record<ShowcaseIconKey, React.ComponentType<{ className?: string }>> = {
  PlayCircle,
  Sparkles,
  BookOpen,
  FileCheck2,
  Users,
  ShieldCheck,
  Bot,
  Layers,
};

/** Subtle layered wavy seasonal tint shared across both Auth cards. */
export const AuthSeasonalCardWave: React.FC<{
  primaryColor?: string;
  accentColor?: string;
}> = ({ primaryColor = '#008689', accentColor = '#0ea5e9' }) => (
  <div className="pointer-events-none select-none absolute inset-0 overflow-hidden z-0" aria-hidden="true">
    <div
      className="absolute inset-0 transition-all duration-500"
      style={{
        background: `linear-gradient(145deg, ${primaryColor}10 0%, rgba(255,255,255,0.92) 42%, rgba(255,255,255,0.96) 64%, ${accentColor}12 100%)`,
      }}
    />
    <svg
      viewBox="0 0 600 160"
      preserveAspectRatio="none"
      className="absolute top-0 left-0 w-full h-28 opacity-70 transition-all duration-500"
    >
      <path
        d="M0,48 C130,96 240,8 390,54 C495,86 555,44 600,26 L600,0 L0,0 Z"
        fill={primaryColor}
        fillOpacity="0.09"
      />
      <path
        d="M0,28 C160,74 300,-6 450,38 C525,60 570,34 600,18 L600,0 L0,0 Z"
        fill={accentColor}
        fillOpacity="0.08"
      />
    </svg>
    <svg
      viewBox="0 0 600 160"
      preserveAspectRatio="none"
      className="absolute bottom-0 left-0 w-full h-28 opacity-75 transition-all duration-500"
    >
      <path
        d="M0,118 C145,68 275,148 425,98 C515,68 565,102 600,122 L600,160 L0,160 Z"
        fill={primaryColor}
        fillOpacity="0.09"
      />
      <path
        d="M0,134 C180,92 315,156 470,112 C535,94 575,116 600,132 L600,160 L0,160 Z"
        fill={accentColor}
        fillOpacity="0.08"
      />
    </svg>
  </div>
);

export interface AuthShowcasePanelProps {
  accentColor?: string;
  secondaryColor?: string;
  seasonLabel?: string;
}

export const AuthShowcasePanel: React.FC<AuthShowcasePanelProps> = ({
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  seasonLabel,
}) => {
  const { showcaseSlides } = useTheme();
  const visibleSlides = useMemo(() => {
    const enabled = (showcaseSlides || []).filter((s) => s.enabled !== false);
    return enabled.length > 0 ? enabled : DEFAULT_SHOWCASE_SLIDES;
  }, [showcaseSlides]);

  const [activeIndex, setActiveIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);
  const [isVideoPaused, setIsVideoPaused] = useState(false);
  const touchStartXRef = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (activeIndex >= visibleSlides.length) {
      setActiveIndex(0);
    }
  }, [activeIndex, visibleSlides.length]);

  const safeIndex = Math.min(activeIndex, Math.max(0, visibleSlides.length - 1));
  const activeTab = visibleSlides[safeIndex] || DEFAULT_SHOWCASE_SLIDES[0];
  const isVideoTab = Boolean((activeTab.video || '').trim());

  // Sync video playback when entering/leaving the video tab
  useEffect(() => {
    const vid = videoRef.current;
    if (!vid) return;
    if (isVideoTab) {
      vid.currentTime = 0;
      setIsVideoPaused(false);
      void vid.play().catch(() => {
        setIsVideoPaused(true);
      });
    } else {
      vid.pause();
    }
  }, [isVideoTab, safeIndex]);

  // Auto-advance: uses admin-configured durationSec (default 5s static, 30s video)
  useEffect(() => {
    if (visibleSlides.length <= 1) return;
    if (isVideoTab) {
      if (isVideoPaused) return;
      const fallbackMs = Math.max(5, (activeTab.durationSec || 30) + 1.5) * 1000;
      const fallbackTimer = window.setTimeout(() => {
        setActiveIndex((prev) => (prev + 1) % visibleSlides.length);
      }, fallbackMs);
      return () => window.clearTimeout(fallbackTimer);
    }
    if (isPaused) return;
    const intervalMs = Math.max(2, activeTab.durationSec || 5) * 1000;
    const timer = window.setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % visibleSlides.length);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPaused, isVideoTab, isVideoPaused, visibleSlides.length, activeTab.durationSec]);

  const handleToggleVideoPlay = () => {
    const vid = videoRef.current;
    if (!vid) return;
    if (vid.paused) {
      void vid.play().then(() => setIsVideoPaused(false)).catch(() => {});
    } else {
      vid.pause();
      setIsVideoPaused(true);
    }
  };

  const handleTouchStart = (e: React.TouchEvent<HTMLDivElement>) => {
    touchStartXRef.current = e.touches[0]?.clientX ?? null;
    setIsPaused(true);
  };

  const handleTouchEnd = (e: React.TouchEvent<HTMLDivElement>) => {
    const startX = touchStartXRef.current;
    const endX = e.changedTouches[0]?.clientX ?? null;
    if (startX !== null && endX !== null) {
      const delta = endX - startX;
      if (delta <= -40) {
        setActiveIndex((prev) => (prev + 1) % visibleSlides.length);
      } else if (delta >= 40) {
        setActiveIndex((prev) => (prev - 1 + visibleSlides.length) % visibleSlides.length);
      }
    }
    touchStartXRef.current = null;
    setIsPaused(false);
  };

  return (
    <div
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
      className="relative overflow-hidden w-full h-full bg-white/90 backdrop-blur-md rounded-2xl border p-4 sm:p-7 flex flex-col justify-between gap-3.5 sm:gap-4 transition-all duration-500"
      style={{
        borderColor: `${accentColor}30`,
        boxShadow: `0 12px 34px -14px ${accentColor}35`,
      }}
    >
      <AuthSeasonalCardWave primaryColor={accentColor} accentColor={secondaryColor} />

      {/* Top Header */}
      <div className="relative z-10 flex items-center justify-between gap-2 pb-3 border-b border-slate-200/70">
        <div className="flex items-center gap-2.5 min-w-0">
          <div
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-xl flex items-center justify-center text-white shadow-sm shrink-0 transition-colors duration-300"
            style={{ backgroundColor: accentColor }}
          >
            <Layers className="w-4 h-4 sm:w-[18px] sm:h-[18px]" />
          </div>
          <div className="min-w-0">
            <h2 className="text-xs sm:text-sm font-extrabold uppercase tracking-wide text-slate-800 truncate">
              Giới thiệu QuizGen AI
            </h2>
            <p className="text-[11px] text-slate-500 truncate">
              {seasonLabel ? `${seasonLabel} • ` : ''}Hệ sinh thái Khảo thí &amp; Sinh đề thông minh
            </p>
          </div>
        </div>

        <span
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border shrink-0 transition-colors duration-300"
          style={{
            backgroundColor: `${accentColor}14`,
            borderColor: `${accentColor}38`,
            color: accentColor,
          }}
        >
          <Bot className="w-3.5 h-3.5" />
          <span>
            {safeIndex + 1} / {visibleSlides.length}
          </span>
        </span>
      </div>

      {/* Horizontal Sliding Carousel Track */}
      <div className="relative z-10 flex-1 overflow-hidden flex items-center">
        <div
          className="flex w-full transition-transform duration-500 ease-out"
          style={{ transform: `translateX(-${safeIndex * 100}%)` }}
        >
          {visibleSlides.map((tab) => {
            const TabIcon = SHOWCASE_ICON_MAP[tab.iconKey] || Sparkles;
            const resolvedVideo = resolveShowcaseMediaUrl(tab.video);
            const resolvedImage = resolveShowcaseMediaUrl(tab.image) || '/showcase/ai-quiz.jpg';
            return (
              <div key={tab.id} className="w-full shrink-0 flex flex-col justify-center space-y-3.5 sm:space-y-4">
                <div
                  className={`relative w-full rounded-xl overflow-hidden border border-slate-200/70 shadow-sm ${
                    resolvedVideo ? 'aspect-video bg-[#050B16]' : 'h-36 sm:h-48 bg-white/70'
                  }`}
                >
                  {resolvedVideo ? (
                    <>
                      <video
                        ref={videoRef}
                        src={resolvedVideo}
                        poster={resolvedImage}
                        autoPlay
                        muted
                        playsInline
                        preload="metadata"
                        onEnded={() => {
                          setActiveIndex((prev) => (prev + 1) % visibleSlides.length);
                        }}
                        className="w-full h-full object-cover"
                      />
                      <button
                        type="button"
                        data-testid="auth-showcase-video-toggle-btn"
                        onClick={handleToggleVideoPlay}
                        title={isVideoPaused ? 'Tiếp tục phát video' : 'Tạm dừng video'}
                        aria-label={isVideoPaused ? 'Tiếp tục phát video' : 'Tạm dừng video'}
                        className="absolute bottom-2 right-2 w-7 h-7 rounded-full inline-flex items-center justify-center bg-slate-950/65 hover:bg-slate-950/85 text-white backdrop-blur-sm border border-white/20 transition-colors cursor-pointer"
                      >
                        {isVideoPaused ? (
                          <Play className="w-3 h-3 translate-x-[0.5px]" />
                        ) : (
                          <Pause className="w-3 h-3" />
                        )}
                      </button>
                    </>
                  ) : (
                    <>
                      <img
                        src={resolvedImage}
                        alt={tab.title}
                        className="w-full h-full object-cover object-center"
                      />
                      <div className="absolute top-2.5 left-2.5 sm:top-3 sm:left-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/90 backdrop-blur-sm text-slate-800 text-[11px] font-bold shadow-sm border border-slate-200/70">
                        <TabIcon className="w-3.5 h-3.5" />
                        <span>{tab.badge}</span>
                      </div>
                    </>
                  )}
                </div>

                <div className="space-y-1.5">
                  <h3 className="text-base sm:text-lg font-extrabold text-slate-900 leading-snug">
                    {tab.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                    {tab.description}
                  </p>
                </div>

                {tab.highlights.length > 0 && (
                  <div className="space-y-2">
                    {tab.highlights.map((item) => (
                      <div
                        key={item.label}
                        className="flex items-start gap-2.5 p-2.5 rounded-xl bg-white/80 border border-slate-200/70 hover:border-slate-300/80 transition-colors"
                      >
                        <CheckCircle2
                          className="w-4 h-4 shrink-0 mt-0.5 transition-colors duration-300"
                          style={{ color: accentColor }}
                        />
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-slate-800">{item.label}</div>
                          <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                            {item.detail}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Bottom Clickable Dots & Footer Note */}
      <div className="relative z-10 pt-3 border-t border-slate-200/70 flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-2.5 sm:gap-3">
        <div className="flex items-center gap-2 text-[11px] font-medium text-slate-500">
          <Database className="w-3.5 h-3.5 shrink-0 transition-colors duration-300" style={{ color: accentColor }} />
          <span>{activeTab.footerNote}</span>
        </div>

        <div className="flex items-center justify-center sm:justify-end gap-2 sm:gap-1.5">
          {visibleSlides.map((tab, idx) => {
            const isActive = idx === safeIndex;
            return (
              <button
                data-testid={`auth-showcase-dot-${idx + 1}-btn`}
                key={tab.id}
                type="button"
                onClick={() => setActiveIndex(idx)}
                title={tab.title}
                aria-label={tab.title}
                className={`h-2.5 sm:h-2 rounded-full transition-all duration-300 cursor-pointer ${
                  isActive ? 'w-7 sm:w-6' : 'w-2.5 sm:w-2 bg-slate-200 hover:bg-slate-300'
                }`}
                style={isActive ? { backgroundColor: accentColor } : undefined}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
};
