import { useState, useEffect } from 'react';
import { UserProfile, SecurityAuditLog } from '../../../types';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { useTheme } from '../../../context/ThemeContext';
import { SYSTEM_THEMES, SystemThemeId } from '../../../types/theme';
import { useQuantaAction } from '../../../hooks/useQuantaAction';
import {
  RealOverviewKPIs,
  ExamComplianceData,
  PaymentOverviewData,
  RevenueBreakdownData,
} from '../adminTypes';
import { useAdminPipelineAndHealth } from './useAdminPipelineAndHealth';

export type AdminPortalTab =
  | 'overview'
  | 'pipeline_monitor'
  | 'quanta_observatory'
  | 'users'
  | 'tokens'
  | 'library'
  | 'services'
  | 'security'
  | 'audit'
  | 'exams'
  | 'community'
  | 'forum'
  | 'qgroup'
  | 'rbac'
  | 'payments'
  | 'themes'
  | 'support';

export interface AdminConfirmAction {
  title: string;
  message: string;
  confirmLabel: string;
  tone: 'danger' | 'primary';
  onConfirm: () => Promise<void> | void;
}

interface UseAdminPortalDataParams {
  currentUser: UserProfile | null;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  activeTab: any;
  setActiveTab: (tab: any) => void;
  showQuickHealthModal: boolean;
  setShowQuickHealthModal: (v: boolean) => void;
  setShowQuickThemeModal: (v: boolean) => void;
  setShowSecretAuthModal: (v: boolean) => void;
  setConfirmAction: (action: AdminConfirmAction | null) => void;
}

export function useAdminPortalData({
  currentUser,
  onShowToast,
  activeTab,
  setActiveTab,
  showQuickHealthModal,
  setShowQuickHealthModal,
  setShowQuickThemeModal,
  setShowSecretAuthModal,
  setConfirmAction,
}: UseAdminPortalDataParams) {
  const [quarantinePendingCount, setQuarantinePendingCount] = useState<number>(0);

  const health = useAdminPipelineAndHealth({
    activeTab,
    showQuickHealthModal,
    onShowToast,
    setConfirmAction,
  });

  useEffect(() => {
    let active = true;
    void apiClient
      .get<{ summary?: { appealingCount?: number } }>('/documents/admin/quarantine?filter_status=appealing')
      .then((res) => {
        if (active && typeof res?.summary?.appealingCount === 'number') {
          setQuarantinePendingCount(res.summary.appealingCount);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [activeTab]);

  useEffect(() => {
    if (activeTab === 'secret_command') {
      setShowSecretAuthModal(true);
      setActiveTab('overview');
    } else if (activeTab === 'themes') {
      setShowQuickThemeModal(true);
      setActiveTab('overview');
    }
  }, [activeTab]);

  const {
    currentTheme,
    activeThemeId,
    setTheme,
    showParticles,
    toggleParticles,
    isLoadingTheme,
    themeLastUpdated,
  } = useTheme();
  const [activatingThemeId, setActivatingThemeId] = useState<SystemThemeId | null>(null);

  const handleActivateTheme = async (themeId: SystemThemeId) => {
    setActivatingThemeId(themeId);
    try {
      const success = await setTheme(themeId, currentUser?.email || 'admin@uth.edu.vn');
      if (success) {
        onShowToast('success', 'Đổi Giao Diện Thành Công', `Đã kích hoạt giao diện "${SYSTEM_THEMES[themeId].name}" trên toàn bộ hệ thống QuizGen AI.`);
      } else {
        onShowToast('error', 'Lỗi Đồng Bộ', 'Không thể lưu cấu hình theme vào CSDL admin.db.');
      }
    } finally {
      setActivatingThemeId(null);
    }
  };

  const [isLoading, setIsLoading] = useState(false);
  const [usersList, setUsersList] = useState<UserProfile[]>([]);
  const [auditLogs, setAuditLogs] = useState<SecurityAuditLog[]>([]);
  const [overviewKpis, setOverviewKpis] = useState<RealOverviewKPIs | null>(null);
  const [complianceData, setComplianceData] = useState<ExamComplianceData | null>(null);
  const [paymentData, setPaymentData] = useState<PaymentOverviewData | null>(null);
  const [revenueBreakdown, setRevenueBreakdown] = useState<RevenueBreakdownData | null>(null);

  const loadAllRealData = async () => {
    setIsLoading(true);
    try {
      const [overviewRes, usersRes, logsRes, examsRes, paymentRes, revenueRes, healthRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/admin/overview`).catch(() => null),
        apiClient.fetch(`${API_BASE}/admin/users`).catch(() => null),
        apiClient.fetch(`${API_BASE}/admin/audit/logs`).catch(() => null),
        apiClient.fetch(`${API_BASE}/admin/exams/compliance`).catch(() => null),
        apiClient.fetch(`${API_BASE}/payment/admin/overview`).catch(() => null),
        apiClient.fetch(`${API_BASE}/payment/admin/revenue-breakdown`).catch(() => null),
        apiClient.fetch(`${API_BASE}/admin/services/health`).catch(() => null),
      ]);

      if (overviewRes && overviewRes.ok) {
        const oData = await overviewRes.json();
        if (oData && oData.kpis) setOverviewKpis(oData.kpis);
      }
      if (usersRes && usersRes.ok) {
        const uData = await usersRes.json();
        if (Array.isArray(uData)) setUsersList(uData);
      }
      if (logsRes && logsRes.ok) {
        const lData = await logsRes.json();
        if (Array.isArray(lData)) setAuditLogs(lData);
      }
      if (examsRes && examsRes.ok) setComplianceData(await examsRes.json());
      if (paymentRes && paymentRes.ok) setPaymentData(await paymentRes.json());
      if (revenueRes && revenueRes.ok) setRevenueBreakdown(await revenueRes.json());
      if (healthRes && healthRes.ok) {
        const hData = await healthRes.json();
        if (Array.isArray(hData.services) && hData.services.length > 0) {
          health.setServicesStatus(hData.services);
          health.setServicesLastUpdated(new Date().toLocaleTimeString('vi-VN', { hour12: false }));
        }
      }
    } catch (err) {
      console.error('[ADMIN PORTAL] Lỗi tải dữ liệu thực tế:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    void loadAllRealData();
  }, []);

  useQuantaAction('ADMIN_SET_TAB', (payload: any) => {
    const targetTab = String(payload?.tab || 'overview');
    if (targetTab === 'themes') {
      setShowQuickThemeModal(true);
      return;
    }
    if (targetTab === 'secret_command') {
      setShowSecretAuthModal(true);
      return;
    }
    setActiveTab(targetTab);
  });

  useQuantaAction('ADMIN_RELOAD_DATA', async () => {
    await loadAllRealData();
    window.dispatchEvent(new CustomEvent('admin:reload-charts'));
  });

  useQuantaAction('ADMIN_PING_SERVICES', async (payload: any) => {
    if (payload?.openModal !== false) setShowQuickHealthModal(true);
    await health.refreshServicesHealth(false);
  });

  useQuantaAction('ADMIN_ACTIVATE_THEME', async (payload: any) => {
    await handleActivateTheme(String(payload?.themeId || 'default') as SystemThemeId);
  });

  return {
    ...health,
    quarantinePendingCount,
    setQuarantinePendingCount,
    currentTheme,
    activeThemeId,
    showParticles,
    toggleParticles,
    isLoadingTheme,
    themeLastUpdated,
    activatingThemeId,
    handleActivateTheme,
    isLoading,
    usersList,
    auditLogs,
    overviewKpis,
    complianceData,
    paymentData,
    revenueBreakdown,
    loadAllRealData,
  };
}
