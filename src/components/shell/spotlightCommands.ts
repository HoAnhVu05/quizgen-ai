import React from 'react';
import {
  LayoutDashboard,
  UploadCloud,
  Sparkles,
  CheckSquare,
  Database,
  Users,
  MessageSquare,
  Crown,
  User,
  ShieldCheck,
  BookOpen,
  LifeBuoy,
  Cpu,
} from 'lucide-react';
import { ScreenId } from '../../types';

export interface NavCommand {
  id: string;
  title: string;
  category: 'workflow' | 'workspace' | 'account';
  categoryLabel: string;
  stepTag?: string;
  description: string;
  keywords: string[];
  screenId?: ScreenId;
  action?: () => void;
  icon: React.ComponentType<{ className?: string }>;
  iconBg: string;
  iconColor: string;
}

export function removeVietnameseTones(str: string): string {
  return str
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()
    .trim();
}

export function buildSystemCommands(opts: {
  onOpenPricingModal?: () => void;
  onOpenProfileModal?: () => void;
}): NavCommand[] {
  return [
    {
      id: 'nav-upload',
      title: 'Kho Giáo trình & Thư viện Môn học',
      category: 'workflow',
      categoryLabel: 'Quy trình Biên soạn',
      stepTag: 'Bước 1',
      description: 'Nạp giáo trình PDF/Word, xem thư viện dùng chung, trích xuất mục lục sách',
      keywords: ['thư viện', 'giáo trình', 'tài liệu', 'sách', 'pdf', 'word', 'upload', 'nạp sách'],
      screenId: 'upload',
      icon: UploadCloud,
      iconBg: 'bg-teal-50',
      iconColor: 'text-[#008689]',
    },
    {
      id: 'nav-generate',
      title: 'Sinh Câu hỏi AI theo Ma trận Bloom',
      category: 'workflow',
      categoryLabel: 'Quy trình Biên soạn',
      stepTag: 'Bước 2',
      description: 'Cấu hình ma trận nhận thức Bloom, sinh đề thi tự động',
      keywords: ['sinh đề', 'tạo câu hỏi', 'bloom', 'ma trận', 'giữa kỳ', 'cuối kỳ', 'ai', 'tạo đề'],
      screenId: 'generate',
      icon: Sparkles,
      iconBg: 'bg-blue-50',
      iconColor: 'text-blue-600',
    },
    {
      id: 'nav-review',
      title: 'Đối soát Trích dẫn & Biên tập Đề',
      category: 'workflow',
      categoryLabel: 'Quy trình Biên soạn',
      stepTag: 'Bước 3',
      description: 'Đối soát từng câu hỏi với trích dẫn trang sách gốc, biên tập đáp án và duyệt',
      keywords: ['đối soát', 'biên tập', 'sửa đề', 'trích dẫn', 'duyệt', 'review'],
      screenId: 'review',
      icon: CheckSquare,
      iconBg: 'bg-amber-50',
      iconColor: 'text-amber-600',
    },
    {
      id: 'nav-bank',
      title: 'Đóng gói & Xuất Bản Đề Thi',
      category: 'workflow',
      categoryLabel: 'Quy trình Biên soạn',
      stepTag: 'Bước 4',
      description: 'Trộn mã đề, xuất bản Word, PDF/OMR hoặc gói QTI nạp Canvas/LMS',
      keywords: ['xuất đề', 'đóng gói', 'trộn đề', 'ngân hàng đề', 'word', 'pdf', 'omr', 'qti', 'lms', 'in đề'],
      screenId: 'bank',
      icon: Database,
      iconBg: 'bg-purple-50',
      iconColor: 'text-purple-600',
    },
    {
      id: 'nav-dashboard',
      title: 'Tổng quan Học thuật (Dashboard)',
      category: 'workspace',
      categoryLabel: 'Không gian Làm việc',
      description: 'Trang chủ trung tâm, thống kê giáo trình, số câu hỏi và lối tắt thư viện',
      keywords: ['tổng quan', 'bảng điều khiển', 'trang chủ', 'dashboard', 'home', 'thống kê'],
      screenId: 'dashboard',
      icon: LayoutDashboard,
      iconBg: 'bg-slate-100',
      iconColor: 'text-slate-700',
    },
    {
      id: 'nav-qgroup',
      title: 'Hội nhóm Chuyên môn Q-Group',
      category: 'workspace',
      categoryLabel: 'Không gian Làm việc',
      description: 'Trao đổi bộ môn, chat 1-1, gọi Huddle âm thanh và chia sẻ giáo trình',
      keywords: ['hội nhóm', 'nhóm', 'qgroup', 'q-group', 'chat', 'nhắn tin', 'kết bạn', 'huddle'],
      screenId: 'qgroup',
      icon: Users,
      iconBg: 'bg-purple-50',
      iconColor: 'text-purple-600',
    },
    {
      id: 'nav-forum',
      title: 'Diễn đàn Học thuật & Trao đổi',
      category: 'workspace',
      categoryLabel: 'Không gian Làm việc',
      description: 'Chia sẻ kinh nghiệm giảng dạy, đề cương môn học và ma trận đề thi',
      keywords: ['diễn đàn', 'forum', 'bài viết', 'bình luận', 'thảo luận', 'chia sẻ'],
      screenId: 'forum',
      icon: MessageSquare,
      iconBg: 'bg-indigo-50',
      iconColor: 'text-indigo-600',
    },
    {
      id: 'nav-pricing',
      title: 'Nâng cấp Gói PRO / Đổi gói cước',
      category: 'account',
      categoryLabel: 'Tài khoản & Dịch vụ',
      description: 'Xem bảng giá và quản lý hạn mức tải giáo trình, sinh đề AI',
      keywords: ['gói', 'pro', 'vip', 'nâng cấp', 'bảng giá', 'mua gói', 'thanh toán', 'quota', 'pricing'],
      action: opts.onOpenPricingModal,
      icon: Crown,
      iconBg: 'bg-amber-50',
      iconColor: 'text-amber-700',
    },
    {
      id: 'nav-profile',
      title: 'Hồ sơ Cá nhân & Khoa Bộ Môn',
      category: 'account',
      categoryLabel: 'Tài khoản & Dịch vụ',
      description: 'Cập nhật học vị, khoa, thông tin liên hệ và bảo mật tài khoản',
      keywords: ['hồ sơ', 'cá nhân', 'tài khoản', 'profile', 'thông tin', 'giảng viên', 'mật khẩu'],
      action: opts.onOpenProfileModal,
      icon: User,
      iconBg: 'bg-slate-100',
      iconColor: 'text-slate-700',
    },
  ];
}

export function getHeaderScreenMeta(
  screen: ScreenId,
  isStudent: boolean,
  studentTab: 'overview' | 'groups' | 'history' | 'support'
) {
  if (isStudent) {
    const effective = screen === 'support' ? 'support' : studentTab;
    if (effective === 'groups') {
      return { label: 'Nhóm Học tập & Phòng Thi thử', shortLabel: 'Nhóm học tập', icon: Users, iconStyle: 'bg-teal-50 text-[#008689] border-teal-200' };
    }
    if (effective === 'history') {
      return { label: 'Lịch sử Làm bài, Điểm số & Câu sai', shortLabel: 'Lịch sử & Điểm', icon: BookOpen, iconStyle: 'bg-indigo-50 text-indigo-600 border-indigo-200' };
    }
    if (effective === 'support') {
      return { label: 'Trung tâm Hỗ trợ Học sinh / Sinh viên', shortLabel: 'Hỗ trợ', icon: LifeBuoy, iconStyle: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    }
    return { label: 'Tổng quan Học tập & Ôn luyện', shortLabel: 'Tổng quan Học tập', icon: LayoutDashboard, iconStyle: 'bg-teal-50 text-[#008689] border-teal-200' };
  }

  switch (screen) {
    case 'admin_portal':
      return { label: 'Cổng Quản trị Hệ thống', shortLabel: 'Cổng Quản trị', icon: ShieldCheck, iconStyle: 'bg-teal-50 text-[#008689] border-teal-200' };
    case 'dashboard':
      return { label: 'Bảng điều khiển Biên soạn Học thuật', shortLabel: 'Tổng quan Học thuật', icon: LayoutDashboard, iconStyle: 'bg-slate-100 text-slate-700 border-slate-200' };
    case 'forum':
      return { label: 'Diễn đàn Học thuật & Trao đổi', shortLabel: 'Diễn đàn', icon: MessageSquare, iconStyle: 'bg-indigo-50 text-indigo-600 border-indigo-200' };
    case 'qgroup':
      return { label: 'Hội nhóm Chuyên môn Q-Group', shortLabel: 'Hội nhóm Q-Group', icon: Users, iconStyle: 'bg-purple-50 text-purple-600 border-purple-200' };
    case 'upload':
      return { label: 'Bước 1/4: Kho Giáo trình & Tài liệu Môn học', shortLabel: 'Bước 1: Nạp Giáo trình', icon: UploadCloud, iconStyle: 'bg-teal-50 text-[#008689] border-teal-200' };
    case 'generate':
      return { label: 'Bước 2/4: Sinh Câu hỏi AI theo Ma trận Bloom', shortLabel: 'Bước 2: Sinh Đề AI', icon: Sparkles, iconStyle: 'bg-blue-50 text-blue-600 border-blue-200' };
    case 'review':
      return { label: 'Bước 3/4: Đối soát Trích dẫn & Biên tập Đề', shortLabel: 'Bước 3: Đối soát Đề', icon: CheckSquare, iconStyle: 'bg-amber-50 text-amber-600 border-amber-200' };
    case 'bank':
      return { label: 'Bước 4/4: Đóng gói, Trộn Mã & Xuất Bản Đề Thi', shortLabel: 'Bước 4: Xuất Đề Thi', icon: Database, iconStyle: 'bg-purple-50 text-purple-600 border-purple-200' };
    case 'support':
      return { label: 'Trung tâm Hỗ trợ Kỹ thuật', shortLabel: 'Hỗ trợ', icon: LifeBuoy, iconStyle: 'bg-emerald-50 text-emerald-700 border-emerald-200' };
    default:
      return { label: 'QuizGen AI', shortLabel: 'QuizGen AI', icon: Cpu, iconStyle: 'bg-slate-100 text-slate-700 border-slate-200' };
  }
}
