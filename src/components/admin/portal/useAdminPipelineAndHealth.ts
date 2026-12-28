import { useState, useEffect, useRef, useCallback } from 'react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { MicroserviceStatus, VmHardwareMetrics } from '../adminTypes';
import type { AdminConfirmAction } from './useAdminPortalData';

export const INITIAL_SERVICES_STATUS: MicroserviceStatus[] = [
  { name: 'API Gateway', port: 8000, role: 'Cổng định tuyến tập trung, CORS & Reverse Proxy', technology: 'FastAPI, Uvicorn', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Auth Service', port: 8001, role: 'Xác thực đa vai trò, Bcrypt & JWT Access/Refresh', technology: 'FastAPI, PostgreSQL, Bcrypt', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Document Service', port: 8002, role: 'Trích xuất giáo trình PDF/DOCX, Lọc nhiễu Noise Filter', technology: 'PyMuPDF, python-docx, OCR', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'RAG Service', port: 8003, role: 'Vector Search, MMR Diversity Re-rank & SLA Window', technology: 'E5 Đa ngữ INT8 · PostgreSQL', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'AI Service', port: 8004, role: 'Sinh câu hỏi ma trận Bloom, Prompt Engineering', technology: 'Google Gemini API', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Exam Service', port: 8005, role: 'Trộn 4 mã đề, Đóng gói xuất Word DOCX / PDF OMR', technology: 'FastAPI, python-docx, ReportLab', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Admin Service', port: 8006, role: 'Quản trị RBAC, Giám sát 10 Services & Khóa tài khoản', technology: 'FastAPI, PostgreSQL, SQLAlchemy', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Payment Service', port: 8007, role: 'Quản lý Gói cước, Sinh mã VietQR & Kích hoạt tự động', technology: 'FastAPI, PostgreSQL, PayOS SDK', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Support Service', port: 8008, role: 'Quản trị Ticket Hỗ trợ, SLA Tracking & Cẩm nang FAQ', technology: 'FastAPI, PostgreSQL', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
  { name: 'Student Service', port: 8009, role: 'Quản lý Lớp học tập HS/SV, Thi thử SEB & Trợ lý AI Học tập', technology: 'FastAPI, PostgreSQL, Gemini', status: 'checking', latencyMs: 0, details: 'Đang kiểm tra...' },
];

interface UseAdminPipelineAndHealthParams {
  activeTab: any;
  showQuickHealthModal: boolean;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  setConfirmAction: (action: AdminConfirmAction | null) => void;
}

export function useAdminPipelineAndHealth({
  activeTab,
  showQuickHealthModal,
  onShowToast,
  setConfirmAction,
}: UseAdminPipelineAndHealthParams) {
  const [vmMetrics, setVmMetrics] = useState<VmHardwareMetrics | null>(null);
  const [isFetchingVmMetrics, setIsFetchingVmMetrics] = useState(false);
  const [servicesStatus, setServicesStatus] = useState<MicroserviceStatus[]>(INITIAL_SERVICES_STATUS);
  const [isCheckingServices, setIsCheckingServices] = useState(false);
  const [servicesLastUpdated, setServicesLastUpdated] = useState<string | null>(null);
  const isPollingServicesRef = useRef(false);
  const isPollingPipelinesRef = useRef(false);
  const isPollingVmRef = useRef(false);
  const servicesStatusRef = useRef(servicesStatus);
  servicesStatusRef.current = servicesStatus;

  const [pipelineTasks, setPipelineTasks] = useState<any[]>([]);
  const [pipelineSummary, setPipelineSummary] = useState<any | null>(null);
  const [isLoadingPipelines, setIsLoadingPipelines] = useState(false);
  const [isRetryingTaskId, setIsRetryingTaskId] = useState<string | null>(null);
  const [isCancelingTaskId, setIsCancelingTaskId] = useState<string | null>(null);

  const fetchLivePipelines = async (silent = false) => {
    if (isPollingPipelinesRef.current) return;
    isPollingPipelinesRef.current = true;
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
      isPollingPipelinesRef.current = false;
      if (!silent) setIsLoadingPipelines(false);
    }
  };

  useEffect(() => {
    if (activeTab === 'pipeline_monitor') {
      void fetchLivePipelines(false);
      const interval = setInterval(() => {
        if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
        void fetchLivePipelines(true);
      }, 5000);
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

  const refreshServicesHealth = useCallback(async (silent = false) => {
    if (isPollingServicesRef.current) return;
    isPollingServicesRef.current = true;
    if (!silent) setIsCheckingServices(true);
    try {
      try {
        const healthUrl = silent ? `${API_BASE}/admin/services/health` : `${API_BASE}/admin/services/health?force=true`;
        const res = await apiClient.fetch(healthUrl);
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.services) && data.services.length > 0) {
            setServicesStatus(data.services);
            setServicesLastUpdated(new Date().toLocaleTimeString('vi-VN', { hour12: false }));
            if (!silent) {
              onShowToast('success', 'Kiểm tra hạ tầng hoàn tất', `${data.onlineCount}/${data.totalServices} Microservices (8000–8009) đang phản hồi thực tế!`);
            }
            return;
          }
        }
      } catch (err) {
        console.warn('[ADMIN HEALTH] Không lấy được /admin/services/health:', err);
      }
      if (silent) return;
      const isLocalHost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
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
            if (res.ok) return { ...svc, status: 'healthy' as const, latencyMs: latency, details: `HTTP 200 (${latency}ms)` };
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
    if (isPollingVmRef.current) return;
    isPollingVmRef.current = true;
    if (!silent) setIsFetchingVmMetrics(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/vm/metrics`);
      if (res.ok) {
        const data = await res.json();
        if (data && data.status === 'success') setVmMetrics(data as VmHardwareMetrics);
      }
    } catch (err) {
      if (!silent) console.warn('[ADMIN VM] Không lấy được /admin/vm/metrics:', err);
    } finally {
      isPollingVmRef.current = false;
      if (!silent) setIsFetchingVmMetrics(false);
    }
  }, []);

  const handlePingServices = async () => {
    await Promise.all([refreshServicesHealth(false), fetchVmMetrics(false)]);
  };

  useEffect(() => {
    const isDetailedView = activeTab === 'services' || showQuickHealthModal;
    const isOverview = activeTab === 'overview' && !isDetailedView;
    if (!isDetailedView && !isOverview) return;
    void fetchVmMetrics(true);
    if (activeTab === 'services') void fetchLivePipelines(true);
    const pollMs = isDetailedView ? 8000 : 15000;
    const triggerLivePing = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      void refreshServicesHealth(true);
      if (isDetailedView) void fetchVmMetrics(true);
      if (activeTab === 'services') void fetchLivePipelines(true);
    };
    const interval = setInterval(triggerLivePing, pollMs);
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') triggerLivePing();
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [activeTab, showQuickHealthModal, refreshServicesHealth, fetchVmMetrics]);

  return {
    vmMetrics,
    isFetchingVmMetrics,
    servicesStatus,
    setServicesStatus,
    isCheckingServices,
    servicesLastUpdated,
    setServicesLastUpdated,
    pipelineTasks,
    pipelineSummary,
    isLoadingPipelines,
    isRetryingTaskId,
    isCancelingTaskId,
    fetchLivePipelines,
    handleRetryPipeline,
    handleCancelPipeline,
    refreshServicesHealth,
    fetchVmMetrics,
    handlePingServices,
  };
}
