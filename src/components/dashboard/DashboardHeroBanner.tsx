import React from 'react';
import { BookOpen, Database, FileCheck2, Plus, ShieldCheck } from 'lucide-react';
import { ScreenId, UserRole } from '../../types';
import { Button } from '../common/Button';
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

export const DashboardHeroBanner: React.FC<DashboardHeroBannerProps> = ({
  role,
  pendingReviewCount,
  onNavigate,
}) => {
  const { activeThemeId, currentTheme } = useTheme();
  const copy = HERO_COPY[role] || HERO_COPY.lecturer;

  return (
    <div className="rounded-2xl border border-teal-200/70 bg-gradient-to-r from-[#e6f7f6] via-white to-white p-4 sm:p-5 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 relative overflow-hidden">
      {activeThemeId !== 'default' && currentTheme?.cardImage && (
        <div
          className="absolute inset-y-0 right-0 w-72 pointer-events-none select-none hidden md:block overflow-hidden"
          aria-hidden="true"
        >
          <img
            src={currentTheme.cardImage}
            alt=""
            className="w-full h-full object-cover object-center opacity-25"
            style={{
              maskImage: 'linear-gradient(to left, rgba(0,0,0,0.8) 0%, transparent 100%)',
              WebkitMaskImage: 'linear-gradient(to left, rgba(0,0,0,0.8) 0%, transparent 100%)',
            }}
          />
        </div>
      )}

      <div className="min-w-0 relative z-10 space-y-1">
        <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-teal-100/80 text-[#006d70]">
          {copy.badge}
        </span>
        <h2 className="text-lg sm:text-xl font-bold text-slate-900">{copy.title}</h2>
        <p className="text-xs sm:text-sm text-slate-600 max-w-2xl">{copy.subtitle}</p>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 shrink-0 relative z-10">
        {role === 'lecturer' && (
          <>
            <Button
              variant="secondary"
              size="md"
              data-testid="dashboard-hero-upload-btn"
              leftIcon={<BookOpen className="w-4 h-4 text-[#008689]" />}
              onClick={() => onNavigate('upload')}
            >
              Nạp giáo trình
            </Button>
            <Button
              variant="primary"
              size="md"
              data-testid="dashboard-hero-generate-btn"
              leftIcon={<Plus className="w-4 h-4" />}
              onClick={() => onNavigate('generate')}
            >
              Tạo đề thi mới
            </Button>
          </>
        )}
        {role === 'head_of_department' && (
          <>
            <Button
              variant="primary"
              size="md"
              data-testid="dashboard-hero-hod-review-btn"
              leftIcon={<ShieldCheck className="w-4 h-4" />}
              onClick={() => onNavigate('review')}
            >
              Duyệt đề ({pendingReviewCount})
            </Button>
            <Button
              variant="secondary"
              size="md"
              data-testid="dashboard-hero-hod-bank-btn"
              leftIcon={<Database className="w-4 h-4 text-[#008689]" />}
              onClick={() => onNavigate('bank')}
            >
              Ngân hàng đề
            </Button>
          </>
        )}
        {role === 'admin' && (
          <>
            <Button
              variant="primary"
              size="md"
              data-testid="dashboard-hero-admin-review-btn"
              leftIcon={<FileCheck2 className="w-4 h-4" />}
              onClick={() => onNavigate('review')}
            >
              Giám sát đề thi
            </Button>
            <Button
              variant="secondary"
              size="md"
              data-testid="dashboard-hero-admin-bank-btn"
              leftIcon={<Database className="w-4 h-4 text-[#008689]" />}
              onClick={() => onNavigate('bank')}
            >
              Kho khảo thí
            </Button>
          </>
        )}
      </div>
    </div>
  );
};
