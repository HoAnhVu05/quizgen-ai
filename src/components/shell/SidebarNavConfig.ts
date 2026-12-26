import React from 'react';
import {
  Activity,
  CheckSquare,
  Clock,
  CreditCard,
  Database,
  LayoutDashboard,
  LifeBuoy,
  MessageSquare,
  Server,
  Sparkles,
  UploadCloud,
  Users,
} from 'lucide-react';
import { ScreenId } from '../../types';

export interface SidebarNavItem {
  id: ScreenId;
  adminSubTab?: string;
  label: string;
  stepTag?: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: number | string;
}

export const ADMIN_GROUP_TABS: Record<string, string[]> = {
  overview: ['overview', 'themes', 'secret_command'],
  services: ['services', 'pipeline_monitor'],
  quanta_observatory: ['quanta_observatory'],
  users: ['users', 'rbac', 'audit', 'security'],
  payments: ['payments', 'tokens'],
  exams: ['exams', 'library'],
  community: ['community', 'forum', 'qgroup'],
  support: ['support'],
};

export const ADMIN_NAV_ITEMS: SidebarNavItem[] = [
  { id: 'admin_portal', adminSubTab: 'overview', label: 'Tổng quan', icon: Activity },
  { id: 'admin_portal', adminSubTab: 'services', label: 'Hạ tầng & Tác vụ', icon: Server },
  { id: 'admin_portal', adminSubTab: 'quanta_observatory', label: 'Quanta AI & Kiểm định', icon: Sparkles },
  { id: 'admin_portal', adminSubTab: 'users', label: 'Người dùng & An ninh', icon: Users },
  { id: 'admin_portal', adminSubTab: 'payments', label: 'Tài chính & Token AI', icon: CreditCard },
  { id: 'admin_portal', adminSubTab: 'exams', label: 'Đề thi & Giáo trình', icon: Database },
  { id: 'admin_portal', adminSubTab: 'community', label: 'Diễn đàn & Q-Group', icon: MessageSquare },
  { id: 'admin_portal', adminSubTab: 'support', label: 'Hỗ trợ kỹ thuật', icon: LifeBuoy },
];

export const LECTURER_PRIMARY_ITEMS: SidebarNavItem[] = [
  { id: 'dashboard', label: 'Tổng quan Học thuật', icon: LayoutDashboard },
  { id: 'qgroup', label: 'Hội nhóm Q-Group', icon: Users },
  { id: 'forum', label: 'Diễn đàn', icon: MessageSquare },
];

export function buildLecturerWorkflowSteps(pendingReviewCount: number): SidebarNavItem[] {
  return [
    { id: 'upload', stepTag: 'Bước 1', label: 'Kho Giáo trình Môn học', icon: UploadCloud },
    { id: 'generate', stepTag: 'Bước 2', label: 'Sinh Câu hỏi AI (Bloom)', icon: Sparkles },
    {
      id: 'review',
      stepTag: 'Bước 3',
      label: 'Đối soát & Biên tập Đề',
      icon: CheckSquare,
      badge: pendingReviewCount > 0 ? pendingReviewCount : undefined,
    },
    { id: 'bank', stepTag: 'Bước 4', label: 'Đóng gói & Xuất Đề Thi', icon: Database },
  ];
}

export const STUDENT_NAV_ITEMS = [
  { id: 'overview' as const, label: 'Tổng quan Học tập', icon: LayoutDashboard },
  { id: 'groups' as const, label: 'Nhóm Học tập & Thi thử', icon: Users },
  { id: 'history' as const, label: 'Lịch sử & Xem lại', icon: Clock },
  { id: 'support' as const, label: 'Hỗ trợ kỹ thuật', icon: LifeBuoy },
];

export const FOCUSED_WORKFLOW_SCREENS = new Set<ScreenId>(['upload', 'generate', 'review', 'bank']);
