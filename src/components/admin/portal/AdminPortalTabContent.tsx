import React from 'react';
import {
  Users,
  Activity,
  Cpu,
  Server,
  Layers,
  CreditCard,
  Shield,
  GraduationCap,
} from 'lucide-react';
import { UserProfile, SecurityAuditLog, UserRole } from '../../../types';
import { SystemThemeId } from '../../../types/theme';
import {
  AdminOverviewTab,
  AdminUsersTab,
  AdminRbacTab,
  AdminServicesTab,
  AdminAuditTab,
  AdminPaymentsTab,
  AdminThemesTab,
  AdminSupportTab,
  AdminSystemTokenSection,
  AdminSubTabBar,
  MicroserviceStatus,
  VmHardwareMetrics,
  RealOverviewKPIs,
  ExamComplianceData,
  PlanItem,
  OrderItem,
  PaymentOverviewData,
  RevenueBreakdownData,
} from '..';
import { AdminCommunityTab } from '../AdminCommunityTab';
import { AdminMoodleInstitutionsPanel } from '../AdminMoodleInstitutionsPanel';
import { AdminPipelineAndWorkerView } from '../infra/AdminPipelineAndWorkerView';
import { AdminQuantaObservatoryTab } from '../quanta/AdminQuantaObservatoryTab';
import { AdminPortalAcademicSection } from './AdminPortalAcademicSection';
import type { UserDetailsTabId } from './useAdminUserActions';

interface AdminPortalTabContentProps {
  activeTab: any;
  setActiveTab: (tab: any) => void;
  currentUser: UserProfile | null;
  isCurrentRootAdmin: boolean;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  librarySubView: 'library' | 'moderation' | 'quarantine' | 'policy';
  setLibrarySubView: (v: 'library' | 'moderation' | 'quarantine' | 'policy') => void;
  quarantinePendingCount: number;
  setQuarantinePendingCount: (n: number) => void;
  setShowSecretAuthModal: (v: boolean) => void;
  usersList: UserProfile[];
  auditLogs: SecurityAuditLog[];
  overviewKpis: RealOverviewKPIs | null;
  complianceData: ExamComplianceData | null;
  paymentData: PaymentOverviewData | null;
  revenueBreakdown: RevenueBreakdownData | null;
  servicesStatus: MicroserviceStatus[];
  servicesLastUpdated: string | null;
  isCheckingServices: boolean;
  vmMetrics: VmHardwareMetrics | null;
  isFetchingVmMetrics: boolean;
  pipelineTasks: any[];
  pipelineSummary: any | null;
  isLoadingPipelines: boolean;
  isRetryingTaskId: string | null;
  isCancelingTaskId: string | null;
  isLoading: boolean;
  isLoadingUserDetails: boolean;
  approvingOrderId: string | null;
  rejectingOrderId: string | null;
  loadAllRealData: () => Promise<void>;
  handlePingServices: () => Promise<void>;
  fetchVmMetrics: (silent?: boolean) => Promise<void>;
  fetchLivePipelines: (silent?: boolean) => Promise<void>;
  handleRetryPipeline: (task: any) => Promise<void>;
  handleCancelPipeline: (task: any) => Promise<void>;
  setShowAddUserModal: (v: boolean) => void;
  handleOpenLockModal: (target: UserProfile) => void;
  handleUnlockUser: (target: UserProfile) => Promise<void>;
  handleChangeRole: (target: UserProfile, newRole: UserRole) => Promise<void>;
  handleDeleteUser: (target: UserProfile, reason?: string) => Promise<void>;
  handleRestoreUser: (target: UserProfile) => Promise<void>;
  handlePermanentDeleteUser: (target: UserProfile) => Promise<void>;
  handleViewUserDetails: (target: UserProfile | string, initialTab?: UserDetailsTabId) => Promise<void>;
  setEditingPlan: (plan: PlanItem | null) => void;
  handleApproveOrder: (order: OrderItem) => Promise<void>;
  handleRejectOrder: (order: OrderItem, reason: string) => Promise<void>;
  currentTheme: any;
  activeThemeId: SystemThemeId;
  showParticles: boolean;
  toggleParticles: () => void;
  isLoadingTheme: boolean;
  themeLastUpdated: string | null;
  activatingThemeId: SystemThemeId | null;
  handleActivateTheme: (themeId: SystemThemeId) => Promise<void>;
}

export const AdminPortalTabContent: React.FC<AdminPortalTabContentProps> = ({
  activeTab,
  setActiveTab,
  currentUser,
  isCurrentRootAdmin,
  onShowToast,
  librarySubView,
  setLibrarySubView,
  quarantinePendingCount,
  setQuarantinePendingCount,
  setShowSecretAuthModal,
  usersList,
  auditLogs,
  overviewKpis,
  complianceData,
  paymentData,
  revenueBreakdown,
  servicesStatus,
  servicesLastUpdated,
  isCheckingServices,
  vmMetrics,
  isFetchingVmMetrics,
  pipelineTasks,
  pipelineSummary,
  isLoadingPipelines,
  isRetryingTaskId,
  isCancelingTaskId,
  isLoading,
  isLoadingUserDetails,
  approvingOrderId,
  rejectingOrderId,
  loadAllRealData,
  handlePingServices,
  fetchVmMetrics,
  fetchLivePipelines,
  handleRetryPipeline,
  handleCancelPipeline,
  setShowAddUserModal,
  handleOpenLockModal,
  handleUnlockUser,
  handleChangeRole,
  handleDeleteUser,
  handleRestoreUser,
  handlePermanentDeleteUser,
  handleViewUserDetails,
  setEditingPlan,
  handleApproveOrder,
  handleRejectOrder,
  currentTheme,
  activeThemeId,
  showParticles,
  toggleParticles,
  isLoadingTheme,
  themeLastUpdated,
  activatingThemeId,
  handleActivateTheme,
}) => {
  const activeDirectoryUsers = usersList.filter((u) => u.status !== 'deleted');
  const adminCount = overviewKpis?.adminsCount ?? activeDirectoryUsers.filter((u) => u.role === 'admin').length;
  const hodCount = overviewKpis?.hodCount ?? activeDirectoryUsers.filter((u) => u.role === 'head_of_department').length;
  const lecCount = overviewKpis?.lecturerCount ?? activeDirectoryUsers.filter((u) => u.role === 'lecturer').length;
  const studentCount = activeDirectoryUsers.filter((u) => u.role === 'student').length;
  const totalDocs = overviewKpis?.totalDocuments ?? 0;
  const totalQuestions = overviewKpis?.totalQuestionBank ?? 0;
  const totalExams = overviewKpis?.totalApprovedExams ?? 0;

  return (
    <>
      {activeTab === 'overview' && (
        <AdminOverviewTab
          usersList={usersList}
          servicesStatus={servicesStatus}
          servicesLastUpdated={servicesLastUpdated}
          auditLogs={auditLogs}
          overviewKpis={overviewKpis}
          quarantinePendingCount={quarantinePendingCount}
          isLoading={isLoading}
          loadAllRealData={loadAllRealData}
          setActiveTab={setActiveTab}
          onOpenLibraryPolicy={() => {
            setLibrarySubView('policy');
            setActiveTab('library');
          }}
          onOpenQuarantine={() => {
            setLibrarySubView('quarantine');
            setActiveTab('library');
          }}
          onOpenSecretCommand={() => setShowSecretAuthModal(true)}
          onInspectUserEmailOrId={(uidOrEmail) => handleViewUserDetails(uidOrEmail)}
          actorEmail={currentUser?.email}
        />
      )}

      {activeTab === 'quanta_observatory' && (
        <AdminQuantaObservatoryTab onShowToast={onShowToast} />
      )}

      {(activeTab === 'services' || activeTab === 'pipeline_monitor' || activeTab === 'lms_moodle') && (
        <div className="space-y-4">
          <AdminSubTabBar
            sectionLabel="Hạ tầng & Tác vụ"
            items={[
              { id: 'services', label: 'Máy chủ & Dịch vụ', testId: 'admin-subtab-services-infra-btn', icon: Server, active: activeTab === 'services', onClick: () => setActiveTab('services') },
              { id: 'pipeline_monitor', label: 'Tiến trình & Worker GPU', testId: 'admin-subtab-services-pipeline-btn', icon: Activity, badge: pipelineSummary?.activePipelines || 0, active: activeTab === 'pipeline_monitor', onClick: () => setActiveTab('pipeline_monitor') },
              { id: 'lms_moodle', label: 'Tích hợp LMS (Moodle)', testId: 'admin-subtab-services-lms-btn', icon: GraduationCap, active: activeTab === 'lms_moodle', onClick: () => setActiveTab('lms_moodle') },
            ]}
          />
          {activeTab === 'services' ? (
            <AdminServicesTab
              servicesStatus={servicesStatus}
              servicesLastUpdated={servicesLastUpdated}
              isCheckingServices={isCheckingServices}
              handlePingServices={handlePingServices}
              vmMetrics={vmMetrics}
              isFetchingVmMetrics={isFetchingVmMetrics}
              onRefreshVmMetrics={() => void fetchVmMetrics(false)}
              onOpenPipelineMonitor={() => setActiveTab('pipeline_monitor')}
              pipelineSummary={pipelineSummary}
              pipelineTasks={pipelineTasks}
              onShowToast={onShowToast}
            />
          ) : activeTab === 'pipeline_monitor' ? (
            <AdminPipelineAndWorkerView
              pipelineTasks={pipelineTasks}
              pipelineSummary={pipelineSummary}
              isLoadingPipelines={isLoadingPipelines}
              fetchLivePipelines={fetchLivePipelines}
              handleRetryPipeline={handleRetryPipeline}
              handleCancelPipeline={handleCancelPipeline}
              isRetryingTaskId={isRetryingTaskId}
              isCancelingTaskId={isCancelingTaskId}
              onOpenLibrary={() => {
                setLibrarySubView('library');
                setActiveTab('library');
              }}
              onShowToast={onShowToast}
            />
          ) : (
            <AdminMoodleInstitutionsPanel onShowToast={onShowToast} />
          )}
        </div>
      )}

      {(activeTab === 'users' || activeTab === 'rbac' || activeTab === 'audit') && (
        <div className="space-y-4">
          <AdminSubTabBar
            sectionLabel="Người dùng & An ninh"
            items={[
              { id: 'users', label: 'Danh bạ Users', testId: 'admin-subtab-users-list-btn', icon: Users, badge: activeDirectoryUsers.length, active: activeTab === 'users', onClick: () => setActiveTab('users') },
              { id: 'rbac', label: 'Phân quyền RBAC', testId: 'admin-subtab-users-rbac-btn', icon: Layers, active: activeTab === 'rbac', onClick: () => setActiveTab('rbac') },
              { id: 'audit', label: 'Nhật ký An ninh (Audit)', testId: 'admin-subtab-users-audit-btn', icon: Shield, badge: auditLogs.length, active: activeTab === 'audit', onClick: () => setActiveTab('audit') },
            ]}
          />
          {activeTab === 'users' ? (
            <AdminUsersTab
              usersList={usersList}
              currentUser={currentUser}
              isCurrentRootAdmin={isCurrentRootAdmin}
              isLoadingUserDetails={isLoadingUserDetails}
              setShowAddUserModal={setShowAddUserModal}
              handleOpenLockModal={handleOpenLockModal}
              handleUnlockUser={handleUnlockUser}
              handleChangeRole={handleChangeRole}
              handleDeleteUser={handleDeleteUser}
              handleRestoreUser={handleRestoreUser}
              handlePermanentDeleteUser={handlePermanentDeleteUser}
              handleViewUserDetails={handleViewUserDetails}
              onReloadUsers={loadAllRealData}
              onShowToast={onShowToast}
            />
          ) : activeTab === 'rbac' ? (
            <AdminRbacTab
              lecCount={lecCount}
              hodCount={hodCount}
              studentCount={studentCount}
              adminCount={adminCount}
              actorEmail={currentUser?.email}
              onShowToast={onShowToast}
            />
          ) : (
            <AdminAuditTab
              auditLogs={auditLogs}
              isLoading={isLoading}
              loadAllRealData={loadAllRealData}
            />
          )}
        </div>
      )}

      {(activeTab === 'payments' || activeTab === 'tokens') && (
        <div className="space-y-4">
          <AdminSubTabBar
            sectionLabel="Tài chính & Token AI"
            items={[
              {
                id: 'payments',
                label: 'Gói cước & Doanh thu',
                testId: 'admin-subtab-finance-payments-btn',
                icon: CreditCard,
                active: activeTab === 'payments',
                onClick: () => setActiveTab('payments'),
              },
              {
                id: 'tokens',
                label: 'Token AI toàn hệ thống',
                testId: 'admin-subtab-finance-tokens-btn',
                icon: Cpu,
                active: activeTab === 'tokens',
                onClick: () => setActiveTab('tokens'),
              },
            ]}
          />
          {activeTab === 'tokens' ? (
            <AdminSystemTokenSection
              actorEmail={currentUser?.email}
              onInspectUser={(uid) => handleViewUserDetails(uid, 'tokens')}
              onShowToast={onShowToast}
            />
          ) : (
            <AdminPaymentsTab
              paymentData={paymentData}
              isLoading={isLoading}
              loadAllRealData={loadAllRealData}
              setEditingPlan={setEditingPlan}
              handleApproveOrder={handleApproveOrder}
              approvingOrderId={approvingOrderId}
              handleRejectOrder={handleRejectOrder}
              rejectingOrderId={rejectingOrderId}
              revenueBreakdown={revenueBreakdown}
              actorEmail={currentUser?.email}
              onShowToast={onShowToast}
            />
          )}
        </div>
      )}

      {(activeTab === 'exams' || activeTab === 'library') && (
        <AdminPortalAcademicSection
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          currentUser={currentUser}
          onShowToast={onShowToast}
          librarySubView={librarySubView}
          setLibrarySubView={setLibrarySubView}
          quarantinePendingCount={quarantinePendingCount}
          setQuarantinePendingCount={setQuarantinePendingCount}
          complianceData={complianceData}
          isLoading={isLoading}
          totalExams={totalExams}
          totalDocs={totalDocs}
          totalQuestions={totalQuestions}
        />
      )}

      {activeTab === 'themes' && (
        <AdminThemesTab
          currentTheme={currentTheme}
          activeThemeId={activeThemeId}
          showParticles={showParticles}
          toggleParticles={toggleParticles}
          isLoadingTheme={isLoadingTheme}
          themeLastUpdated={themeLastUpdated}
          activatingThemeId={activatingThemeId}
          handleActivateTheme={handleActivateTheme}
        />
      )}

      {(activeTab === 'community' || activeTab === 'forum' || activeTab === 'qgroup') && (
        <AdminCommunityTab
          initialSubTab={activeTab === 'qgroup' ? 'qgroup' : 'forum'}
          actorEmail={currentUser?.email}
          actorName={currentUser?.fullName}
          onShowToast={onShowToast}
        />
      )}

      {activeTab === 'support' && (
        <AdminSupportTab
          currentUser={currentUser}
          onShowToast={onShowToast}
        />
      )}
    </>
  );
};
