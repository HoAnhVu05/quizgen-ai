import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  Bot,
  CheckCircle2,
  Database,
  FileCheck2,
  Layers,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';

interface ShowcaseTabItem {
  id: string;
  shortLabel: string;
  badge: string;
  title: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  highlights: { label: string; detail: string }[];
  footerNote: string;
}

const SHOWCASE_TABS: ShowcaseTabItem[] = [
  {
    id: 'ai-quiz',
    shortLabel: 'AI Sinh Đề',
    badge: 'Công nghệ AI Khảo thí',
    title: 'Sinh Đề Thi Chuẩn Ma Trận Bloom Chỉ Trong Vài Giây',
    description:
      'Tự động phân tích giáo trình, đề cương và tạo bộ câu hỏi đa dạng theo 6 mức độ nhận thức Bloom kèm đáp án và lời giải chi tiết.',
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
    shortLabel: 'Giáo Trình RAG',
    badge: 'Tri thức Học thuật',
    title: 'Kho Giáo Trình Số Hóa & Truy Xuất Ngữ Cảnh RAG',
    description:
      'Tải lên PDF hoặc Word, hệ thống tự động OCR, sửa lỗi font tiếng Việt cũ và đánh dấu Ngành, Khoa, Trường, Tác giả thông minh.',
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
    shortLabel: 'Kho & Xuất Đề',
    badge: 'Quản lý Khảo thí',
    title: 'Ngân Hàng Câu Hỏi, Trộn Mã Đề & Xuất Phiếu OMR',
    description:
      'Tổ chức kho đề theo học phần, tự động hoán vị nhiều mã đề thi chống sao chép và xuất file in ấn chuyên nghiệp.',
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
    shortLabel: 'Q-Group & Diễn Đàn',
    badge: 'Cộng đồng Giảng viên',
    title: 'Kết Nối Chuyên Môn, Chia Sẻ Học Liệu & Họp Nhóm',
    description:
      'Không gian trao đổi học thuật giữa các giảng viên cùng chuyên ngành, chia sẻ giáo trình chuẩn và thảo luận trực tuyến.',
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
    shortLabel: 'Quanta & Bảo Mật',
    badge: 'Trợ lý & An toàn',
    title: 'Trợ Lý Ảo Quanta AI & Bảo Mật Đa Lớp 2FA',
    description:
      'Điều phối thao tác nhanh bằng ngôn ngữ tự nhiên cùng hệ thống bảo vệ tài khoản, nhật ký kiểm toán và quản lý hạn mức minh bạch.',
    icon: ShieldCheck,
    highlights: [
      { label: 'Bàn tay ảo Quanta', detail: 'Hỗ trợ tra cứu, hướng dẫn và thao tác giao diện thông minh' },
      { label: 'Xác thực 2FA qua Email', detail: 'Bảo vệ tài khoản quản trị và dữ liệu đề thi tuyệt đối' },
      { label: 'Giám sát minh bạch', detail: 'Theo dõi Token AI, phiên đăng nhập và nhật ký an ninh chi tiết' },
    ],
    footerNote: 'Kiến trúc Microservices ổn định, sẵn sàng mở rộng',
  },
];

export interface AuthShowcasePanelProps {
  accentColor?: string;
  seasonLabel?: string;
}

export const AuthShowcasePanel: React.FC<AuthShowcasePanelProps> = ({
  accentColor = '#008689',
  seasonLabel,
}) => {
  const [activeIndex, setActiveIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);

  useEffect(() => {
    if (isPaused) return;
    const timer = window.setInterval(() => {
      setActiveIndex((prev) => (prev + 1) % SHOWCASE_TABS.length);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [isPaused]);

  const activeTab = SHOWCASE_TABS[activeIndex];
  const ActiveIcon = activeTab.icon;

  return (
    <div
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      className="w-full h-full bg-white/95 backdrop-blur-sm rounded-2xl border border-slate-200/90 border-t-4 shadow-md p-5 sm:p-7 flex flex-col justify-between gap-5 transition-all duration-300"
      style={{ borderTopColor: accentColor }}
    >
      {/* Top Header */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div
              className="w-9 h-9 rounded-xl flex items-center justify-center text-white shadow-xs shrink-0"
              style={{ backgroundColor: accentColor }}
            >
              <Layers className="w-4.5 h-4.5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold uppercase tracking-wide text-slate-800">
                Giới thiệu QuizGen AI
              </h2>
              <p className="text-[11px] text-slate-500">
                {seasonLabel ? `${seasonLabel} • ` : ''}Hệ sinh thái Khảo thí &amp; Sinh đề thông minh
              </p>
            </div>
          </div>

          <span
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-bold border"
            style={{
              backgroundColor: `${accentColor}12`,
              borderColor: `${accentColor}35`,
              color: accentColor,
            }}
          >
            <Bot className="w-3.5 h-3.5" />
            <span>
              {activeIndex + 1} / {SHOWCASE_TABS.length}
            </span>
          </span>
        </div>

        {/* 5 Small Tabs (Auto-cycle every 3s) */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-1.5 bg-slate-100/90 p-1.5 rounded-xl">
          {SHOWCASE_TABS.map((tab, idx) => {
            const isActive = idx === activeIndex;
            return (
              <button
                data-testid={`auth-showcase-tab-${idx + 1}-btn`}
                key={tab.id}
                type="button"
                onClick={() => setActiveIndex(idx)}
                className={`px-2 py-2 rounded-lg text-[11px] font-bold transition-all cursor-pointer truncate ${
                  isActive
                    ? 'bg-white shadow-xs'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
                }`}
                style={isActive ? { color: accentColor } : undefined}
                title={tab.title}
              >
                {tab.shortLabel}
              </button>
            );
          })}
        </div>
      </div>

      {/* Active Tab Content */}
      <div key={activeTab.id} className="flex-1 flex flex-col justify-center space-y-5 animate-in fade-in duration-300">
        <div className="space-y-2.5">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-[11px] font-bold">
            <ActiveIcon className="w-3.5 h-3.5" />
            <span>{activeTab.badge}</span>
          </div>
          <h3 className="text-lg sm:text-xl font-extrabold text-slate-900 leading-snug">
            {activeTab.title}
          </h3>
          <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
            {activeTab.description}
          </p>
        </div>

        <div className="space-y-2.5">
          {activeTab.highlights.map((item) => (
            <div
              key={item.label}
              className="flex items-start gap-3 p-3 rounded-xl bg-slate-50/90 border border-slate-100 hover:border-slate-200 transition-colors"
            >
              <CheckCircle2
                className="w-4 h-4 shrink-0 mt-0.5"
                style={{ color: accentColor }}
              />
              <div className="min-w-0">
                <div className="text-xs font-bold text-slate-800">{item.label}</div>
                <div className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">
                  {item.detail}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Progress & Footer Note */}
      <div className="pt-3.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-[11px] font-medium text-slate-500">
          <Database className="w-3.5 h-3.5 shrink-0" style={{ color: accentColor }} />
          <span>{activeTab.footerNote}</span>
        </div>

        <div className="flex items-center gap-1.5">
          {SHOWCASE_TABS.map((tab, idx) => (
            <span
              key={tab.id}
              className={`h-1.5 rounded-full transition-all duration-300 ${
                idx === activeIndex ? 'w-5' : 'w-1.5 bg-slate-200'
              }`}
              style={idx === activeIndex ? { backgroundColor: accentColor } : undefined}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
