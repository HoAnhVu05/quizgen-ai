import React, { useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { UserProfile, ScreenId } from '../types';
import { apiClient, API_BASE } from '../services/apiClient';
import { AdminQuantaCopilot } from './admin/copilot/AdminQuantaCopilot';
import {
  QuickHealthModal,
  QuickThemeModal,
  MicroserviceStatus,
  RealOverviewKPIs,
  ExamComplianceData,
  PlanItem,
  OrderItem,
  PaymentOverviewData,
  RevenueBreakdownData,
} from './admin';
import { SecretCommandAuthModal } from './admin/SecretCommandAuthModal';
import { AdminSecretCommandCenterScreen } from './admin/AdminSecretCommandCenterScreen';
import {
  AdminConfirmAction,
  AdminPortalTab,
  useAdminPortalData,
} from './admin/portal/useAdminPortalData';
import { useAdminBillingActions } from './admin/portal/useAdminBillingActions';
import { useAdminUserActions } from './admin/portal/useAdminUserActions';
import { AdminPortalTabContent } from './admin/portal/AdminPortalTabContent';
import { AdminEditPlanModal } from './admin/portal/AdminEditPlanModal';
import { AdminLockUserModal } from './admin/portal/AdminLockUserModal';
import { AdminAddUserModal } from './admin/portal/AdminAddUserModal';
import { AdminUserDetailModal } from './admin/portal/AdminUserDetailModal';
import { AdminPortalConfirmModal } from './admin/portal/AdminPortalConfirmModal';

interface AdminPortalScreenProps {
  currentUser: UserProfile | null;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
  activeTab?: string;
  onTabChange?: (tab: string) => void;
  onCurrentUserChange?: (user: UserProfile) => void;
}

export type {
  MicroserviceStatus,
  RealOverviewKPIs,
  ExamComplianceData,
  PlanItem,
  OrderItem,
  PaymentOverviewData,
  RevenueBreakdownData,
};

export const AdminPortalScreen: React.FC<AdminPortalScreenProps> = ({
  currentUser,
  onNavigate,
  onShowToast,
  activeTab: externalTab,
  onTabChange: externalSetTab,
  onCurrentUserChange,
}) => {
  const ROOT_ADMIN_EMAIL = 'quizgen.ai.team@gmail.com';
  const isCurrentRootAdmin = (currentUser?.email || '').toLowerCase() === ROOT_ADMIN_EMAIL;

  const [internalTab, setInternalTab] = useState<AdminPortalTab>('overview');
  const activeTab = (externalTab as any) || internalTab;
  const setActiveTab = (tab: any) => {
    setInternalTab(tab);
    if (externalSetTab) externalSetTab(tab);
  };

  // Modal & sub-view coordination state
  const [showSecretAuthModal, setShowSecretAuthModal] = useState(false);
  const [isSecretCommandCenterOpen, setIsSecretCommandCenterOpen] = useState(false);
  const [showQuickHealthModal, setShowQuickHealthModal] = useState(false);
  const [showQuickThemeModal, setShowQuickThemeModal] = useState(false);
  const [confirmAction, setConfirmAction] = useState<AdminConfirmAction | null>(null);
  const [isConfirmBusy, setIsConfirmBusy] = useState(false);
  const [librarySubView, setLibrarySubView] = useState<'library' | 'moderation' | 'quarantine' | 'policy'>('library');

  const data = useAdminPortalData({
    currentUser,
    onShowToast,
    activeTab,
    setActiveTab,
    showQuickHealthModal,
    setShowQuickHealthModal,
    setShowQuickThemeModal,
    setShowSecretAuthModal,
    setConfirmAction,
  });

  const billing = useAdminBillingActions({
    onShowToast,
    loadAllRealData: data.loadAllRealData,
    setConfirmAction,
  });

  const users = useAdminUserActions({
    currentUser,
    isCurrentRootAdmin,
    rootAdminEmail: ROOT_ADMIN_EMAIL,
    onNavigate,
    onShowToast,
    onCurrentUserChange,
    loadAllRealData: data.loadAllRealData,
  });

  return (
    <div
      className="flex-1 overflow-y-auto bg-[#f0f4f8] p-5 sm:p-6 space-y-5 sm:space-y-6 transition-colors duration-300"
      style={
        data.activeThemeId !== 'default'
          ? {
              background: `linear-gradient(180deg, ${data.currentTheme.colors.primary}0a 0%, #f0f4f8 220px, #f0f4f8 100%)`,
            }
          : undefined
      }
    >
      {data.loadError && (
        <div
          data-testid="admin-portal-load-error-banner"
          className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-800"
        >
          <span className="inline-flex items-center gap-2 font-medium">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>{data.loadError}</span>
          </span>
          <button
            type="button"
            data-testid="admin-portal-retry-load-btn"
            disabled={data.isLoading}
            onClick={() => void data.loadAllRealData()}
            className="inline-flex items-center gap-1.5 h-7 px-3 rounded-lg bg-white hover:bg-amber-100 border border-amber-300 text-[11px] font-bold text-amber-900 cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${data.isLoading ? 'animate-spin' : ''}`} />
            <span>Thử lại ngay</span>
          </button>
        </div>
      )}

      <AdminPortalTabContent
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        currentUser={currentUser}
        isCurrentRootAdmin={isCurrentRootAdmin}
        onShowToast={onShowToast}
        librarySubView={librarySubView}
        setLibrarySubView={setLibrarySubView}
        quarantinePendingCount={data.quarantinePendingCount}
        setQuarantinePendingCount={data.setQuarantinePendingCount}
        setShowSecretAuthModal={setShowSecretAuthModal}
        usersList={data.usersList}
        auditLogs={data.auditLogs}
        overviewKpis={data.overviewKpis}
        complianceData={data.complianceData}
        paymentData={data.paymentData}
        revenueBreakdown={data.revenueBreakdown}
        servicesStatus={data.servicesStatus}
        servicesLastUpdated={data.servicesLastUpdated}
        isCheckingServices={data.isCheckingServices}
        vmMetrics={data.vmMetrics}
        isFetchingVmMetrics={data.isFetchingVmMetrics}
        pipelineTasks={data.pipelineTasks}
        pipelineSummary={data.pipelineSummary}
        isLoadingPipelines={data.isLoadingPipelines}
        isRetryingTaskId={data.isRetryingTaskId}
        isCancelingTaskId={data.isCancelingTaskId}
        isLoading={data.isLoading}
        isLoadingUserDetails={users.isLoadingUserDetails}
        approvingOrderId={billing.approvingOrderId}
        rejectingOrderId={billing.rejectingOrderId}
        loadAllRealData={data.loadAllRealData}
        handlePingServices={data.handlePingServices}
        fetchVmMetrics={data.fetchVmMetrics}
        fetchLivePipelines={data.fetchLivePipelines}
        handleRetryPipeline={data.handleRetryPipeline}
        handleCancelPipeline={data.handleCancelPipeline}
        setShowAddUserModal={users.setShowAddUserModal}
        handleOpenLockModal={users.handleOpenLockModal}
        handleUnlockUser={users.handleUnlockUser}
        handleChangeRole={users.handleChangeRole}
        handleDeleteUser={users.handleDeleteUser}
        handleRestoreUser={users.handleRestoreUser}
        handlePermanentDeleteUser={users.handlePermanentDeleteUser}
        handleViewUserDetails={users.handleViewUserDetails}
        setEditingPlan={billing.setEditingPlan}
        handleApproveOrder={billing.handleApproveOrder}
        handleRejectOrder={billing.handleRejectOrder}
        currentTheme={data.currentTheme}
        activeThemeId={data.activeThemeId}
        showParticles={data.showParticles}
        toggleParticles={data.toggleParticles}
        isLoadingTheme={data.isLoadingTheme}
        themeLastUpdated={data.themeLastUpdated}
        activatingThemeId={data.activatingThemeId}
        handleActivateTheme={data.handleActivateTheme}
      />

      <AdminEditPlanModal
        editingPlan={billing.editingPlan}
        setEditingPlan={billing.setEditingPlan}
        newFeatureText={billing.newFeatureText}
        setNewFeatureText={billing.setNewFeatureText}
        isSavingPlan={billing.isSavingPlan}
        onSubmit={billing.handleSavePlan}
      />

      <AdminLockUserModal
        isOpen={users.showLockModal}
        targetUser={users.targetUserForLock}
        lockType={users.lockType}
        setLockType={users.setLockType}
        lockReason={users.lockReason}
        setLockReason={users.setLockReason}
        lockedUntil={users.lockedUntil}
        setLockedUntil={users.setLockedUntil}
        isSubmittingLock={users.isSubmittingLock}
        onSetPresetMinutes={users.handleSetLockPresetMinutes}
        onClose={() => {
          users.setShowLockModal(false);
          users.setTargetUserForLock(null);
        }}
        onSubmit={users.handleConfirmLockUser}
      />

      <AdminAddUserModal
        isOpen={users.showAddUserModal}
        isCurrentRootAdmin={isCurrentRootAdmin}
        newEmail={users.newEmail}
        setNewEmail={users.setNewEmail}
        newName={users.newName}
        setNewName={users.setNewName}
        newTitle={users.newTitle}
        setNewTitle={users.setNewTitle}
        newDept={users.newDept}
        setNewDept={users.setNewDept}
        newRole={users.newRole}
        setNewRole={users.setNewRole}
        newPass={users.newPass}
        setNewPass={users.setNewPass}
        onClose={() => users.setShowAddUserModal(false)}
        onSubmit={users.handleCreateNewUser}
      />

      <AdminUserDetailModal
        details={users.selectedUserDetails}
        currentUser={currentUser}
        userDetailsTab={users.userDetailsTab}
        setUserDetailsTab={users.setUserDetailsTab}
        onClose={() => users.setSelectedUserDetails(null)}
        onRevokeSingleSession={users.handleRevokeSingleSession}
        onShowToast={onShowToast}
      />

      <SecretCommandAuthModal
        isOpen={showSecretAuthModal}
        userEmail={currentUser?.email}
        userName={currentUser?.fullName || 'Hồ Anh Vũ'}
        onClose={() => setShowSecretAuthModal(false)}
        onSuccess={(method) => {
          setShowSecretAuthModal(false);
          void apiClient.fetch(`${API_BASE}/agent-bridge/session/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              user: currentUser?.email || 'admin@quizgen.ai',
              authMethod: method || 'biometric',
            }),
          });
          setIsSecretCommandCenterOpen(true);
        }}
      />

      {isSecretCommandCenterOpen && (
        <AdminSecretCommandCenterScreen
          currentUser={currentUser}
          onExit={() => {
            void apiClient.fetch(`${API_BASE}/agent-bridge/session/stop`, { method: 'POST' });
            setIsSecretCommandCenterOpen(false);
          }}
        />
      )}

      <QuickHealthModal
        isOpen={showQuickHealthModal}
        onClose={() => setShowQuickHealthModal(false)}
        servicesStatus={data.servicesStatus}
        isChecking={data.isCheckingServices}
        onRefresh={data.handlePingServices}
        vmMetrics={data.vmMetrics}
        onOpenFullServices={() => {
          setShowQuickHealthModal(false);
          setActiveTab('services');
        }}
      />

      <QuickThemeModal
        isOpen={showQuickThemeModal}
        onClose={() => setShowQuickThemeModal(false)}
        currentUserEmail={currentUser?.email}
      />

      <AdminPortalConfirmModal
        confirmAction={confirmAction}
        isConfirmBusy={isConfirmBusy}
        setIsConfirmBusy={setIsConfirmBusy}
        onClose={() => setConfirmAction(null)}
      />

      {!isSecretCommandCenterOpen && (
        <AdminQuantaCopilot
          currentUser={currentUser}
          activeTab={activeTab}
          onShowToast={onShowToast}
        />
      )}
    </div>
  );
};

export default AdminPortalScreen;
