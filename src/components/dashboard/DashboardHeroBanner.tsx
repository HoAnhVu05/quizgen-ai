import React from 'react';
import { BookOpen, Check, Database, FileCheck2, ShieldCheck, Sparkles } from 'lucide-react';
import { ScreenId, UserRole } from '../../types';
import { useTheme } from '../../context/ThemeContext';

interface DashboardHeroBannerProps {
  role: UserRole;
  pendingReviewCount: number;
  onNavigate: (screen: ScreenId) => void;
}

const HERO_COPY: Record<UserRole, { badge: string; title: string; subtitle: string }> = {
  student: {
    badge: 'Cổng Học sinh / Sinh viên',
    title: 'Không gian Ôn tập & Thi thử',
    subtitle: 'Tham gia lớp học tập, làm bài thi thử và hỏi đáp cùng Quanta Student AI.',
  },
  lecturer: {
    badge: 'Không gian Biên soạn',
    title: 'Khảo thí & Biên soạn Học thuật',
    subtitle: 'Nạp giáo trình, cấu hình ma trận Bloom và đối soát trích dẫn trước khi xuất bản.',
  },
  head_of_department: {
    badge: 'Trưởng Bộ môn (HOD)',
    title: 'Kiểm định & Phê duyệt Đề thi',
    subtitle: 'Thẩm định câu hỏi, kiểm tra chuẩn đầu ra Bloom và khóa mã đề chính thức.',
  },
  admin: {
    badge: 'Trung tâm Khảo thí & Quản trị',
    title: 'Giám sát Khảo thí & Hạ tầng AI',
    subtitle: 'Quản lý xuất bản đề thi PDF/OMR, gói QTI 2.1 và nhật ký vận hành.',
  },
};

const HERO_SURFACE: Record<string, string> = {
  spring: 'bg-gradient-to-r from-[#FFF8E9] via-[#FFF1F2] to-[#FFF8E9] border-[#E7B947]/60',
  summer: 'bg-gradient-to-r from-[#EAFBFF] via-white to-[#EAFBFF] border-[#26B9D5]/40',
  autumn: 'bg-gradient-to-r from-[#FFF3DF] via-white to-[#FFF3DF] border-[#E9B85D]/45',
  winter: 'bg-gradient-to-r from-[#F3FAFF] via-white to-[#F3FAFF] border-[#C8E8FA]',
  victory_30_4: 'bg-gradient-to-r from-[#FFF3D1] via-white to-[#FFF3D1] border-[#E7B947]/50',
  national_day_2_9: 'bg-gradient-to-r from-[#FFF7E6] via-white to-[#FFF7E6] border-[#E7B947]/50',
};

const HERO_BADGE: Record<string, string> = {
  spring: 'text-[#B82025] bg-[#FFF8E9] border border-[#E7B947]/60',
  summer: 'text-[#087EAD] bg-[#EAFBFF] border border-[#26B9D5]/40',
  autumn: 'text-[#B85C38] bg-[#FFF3DF] border border-[#E9B85D]/50',
  winter: 'text-[#2563A6] bg-[#F3FAFF] border border-[#C8E8FA]',
  victory_30_4: 'text-[#DA251D] bg-[#FFF3D1] border border-[#E7B947]/60',
  national_day_2_9: 'text-[#DA251D] bg-[#FFF3D1] border border-[#E7B947]/60',
};

const SEASON_GREETING: Record<string, { className: string; text: string }> = {
  spring: { className: 'text-[#8F171C]', text: 'Chào mừng Xuân Đinh Mùi 2027. 🧧 Kính chúc quý thầy cô sức khỏe, thành công và nhiều may mắn!' },
  summer: { className: 'text-[#087EAD]', text: 'Chào đón mùa hè rực rỡ! ☀️ Khơi nguồn tri thức – Bứt phá sáng tạo – Chinh phục những mục tiêu mới!' },
  autumn: { className: 'text-[#B85C38]', text: 'Chào mùa thu tri thức! 🍂 Thu hoạch kiến thức – Gặt hái thành công – Không ngừng phát triển!' },
  winter: { className: 'text-[#2563A6]', text: 'Chào mùa đông! ❄️ Giữ lửa đam mê – Vững bước tri thức – Chinh phục những đỉnh cao mới!' },
  victory_30_4: { className: 'text-[#DA251D]', text: 'Kỷ niệm Ngày Giải phóng miền Nam, thống nhất đất nước 30/4 (30/04/1975 – 30/04/2027). ⭐ Tự hào lịch sử – Tiếp bước tương lai – Phát triển tri thức Việt Nam!' },
  national_day_2_9: { className: 'text-[#DA251D]', text: 'Chào mừng Quốc khánh nước Cộng hòa Xã hội Chủ nghĩa Việt Nam 2/9 (02/09/1945 – 02/09/2027). 🇻🇳 Độc lập – Tự do – Hạnh phúc. Tự hào Việt Nam, vững bước tương lai!' },
};

export const DashboardHeroBanner: React.FC<DashboardHeroBannerProps> = ({
  role,
  pendingReviewCount,
  onNavigate,
}) => {
  const { activeThemeId, currentTheme } = useTheme();
  const copy = HERO_COPY[role] || HERO_COPY.lecturer;
  const greeting = SEASON_GREETING[activeThemeId];

  return (
    <div
      className={`rounded-2xl border p-4 sm:p-6 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 relative overflow-hidden transition-all duration-300 ${
        HERO_SURFACE[activeThemeId] || 'bg-gradient-to-r from-[#d0f2f0] via-[#ebfaf9] to-white border-[#b2e5e7]/80'
      }`}
    >
      {activeThemeId !== 'default' && currentTheme?.cardImage && (
        <div className="absolute inset-y-0 right-0 w-72 sm:w-96 pointer-events-none select-none hidden md:block overflow-hidden" aria-hidden="true">
          <img
            src={currentTheme.cardImage}
            alt=""
            className="w-full h-full object-cover object-center opacity-35"
            style={{
              maskImage: 'linear-gradient(to left, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.35) 55%, transparent 100%)',
              WebkitMaskImage: 'linear-gradient(to left, rgba(0,0,0,0.95) 0%, rgba(0,0,0,0.35) 55%, transparent 100%)',
            }}
          />
        </div>
      )}

      <div className="flex items-center gap-4 relative z-10 min-w-0">
        <div className="hidden sm:flex relative w-12 h-14 bg-white/95 rounded-xl shadow-sm border border-teal-100 flex-col justify-center px-2.5 space-y-1.5 shrink-0">
          <div className="w-4 h-1 bg-slate-200 rounded-full" />
          <div className="w-7 h-1 bg-slate-200 rounded-full" />
          <div className="w-5 h-1 bg-slate-200 rounded-full" />
          <div className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-emerald-500 text-white flex items-center justify-center shadow-sm border-2 border-white">
            <Check className="w-3 h-3 stroke-[3]" />
          </div>
        </div>

        <div className="space-y-1 min-w-0">
          <div className={`inline-flex items-center gap-2 text-[11px] font-bold px-2.5 py-0.5 rounded-full ${HERO_BADGE[activeThemeId] || 'text-[#007d80] bg-[#cbf0ee]'}`}>
            <span>{copy.badge}</span>
          </div>
          <h2 className="text-lg sm:text-xl font-extrabold text-slate-800 pt-0.5">{copy.title}</h2>
          <p className="text-[11px] sm:text-xs max-w-2xl font-medium">
            {greeting ? <span className={greeting.className}>{greeting.text}</span> : <span className="text-slate-500">{copy.subtitle}</span>}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 shrink-0 relative z-10">
        {role === 'lecturer' && (
          <>
            <button
              type="button"
              data-testid="dashboard-hero-upload-btn"
              onClick={() => onNavigate('upload')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <BookOpen className="w-4 h-4" />
              <span>Nạp Giáo trình Mới</span>
            </button>
            <button
              type="button"
              data-testid="dashboard-hero-generate-btn"
              onClick={() => onNavigate('generate')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <Sparkles className="w-4 h-4" />
              <span>Sinh Đề Thi AI</span>
            </button>
          </>
        )}
        {role === 'head_of_department' && (
          <>
            <button
              type="button"
              data-testid="dashboard-hero-hod-review-btn"
              onClick={() => onNavigate('review')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <ShieldCheck className="w-4 h-4" />
              <span>Duyệt Đề thi Bộ môn ({pendingReviewCount})</span>
            </button>
            <button
              type="button"
              data-testid="dashboard-hero-hod-bank-btn"
              onClick={() => onNavigate('bank')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <Database className="w-4 h-4" />
              <span>Ngân hàng Đề Bộ môn</span>
            </button>
          </>
        )}
        {role === 'admin' && (
          <>
            <button
              type="button"
              data-testid="dashboard-hero-admin-review-btn"
              onClick={() => onNavigate('review')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <FileCheck2 className="w-4 h-4" />
              <span>Giám sát &amp; Xuất bản OMR / QTI</span>
            </button>
            <button
              type="button"
              data-testid="dashboard-hero-admin-bank-btn"
              onClick={() => onNavigate('bank')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold shadow-sm transition-colors cursor-pointer"
            >
              <Database className="w-4 h-4" />
              <span>Kho Khảo thí Tập trung</span>
            </button>
          </>
        )}
      </div>
    </div>
  );
};
