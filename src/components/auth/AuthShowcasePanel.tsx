import React, { useEffect, useRef, useState } from 'react';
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

interface ShowcaseTabItem {
  id: string;
  badge: string;
  title: string;
  description: string;
  image: string;
  video?: string;
  icon: React.ComponentType<{ className?: string }>;
  highlights: { label: string; detail: string }[];
  footerNote: string;
}

const SHOWCASE_TABS: ShowcaseTabItem[] = [
  {
    id: 'video-intro',
    badge: 'Video Giới thiệu · 30s',
    title: 'Toàn Cảnh Hệ Sinh Thái QuizGen AI Trong 30 Giây',
    description:
      'Xem nhanh quy trình khép kín từ tải giáo trình PDF, cấu hình ma trận Bloom, đối soát minh chứng RAG đến xuất 8 mã đề A4 kèm phiếu OMR.',
    image: '/showcase/ai-quiz.jpg',
    video: '/showcase/quizgen-intro-30s.mp4',
    icon: PlayCircle,
    highlights: [
      { label: 'Từ PDF đến đề thi trong 3 phút', detail: 'Tự động bóc tách vector RAG & cân bằng 4 cấp độ tư duy Bloom' },
      { label: 'Đối soát minh chứng 2 chiều', detail: 'Trích dẫn chính xác số trang giáo trình gốc, nói không với AI bịa đặt' },
      { label: 'Đảo 8 mã đề & Trợ lý Quanta AI', detail: 'Xuất Word, PDF A4 + OMR, QTI 2.1 và cộng tác Q-Group thời gian thực' },
    ],
    footerNote: 'Tự động chuyển sang 5 trang tính năng chi tiết sau khi hết video 30s',
  },
  {
    id: 'ai-quiz',
    badge: 'Công nghệ AI Khảo thí',
    title: 'Sinh Đề Thi Chuẩn Ma Trận Bloom Chỉ Trong Vài Giây',
    description:
      'Tự động phân tích giáo trình, đề cương và tạo bộ câu hỏi đa dạng theo 6 mức độ nhận thức Bloom kèm đáp án và lời giải chi tiết.',
    image: '/showcase/ai-quiz.jpg',
    icon: Sparkles,
    highlights: [
      { label: '7 dạng câu hỏi chuẩn', detail: 'Trắc nghiệm, Đúng/Sai, Điền khuyết, Ghép nối, Tự luận...' },
      { label: 'Ma trận độ khó', detail: 'Tùy chỉnh tỷ lệ Nhận biết, Thông hiểu, Vận dụng linh hoạt' },
      { label: 'Kiểm soát công thức', detail: 'Hiển thị chuẩn LaTeX/KaTeX cho Toán, Lý, Hóa, Kỹ thuật' },
    ],
    footerNote: 'Tối ưu thời gian soạn đề lên đến 85% cho Giảng viên',
  },
  {
    id: 'rag-textbook',
    badge: 'Tri thức Học thuật',
    title: 'Kho Giáo Trình Số Hóa & Truy Xuất Ngữ Cảnh RAG',
    description:
      'Tải lên PDF hoặc Word, hệ thống tự động OCR, sửa lỗi font tiếng Việt cũ và đánh dấu Ngành, Khoa, Trường, Tác giả thông minh.',
    image: '/showcase/rag-textbook.jpg',
    icon: BookOpen,
    highlights: [
      { label: 'OCR & Sửa font 0 Token', detail: 'Khôi phục văn bản tiếng Việt từ tài liệu scan hoặc lỗi bảng mã' },
      { label: 'Phân loại học thuật', detail: 'Lọc nhanh giáo trình theo Trường, Khoa/Viện và Chuyên ngành' },
      { label: 'Trích dẫn chính xác', detail: 'Sinh câu hỏi bám sát từng chương mục trong giáo trình gốc' },
    ],
    footerNote: 'Đồng bộ trực tiếp với ChromaDB Vector Search tốc độ cao',
  },
  {
    id: 'exam-bank',
    badge: 'Quản lý Khảo thí',
    title: 'Ngân Hàng Câu Hỏi, Trộn Mã Đề & Xuất Phiếu OMR',
    description:
      'Tổ chức kho đề theo học phần, tự động hoán vị nhiều mã đề thi chống sao chép và xuất file in ấn chuyên nghiệp.',
    image: '/showcase/exam-bank.jpg',
    icon: FileCheck2,
    highlights: [
      { label: 'Trộn nhiều mã đề', detail: 'Hoán vị câu hỏi và đáp án tự động, xuất kèm bảng đáp án từng mã' },
      { label: 'Xuất Word / PDF / ZIP', detail: 'Định dạng chuẩn đề thi đại học, sẵn sàng in ấn ngay' },
      { label: 'Phiếu tô trắc nghiệm OMR', detail: 'Tích hợp phiếu trả lời chuẩn hóa cho chấm thi tự động' },
    ],
    footerNote: 'Hỗ trợ quy trình phê duyệt đề thi của Trưởng bộ môn',
  },
  {
    id: 'qgroup-forum',
    badge: 'Cộng đồng Giảng viên',
    title: 'Kết Nối Chuyên Môn, Chia Sẻ Học Liệu & Họp Nhóm',
    description:
      'Không gian trao đổi học thuật giữa các giảng viên cùng chuyên ngành, chia sẻ giáo trình chuẩn và thảo luận trực tuyến.',
    image: '/showcase/qgroup-forum.jpg',
    icon: Users,
    highlights: [
      { label: 'Hội nhóm Q-Group', detail: 'Nhắn tin thời gian thực, ghim thông báo và họp nhóm Huddle' },
      { label: 'Diễn đàn học thuật', detail: 'Chia sẻ kinh nghiệm ra đề, ngân hàng câu hỏi và tài liệu mở' },
      { label: 'Kiểm duyệt chuẩn hóa', detail: 'Nội dung chia sẻ công khai được rà soát đảm bảo chất lượng' },
    ],
    footerNote: 'Xây dựng cộng đồng giảng dạy số đồng bộ toàn trường',
  },
  {
    id: 'quanta-security',
    badge: 'Trợ lý & An toàn',
    title: 'Trợ Lý Ảo Quanta AI & Bảo Mật Đa Lớp 2FA',
    description:
      'Điều phối thao tác nhanh bằng ngôn ngữ tự nhiên cùng hệ thống bảo vệ tài khoản, nhật ký kiểm toán và quản lý hạn mức minh bạch.',
    image: '/showcase/quanta-security.jpg',
    icon: ShieldCheck,
    highlights: [
      { label: 'Bàn tay ảo Quanta', detail: 'Hỗ trợ tra cứu, hướng dẫn và thao tác giao diện thông minh' },
      { label: 'Xác thực 2FA qua Email', detail: 'Bảo vệ tài khoản quản trị và dữ liệu đề thi tuyệt đối' },
      { label: 'Giám sát minh bạch', detail: 'Theo dõi Token AI, phiên đăng nhập và nhật ký an ninh chi tiết' },
    ],
    footerNote: 'Kiến trúc Microservices ổn định, sẵn sàng mở rộng',
  },
];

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
  const [activeIndex, setActiveIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);
  const [isVideoPaused, setIsVideoPaused] = useState(false);
  const touchStartXRef = useRef<number | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const activeTab = SHOWCASE_TABS[activeIndex];
  const isVideoTab = Boolean(activeTab.video);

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
  }, [isVideoTab, activeIndex]);

  // Auto-advance: 5s for static slides; 30s (onEnded + 31.5s fallback) for video tab
  useEffect(() => {
    if (isVideoTab) {
      if (isVideoPaused) return;
      const fallbackTimer = window.setTimeout(() => {
        setActiveIndex((prev) => (prev === 0 ? 1 : prev));
      }, 31500);
      return () => window.clearTimeout(fallbackTimer);
    }
    if (isPaused) return;
    const timer = window.setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % SHOWCASE_TABS.length);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [isPaused, isVideoTab, isVideoPaused]);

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
        setActiveIndex((prev) => (prev + 1) % SHOWCASE_TABS.length);
      } else if (delta >= 40) {
        setActiveIndex((prev) => (prev - 1 + SHOWCASE_TABS.length) % SHOWCASE_TABS.length);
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
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-xl flex items-center justify-center text-white shadow-xs shrink-0 transition-colors duration-300"
            style={{ backgroundColor: accentColor }}
          >
            <Layers className="w-4 h-4 sm:w-4.5 sm:h-4.5" />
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
            {activeIndex + 1} / {SHOWCASE_TABS.length}
          </span>
        </span>
      </div>

      {/* Horizontal Sliding Carousel Track */}
      <div className="relative z-10 flex-1 overflow-hidden flex items-center">
        <div
          className="flex w-full transition-transform duration-500 ease-out"
          style={{ transform: `translateX(-${activeIndex * 100}%)` }}
        >
          {SHOWCASE_TABS.map((tab) => {
            const TabIcon = tab.icon;
            return (
              <div key={tab.id} className="w-full shrink-0 flex flex-col justify-center space-y-3.5 sm:space-y-4">
                <div
                  className={`relative w-full rounded-xl overflow-hidden border border-slate-200/70 shadow-xs ${
                    tab.video ? 'aspect-video bg-[#050B16]' : 'h-36 sm:h-48 bg-white/70'
                  }`}
                >
                  {tab.video ? (
                    <>
                      <video
                        ref={videoRef}
                        src={tab.video}
                        poster={tab.image}
                        autoPlay
                        muted
                        playsInline
                        preload="metadata"
                        onEnded={() => {
                          setActiveIndex((prev) => (prev + 1) % SHOWCASE_TABS.length);
                        }}
                        className="w-full h-full object-cover"
                      />
                      <button
                        type="button"
                        data-testid="auth-showcase-video-toggle-btn"
                        onClick={handleToggleVideoPlay}
                        title={isVideoPaused ? 'Tiếp tục phát video' : 'Tạm dừng video'}
                        aria-label={isVideoPaused ? 'Tiếp tục phát video' : 'Tạm dừng video'}
                        className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-950/75 hover:bg-slate-950/90 text-white text-[11px] font-bold backdrop-blur-xs border border-white/20 transition-colors cursor-pointer"
                      >
                        {isVideoPaused ? (
                          <>
                            <Play className="w-3.5 h-3.5" />
                            <span>Phát tiếp</span>
                          </>
                        ) : (
                          <>
                            <Pause className="w-3.5 h-3.5" />
                            <span>Tạm dừng</span>
                          </>
                        )}
                      </button>
                    </>
                  ) : (
                    <img
                      src={tab.image}
                      alt={tab.title}
                      className="w-full h-full object-cover object-center"
                    />
                  )}
                  <div className="absolute top-2.5 left-2.5 sm:top-3 sm:left-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/90 backdrop-blur-xs text-slate-800 text-[11px] font-bold shadow-xs border border-slate-200/70">
                    <TabIcon className="w-3.5 h-3.5" />
                    <span>{tab.badge}</span>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <h3 className="text-base sm:text-lg font-extrabold text-slate-900 leading-snug">
                    {tab.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
                    {tab.description}
                  </p>
                </div>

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
          {SHOWCASE_TABS.map((tab, idx) => {
            const isActive = idx === activeIndex;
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
