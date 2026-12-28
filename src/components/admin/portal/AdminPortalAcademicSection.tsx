import React from 'react';
import {
  ShieldCheck,
  Database,
  BookOpen,
  ShieldAlert,
} from 'lucide-react';
import { UserProfile } from '../../../types';
import {
  AdminLibraryTab,
  AdminExamsTab,
  AdminSubTabBar,
  ExamComplianceData,
} from '..';

interface AdminPortalAcademicSectionProps {
  activeTab: any;
  setActiveTab: (tab: any) => void;
  currentUser: UserProfile | null;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  librarySubView: 'library' | 'moderation' | 'quarantine' | 'policy';
  setLibrarySubView: (v: 'library' | 'moderation' | 'quarantine' | 'policy') => void;
  quarantinePendingCount: number;
  setQuarantinePendingCount: (n: number) => void;
  complianceData: ExamComplianceData | null;
  isLoading: boolean;
  totalExams: number;
  totalDocs: number;
  totalQuestions: number;
}

export const AdminPortalAcademicSection: React.FC<AdminPortalAcademicSectionProps> = ({
  activeTab,
  setActiveTab,
  currentUser,
  onShowToast,
  librarySubView,
  setLibrarySubView,
  quarantinePendingCount,
  setQuarantinePendingCount,
  complianceData,
  isLoading,
  totalExams,
  totalDocs,
  totalQuestions,
}) => (
  <div className="space-y-4">
    <AdminSubTabBar
      sectionLabel="Đề thi & Giáo trình"
      items={[
        {
          id: 'exams',
          label: 'Kho Đề thi & Bloom',
          testId: 'admin-subtab-academic-exams-btn',
          icon: Database,
          badge: totalExams,
          active: activeTab === 'exams',
          onClick: () => setActiveTab('exams'),
        },
        {
          id: 'library',
          label: 'Thư viện Giáo trình & RAG',
          testId: 'admin-subtab-academic-library-btn',
          icon: BookOpen,
          badge: totalDocs,
          active: activeTab === 'library' && librarySubView === 'library',
          onClick: () => {
            setLibrarySubView('library');
            setActiveTab('library');
          },
        },
        {
          id: 'moderation',
          label: 'Duyệt chia sẻ chung',
          testId: 'admin-subtab-academic-moderation-btn',
          icon: ShieldCheck,
          active: activeTab === 'library' && librarySubView === 'moderation',
          onClick: () => {
            setLibrarySubView('moderation');
            setActiveTab('library');
          },
        },
        {
          id: 'quarantine',
          label: 'Kiểm duyệt Rác & Khiếu nại',
          testId: 'admin-subtab-academic-quarantine-btn',
          icon: ShieldAlert,
          badge: quarantinePendingCount > 0 ? quarantinePendingCount : undefined,
          active: activeTab === 'library' && librarySubView === 'quarantine',
          onClick: () => {
            setLibrarySubView('quarantine');
            setActiveTab('library');
          },
        },
        {
          id: 'policy',
          label: 'Chính sách Upload & Bảo vệ',
          testId: 'admin-subtab-academic-policy-btn',
          icon: ShieldCheck,
          active: activeTab === 'library' && librarySubView === 'policy',
          onClick: () => {
            setLibrarySubView('policy');
            setActiveTab('library');
          },
        },
      ]}
    />
    {activeTab === 'library' ? (
      <AdminLibraryTab
        isLoading={isLoading}
        actorEmail={currentUser?.email}
        subViewOverride={librarySubView}
        onSubViewChange={setLibrarySubView}
        hideViewTabs
        onShowToast={onShowToast}
        onQuarantinePendingCountChange={setQuarantinePendingCount}
        onOpenPaymentsPlans={() => setActiveTab('payments')}
      />
    ) : (
      <AdminExamsTab
        complianceData={complianceData}
        totalQuestions={totalQuestions}
        isLoading={isLoading}
        hideLibraryShortcut
        actorEmail={currentUser?.email}
        onShowToast={onShowToast}
      />
    )}
  </div>
);
