import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  ShieldCheck,
  Users,
  Activity,
  Lock,
  Unlock,
  Search,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  KeyRound,
  RefreshCw,
  Trash2,
  UserCheck,
  Database,
  Server,
  Terminal,
  UserPlus,
  Mail,
  Clock,
  Sparkles,
  ArrowRight,
  Filter,
  Check,
  X,
  RotateCcw,
  Zap,
  Globe,
  Sliders,
  Plus,
  Award,
  Layers,
  FileText,
  Calendar,
  AlertCircle,
  Eye,
  Printer,
  HelpCircle,
  FileCheck,
  CreditCard,
  DollarSign,
  TrendingUp,
  Edit3,
  ExternalLink,
  Crown,
  Copy,
  Package,
  Shield,
  ShieldAlert,
  BookOpen,
  Key,
  Lightbulb,
  Palette,
} from 'lucide-react';
import { UserProfile, SecurityAuditLog, ScreenId, UserRole } from '../types';
import { formatVietnameseDateTime } from '../utils/dateUtils';
import { apiClient, API_BASE } from '../services/apiClient';
import { useTheme } from '../context/ThemeContext';
import { SYSTEM_THEMES, SystemThemeId } from '../types/theme';
import { ThemeCornerSticker, ThemeLogoBadge } from './ThemeStickers';
import { useQuantaAction } from '../hooks/useQuantaAction';
import { AdminQuantaCopilot } from './admin/copilot/AdminQuantaCopilot';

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

import {
  AdminOverviewTab,
  AdminPipelineTab,
  AdminUsersTab,
  AdminLibraryTab,
  AdminRbacTab,
  AdminServicesTab,
  AdminAuditTab,
  AdminExamsTab,
  AdminPaymentsTab,
  AdminThemesTab,
  AdminSupportTab,
  AdminUserPermissionsPanel,
  AdminUserTokenPanel,
  AdminSystemTokenSection,
  AdminSubTabBar,
  QuickHealthModal,
  QuickThemeModal,
  MicroserviceStatus,
  VmHardwareMetrics,
  RealOverviewKPIs,
  ExamComplianceData,
  PlanItem,
  OrderItem,
  PaymentOverviewData,
  RevenueBreakdownData,
} from './admin';
import { SecretCommandAuthModal } from './admin/SecretCommandAuthModal';
import { AdminSecretCommandCenterScreen } from './admin/AdminSecretCommandCenterScreen';
import { AdminCommunityTab } from './admin/AdminCommunityTab';
import { AdminQuantaObservatoryTab } from './admin/quanta/AdminQuantaObservatoryTab';
import { LecturerProofReviewCard } from './admin/LecturerProofReviewCard';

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

  const [internalTab, setInternalTab] = useState<'overview' | 'pipeline_monitor' | 'quanta_observatory' | 'users' | 'tokens' | 'library' | 'services' | 'security' | 'audit' | 'exams' | 'community' | 'forum' | 'qgroup' | 'rbac' | 'payments' | 'themes' | 'support'>('overview');
  const activeTab = (externalTab as any) || internalTab;
  const setActiveTab = (tab: any) => {
    setInternalTab(tab);
    if (externalSetTab) externalSetTab(tab);
  };

  // Secret Command Center State
  const [showSecretAuthModal, setShowSecretAuthModal] = useState(false);
  const [isSecretCommandCenterOpen, setIsSecretCommandCenterOpen] = useState(false);
  const [showQuickHealthModal, setShowQuickHealthModal] = useState(false);
  const [showQuickThemeModal, setShowQuickThemeModal] = useState(false);
  const [confirmAction, setConfirmAction] = useState<{
    title: string;
    message: string;
    confirmLabel: string;
    tone: 'danger' | 'primary';
    onConfirm: () => Promise<void> | void;
  } | null>(null);
  const [isConfirmBusy, setIsConfirmBusy] = useState(false);
  const [vmMetrics, setVmMetrics] = useState<VmHardwareMetrics | null>(null);
  const [isFetchingVmMetrics, setIsFetchingVmMetrics] = useState(false);
  const [librarySubView, setLibrarySubView] = useState<'library' | 'moderation' | 'quarantine' | 'policy'>('library');
  const [quarantinePendingCount, setQuarantinePendingCount] = useState<number>(0);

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

  // ─── Theme Management State (theme engine) ─────────────────────────────────
  const {
    currentTheme,
    activeThemeId,
    setTheme,
    showParticles,
    toggleParticles,
    isLoadingTheme,
    themeLastUpdated,
    themeUpdatedBy,
  } = useTheme();
  const [activatingThemeId, setActivatingThemeId] = useState<SystemThemeId | null>(null);

  const handleActivateTheme = async (themeId: SystemThemeId) => {
    setActivatingThemeId(themeId);
    try {
      const success = await setTheme(themeId, currentUser?.email || 'admin@uth.edu.vn');
      if (success) {
        onShowToast(
          'success',
          'Đổi Giao Diện Thành Công',
          `Đã kích hoạt giao diện "${SYSTEM_THEMES[themeId].name}" trên toàn bộ hệ thống QuizGen AI.`
        );
      } else {
        onShowToast(
          'error',
          'Lỗi Đồng Bộ',
          'Không thể lưu cấu hình theme vào CSDL admin.db.'
        );
      }
    } finally {
      setActivatingThemeId(null);
    }
  };

  const [isLoading, setIsLoading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'lecturer' | 'head_of_department'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'locked' | 'deleted'>('all');
  
  // Real Data States (Zero Mock)
  const [usersList, setUsersList] = useState<UserProfile[]>([]);
  const [auditLogs, setAuditLogs] = useState<SecurityAuditLog[]>([]);
  const [overviewKpis, setOverviewKpis] = useState<RealOverviewKPIs | null>(null);
  const [complianceData, setComplianceData] = useState<ExamComplianceData | null>(null);
  const [auditSeverityFilter, setAuditSeverityFilter] = useState<'all' | 'critical' | 'warning' | 'info'>('all');

  // Payment & Subscription Management State (payment.db)
  const [paymentData, setPaymentData] = useState<PaymentOverviewData | null>(null);
  const [paymentSearch, setPaymentSearch] = useState('');
  const [paymentStatusFilter, setPaymentStatusFilter] = useState<'all' | 'COMPLETED' | 'PENDING' | 'EXPIRED'>('all');
  const [editingPlan, setEditingPlan] = useState<PlanItem | null>(null);
  const [newFeatureText, setNewFeatureText] = useState('');
  const [isSavingPlan, setIsSavingPlan] = useState(false);
  const [approvingOrderId, setApprovingOrderId] = useState<string | null>(null);
  const [rejectingOrderId, setRejectingOrderId] = useState<string | null>(null);
  const [revenueBreakdown, setRevenueBreakdown] = useState<RevenueBreakdownData | null>(null);

  // User 360 Inspection State (Nút Con Mắt Xem Toàn Bộ Hoạt Động)
  const [selectedUserDetails, setSelectedUserDetails] = useState<any | null>(null);
  const [isLoadingUserDetails, setIsLoadingUserDetails] = useState(false);
  const [userDetailsTab, setUserDetailsTab] = useState<'overview' | 'tokens' | 'permissions' | 'documents' | 'questions' | 'exams' | 'logins' | 'audits' | 'subscriptions'>('overview');

  // Lock Account Modal State
  const [showLockModal, setShowLockModal] = useState(false);
  const [targetUserForLock, setTargetUserForLock] = useState<UserProfile | null>(null);
  const [lockType, setLockType] = useState<'temporary' | 'permanent'>('temporary');
  const [lockReason, setLockReason] = useState('');
  const [lockedUntil, setLockedUntil] = useState('');
  const [isSubmittingLock, setIsSubmittingLock] = useState(false);

  // New User Modal State
  const [showAddUserModal, setShowAddUserModal] = useState(false);
  const [newEmail, setNewEmail] = useState('');
  const [newName, setNewName] = useState('');
  const [newTitle, setNewTitle] = useState('TS.');
  const [newDept, setNewDept] = useState('Khoa Công nghệ Thông tin');
  const [newRole, setNewRole] = useState<'lecturer' | 'head_of_department' | 'admin'>('lecturer');
  const [newPass, setNewPass] = useState('');


  // 9 Microservices Health Monitor State (8000–8008) — Zero Mock: kiểm tra live từ Backend
  const [servicesStatus, setServicesStatus] = useState<MicroserviceStatus[]>([
    { name: 'API Gateway', port: 8000, role: 'Cổng định tuyến tập trung, CORS & Reverse Proxy', technology: 'FastAPI, Uvicorn', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Auth Service', port: 8001, role: 'Xác thực đa vai trò, Bcrypt & JWT Access/Refresh', technology: 'FastAPI, SQLite, Bcrypt', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Document Service', port: 8002, role: 'Trích xuất giáo trình PDF/DOCX, Lọc nhiễu Noise Filter', technology: 'PyMuPDF, python-docx, OCR', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'RAG Service', port: 8003, role: 'Vector Search, MMR Diversity Re-rank & SLA Window', technology: 'ChromaDB, all-MiniLM-L6-v2', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'AI Service', port: 8004, role: 'Sinh câu hỏi ma trận Bloom, Prompt Engineering', technology: 'Google Gemini API', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Exam Service', port: 8005, role: 'Trộn 4 mã đề, Đóng gói xuất Word DOCX / PDF OMR', technology: 'FastAPI, python-docx, ReportLab', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Admin Service', port: 8006, role: 'Quản trị RBAC, Giám sát 9 Services & Khóa tài khoản', technology: 'FastAPI, SQLite, SQLAlchemy', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Payment Service', port: 8007, role: 'Quản lý Gói cước, Sinh mã VietQR & Kích hoạt tự động', technology: 'FastAPI, SQLite, PayOS SDK', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
    { name: 'Support Service', port: 8008, role: 'Quản trị Ticket Hỗ trợ, SLA Tracking & Cẩm nang FAQ', technology: 'FastAPI, SQLite WAL', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  ]);
  const [isCheckingServices, setIsCheckingServices] = useState(false);
  const [servicesLastUpdated, setServicesLastUpdated] = useState<string | null>(null);
  const isPollingServicesRef = useRef(false);
  const servicesStatusRef = useRef(servicesStatus);
  servicesStatusRef.current = servicesStatus;

  // ─── Live Pipeline & Performance Monitor State (NOC Command Center) ──────────
  const [pipelineTasks, setPipelineTasks] = useState<any[]>([]);
  const [pipelineSummary, setPipelineSummary] = useState<any | null>(null);
  const [isLoadingPipelines, setIsLoadingPipelines] = useState(false);
  const [pipelineSearchQuery, setPipelineSearchQuery] = useState('');
  const [pipelineFilterType, setPipelineFilterType] = useState<'all' | 'document' | 'exam'>('all');
  const [pipelineFilterStatus, setPipelineFilterStatus] = useState<'all' | 'running' | 'ready' | 'error' | 'stalled'>('all');
  const [selectedTaskForLog, setSelectedTaskForLog] = useState<any | null>(null);
  const [isRetryingTaskId, setIsRetryingTaskId] = useState<string | null>(null);
  const [isCancelingTaskId, setIsCancelingTaskId] = useState<string | null>(null);

  const fetchLivePipelines = async (silent = false) => {
    if (!silent) setIsLoadingPipelines(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/live`);
      if (res.ok) {
        const data = await res.json();
        setPipelineSummary(data.summary || null);
        setPipelineTasks(data.tasks || []);
      }
    } catch (err) {
      console.warn('[ADMIN PIPELINES] Lỗi tải dữ liệu live pipeline:', err);
    } finally {
      if (!silent) setIsLoadingPipelines(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'pipeline_monitor') {
      void fetchLivePipelines(false);
      const interval = setInterval(() => {
        void fetchLivePipelines(true);
      }, 2000);
      return () => clearInterval(interval);
    }
  }, [activeTab]);

  const handleRetryPipeline = async (task: any) => {
    setIsRetryingTaskId(task.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${task.id}/retry`, { method: 'POST' });
      if (res.ok) {
        onShowToast('success', 'Đã Kích Hoạt Chạy Lại', `Đang tái thực thi pipeline cho "${task.title}".`);
        await fetchLivePipelines(true);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Chạy Lại Thất Bại', err.detail || 'Không thể chạy lại tác vụ.');
      }
    } catch (e: any) {
      onShowToast('error', 'Lỗi Kết Nối', e.message);
    } finally {
      setIsRetryingTaskId(null);
    }
  };

  const executeCancelPipeline = async (task: any) => {
    setIsCancelingTaskId(task.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/pipelines/${task.id}/cancel`, { method: 'POST' });
      if (res.ok) {
        onShowToast('info', 'Đã Hủy Tác Vụ', `Tác vụ "${task.title}" đã được giải phóng thành công.`);
        await fetchLivePipelines(true);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Hủy Thất Bại', err.detail || 'Không thể hủy tác vụ.');
      }
    } catch (e: any) {
      onShowToast('error', 'Lỗi Kết Nối', e.message);
    } finally {
      setIsCancelingTaskId(null);
    }
  };

  const handleCancelPipeline = async (task: any): Promise<void> => {
    setConfirmAction({
      title: 'Xác nhận hủy tác vụ',
      message: `Bạn có chắc chắn muốn hủy tác vụ "${task.title}" để giải phóng tài nguyên CPU/RAM?`,
      confirmLabel: 'Hủy tác vụ',
      tone: 'danger',
      onConfirm: () => executeCancelPipeline(task),
    });
  };

  // ─── Tải dữ liệu thực tế 100% từ Database qua Admin Service (Zero Mock) ────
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
        if (oData && oData.kpis) {
          setOverviewKpis(oData.kpis);
        }
      }

      if (usersRes && usersRes.ok) {
        const uData = await usersRes.json();
        if (Array.isArray(uData)) {
          setUsersList(uData);
        }
      }

      if (logsRes && logsRes.ok) {
        const lData = await logsRes.json();
        if (Array.isArray(lData)) {
          setAuditLogs(lData);
        }
      }

      if (examsRes && examsRes.ok) {
        const eData = await examsRes.json();
        setComplianceData(eData);
      }

      if (paymentRes && paymentRes.ok) {
        const pData = await paymentRes.json();
        setPaymentData(pData);
      }

      if (revenueRes && revenueRes.ok) {
        const rData = await revenueRes.json();
        setRevenueBreakdown(rData);
      }

      if (healthRes && healthRes.ok) {
        const hData = await healthRes.json();
        if (Array.isArray(hData.services) && hData.services.length > 0) {
          setServicesStatus(hData.services);
          setServicesLastUpdated(new Date().toLocaleTimeString('vi-VN', { hour12: false }));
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

  // ─── Lưu chỉnh sửa đơn giá & cấu hình gói cước (payment.db) ───────────────
  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingPlan) return;
    setIsSavingPlan(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/plans/${editingPlan.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: editingPlan.name,
          price_vnd: editingPlan.price_vnd,
          duration_days: editingPlan.duration_days,
          max_documents: editingPlan.max_documents,
          max_questions_month: editingPlan.max_questions_month,
          max_upload_mb:
            editingPlan.max_upload_mb != null
              ? Math.min(100, Math.max(1, Number(editingPlan.max_upload_mb)))
              : undefined,
          upload_burst_2m:
            editingPlan.upload_burst_2m != null
              ? Math.min(50, Math.max(1, Number(editingPlan.upload_burst_2m)))
              : undefined,
          upload_hourly:
            editingPlan.upload_hourly != null
              ? Math.min(500, Math.max(1, Number(editingPlan.upload_hourly)))
              : undefined,
          token_limit: Math.max(0, Number(editingPlan.token_limit ?? 200000)),
          features: editingPlan.features || [],
          is_popular: editingPlan.is_popular,
          is_active: editingPlan.is_active,
        }),
      });
      if (res.ok) {
        onShowToast(
          'success',
          'Cập nhật gói cước thành công',
          `Đã lưu đơn giá ${editingPlan.price_vnd.toLocaleString('vi-VN')}đ cho gói "${editingPlan.name}". Giá mới đã áp dụng tức thì trên trang thanh toán.`
        );
        setEditingPlan(null);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi cập nhật gói cước', err.detail || 'Không thể lưu gói cước.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setIsSavingPlan(false);
    }
  };

  // ─── Admin duyệt đơn hàng thủ công ──────────────────────────────────────────
  const executeApproveOrder = async (order: OrderItem) => {
    setApprovingOrderId(order.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/approve`, {
        method: 'POST',
      });
      if (res.ok) {
        const data = await res.json();
        onShowToast(
          'success',
          'Đã duyệt đơn hàng thành công',
          data.message || `Đơn hàng #${order.order_code} đã được kích hoạt thành công.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi duyệt đơn hàng', err.detail || 'Không thể duyệt đơn hàng.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setApprovingOrderId(null);
    }
  };

  const handleApproveOrder = async (order: OrderItem): Promise<void> => {
    setConfirmAction({
      title: 'Xác nhận duyệt thanh toán thủ công',
      message: `Xác nhận duyệt thanh toán thủ công cho đơn hàng #${order.order_code} (${order.plan_name} - ${order.amount_vnd.toLocaleString('vi-VN')}đ)?`,
      confirmLabel: 'Duyệt đơn hàng',
      tone: 'primary',
      onConfirm: () => executeApproveOrder(order),
    });
  };

  // ─── Admin từ chối / hủy đơn hàng thủ công (kèm lý do) ─────────────────────
  const handleRejectOrder = async (order: OrderItem, reason: string) => {
    setRejectingOrderId(order.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/payment/admin/orders/${order.id}/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason }),
      });
      if (res.ok) {
        const data = await res.json();
        onShowToast(
          'success',
          'Đã từ chối đơn hàng',
          data.message || `Đơn hàng #${order.order_code} đã bị từ chối / hủy.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi từ chối đơn hàng', err.detail || 'Không thể hủy đơn hàng.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Payment Service.');
    } finally {
      setRejectingOrderId(null);
    }
  };

  // Ping Microservices Live Check qua Admin Service (Port 8006) — hỗ trợ cả polling ngầm thời gian thực
  const refreshServicesHealth = useCallback(async (silent = false) => {
    if (isPollingServicesRef.current) return;
    isPollingServicesRef.current = true;
    if (!silent) setIsCheckingServices(true);

    try {
      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/services/health`);
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.services) && data.services.length > 0) {
            setServicesStatus(data.services);
            setServicesLastUpdated(new Date().toLocaleTimeString('vi-VN', { hour12: false }));
            if (!silent) {
              onShowToast('success', 'Kiểm tra hạ tầng hoàn tất', `${data.onlineCount}/${data.totalServices} Microservices (8000–8008) đang phản hồi thực tế!`);
            }
            return;
          }
        }
      } catch {}

      if (silent) return;

      const isLocalHost =
        typeof window !== 'undefined' &&
        (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
      if (!isLocalHost) {
        onShowToast('error', 'Không kiểm tra được hạ tầng', 'Không thể lấy trạng thái Microservices từ Admin Service.');
        return;
      }

      const updated = await Promise.all(
        servicesStatusRef.current.map(async (svc) => {
          const start = performance.now();
          try {
            const res = await fetch(`http://127.0.0.1:${svc.port}/health`, { signal: AbortSignal.timeout(3000) });
            const latency = Math.round((performance.now() - start) * 10) / 10;
            if (res.ok) {
              return { ...svc, status: 'healthy' as const, latencyMs: latency, details: `HTTP 200 (${latency}ms)` };
            }
            return { ...svc, status: 'down' as const, latencyMs: latency, details: `HTTP ${res.status}` };
          } catch {
            return { ...svc, status: 'down' as const, latencyMs: 0, details: `Không thể kết nối cổng ${svc.port}` };
          }
        })
      );
      setServicesStatus(updated);
      setServicesLastUpdated(new Date().toLocaleTimeString('vi-VN', { hour12: false }));
      const upCnt = updated.filter((s) => s.status === 'healthy').length;
      onShowToast(upCnt === updated.length ? 'success' : 'warning', 'Kiểm tra hạ tầng hoàn tất', `${upCnt}/${updated.length} Microservices đang hoạt động!`);
    } finally {
      isPollingServicesRef.current = false;
      if (!silent) setIsCheckingServices(false);
    }
  }, [onShowToast]);

  const fetchVmMetrics = useCallback(async (silent: boolean = true) => {
    if (!silent) setIsFetchingVmMetrics(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/vm/metrics`);
      if (res.ok) {
        const data = await res.json();
        if (data && data.status === 'success') {
          setVmMetrics(data as VmHardwareMetrics);
        }
      }
    } catch {
      // Im lặng khi poll nền
    } finally {
      if (!silent) setIsFetchingVmMetrics(false);
    }
  }, []);

  const handlePingServices = async () => {
    await Promise.all([refreshServicesHealth(false), fetchVmMetrics(false)]);
  };

  // Tự động đồng bộ độ trễ (...ms), chỉ số VM mượt 2s/nhịp & tiến trình đang chạy khi xem Tổng quan, Dịch vụ hoặc Quick Health
  useEffect(() => {
    const shouldPoll =
      activeTab === 'overview' ||
      activeTab === 'services' ||
      activeTab === 'pipeline_monitor' ||
      showQuickHealthModal;
    if (!shouldPoll) return;

    void fetchVmMetrics(true);
    if (activeTab === 'services') {
      void fetchLivePipelines(true);
    }

    const triggerLivePing = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      void refreshServicesHealth(true);
      void fetchVmMetrics(true);
      if (activeTab === 'services') {
        void fetchLivePipelines(true);
      }
    };

    const interval = setInterval(triggerLivePing, 2000);
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        void refreshServicesHealth(true);
        void fetchVmMetrics(true);
        if (activeTab === 'services') {
          void fetchLivePipelines(true);
        }
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [activeTab, showQuickHealthModal, refreshServicesHealth, fetchVmMetrics]);

  // ─── Kết nối Quanta Bàn tay ảo cho toàn bộ luồng Admin ──────────────────────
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
    await refreshServicesHealth(false);
  });

  useQuantaAction('ADMIN_ACTIVATE_THEME', async (payload: any) => {
    const themeId = String(payload?.themeId || 'default') as SystemThemeId;
    await handleActivateTheme(themeId);
  });

  // ─── Xử lý Xem Chi Tiết 360° Người Dùng (Nút Con Mắt) ───────────────────
  const handleViewUserDetails = async (
    target: UserProfile | string,
    initialTab: 'overview' | 'tokens' | 'permissions' | 'documents' | 'questions' | 'exams' | 'logins' | 'audits' | 'subscriptions' = 'overview'
  ) => {
    const uid = typeof target === 'string' ? target : target.id;
    setIsLoadingUserDetails(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(uid)}/details`);
      if (res.ok) {
        const data = await res.json();
        setSelectedUserDetails(data);
        setUserDetailsTab(initialTab);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi tải dữ liệu', err.detail || 'Không thể xem thông tin chi tiết.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    } finally {
      setIsLoadingUserDetails(false);
    }
  };

  useQuantaAction('ADMIN_INSPECT_USER', async (payload: any) => {
    const target = String(payload?.userIdOrEmail || '').trim();
    if (!target) return;
    await handleViewUserDetails(target, payload?.initialTab || 'overview');
  });

  const handleRevokeSingleSession = async (userId: string, tokenId: string) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(userId)}/revoke-session/${encodeURIComponent(tokenId)}`, {
        method: 'POST',
      });
      if (res.ok) {
        onShowToast('success', 'Đã thu hồi phiên', 'Thiết bị đã bị đăng xuất khỏi hệ thống.');
        await handleViewUserDetails(userId);
      } else {
        onShowToast('error', 'Lỗi thu hồi', 'Không thể đăng xuất thiết bị này.');
      }
    } catch (e: any) {
      onShowToast('error', 'Lỗi kết nối', e?.message || 'Không thể thu hồi phiên.');
    }
  };

  // ─── Xử lý Mở Popup Khóa Tài Khoản ─────────────────────────────────────────
  const handleOpenLockModal = (target: UserProfile) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast(
        'warning',
        'Không thể khóa Super Admin',
        'Tài khoản Quản trị viên chính thức (quizgen.ai.team@gmail.com) được bảo vệ tối cao.'
      );
      return;
    }
    setTargetUserForLock(target);
    setLockType('temporary');
    setLockReason('');
    
    // Mặc định hẹn mở khóa sau 24h
    const default24h = new Date(Date.now() + 24 * 60 * 60 * 1000);
    const tzOffset = default24h.getTimezoneOffset() * 60000;
    const localISOTime = new Date(default24h.getTime() - tzOffset).toISOString().slice(0, 16);
    setLockedUntil(localISOTime);
    
    setShowLockModal(true);
  };

  // ─── Thiết lập nhanh thời gian khóa (Presets) ──────────────────────────────
  const handleSetLockPresetMinutes = (minutes: number) => {
    const targetDate = new Date(Date.now() + minutes * 60 * 1000);
    const tzOffset = targetDate.getTimezoneOffset() * 60000;
    const localISOTime = new Date(targetDate.getTime() - tzOffset).toISOString().slice(0, 16);
    setLockedUntil(localISOTime);
  };

  // ─── Gửi yêu cầu Khóa tài khoản lên Backend thực tế ────────────────────────
  const handleConfirmLockUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetUserForLock) return;
    if (!lockReason.trim()) {
      onShowToast('warning', 'Thiếu lý do', 'Vui lòng nhập lý do khóa tài khoản.');
      return;
    }

    let finalLockedUntil: string | null = null;
    if (lockType === 'temporary') {
      if (!lockedUntil) {
        onShowToast('warning', 'Thiếu thời gian', 'Vui lòng chọn ngày giờ tự động mở khóa.');
        return;
      }
      const parsedLocal = new Date(lockedUntil);
      if (isNaN(parsedLocal.getTime()) || parsedLocal.getTime() <= Date.now()) {
        onShowToast('warning', 'Thời gian không hợp lệ', 'Thời gian tự động mở khóa phải lớn hơn thời điểm hiện tại.');
        return;
      }
      // Chuẩn hóa sang UTC (YYYY-MM-DD HH:MM:SS) để khớp 100% với datetime.utcnow() ở backend
      finalLockedUntil = parsedLocal.toISOString().replace('T', ' ').slice(0, 19);
    }

    setIsSubmittingLock(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${targetUserForLock.id}/lock`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lock_type: lockType,
          lock_reason: lockReason.trim(),
          locked_until: finalLockedUntil,
        }),
      });

      if (res.ok) {
        const data = await res.json();
        onShowToast(
          'success',
          'Đã khóa tài khoản thành công',
          `Tài khoản ${targetUserForLock.email} đã bị ${lockType === 'temporary' ? 'tạm khóa' : 'khóa vĩnh viễn'}. Phiên làm việc của người này đã bị thu hồi ngay lập tức!`
        );
        setShowLockModal(false);
        setTargetUserForLock(null);
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi khóa tài khoản', err.detail || 'Không thể khóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    } finally {
      setIsSubmittingLock(false);
    }
  };

  // ─── Mở Khóa Tài Khoản Bất Cứ Lúc Nào ──────────────────────────────────────
  const handleUnlockUser = async (target: UserProfile) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/unlock`, {
        method: 'POST',
      });
      if (res.ok) {
        onShowToast(
          'success',
          'Đã mở khóa tài khoản',
          `Tài khoản ${target.email} đã được mở khóa khôi phục quyền truy cập bình thường.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi mở khóa', err.detail || 'Không thể mở khóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Thay đổi vai trò người dùng (RBAC) trực tiếp vào auth.db ──────────────
  const handleChangeRole = async (target: UserProfile, newRole: UserRole) => {
    const targetEmail = target.email.toLowerCase();
    if (targetEmail === ROOT_ADMIN_EMAIL) {
      onShowToast('warning', 'Không thể đổi quyền', 'Tài khoản Super Admin không thể bị hạ quyền.');
      return;
    }

    // Quy tắc bảo mật: Chỉ Admin chính gốc mới được cấp quyền Admin cho tài khoản khác
    if (newRole === 'admin' && !isCurrentRootAdmin) {
      onShowToast(
        'error',
        'Hạn chế phân quyền',
        'Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền cấp vai trò Quản trị viên (Admin).'
      );
      return;
    }

    // Quy tắc bảo mật: Tài khoản được cấp quyền Admin không được phép thay đổi vai trò của Admin khác
    if (target.role === 'admin' && !isCurrentRootAdmin && targetEmail !== (currentUser?.email || '').toLowerCase()) {
      onShowToast(
        'error',
        'Hạn chế phân quyền',
        'Chỉ tài khoản Quản trị viên chính gốc mới có quyền thay đổi vai trò của Quản trị viên khác.'
      );
      return;
    }

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/role`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          role: newRole,
          actor_email: currentUser?.email || '',
        }),
      });

      if (res.ok) {
        const roleLabels: Record<string, string> = {
          admin: 'Quản trị viên (Admin)',
          head_of_department: 'Trưởng bộ môn (HOD)',
          lecturer: 'Giảng viên (Lecturer)',
        };
        onShowToast(
          'info',
          'Đã cập nhật phân quyền',
          `Tài khoản ${target.fullName} (${target.email}) đã chuyển sang vai trò: ${roleLabels[newRole]}.`
        );

        // Đồng bộ tức thì nếu đang thay đổi chính tài khoản hiện tại
        if (target.id === currentUser?.id || targetEmail === (currentUser?.email || '').toLowerCase()) {
          const updatedUser: UserProfile = {
            ...currentUser!,
            role: newRole,
            roleLabel: roleLabels[newRole],
          };
          localStorage.setItem('quizgen_user', JSON.stringify(updatedUser));
          if (onCurrentUserChange) {
            onCurrentUserChange(updatedUser);
          }
          if (newRole !== 'admin') {
            onNavigate('dashboard');
            return;
          }
        } else {
          // Broadcast đồng bộ sự kiện sang các tab khác (nếu người dùng A đang mở tab khác)
          localStorage.setItem('quizgen_role_sync', JSON.stringify({
            userId: target.id,
            email: target.email,
            newRole,
            timestamp: Date.now(),
          }));
        }

        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi phân quyền', err.detail || 'Không thể cập nhật vai trò.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Xóa mềm tài khoản người dùng (Cách 1 - đưa vào Thùng rác, bảo lưu dữ liệu) ─
  const handleDeleteUser = async (target: UserProfile, reason?: string) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast('warning', 'Không thể xóa', 'Không thể xóa tài khoản Quản trị viên tối cao.');
      return;
    }

    try {
      const params = new URLSearchParams();
      if (reason && reason.trim()) params.set('reason', reason.trim());
      if (currentUser?.email) params.set('actor_email', currentUser.email);
      const qs = params.toString();
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}${qs ? `?${qs}` : ''}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast(
          'success',
          'Đã chuyển vào Thùng rác',
          data?.message || `Tài khoản ${target.email} đã được xóa mềm (dữ liệu vẫn được bảo lưu).`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi xóa tài khoản', err.detail || 'Không thể xóa tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Khôi phục tài khoản từ Thùng rác (Soft Delete -> Active) ──────────────
  const handleRestoreUser = async (target: UserProfile) => {
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}/restore`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: currentUser?.email || 'quizgen.ai.team@gmail.com' }),
      });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast(
          'success',
          'Đã khôi phục tài khoản',
          data?.message || `Đã khôi phục tài khoản ${target.email} cùng toàn bộ dữ liệu.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi khôi phục', err.detail || 'Không thể khôi phục tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Xóa vĩnh viễn tài khoản khỏi database (từ Thùng rác) ─────────────────
  const handlePermanentDeleteUser = async (target: UserProfile) => {
    if (target.email.toLowerCase() === 'quizgen.ai.team@gmail.com') {
      onShowToast('warning', 'Không thể xóa', 'Không thể xóa tài khoản Quản trị viên tối cao.');
      return;
    }

    try {
      const params = new URLSearchParams();
      params.set('permanent', 'true');
      if (currentUser?.email) params.set('actor_email', currentUser.email);
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${target.id}?${params.toString()}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        const data = await res.json().catch(() => ({}));
        onShowToast(
          'success',
          'Đã xóa vĩnh viễn',
          data?.message || `Đã xóa vĩnh viễn tài khoản ${target.email} khỏi cơ sở dữ liệu.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast('error', 'Lỗi xóa vĩnh viễn', err.detail || 'Không thể xóa vĩnh viễn tài khoản.');
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Tạo người dùng mới vào Database auth.db ────────────────────────────────
  const handleCreateNewUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEmail.trim() || !newName.trim()) {
      onShowToast('warning', 'Thiếu thông tin', 'Vui lòng nhập đầy đủ Email và Họ tên.');
      return;
    }
    const cleanEmail = newEmail.trim().toLowerCase();
    if (!newPass.trim() || newPass.trim().length < 8) {
      onShowToast(
        'warning',
        'Mật khẩu khởi tạo chưa hợp lệ',
        'Vui lòng nhập mật khẩu khởi tạo tối thiểu 8 ký tự trước khi tạo tài khoản.'
      );
      return;
    }

    if (newRole === 'admin' && !isCurrentRootAdmin) {
      onShowToast(
        'error',
        'Hạn chế phân quyền',
        'Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền tạo thêm tài khoản vai trò Admin.'
      );
      return;
    }

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: cleanEmail,
          full_name: newName.trim(),
          academic_title: newTitle,
          department: newDept,
          university: 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
          role: newRole,
          password: newPass,
          actor_email: currentUser?.email || '',
        }),
      });

      if (res.ok) {
        setShowAddUserModal(false);
        setNewEmail('');
        setNewName('');
        setNewPass('');
        onShowToast(
          'success',
          'Tạo tài khoản thành công',
          `Đã tạo tài khoản ${cleanEmail} vào Database thực tế với vai trò ${newRole}.`
        );
        await loadAllRealData();
      } else {
        const err = await res.json().catch(() => ({}));
        const detailMsg =
          typeof err.detail === 'string'
            ? err.detail
            : Array.isArray(err.detail)
              ? err.detail.map((d: any) => d?.msg || '').filter(Boolean).join('; ')
              : '';
        onShowToast('error', 'Lỗi tạo tài khoản', detailMsg || `Không thể tạo tài khoản (HTTP ${res.status}).`);
      }
    } catch (err: any) {
      onShowToast('error', 'Lỗi kết nối', err.message || 'Không thể kết nối đến Admin Service.');
    }
  };

  // ─── Xử lý tìm kiếm người dùng ─────────────────────────────────────────────

  const filteredUsers = usersList.filter((u) => {
    const matchSearch =
      (u.fullName || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.email || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
      (u.department || '').toLowerCase().includes(searchQuery.toLowerCase());
    const matchRole = roleFilter === 'all' || u.role === roleFilter;
    const matchStatus = statusFilter === 'all' || (u.status || 'active') === statusFilter;
    return matchSearch && matchRole && matchStatus;
  });

  const filteredAuditLogs = auditLogs.filter((l) => {
    if (auditSeverityFilter === 'all') return true;
    return l.severity === auditSeverityFilter;
  });

  const activeDirectoryUsers = usersList.filter((u) => u.status !== 'deleted');
  const adminCount = overviewKpis?.adminsCount ?? activeDirectoryUsers.filter((u) => u.role === 'admin').length;
  const hodCount = overviewKpis?.hodCount ?? activeDirectoryUsers.filter((u) => u.role === 'head_of_department').length;
  const lecCount = overviewKpis?.lecturerCount ?? activeDirectoryUsers.filter((u) => u.role === 'lecturer').length;
  const lockedCount = overviewKpis?.lockedUsers ?? activeDirectoryUsers.filter((u) => u.status === 'locked').length;
  const totalDocs = overviewKpis?.totalDocuments ?? 0;
  const totalQuestions = overviewKpis?.totalQuestionBank ?? 0;
  const totalExams = overviewKpis?.totalApprovedExams ?? 0;

  return (
    <div
      className="flex-1 overflow-y-auto bg-[#f0f4f8] p-5 sm:p-6 space-y-5 sm:space-y-6 transition-colors duration-300"
      style={
        activeThemeId !== 'default'
          ? {
              background: `linear-gradient(180deg, ${currentTheme.colors.primary}0a 0%, #f0f4f8 220px, #f0f4f8 100%)`,
            }
          : undefined
      }
    >
      {/* ── TAB 1: EXECUTIVE OVERVIEW & KPIS (REAL DATA) ── */}
      {activeTab === 'overview' && (
        <AdminOverviewTab
          usersList={usersList}
          servicesStatus={servicesStatus}
          servicesLastUpdated={servicesLastUpdated}
          auditLogs={auditLogs}
          overviewKpis={overviewKpis}
          isLoading={isLoading}
          loadAllRealData={loadAllRealData}
          setActiveTab={setActiveTab}
          onOpenLibraryPolicy={() => {
            setLibrarySubView('policy');
            setActiveTab('library');
          }}
          onOpenSecretCommand={() => setShowSecretAuthModal(true)}
          onInspectUserEmailOrId={(uidOrEmail) => handleViewUserDetails(uidOrEmail)}
          actorEmail={currentUser?.email}
        />
      )}

      {/* ── MODULE: QUANTA AI OBSERVATORY & KIỂM ĐỊNH ── */}
      {activeTab === 'quanta_observatory' && (
        <AdminQuantaObservatoryTab onShowToast={onShowToast} />
      )}

      {/* ── MODULE: HẠ TẦNG & TÁC VỤ (VM & MICROSERVICES + HÀNG ĐỢI OCR/AI) ── */}
      {(activeTab === 'services' || activeTab === 'pipeline_monitor') && (
        <div className="space-y-4">
          <AdminSubTabBar
            items={[
              {
                id: 'services',
                label: 'VM & 9 Microservices',
                testId: 'admin-subtab-services-infra-btn',
                icon: Server,
                active: activeTab === 'services',
                onClick: () => setActiveTab('services'),
              },
              {
                id: 'pipeline_monitor',
                label: 'Hàng đợi Tác vụ nền (OCR / AI)',
                testId: 'admin-subtab-services-pipeline-btn',
                icon: Activity,
                badge: pipelineSummary?.activePipelines || 0,
                active: activeTab === 'pipeline_monitor',
                onClick: () => setActiveTab('pipeline_monitor'),
              },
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
          ) : (
            <AdminPipelineTab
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
            />
          )}
        </div>
      )}

      {/* ── MODULE: NGƯỜI DÙNG & AN NINH (USERS + RBAC + AUDIT LOGS) ── */}
      {(activeTab === 'users' || activeTab === 'rbac' || activeTab === 'audit') && (
        <div className="space-y-4">
          <AdminSubTabBar
            sectionLabel="Người dùng & An ninh"
            items={[
              {
                id: 'users',
                label: 'Danh bạ Users',
                testId: 'admin-subtab-users-list-btn',
                icon: Users,
                badge: activeDirectoryUsers.length,
                active: activeTab === 'users',
                onClick: () => setActiveTab('users'),
              },
              {
                id: 'rbac',
                label: 'Phân quyền RBAC',
                testId: 'admin-subtab-users-rbac-btn',
                icon: Layers,
                active: activeTab === 'rbac',
                onClick: () => setActiveTab('rbac'),
              },
              {
                id: 'audit',
                label: 'Nhật ký An ninh (Audit)',
                testId: 'admin-subtab-users-audit-btn',
                icon: Shield,
                badge: auditLogs.length,
                active: activeTab === 'audit',
                onClick: () => setActiveTab('audit'),
              },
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

      {/* ── MODULE: TÀI CHÍNH & TOKEN AI (PAYMENTS + TOKENS) ── */}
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

      {/* ── MODULE: ĐỀ THI & GIÁO TRÌNH (EXAMS + LIBRARY + MODERATION) ── */}
      {(activeTab === 'exams' || activeTab === 'library') && (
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
      )}

      {/* ── TAB: TÙY BIẾN GIAO DIỆN HỆ THỐNG THEO MÙA & LỄ HỘI TOÀN TRƯỜNG (THEME ENGINE) ── */}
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

      {/* ── TAB: DIỄN ĐÀN & HỘI NHÓM Q-GROUP (GỘP 1 MỤC SIDEBAR, 2 TAB CON ĐẦY ĐỦ QUYỀN) ── */}
      {(activeTab === 'community' || activeTab === 'forum' || activeTab === 'qgroup') && (
        <AdminCommunityTab
          initialSubTab={activeTab === 'qgroup' ? 'qgroup' : 'forum'}
          actorEmail={currentUser?.email}
          actorName={currentUser?.fullName}
          onShowToast={onShowToast}
        />
      )}

      {/* ── TAB: TIẾP NHẬN & CSKH KỸ THUẬT (SUPPORT HELPDESK - PORT 8008) ── */}
      {activeTab === 'support' && (
        <AdminSupportTab
          currentUser={currentUser}
          onShowToast={onShowToast}
        />
      )}

      {/* ── MODAL: CHỈNH SỬA GIÁ & CẤU HÌNH GÓI CƯỚC (ADMIN) ── */}
      {editingPlan && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-3 sm:p-4">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            {/* Modal Header (Fixed Top) */}
            <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <CreditCard className="w-5 h-5 text-amber-400" />
                <div>
                  <h3 className="font-bold text-sm">Chỉnh Sửa Gói Cước &amp; Đơn Giá</h3>
                  <p className="text-[11px] text-slate-300 font-mono">Mã gói: {editingPlan.code}</p>
                </div>
              </div>
              <button
                type="button"
                data-testid="admin-plan-edit-close-btn"
                onClick={() => setEditingPlan(null)}
                className="p-1.5 rounded-lg hover:bg-white/10 text-slate-300 hover:text-white transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Form with Scrollable Body + Pinned Footer */}
            <form onSubmit={handleSavePlan} className="flex-1 min-h-0 flex flex-col text-xs">
              <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-4 space-y-4">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Tên hiển thị gói cước (*)</label>
                <input
                  type="text"
                  data-testid="admin-plan-edit-name-input"
                  value={editingPlan.name}
                  onChange={(e) => setEditingPlan({ ...editingPlan, name: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-slate-900"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Đơn giá niêm yết (VNĐ) (*)</label>
                  <input
                    type="number"
                    data-testid="admin-plan-edit-price-input"
                    min="0"
                    step="500"
                    value={editingPlan.price_vnd}
                    onChange={(e) => setEditingPlan({ ...editingPlan, price_vnd: parseInt(e.target.value) || 0 })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-black text-amber-600 text-sm"
                    required
                  />
                  <span className="text-[10px] text-slate-500 font-semibold mt-1 block">
                    {editingPlan.price_vnd.toLocaleString('vi-VN')} VNĐ
                  </span>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">Thời hạn sử dụng (Ngày) (*)</label>
                  <input
                    type="number"
                    data-testid="admin-plan-edit-duration-input"
                    min="0"
                    value={editingPlan.duration_days}
                    onChange={(e) => setEditingPlan({ ...editingPlan, duration_days: parseInt(e.target.value) || 0 })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                    required
                  />
                  <span className="text-[10px] text-slate-500 mt-1 block">
                    {editingPlan.duration_days === 0 ? 'Vĩnh viễn (Trải nghiệm)' : `${editingPlan.duration_days} ngày kể từ khi thanh toán`}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Giới hạn giáo trình tối đa</label>
                  <input
                    type="number"
                    data-testid="admin-plan-edit-max-docs-input"
                    min="1"
                    value={editingPlan.max_documents}
                    onChange={(e) => setEditingPlan({ ...editingPlan, max_documents: parseInt(e.target.value) || 3 })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  />
                  <span className="text-[10px] text-slate-400 mt-0.5 block">
                    {editingPlan.max_documents >= 999999 ? 'Không giới hạn' : `${editingPlan.max_documents} file giáo trình`}
                  </span>
                </div>

                <div>
                  <label className="block font-bold text-slate-700 mb-1">Số câu hỏi AI / tháng</label>
                  <input
                    type="number"
                    data-testid="admin-plan-edit-max-questions-input"
                    min="10"
                    value={editingPlan.max_questions_month}
                    onChange={(e) => setEditingPlan({ ...editingPlan, max_questions_month: parseInt(e.target.value) || 50 })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label htmlFor="admin-plan-edit-max-upload-mb-input" className="block font-bold text-slate-700 mb-1">Tối đa MB / tệp</label>
                    <input
                      id="admin-plan-edit-max-upload-mb-input"
                      type="number"
                      data-testid="admin-plan-edit-max-upload-mb-input"
                      min="1"
                      max="100"
                      value={editingPlan.max_upload_mb ?? (editingPlan.code === 'FREE' ? 15 : editingPlan.code === 'ENTERPRISE' ? 80 : 50)}
                      onChange={(e) =>
                        setEditingPlan({
                          ...editingPlan,
                          max_upload_mb: Math.min(100, Math.max(1, parseInt(e.target.value, 10) || 1)),
                        })
                      }
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                    />
                  </div>
                  <div>
                    <label htmlFor="admin-plan-edit-burst-2m-input" className="block font-bold text-slate-700 mb-1">Tối đa / 2 phút</label>
                    <input
                      id="admin-plan-edit-burst-2m-input"
                      type="number"
                      data-testid="admin-plan-edit-burst-2m-input"
                      min="1"
                      max="50"
                      value={editingPlan.upload_burst_2m ?? (editingPlan.code === 'FREE' ? 3 : editingPlan.code === 'ENTERPRISE' ? 15 : 5)}
                      onChange={(e) =>
                        setEditingPlan({
                          ...editingPlan,
                          upload_burst_2m: Math.min(50, Math.max(1, parseInt(e.target.value, 10) || 1)),
                        })
                      }
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                    />
                  </div>
                  <div>
                    <label htmlFor="admin-plan-edit-hourly-input" className="block font-bold text-slate-700 mb-1">Tối đa / 1 giờ</label>
                    <input
                      id="admin-plan-edit-hourly-input"
                      type="number"
                      data-testid="admin-plan-edit-hourly-input"
                      min="1"
                      max="500"
                      value={editingPlan.upload_hourly ?? (editingPlan.code === 'FREE' ? 10 : editingPlan.code === 'ENTERPRISE' ? 100 : 25)}
                      onChange={(e) =>
                        setEditingPlan({
                          ...editingPlan,
                          upload_hourly: Math.min(500, Math.max(1, parseInt(e.target.value, 10) || 1)),
                        })
                      }
                      className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                    />
                  </div>
                </div>
                <p className="text-[10.5px] text-amber-700 font-medium">
                  Tối đa an toàn cho server 2GB RAM: 100 MB/tệp; khuyến nghị Enterprise 80 MB (Burst ≤ 50/2p, ≤ 500/1h).
                </p>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block font-bold text-slate-700">Hạn mức Token AI / chu kỳ (liên kết Hệ thống Token)</label>
                  <span className="text-[11px] font-bold text-[#008689] tabular-nums">
                    {Number(editingPlan.token_limit ?? 200000) >= 999_999_999
                      ? 'Vô hạn tokens'
                      : `${Number(editingPlan.token_limit ?? 200000).toLocaleString('vi-VN')} tokens`}
                  </span>
                </div>
                <input
                  type="number"
                  min="0"
                  step="50000"
                  data-testid="admin-plan-edit-token-limit-input"
                  value={editingPlan.token_limit ?? 200000}
                  onChange={(e) => setEditingPlan({ ...editingPlan, token_limit: Math.max(0, parseInt(e.target.value, 10) || 0) })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-[#008689]"
                />
                <div className="flex flex-wrap gap-1.5 mt-1.5">
                  {[200_000, 500_000, 1_000_000, 2_000_000, 3_000_000, 15_000_000, 999_999_999].map((val) => (
                    <button
                      key={val}
                      type="button"
                      data-testid={`admin-plan-edit-token-preset-${val}-btn`}
                      onClick={() => setEditingPlan({ ...editingPlan, token_limit: val })}
                      className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                        (editingPlan.token_limit ?? 200000) === val
                          ? 'bg-[#008689] text-white border-[#008689]'
                          : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-teal-50'
                      }`}
                    >
                      {val >= 999_999_999 ? 'Vô hạn' : val >= 1_000_000 ? `${val / 1_000_000}M` : `${val / 1000}K`}
                    </button>
                  ))}
                </div>
              </div>

              {/* Toggles */}
              <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2.5">
                <label className="flex items-center gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid="admin-plan-edit-active-checkbox"
                    checked={editingPlan.is_active}
                    onChange={(e) => setEditingPlan({ ...editingPlan, is_active: e.target.checked })}
                    className="rounded text-[#008689] focus:ring-[#008689] w-4 h-4"
                  />
                  <div>
                    <span className="font-bold text-slate-800 block">Đang mở bán trên hệ thống (Active)</span>
                    <span className="text-[10px] text-slate-500">Giảng viên có thể nhìn thấy và chọn mua gói này</span>
                  </div>
                </label>

                <label className="flex items-center gap-2.5 cursor-pointer">
                  <input
                    type="checkbox"
                    data-testid="admin-plan-edit-popular-checkbox"
                    checked={editingPlan.is_popular}
                    onChange={(e) => setEditingPlan({ ...editingPlan, is_popular: e.target.checked })}
                    className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4"
                  />
                  <div>
                    <span className="font-bold text-slate-800 block">Gắn huy hiệu "Khuyên Dùng / Phổ Biến Nhất"</span>
                    <span className="text-[10px] text-slate-500">Hiển thị viền vàng và nhãn nổi bật trong bảng giá</span>
                  </div>
                </label>
              </div>

              {/* Features / Ưu đãi gói cước Editor */}
              <div className="space-y-2 pt-1 border-t border-slate-100">
                <div className="flex items-center justify-between">
                  <label className="block font-bold text-slate-700">
                    Danh sách ưu đãi &amp; đặc quyền gói cước ({editingPlan.features?.length || 0})
                  </label>
                  <span className="text-[10px] text-slate-400">Hiển thị trực tiếp trên thẻ bảng giá</span>
                </div>

                <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
                  {(editingPlan.features || []).map((feat, idx) => (
                    <div key={idx} className="flex items-center justify-between gap-2 p-2 bg-slate-50 border border-slate-200/80 rounded-xl text-xs">
                      <div className="flex items-center gap-2 flex-1 min-w-0">
                        <span className="w-5 h-5 rounded-md bg-teal-100 text-[#008689] flex items-center justify-center font-bold text-[10px] shrink-0">
                          {idx + 1}
                        </span>
                        <input
                          type="text"
                          data-testid={`admin-plan-edit-feature-${idx}-input`}
                          value={feat}
                          onChange={(e) => {
                            const updated = [...(editingPlan.features || [])];
                            updated[idx] = e.target.value;
                            setEditingPlan({ ...editingPlan, features: updated });
                          }}
                          className="bg-transparent text-slate-800 text-xs font-medium outline-none w-full focus:bg-white focus:px-1.5 py-0.5 rounded border-b border-transparent focus:border-[#008689]"
                        />
                      </div>
                      <button
                        type="button"
                        data-testid={`admin-plan-edit-feature-delete-${idx}-btn`}
                        onClick={() => {
                          const updated = (editingPlan.features || []).filter((_, i) => i !== idx);
                          setEditingPlan({ ...editingPlan, features: updated });
                        }}
                        className="p-1 hover:bg-rose-100 text-slate-400 hover:text-rose-600 rounded-lg transition-colors cursor-pointer shrink-0"
                        title="Xóa ưu đãi này"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>

                {/* Add new feature input */}
                <div className="flex items-center gap-2 pt-1">
                  <input
                    type="text"
                    data-testid="admin-plan-edit-feature-new-input"
                    value={newFeatureText}
                    onChange={(e) => setNewFeatureText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        if (newFeatureText.trim()) {
                          setEditingPlan({
                            ...editingPlan,
                            features: [...(editingPlan.features || []), newFeatureText.trim()]
                          });
                          setNewFeatureText('');
                        }
                      }
                    }}
                    placeholder="Thêm ưu đãi mới (nhập rồi nhấn Enter hoặc bấm nút)..."
                    className="flex-1 px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none text-xs text-slate-800"
                  />
                  <button
                    type="button"
                    data-testid="admin-plan-edit-feature-add-btn"
                    onClick={() => {
                      if (newFeatureText.trim()) {
                        setEditingPlan({
                          ...editingPlan,
                          features: [...(editingPlan.features || []), newFeatureText.trim()]
                        });
                        setNewFeatureText('');
                      }
                    }}
                    className="px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] font-bold text-xs border border-teal-200 transition-colors flex items-center gap-1 cursor-pointer shrink-0"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>Thêm ưu đãi</span>
                  </button>
                </div>
              </div>
              </div>

              {/* Action Buttons (Pinned Bottom) */}
              <div className="shrink-0 flex items-center justify-end gap-2 px-5 sm:px-6 py-3.5 bg-slate-50/80 border-t border-slate-100">
                <button
                  type="button"
                  data-testid="admin-plan-edit-cancel-btn"
                  onClick={() => setEditingPlan(null)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-white border border-slate-200 hover:bg-slate-100 transition-colors cursor-pointer"
                >
                  Hủy bỏ
                </button>
                <button
                  type="submit"
                  data-testid="admin-plan-edit-submit-btn"
                  disabled={isSavingPlan}
                  className="px-5 py-2 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006f72] flex items-center gap-1.5 shadow-xs transition-colors disabled:opacity-50 cursor-pointer"
                >
                  {isSavingPlan ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
                  <span>Lưu thay đổi &amp; Cập nhật CSDL</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── MODAL: KHÓA TÀI KHOẢN (POPUP LÝ DO & HẸN GIỜ) ── */}
      {showLockModal && targetUserForLock && (
        <div
          data-testid="admin-lock-user-modal"
          className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4"
        >
          <div className="bg-white border border-slate-200 rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl">
            {/* Modal Header */}
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2 text-[#da1c2d] font-bold text-sm">
                <Lock className="w-5 h-5 text-[#da1c2d]" />
                <span>Khóa Tài Khoản Người Dùng</span>
              </div>
              <button
                type="button"
                data-testid="admin-lock-close-btn"
                onClick={() => {
                  setShowLockModal(false);
                  setTargetUserForLock(null);
                }}
                className="text-slate-400 hover:text-slate-600 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Target User Info Banner */}
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <div className="flex items-center justify-between text-xs">
                <span className="font-bold text-slate-900">{targetUserForLock.fullName}</span>
                <span className="font-mono text-slate-500 text-[11px]">{targetUserForLock.email}</span>
              </div>
              <div className="text-[11px] text-slate-500">
                Vai trò hiện tại: <strong className="text-slate-700 uppercase">{targetUserForLock.role}</strong> • Đơn vị: {targetUserForLock.department || 'Khoa CNTT'}
              </div>
            </div>

            {/* Form */}
            <form onSubmit={handleConfirmLockUser} className="space-y-4 text-xs">
              {/* Lock Type Selector */}
              <div className="space-y-2">
                <label className="block text-slate-700 font-semibold">Hình thức khóa (*)</label>
                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    data-testid="admin-lock-type-temporary-btn"
                    onClick={() => setLockType('temporary')}
                    className={`p-3 rounded-xl border text-left transition-all ${
                      lockType === 'temporary'
                        ? 'border-amber-400 bg-amber-50/60 text-amber-900 font-bold ring-1 ring-amber-400/30'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-bold mb-1">
                      <Clock className="w-3.5 h-3.5 text-amber-600" />
                      <span>Tạm khóa có thời hạn</span>
                    </div>
                    <p className="text-[10px] text-slate-500 font-normal">
                      Tự động mở khóa khi hết thời hạn quy định.
                    </p>
                  </button>

                  <button
                    type="button"
                    data-testid="admin-lock-type-permanent-btn"
                    onClick={() => setLockType('permanent')}
                    className={`p-3 rounded-xl border text-left transition-all ${
                      lockType === 'permanent'
                        ? 'border-rose-400 bg-rose-50/60 text-[#da1c2d] font-bold ring-1 ring-rose-400/30'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-bold mb-1">
                      <Lock className="w-3.5 h-3.5 text-[#da1c2d]" />
                      <span>Khóa vĩnh viễn</span>
                    </div>
                    <p className="text-[10px] text-slate-500 font-normal">
                      Vô thời hạn cho đến khi Admin chủ động mở lại.
                    </p>
                  </button>
                </div>
              </div>

              {/* If Temporary: Date/Time Picker + Presets */}
              {lockType === 'temporary' && (
                <div className="space-y-2.5 p-3.5 rounded-xl bg-amber-50/40 border border-amber-200/60">
                  <div className="flex items-center justify-between">
                    <label className="text-amber-900 font-semibold flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5 text-amber-700" />
                      <span>Thời gian tự động mở khóa (*)</span>
                    </label>
                  </div>

                  {/* Preset quick buttons */}
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[11px] text-slate-500 mr-1">Chọn nhanh:</span>
                    {[
                      { label: '+5 Phút', mins: 5 },
                      { label: '+15 Phút', mins: 15 },
                      { label: '+1 Giờ', mins: 60 },
                      { label: '+24 Giờ', mins: 24 * 60 },
                      { label: '+7 Ngày', mins: 7 * 24 * 60 },
                      { label: '+30 Ngày', mins: 30 * 24 * 60 },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        data-testid={`admin-lock-preset-${preset.mins}-btn`}
                        onClick={() => handleSetLockPresetMinutes(preset.mins)}
                        className="px-2.5 py-1 rounded-lg text-[10px] font-bold bg-white hover:bg-amber-100 text-slate-700 border border-slate-200 transition-colors cursor-pointer"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>

                  {/* Custom Datetime Input */}
                  <div>
                    <input
                      type="datetime-local"
                      data-testid="admin-lock-until-input"
                      required
                      value={lockedUntil}
                      onChange={(e) => setLockedUntil(e.target.value)}
                      className="w-full bg-white border border-slate-300 rounded-xl px-3 py-2 text-slate-800 font-mono outline-none focus:border-amber-500"
                    />
                  </div>
                </div>
              )}

              {/* Lock Reason Textarea (Required) */}
              <div className="space-y-1.5">
                <label className="block text-slate-700 font-semibold">
                  Lý do khóa tài khoản (*) <span className="text-slate-400 font-normal">(Người dùng sẽ nhìn thấy lý do này khi bị đăng xuất)</span>
                </label>
                <textarea
                  required
                  rows={3}
                  data-testid="admin-lock-reason-input"
                  value={lockReason}
                  onChange={(e) => setLockReason(e.target.value)}
                  placeholder="Ví dụ: Vi phạm quy chế học thuật / Nghi vấn sao chép đề thi trái phép / Chờ xác minh danh tính cán bộ..."
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3 text-slate-800 placeholder-slate-400 outline-none focus:border-[#da1c2d] focus:bg-white resize-none"
                />
              </div>

              {/* Immediate Logout Warning */}
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-2.5 text-[11px] text-[#da1c2d]">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <p>
                  <strong>Thực thi tức thì:</strong> Ngay khi xác nhận, toàn bộ phiên đăng nhập (JWT &amp; Refresh Token) của tài khoản này sẽ bị thu hồi. Bên tài khoản bị khóa sẽ lập tức hiển thị thông báo lý do bị khóa và bị đăng xuất khỏi hệ thống ngay tức thì.
                </p>
              </div>

              {/* Form Buttons */}
              <div className="pt-2 flex justify-end gap-2.5">
                <button
                  type="button"
                  data-testid="admin-lock-cancel-btn"
                  onClick={() => {
                    setShowLockModal(false);
                    setTargetUserForLock(null);
                  }}
                  className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold"
                >
                  Hủy bỏ
                </button>
                <button
                  type="submit"
                  data-testid="admin-lock-submit-btn"
                  disabled={isSubmittingLock}
                  className="px-5 py-2 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold transition-all shadow-xs disabled:opacity-50 flex items-center gap-1.5"
                >
                  <Lock className="w-3.5 h-3.5" />
                  <span>{isSubmittingLock ? 'Đang thực thi khóa...' : 'Xác Nhận Khóa Tài Khoản'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ── CREATE USER MODAL (100% REAL auth.db) ── */}
      {showAddUserModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-2xl w-full max-w-md p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center gap-2 text-[#da1c2d] font-bold text-sm">
                <UserPlus className="w-4 h-4" />
                <span>Thêm Tài Khoản Học Thuật Mới (auth.db)</span>
              </div>
              <button
                type="button"
                data-testid="admin-add-user-close-btn"
                onClick={() => setShowAddUserModal(false)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreateNewUser} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-700 font-semibold mb-1">Email tài khoản (*)</label>
                <input
                  type="email"
                  data-testid="admin-add-user-email-input"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="canbo@uth.edu.vn"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
                />
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Họ và tên (*)</label>
                <input
                  type="text"
                  data-testid="admin-add-user-name-input"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="TS. Nguyễn Văn B"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-700 font-semibold mb-1">Học hàm / Học vị</label>
                  <select
                    data-testid="admin-add-user-title-select"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none"
                  >
                    <option value="TS.">TS.</option>
                    <option value="ThS.">ThS.</option>
                    <option value="PGS. TS.">PGS. TS.</option>
                    <option value="GS. TS.">GS. TS.</option>
                    <option value="Admin">Admin</option>
                  </select>
                </div>

                <div>
                  <label className="block text-slate-700 font-semibold mb-1">Vai trò hệ thống</label>
                  <select
                    data-testid="admin-add-user-role-select"
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value as any)}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none"
                  >
                    <option value="lecturer">Giảng viên (Lecturer)</option>
                    <option value="head_of_department">Trưởng bộ môn (HOD)</option>
                    {isCurrentRootAdmin && (
                      <option value="admin">Quản trị viên (Admin)</option>
                    )}
                  </select>
                  {!isCurrentRootAdmin && (
                    <p className="text-[10px] text-slate-400 mt-1">
                      * Chỉ Quản trị viên chính gốc mới có thể tạo tài khoản Admin.
                    </p>
                  )}
                </div>
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Khoa / Bộ môn</label>
                <input
                  type="text"
                  data-testid="admin-add-user-dept-input"
                  value={newDept}
                  onChange={(e) => setNewDept(e.target.value)}
                  placeholder="Khoa Công nghệ Thông tin"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 outline-none focus:border-[#da1c2d] focus:bg-white"
                />
              </div>

              <div>
                <label className="block text-slate-700 font-semibold mb-1">Mật khẩu khởi tạo</label>
                <input
                  type="text"
                  data-testid="admin-add-user-password-input"
                  value={newPass}
                  onChange={(e) => setNewPass(e.target.value)}
                  placeholder="Nhập mật khẩu khởi tạo (tối thiểu 8 ký tự)"
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-slate-800 font-mono outline-none focus:border-[#da1c2d] focus:bg-white"
                />
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  data-testid="admin-add-user-cancel-btn"
                  onClick={() => setShowAddUserModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  data-testid="admin-add-user-submit-btn"
                  className="px-4 py-2 rounded-xl bg-[#da1c2d] hover:bg-[#b81725] text-white font-bold"
                >
                  Tạo Tài Khoản
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
      {/* ── MODAL: CHI TIẾT 360° NGƯỜI DÙNG (THIẾT KẾ MỚI: 2-COLUMN RESPONSIVE WORKSPACE) ── */}
      {selectedUserDetails && (
        <div className="fixed inset-0 z-[60] bg-slate-900/60 backdrop-blur-md flex items-center justify-center p-2 sm:p-5">
          <div className="bg-white border border-slate-200/90 rounded-2xl sm:rounded-3xl w-full max-w-6xl h-[92vh] sm:h-[88vh] flex flex-col shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            {/* ── Compact Executive Top Header ── */}
            <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 bg-slate-50/80 shrink-0 space-y-2.5">
              <div className="flex items-start sm:items-center justify-between gap-2.5">
                <div className="flex items-start sm:items-center gap-3 min-w-0 flex-1">
                  <div className="w-10 h-10 sm:w-11 sm:h-11 rounded-2xl bg-gradient-to-br from-[#008689] to-[#006f72] text-white flex items-center justify-center font-black text-sm sm:text-base shadow-xs shrink-0">
                    {selectedUserDetails.user.fullName ? selectedUserDetails.user.fullName.slice(0, 2).toUpperCase() : 'ND'}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                      <h2 className="text-sm sm:text-base font-extrabold text-slate-900 break-words">
                        {selectedUserDetails.user.academicTitle ? `${selectedUserDetails.user.academicTitle} ` : ''}
                        {selectedUserDetails.user.fullName}
                      </h2>
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
                        selectedUserDetails.user.role === 'admin'
                          ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                          : selectedUserDetails.user.role === 'head_of_department'
                          ? 'bg-indigo-50 text-indigo-700 border border-indigo-200'
                          : 'bg-teal-50 text-[#008689] border border-teal-200'
                      }`}>
                        {selectedUserDetails.user.roleLabel}
                      </span>
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
                        selectedUserDetails.user.status === 'deleted'
                          ? 'bg-amber-50 text-amber-800 border border-amber-200'
                          : selectedUserDetails.user.status === 'locked'
                          ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                          : (selectedUserDetails.user.status === 'pending_approval' || selectedUserDetails.user.verificationStatus === 'pending')
                          ? 'bg-sky-50 text-sky-700 border border-sky-200'
                          : (selectedUserDetails.user.status === 'rejected' || selectedUserDetails.user.verificationStatus === 'rejected')
                          ? 'bg-rose-50 text-rose-700 border border-rose-200'
                          : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      }`}>
                        {selectedUserDetails.user.status === 'deleted'
                          ? 'Đã xóa (Thùng rác)'
                          : selectedUserDetails.user.status === 'locked'
                          ? 'Bị khóa'
                          : (selectedUserDetails.user.status === 'pending_approval' || selectedUserDetails.user.verificationStatus === 'pending')
                          ? 'Chờ duyệt GV'
                          : (selectedUserDetails.user.status === 'rejected' || selectedUserDetails.user.verificationStatus === 'rejected')
                          ? 'Từ chối'
                          : 'Hoạt động'}
                      </span>
                    </div>
                    <p className="text-[11px] sm:text-xs text-slate-500 font-mono mt-0.5 break-all sm:truncate">
                      {selectedUserDetails.user.email} • ID: {selectedUserDetails.user.id}
                      {selectedUserDetails.user.department ? ` • ${selectedUserDetails.user.department}` : ''}
                    </p>
                  </div>
                </div>

                {/* Right: Sleek mini-metrics & close button (always pinned top-right) */}
                <div className="flex items-center gap-2 shrink-0">
                  <div className="hidden lg:flex items-center gap-1.5 text-xs">
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-2xs">
                      <FileText className="w-3.5 h-3.5 text-[#008689]" />
                      <span>{selectedUserDetails.stats.totalDocuments} files</span>
                    </span>
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-2xs">
                      <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                      <span>{selectedUserDetails.stats.totalQuestions} câu hỏi</span>
                    </span>
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-2xs">
                      <Database className="w-3.5 h-3.5 text-indigo-600" />
                      <span>{selectedUserDetails.stats.totalExams} bộ đề</span>
                    </span>
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-2xs">
                      <KeyRound className="w-3.5 h-3.5 text-rose-500" />
                      <span>{selectedUserDetails.stats.totalLogins} lượt</span>
                    </span>
                  </div>

                  <button
                    type="button"
                    data-testid="admin-user-details-close-btn"
                    onClick={() => setSelectedUserDetails(null)}
                    className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors cursor-pointer"
                    title="Đóng cửa sổ"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>
              </div>

              {/* Compact mini-metrics strip on mobile/tablet */}
              <div className="flex lg:hidden flex-wrap items-center gap-1.5 text-[11px]">
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
                  <FileText className="w-3 h-3 text-[#008689]" />
                  <span>{selectedUserDetails.stats.totalDocuments} TL</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
                  <Sparkles className="w-3 h-3 text-amber-500" />
                  <span>{selectedUserDetails.stats.totalQuestions} câu</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
                  <Database className="w-3 h-3 text-indigo-600" />
                  <span>{selectedUserDetails.stats.totalExams} đề</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
                  <KeyRound className="w-3 h-3 text-rose-500" />
                  <span>{selectedUserDetails.stats.totalLogins} phiên</span>
                </span>
              </div>
            </div>

            {/* ── Main Responsive Body: Top Horizontal Strip on Mobile + Left Sidebar on Desktop ── */}
            <div className="flex-1 flex flex-col md:flex-row min-h-0 overflow-hidden">
              {/* Navigation Tabs: Horizontal Scroll Strip (<md) -> Vertical Sidebar (>=md) */}
              <div className="w-full md:w-64 shrink-0 bg-slate-50/80 border-b md:border-b-0 md:border-r border-slate-200/80 px-3 py-2.5 md:p-3.5 flex md:flex-col md:justify-between overflow-x-auto md:overflow-y-auto">
                <div className="flex md:flex-col gap-1.5 md:gap-1 md:space-y-0.5 w-max md:w-full">
                  <span className="hidden md:block text-[10px] font-extrabold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                    Hồ sơ &amp; Hoạt động
                  </span>
                  {[
                    { id: 'subscriptions', label: 'Gói Cước & Thanh Toán', icon: Crown, count: selectedUserDetails.payments?.length ?? 0, highlight: true },
                    { id: 'tokens', label: 'Quản Lý Token AI', icon: Cpu, count: null, highlight: true },
                    { id: 'overview', label: 'Hồ Sơ Học Thuật', icon: UserCheck, count: null },
                    { id: 'permissions', label: 'Quyền Riêng & Quota', icon: ShieldCheck, count: null },
                    { id: 'documents', label: 'Tài Liệu Giáo Trình', icon: FileText, count: selectedUserDetails.documents.length },
                    { id: 'questions', label: 'Ngân Hàng Câu Hỏi', icon: Sparkles, count: selectedUserDetails.questions.length },
                    { id: 'exams', label: 'Lịch Sử In & Xuất Đề', icon: Database, count: selectedUserDetails.exams.length },
                    { id: 'logins', label: 'Phiên Đăng Nhập', icon: KeyRound, count: selectedUserDetails.loginHistory.length },
                    { id: 'audits', label: 'Nhật Ký An Ninh', icon: Terminal, count: selectedUserDetails.auditLogs.length },
                  ].map((t) => {
                    const Icon = t.icon;
                    const isActive = userDetailsTab === t.id;
                    return (
                      <button
                        type="button"
                        key={t.id}
                        data-testid={`admin-user-details-tab-${t.id}-btn`}
                        onClick={() => setUserDetailsTab(t.id as any)}
                        className={`shrink-0 md:w-full flex items-center justify-between gap-2 px-3 md:px-3.5 py-2 md:py-2.5 rounded-xl text-xs font-bold transition-all text-left whitespace-nowrap cursor-pointer ${
                          isActive
                            ? 'bg-[#008689] text-white shadow-xs'
                            : 'text-slate-600 bg-white md:bg-transparent border md:border-0 border-slate-200/80 hover:text-slate-900 hover:bg-slate-200/60'
                        }`}
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <Icon className={`w-3.5 h-3.5 md:w-4 md:h-4 shrink-0 ${isActive ? 'text-white' : t.highlight ? 'text-amber-500' : 'text-slate-400'}`} />
                          <span className="truncate">{t.label}</span>
                        </div>
                        {t.count !== null && (
                          <span className={`text-[10px] px-1.5 md:px-2 py-0.5 rounded-full font-mono shrink-0 ${
                            isActive
                              ? 'bg-white/20 text-white font-bold'
                              : t.highlight
                              ? 'bg-amber-100 text-amber-800 font-bold'
                              : 'bg-slate-200/80 text-slate-600'
                          }`}>
                            {t.count}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>

                <div className="hidden md:block pt-3 border-t border-slate-200/60 mt-3 text-[11px] text-slate-400 font-mono px-2">
                  <span>PostgreSQL: auth • payment</span>
                </div>
              </div>

              {/* Right Column / Main Viewport */}
              <div className="flex-1 min-w-0 min-h-0 bg-white p-4 sm:p-6 overflow-y-auto space-y-5">
              {/* TAB: QUẢN LÝ TOKEN AI THEO GÓI */}
              {userDetailsTab === 'tokens' && (
                <AdminUserTokenPanel
                  userId={selectedUserDetails.user.id}
                  userEmail={selectedUserDetails.user.email}
                  actorEmail={currentUser?.email}
                  onShowToast={onShowToast}
                />
              )}

              {/* TAB: QUYỀN RIÊNG & HẠN MỨC */}
              {userDetailsTab === 'permissions' && (
                <AdminUserPermissionsPanel
                  userId={selectedUserDetails.user.id}
                  userEmail={selectedUserDetails.user.email}
                  actorEmail={currentUser?.email}
                  onSaved={(msg) => onShowToast('success', 'Lưu quyền riêng thành công', msg)}
                />
              )}

              {/* TAB 1: OVERVIEW */}
              {userDetailsTab === 'overview' && (
                <div className="space-y-4">
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                    <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">
                      Thông Tin Hồ Sơ Học Thuật (auth.db)
                    </h4>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      <div>
                        <span className="text-slate-400 block text-[11px]">Họ và tên:</span>
                        <span className="font-bold text-slate-800 break-words">{selectedUserDetails.user.fullName}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Email đăng nhập:</span>
                        <span className="font-mono text-slate-800 break-all">{selectedUserDetails.user.email}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Học hàm / Học vị:</span>
                        <span className="font-semibold text-slate-800">{selectedUserDetails.user.academicTitle}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Khoa / Đơn vị:</span>
                        <span className="font-semibold text-slate-800">{selectedUserDetails.user.department}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Cơ sở đào tạo:</span>
                        <span className="font-semibold text-slate-800">{selectedUserDetails.user.university}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Vai trò hệ thống:</span>
                        <span className="font-bold text-[#008689]">{selectedUserDetails.user.roleLabel}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Ngày khởi tạo tài khoản:</span>
                        <span className="font-mono text-slate-600">{selectedUserDetails.user.createdAt}</span>
                      </div>
                      <div>
                        <span className="text-slate-400 block text-[11px]">Cập nhật lần cuối:</span>
                        <span className="font-mono text-slate-600">{selectedUserDetails.user.updatedAt}</span>
                      </div>
                    </div>

                    {selectedUserDetails.user.status === 'locked' && (
                      <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-[#da1c2d] space-y-1 mt-2">
                        <div className="font-bold flex items-center gap-1.5">
                          <Lock className="w-3.5 h-3.5" />
                          <span>Chi tiết lệnh khóa tài khoản:</span>
                        </div>
                        <p className="text-[11px]">
                          <strong>Hình thức:</strong> {selectedUserDetails.user.lockType === 'temporary' ? 'Tạm khóa có thời hạn' : 'Khóa vĩnh viễn'}
                        </p>
                        <p className="text-[11px]">
                          <strong>Lý do:</strong> {selectedUserDetails.user.lockReason || 'Không có lý do'}
                        </p>
                        {selectedUserDetails.user.lockedUntil && (
                          <p className="text-[11px] font-mono">
                            <strong>Hẹn giờ tự động mở:</strong> {formatVietnameseDateTime(selectedUserDetails.user.lockedUntil)}
                          </p>
                        )}
                        {selectedUserDetails.user.lockedAt && (
                          <p className="text-[11px] font-mono">
                            <strong>Thời điểm khóa:</strong> {formatVietnameseDateTime(selectedUserDetails.user.lockedAt)}
                          </p>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Minh chứng Giảng viên & Kết quả thẩm định Quanta AI */}
                  {(selectedUserDetails.user.proofFileUrl ||
                    selectedUserDetails.user.proofNote ||
                    selectedUserDetails.user.verificationStatus ||
                    selectedUserDetails.user.status === 'pending_approval' ||
                    selectedUserDetails.user.status === 'rejected') && (
                    <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                      <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">
                        Minh Chứng Giảng Viên &amp; Thẩm Định Quanta AI
                      </h4>
                      <LecturerProofReviewCard proof={selectedUserDetails.user} />
                    </div>
                  )}

                  {/* Bloom Breakdown Chart */}
                  <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
                    <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">
                      Phân Bổ Câu Hỏi Theo Mức Độ Tư Duy Bloom (exam.db)
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1">
                      <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center">
                        <span className="text-[11px] text-sky-700 font-bold block">Nhận biết (L1)</span>
                        <span className="text-lg font-black text-sky-600">
                          {selectedUserDetails.stats.bloomBreakdown['Nhận biết'] || 0}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center">
                        <span className="text-[11px] text-emerald-700 font-bold block">Thông hiểu (L2)</span>
                        <span className="text-lg font-black text-emerald-600">
                          {selectedUserDetails.stats.bloomBreakdown['Thông hiểu'] || 0}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center">
                        <span className="text-[11px] text-amber-700 font-bold block">Vận dụng (L3)</span>
                        <span className="text-lg font-black text-amber-600">
                          {selectedUserDetails.stats.bloomBreakdown['Vận dụng'] || 0}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center">
                        <span className="text-[11px] text-rose-700 font-bold block">Phân tích (L4)</span>
                        <span className="text-lg font-black text-[#da1c2d]">
                          {selectedUserDetails.stats.bloomBreakdown['Phân tích'] || 0}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB: SUBSCRIPTIONS & PAYMENT HISTORY */}
              {userDetailsTab === 'subscriptions' && (
                <div className="space-y-4">
                  {/* Current Active Subscription Card */}
                  <div className="p-4 rounded-xl bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-white border border-amber-200/80 shadow-xs flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-xl bg-amber-500 text-white flex items-center justify-center font-bold shadow-xs">
                        <Crown className="w-5 h-5 text-amber-100" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <h4 className="font-bold text-slate-900 text-sm">
                            {selectedUserDetails.subscription?.plan_name || 'Gói Trải Nghiệm Miễn Phí (FREE)'}
                          </h4>
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                            {selectedUserDetails.subscription?.status === 'active' ? 'Đang kích hoạt' : 'Gói mặc định'}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          {selectedUserDetails.subscription?.starts_at 
                            ? `Kích hoạt từ: ${selectedUserDetails.subscription.starts_at.slice(0, 10)} • Hết hạn: ${selectedUserDetails.subscription.expires_at ? selectedUserDetails.subscription.expires_at.slice(0, 10) : 'Vĩnh viễn'}`
                            : 'Tài khoản chưa nâng cấp gói trả phí'}
                        </p>
                      </div>
                    </div>
                    {selectedUserDetails.subscription?.price_vnd !== undefined && (
                      <div className="text-right">
                        <span className="text-xs text-slate-400 block">Đơn giá</span>
                        <span className="text-sm font-black text-amber-700">
                          {selectedUserDetails.subscription.price_vnd.toLocaleString('vi-VN')} VNĐ
                        </span>
                      </div>
                    )}
                  </div>

                  {/* User Orders Table */}
                  <div className="space-y-2">
                    <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px] flex items-center justify-between">
                      <span>Lịch Sử Đơn Hàng &amp; Giao Dịch ({selectedUserDetails.payments?.length || 0})</span>
                      <span className="text-[10px] text-slate-400 font-normal font-mono">payment.db</span>
                    </h4>

                    {(!selectedUserDetails.payments || selectedUserDetails.payments.length === 0) ? (
                      <div className="py-10 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                        Người dùng này chưa phát sinh giao dịch đơn hàng nào trên hệ thống.
                      </div>
                    ) : (
                      <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
                        <table className="w-full min-w-[640px] text-left text-xs">
                          <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                            <tr>
                              <th className="py-2.5 px-3">Mã Đơn</th>
                              <th className="py-2.5 px-3">Gói Cước</th>
                              <th className="py-2.5 px-3">Số Tiền</th>
                              <th className="py-2.5 px-3">Phương Thức</th>
                              <th className="py-2.5 px-3">Ngày Tạo</th>
                              <th className="py-2.5 px-3">Trạng Thái</th>
                              <th className="py-2.5 px-3">Mã Tham Chiếu</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {selectedUserDetails.payments.map((ord: any) => (
                              <tr key={ord.id} className="hover:bg-slate-50">
                                <td className="py-2.5 px-3 font-mono font-bold text-slate-800">#{ord.order_code}</td>
                                <td className="py-2.5 px-3 font-semibold text-slate-900">{ord.plan_name}</td>
                                <td className="py-2.5 px-3 font-mono font-bold text-amber-600">
                                  {ord.amount_vnd.toLocaleString('vi-VN')}đ
                                </td>
                                <td className="py-2.5 px-3 text-slate-600">{ord.payment_method || 'VietQR'}</td>
                                <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{ord.created_at}</td>
                                <td className="py-2.5 px-3">
                                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                    ord.status === 'COMPLETED'
                                      ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                      : ord.status === 'PENDING'
                                      ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                      : 'bg-slate-100 text-slate-600'
                                  }`}>
                                    {ord.status === 'COMPLETED' ? 'Thành công' : ord.status === 'PENDING' ? 'Chờ chuyển khoản' : ord.status}
                                  </span>
                                </td>
                                <td className="py-2.5 px-3 font-mono text-[11px] text-slate-400">
                                  {ord.bank_reference || '—'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* TAB 2: DOCUMENTS */}
              {userDetailsTab === 'documents' && (
                <div className="space-y-3">
                  {selectedUserDetails.documents.length === 0 ? (
                    <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      Giảng viên này chưa tải lên tài liệu hoặc giáo trình nào.
                    </div>
                  ) : (
                    <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
                      <table className="w-full min-w-[600px] text-left text-xs">
                        <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                          <tr>
                            <th className="py-2.5 px-3">Tên Tài Liệu / Giáo Trình</th>
                            <th className="py-2.5 px-3">Dung Lượng</th>
                            <th className="py-2.5 px-3">Quy Mô</th>
                            <th className="py-2.5 px-3">Trạng Thái</th>
                            <th className="py-2.5 px-3">Thời Gian Nạp</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {selectedUserDetails.documents.map((d: any) => (
                            <tr key={d.id} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3">
                                <div className="flex items-center gap-2">
                                  <FileText className="w-4 h-4 text-[#008689] shrink-0" />
                                  <div>
                                    <span className="font-bold text-slate-900 block">{d.name}</span>
                                    <span className="text-[10px] font-mono text-slate-400">ID: {d.id}</span>
                                  </div>
                                </div>
                              </td>
                              <td className="py-2.5 px-3 font-mono text-slate-600">{d.fileSize}</td>
                              <td className="py-2.5 px-3">
                                <span className="font-semibold text-slate-800">{d.totalPages} trang</span>
                                <span className="text-slate-400"> • {d.chaptersCount} chương</span>
                              </td>
                              <td className="py-2.5 px-3">
                                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                                  <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                                  <span>Đã sẵn sàng</span>
                                </span>
                              </td>
                              <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{d.createdAt}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: QUESTIONS */}
              {userDetailsTab === 'questions' && (
                <div className="space-y-3">
                  {selectedUserDetails.questions.length === 0 ? (
                    <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      Chưa có câu hỏi trắc nghiệm nào được sinh bởi tài khoản này.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {selectedUserDetails.questions.map((q: any, idx: number) => (
                        <div key={q.id || idx} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5 hover:border-[#008689]/40 transition-colors">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                              <span className="font-mono font-bold text-slate-700">#{idx + 1} ({q.id})</span>
                              <span className={`px-2 py-0.2 rounded font-bold text-[10px] uppercase ${
                                q.bloomLevel === 'Nhận biết'
                                  ? 'bg-sky-50 text-sky-700 border border-sky-200'
                                  : q.bloomLevel === 'Thông hiểu'
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : q.bloomLevel === 'Vận dụng'
                                  ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                  : 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                              }`}>
                                {q.bloomLevel}
                              </span>
                              <span className="text-slate-500 font-medium">{q.textbookName}</span>
                            </div>
                            <span className="font-mono text-slate-400 text-[10px]">{q.createdAt}</span>
                          </div>
                          <p className="text-slate-800 font-medium leading-relaxed">{q.questionText}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* TAB 4: EXAMS */}
              {userDetailsTab === 'exams' && (
                <div className="space-y-3">
                  {selectedUserDetails.exams.length === 0 ? (
                    <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      Chưa có đề thi nào được đóng gói hoặc in bởi tài khoản này.
                    </div>
                  ) : (
                    <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
                      <table className="w-full min-w-[600px] text-left text-xs">
                        <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                          <tr>
                            <th className="py-2.5 px-3">Mã &amp; Tên Đề Thi</th>
                            <th className="py-2.5 px-3">Học Phần</th>
                            <th className="py-2.5 px-3">Thời Lượng</th>
                            <th className="py-2.5 px-3">Định Dạng Xuất</th>
                            <th className="py-2.5 px-3">Mã Hoán Vị</th>
                            <th className="py-2.5 px-3">Thời Gian Đóng Gói</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {selectedUserDetails.exams.map((ex: any) => (
                            <tr key={ex.id} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3 font-semibold text-slate-900">
                                <div>{ex.title}</div>
                                <span className="font-mono text-[10px] text-slate-400">{ex.id}</span>
                              </td>
                              <td className="py-2.5 px-3 text-slate-700">{ex.subject}</td>
                              <td className="py-2.5 px-3">{ex.durationMinutes} phút ({ex.questionCount} câu)</td>
                              <td className="py-2.5 px-3">
                                <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono ${
                                  ex.format === 'docx' ? 'bg-blue-50 text-blue-700 border border-blue-200' : 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                                }`}>
                                  {ex.format}
                                </span>
                              </td>
                              <td className="py-2.5 px-3 font-mono text-slate-600">
                                {Array.isArray(ex.examCodes) ? ex.examCodes.join(', ') : '101, 102, 103, 104'}
                              </td>
                              <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{ex.createdAt}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 5: LOGIN HISTORY */}
              {userDetailsTab === 'logins' && (
                <div className="space-y-3">
                  {selectedUserDetails.loginHistory.length === 0 ? (
                    <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      Chưa ghi nhận phiên đăng nhập nào trong CSDL auth.db.
                    </div>
                  ) : (
                    <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
                      <table className="w-full min-w-[600px] text-left text-xs">
                        <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                          <tr>
                            <th className="py-2.5 px-3">Thời Gian Đăng Nhập</th>
                            <th className="py-2.5 px-3">Thiết Bị &amp; Môi Trường</th>
                            <th className="py-2.5 px-3">Loại Xác Thực</th>
                            <th className="py-2.5 px-3">Trạng Thái Phiên</th>
                            <th className="py-2.5 px-3">Hạn Hiệu Lực</th>
                            <th className="py-2.5 px-3 text-right">Thao tác</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {selectedUserDetails.loginHistory.map((sess: any, sIdx: number) => (
                            <tr key={sess.id} className="hover:bg-slate-50">
                              <td className="py-2.5 px-3 font-mono text-slate-700">{sess.createdAt}</td>
                              <td className="py-2.5 px-3 text-slate-800">{sess.deviceInfo}</td>
                              <td className="py-2.5 px-3 font-mono text-slate-500 text-[11px]">{sess.tokenType}</td>
                              <td className="py-2.5 px-3">
                                <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                                  sess.status === 'active'
                                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                    : sess.status === 'revoked'
                                    ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                                    : 'bg-slate-100 text-slate-600'
                                }`}>
                                  {sess.status === 'active' ? 'Đang hoạt động' : sess.status === 'revoked' ? 'Đã thu hồi' : 'Hết hạn'}
                                </span>
                              </td>
                              <td className="py-2.5 px-3 font-mono text-[10px] text-slate-400">{sess.expiresAt || 'Không rõ'}</td>
                              <td className="py-2.5 px-3 text-right">
                                {sess.status === 'active' ? (
                                  <button
                                    type="button"
                                    data-testid={`admin-user-revoke-sess-${sIdx}-btn`}
                                    onClick={() => handleRevokeSingleSession(selectedUserDetails.user.id, sess.id)}
                                    className="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-[#da1c2d] border border-rose-200 text-[10px] font-bold cursor-pointer"
                                  >
                                    Đăng xuất
                                  </button>
                                ) : (
                                  <span className="text-[10px] text-slate-300">—</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 6: AUDITS */}
              {userDetailsTab === 'audits' && (
                <div className="space-y-3">
                  {selectedUserDetails.auditLogs.length === 0 ? (
                    <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      Không có sự kiện kiểm toán nào liên quan đến tài khoản này trong CSDL admin.db.
                    </div>
                  ) : (
                    <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-white">
                      {selectedUserDetails.auditLogs.map((log: any) => (
                        <div key={log.id} className="p-3 flex items-start justify-between gap-3 hover:bg-slate-50 transition-colors">
                          <div className="space-y-0.5">
                            <div className="flex items-center gap-2">
                              <span className={`text-[10px] font-bold px-2 py-0.2 rounded uppercase font-mono ${
                                log.severity === 'critical'
                                  ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                                  : log.severity === 'warning'
                                  ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                  : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              }`}>
                                {log.action}
                              </span>
                              <span className="font-mono text-slate-500 text-[11px]">{log.ipAddress}</span>
                            </div>
                            <p className="text-slate-800 text-xs">{log.detail}</p>
                          </div>
                          <span className="font-mono text-slate-400 text-[10px] shrink-0">{log.timestamp}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
              </div>
            </div>

            {/* Modal Footer */}
            <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50/80 flex flex-col-reverse sm:flex-row sm:items-center justify-between gap-2.5 shrink-0">
              <span className="text-[10px] sm:text-[11px] text-slate-400 font-mono leading-relaxed">
                PostgreSQL microservices: auth • payment • documents • exams • admin
              </span>
              <button
                type="button"
                data-testid="admin-user-details-footer-close-btn"
                onClick={() => setSelectedUserDetails(null)}
                className="w-full sm:w-auto shrink-0 whitespace-nowrap px-5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs transition-all shadow-xs cursor-pointer"
              >
                Đóng Cửa Sổ
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── CỔNG XÁC THỰC SINH TRẮC HỌC TỐI MẬT (FACEID / VÂN TAY / PIN) ── */}
      <SecretCommandAuthModal
        isOpen={showSecretAuthModal}
        userEmail={currentUser?.email}
        userName={currentUser?.fullName || 'Hồ Anh Vũ'}
        onClose={() => setShowSecretAuthModal(false)}
        onSuccess={(method) => {
          setShowSecretAuthModal(false);
          // Đánh thức Agent Remote trên laptop (Chuyển từ DORMANT sang ACTIVE theo yêu cầu của anh Vũ)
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

      {/* ── GIAO DIỆN CHỈ HUY TỐI MẬT TOÀN MÀN HÌNH (REMOTE AGENT CHAT) ── */}
      {isSecretCommandCenterOpen && (
        <AdminSecretCommandCenterScreen
          currentUser={currentUser}
          onExit={() => {
            // Đưa Agent Remote về chế độ ngủ đông (DORMANT) ngay khi đóng giao diện
            void apiClient.fetch(`${API_BASE}/agent-bridge/session/stop`, { method: 'POST' });
            setIsSecretCommandCenterOpen(false);
          }}
        />
      )}
      {/* ── MODAL XEM NHANH SỨC KHỎE CỤM MICROSERVICES (PORT 8000-8008) ── */}
      <QuickHealthModal
        isOpen={showQuickHealthModal}
        onClose={() => setShowQuickHealthModal(false)}
        servicesStatus={servicesStatus}
        isChecking={isCheckingServices}
        onRefresh={handlePingServices}
        vmMetrics={vmMetrics}
        onOpenFullServices={() => {
          setShowQuickHealthModal(false);
          setActiveTab('services');
        }}
      />

      {/* ── MODAL ĐỔI GIAO DIỆN HỆ THỐNG & HIỆU ỨNG ── */}
      <QuickThemeModal
        isOpen={showQuickThemeModal}
        onClose={() => setShowQuickThemeModal(false)}
        currentUserEmail={currentUser?.email}
      />

      {/* ── MODAL XÁC NHẬN THAO TÁC QUẢN TRỊ ── */}
      {confirmAction && (
        <div
          className="fixed inset-0 z-[120] flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4"
          data-testid="admin-confirm-modal"
        >
          <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-md w-full p-5 space-y-4">
            <h3 className="text-base font-bold text-slate-900">{confirmAction.title}</h3>
            <p className="text-sm text-slate-600 leading-relaxed">{confirmAction.message}</p>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                data-testid="admin-confirm-modal-cancel-btn"
                disabled={isConfirmBusy}
                onClick={() => setConfirmAction(null)}
                className="px-4 py-2 rounded-xl text-sm font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer disabled:opacity-50"
              >
                Hủy bỏ
              </button>
              <button
                type="button"
                data-testid="admin-confirm-modal-confirm-btn"
                disabled={isConfirmBusy}
                onClick={async () => {
                  setIsConfirmBusy(true);
                  try {
                    await confirmAction.onConfirm();
                    setConfirmAction(null);
                  } finally {
                    setIsConfirmBusy(false);
                  }
                }}
                className={`px-4 py-2 rounded-xl text-sm font-semibold text-white transition-colors cursor-pointer disabled:opacity-50 ${
                  confirmAction.tone === 'danger'
                    ? 'bg-rose-600 hover:bg-rose-700'
                    : 'bg-emerald-600 hover:bg-emerald-700'
                }`}
              >
                {isConfirmBusy ? 'Đang xử lý...' : confirmAction.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── QUANTA ADMIN AI COPILOT & BÀN TAY ẢO TỰ TRỎ (CÔ LẬP 100% KHỎI GIẢNG VIÊN) ── */}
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