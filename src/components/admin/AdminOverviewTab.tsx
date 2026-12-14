import React, { useEffect, useState } from 'react';
import writeXlsxFile from 'write-excel-file/browser';
import { buildSheetDataFromRecords } from '../../utils/paymentExcelHelper';
import {
  Activity,
  ArrowRight,
  BookOpen,
  Check,
  Cpu,
  CreditCard,
  Database,
  Flame,
  Globe,
  HardDrive,
  Key,
  Layers,
  Lightbulb,
  Lock,
  Package,
  RefreshCw,
  Server,
  Settings,
  Shield,
  ShieldCheck,
  Sliders,
  Sparkles,
  Users,
  Zap,
  Terminal,
} from 'lucide-react';
import { UserProfile, SecurityAuditLog } from '../../types';
import { MicroserviceStatus, RealOverviewKPIs } from './adminTypes';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  broadcastSystemConfig,
  getCachedSystemConfig,
  SystemOperationalConfig,
} from '../../utils/systemConfig';
import { AdminGlobalFilterBar, AdminTimeRange } from './AdminGlobalFilterBar';
import { AdminExecutiveCharts, DashboardChartsData } from './AdminExecutiveCharts';
import { AdminUploadPolicyPanel } from './AdminUploadPolicyPanel';
import { DEFAULT_UPLOAD_POLICY, UploadPolicyConfig } from '../../utils/systemConfig';

export interface AdminOverviewTabProps {
  usersList: UserProfile[];
  servicesStatus: MicroserviceStatus[];
  servicesLastUpdated?: string | null;
  auditLogs: SecurityAuditLog[];
  overviewKpis: RealOverviewKPIs | null;
  isLoading: boolean;
  loadAllRealData: () => void;
  setActiveTab: (tab: any) => void;
  onOpenSecretCommand?: () => void;
  onInspectUserEmailOrId?: (userIdOrEmail: string) => void;
  actorEmail?: string;
}

export const AdminOverviewTab: React.FC<AdminOverviewTabProps> = ({
  usersList,
  servicesStatus,
  servicesLastUpdated,
  auditLogs,
  overviewKpis,
  isLoading,
  loadAllRealData,
  setActiveTab,
  onOpenSecretCommand,
  onInspectUserEmailOrId,
  actorEmail,
}) => {
  const activeDirectoryUsers = usersList.filter((u) => u.status !== 'deleted');
  const adminCount = overviewKpis?.adminsCount ?? activeDirectoryUsers.filter((u) => u.role === 'admin').length;
  const hodCount = overviewKpis?.hodCount ?? activeDirectoryUsers.filter((u) => u.role === 'head_of_department').length;
  const lecCount = overviewKpis?.lecturerCount ?? activeDirectoryUsers.filter((u) => u.role === 'lecturer').length;
  const lockedCount = overviewKpis?.lockedUsers ?? activeDirectoryUsers.filter((u) => u.status === 'locked').length;
  const totalDocs = overviewKpis?.totalDocuments ?? 0;
  const totalQuestions = overviewKpis?.totalQuestionBank ?? 0;
  const totalExams = overviewKpis?.totalApprovedExams ?? 0;
  const totalServicesCount = servicesStatus.length;
  const onlineServicesCount = servicesStatus.filter((s) => s.status === 'healthy').length;

  // ─── Global Filter & Visual Analytics State ──────────────────────────────
  const nowInitial = new Date();
  const [timeRange, setTimeRange] = useState<AdminTimeRange>('30d');
  const [department, setDepartment] = useState<string>('all');
  const [heatPeriod, setHeatPeriod] = useState<{ year: number; month: number }>({
    year: nowInitial.getFullYear(),
    month: nowInitial.getMonth() + 1,
  });
  const [chartsData, setChartsData] = useState<DashboardChartsData | null>(null);
  const [loadingCharts, setLoadingCharts] = useState<boolean>(false);

  // ─── Tùy biến Hệ thống Master Controls State (Đồng bộ thật với admin.db) ─
  const [allowRegistration, setAllowRegistration] = useState<boolean>(() => {
    return getCachedSystemConfig().allow_registration;
  });
  const [defaultModel, setDefaultModel] = useState<string>(() => {
    return getCachedSystemConfig().default_ai_model;
  });
  const [maxUploadMb, setMaxUploadMb] = useState<number>(() => {
    return getCachedSystemConfig().max_upload_mb;
  });
  const [peakExamMode, setPeakExamMode] = useState<boolean>(() => {
    return getCachedSystemConfig().peak_exam_mode;
  });
  const [featureFlags, setFeatureFlags] = useState<Record<string, boolean>>(() => ({
    ...getCachedSystemConfig().feature_flags,
  }));
  const [uploadPolicy, setUploadPolicy] = useState<UploadPolicyConfig>(
    () => getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY
  );
  const [actionNotice, setActionNotice] = useState<{ text: string; isError?: boolean } | null>(null);
  const [savingConfig, setSavingConfig] = useState<boolean>(false);

  const applyServerConfig = (cfg: Partial<SystemOperationalConfig>) => {
    const synced = broadcastSystemConfig(cfg);
    setAllowRegistration(synced.allow_registration);
    setDefaultModel(synced.default_ai_model);
    setMaxUploadMb(synced.max_upload_mb);
    setPeakExamMode(synced.peak_exam_mode);
    setFeatureFlags({ ...synced.feature_flags });
    if (synced.upload_policy) setUploadPolicy(synced.upload_policy);
  };

  const loadChartsAndConfig = async (
    rangeVal = timeRange,
    deptVal = department,
    hYear = heatPeriod.year,
    hMonth = heatPeriod.month
  ) => {
    setLoadingCharts(true);
    try {
      const [cRes, sRes] = await Promise.all([
        apiClient.fetch(
          `${API_BASE}/admin/analytics/dashboard-charts?range=${rangeVal}&department=${encodeURIComponent(deptVal)}&heat_year=${hYear}&heat_month=${hMonth}`
        ),
        apiClient.fetch(`${API_BASE}/admin/system-config`),
      ]);
      if (cRes.ok) {
        setChartsData(await cRes.json());
      }
      if (sRes.ok) {
        const sJson = await sRes.json();
        const cfg = sJson?.config;
        if (cfg) {
          applyServerConfig(cfg);
        }
      }
    } finally {
      setLoadingCharts(false);
    }
  };

  useEffect(() => {
    void loadChartsAndConfig(timeRange, department, heatPeriod.year, heatPeriod.month);
  }, [timeRange, department, heatPeriod.year, heatPeriod.month]);

  useEffect(() => {
    const handleReloadEvent = () => {
      void loadChartsAndConfig(timeRange, department, heatPeriod.year, heatPeriod.month);
    };
    window.addEventListener('admin:reload-charts', handleReloadEvent);
    return () => window.removeEventListener('admin:reload-charts', handleReloadEvent);
  }, [timeRange, department, heatPeriod.year, heatPeriod.month]);

  const showNotice = (text: string, isError = false) => {
    setActionNotice({ text, isError });
    setTimeout(() => setActionNotice(null), 4000);
  };

  const persistSystemConfig = async (patch: Record<string, any>, successMessage: string) => {
    setSavingConfig(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...patch, actor_email: actorEmail || 'quizgen.ai.team@gmail.com' }),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody?.detail || `HTTP ${res.status} — Không thể lưu cấu hình vào máy chủ.`);
      }
      const data = await res.json();
      if (data?.config) {
        applyServerConfig(data.config);
      } else {
        broadcastSystemConfig(patch);
      }
      showNotice(successMessage, false);
    } catch (err: any) {
      showNotice(`Lỗi lưu cấu hình: ${err?.message || 'Không kết nối được admin-service (cổng 8006).'}`, true);
      void loadChartsAndConfig(timeRange, department);
    } finally {
      setSavingConfig(false);
    }
  };

  const handleToggleRegistration = () => {
    const nextVal = !allowRegistration;
    setAllowRegistration(nextVal);
    broadcastSystemConfig({ allow_registration: nextVal });
    void persistSystemConfig(
      { allow_registration: nextVal },
      nextVal
        ? 'Đã MỞ cổng đăng ký tự do cho giảng viên (đã lưu admin.db).'
        : 'Đã KHÓA cổng đăng ký tự do toàn hệ thống (đã lưu admin.db).'
    );
  };

  const handleModelChange = (model: string) => {
    setDefaultModel(model);
    broadcastSystemConfig({ default_ai_model: model });
    void persistSystemConfig(
      { default_ai_model: model },
      `Đã đổi mô hình AI mặc định toàn trường sang: ${model} (đã lưu admin.db).`
    );
  };

  const handleUploadLimitChange = (mb: number) => {
    setMaxUploadMb(mb);
    broadcastSystemConfig({ max_upload_mb: mb });
    void persistSystemConfig(
      { max_upload_mb: mb },
      `Đã cập nhật hạn mức tải giáo trình tối đa: ${mb}MB/tệp (đã áp dụng cho backend upload).`
    );
  };

  const handleTogglePeakMode = () => {
    const nextVal = !peakExamMode;
    setPeakExamMode(nextVal);
    broadcastSystemConfig({ peak_exam_mode: nextVal });
    void persistSystemConfig(
      { peak_exam_mode: nextVal },
      nextVal
        ? 'Đã KÍCH HOẠT chế độ Giờ cao điểm Khảo thí (nhân đôi hạn mức AI & ưu tiên đề thi).'
        : 'Đã TẮT chế độ giờ cao điểm, vận hành tiêu chuẩn (đã lưu admin.db).'
    );
  };

  const handleToggleFeatureFlag = (flagKey: string, label: string) => {
    const nextFlags = { ...featureFlags, [flagKey]: !(featureFlags[flagKey] !== false) };
    setFeatureFlags(nextFlags);
    broadcastSystemConfig({ feature_flags: nextFlags as any });
    void persistSystemConfig(
      { feature_flags: nextFlags },
      `${nextFlags[flagKey] ? 'Đã BẬT' : 'Đã TẠM ĐÓNG'} phân hệ ${label} toàn trường (đã lưu admin.db).`
    );
  };

  const handleExportExecutiveExcel = () => {
    const seriesRows: Array<Record<string, string | number>> = (chartsData?.dailySeries || []).map((d) => ({
      'Ngày / Tháng': d.label,
      'Tài liệu': d.documents,
      'Tác vụ AI': d.aiJobs,
      'Token AI': d.aiTokens,
      'Câu hỏi': d.questions,
      'Đề thi': d.exams,
      'Doanh thu (VNĐ)': d.revenueVnd,
    }));
    const topRows: Array<Record<string, string | number>> = (chartsData?.topUsers || []).map((u, idx) => ({
      'Hạng': idx + 1,
      'Họ tên': u.fullName,
      'Email': u.email,
      'Khoa/Bộ môn': u.department,
      'Gói': u.planTier,
      'Tài liệu': u.documents,
      'Câu hỏi': u.questions,
      'Đề thi': u.exams,
      'Token AI': u.aiTokens,
    }));
    void writeXlsxFile([
      {
        sheet: 'BieuDo_TongQuan',
        data: seriesRows.length
          ? buildSheetDataFromRecords(seriesRows)
          : [[{ value: 'Không có dữ liệu', fontWeight: 'bold' as const }]],
      },
      {
        sheet: 'Top_GiangVien',
        data: topRows.length
          ? buildSheetDataFromRecords(topRows)
          : [[{ value: 'Không có dữ liệu', fontWeight: 'bold' as const }]],
      },
    ]).toFile(`QuizGen_Admin_Executive_Report_${timeRange}.xlsx`);
    showNotice('Đã xuất báo cáo điều hành Excel (.xlsx) thành công!');
  };

  const handleClearSystemCache = async () => {
    setSavingConfig(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config/clear-cache`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ actor_email: actorEmail || 'quizgen.ai.team@gmail.com' }),
      });
      await loadChartsAndConfig(timeRange, department);
      if (res.ok) {
        const data = await res.json();
        showNotice(data?.message || 'Đã dọn sạch bộ nhớ đệm Cache & đồng bộ lại toàn bộ số liệu CSDL.');
      } else {
        showNotice(`Không thể dọn cache từ máy chủ (HTTP ${res.status}).`, true);
      }
    } catch (err: any) {
      showNotice(`Lỗi kết nối khi dọn bộ nhớ đệm: ${err?.message || 'admin-service offline'}`, true);
    } finally {
      setSavingConfig(false);
    }
  };

  return (
        <div className="space-y-5 sm:space-y-6">
          {/* Global Control Bar (Time Range, Department, Xuất Excel) */}
          <AdminGlobalFilterBar
            timeRange={timeRange}
            onChangeTimeRange={setTimeRange}
            department={department}
            departmentsList={chartsData?.departmentsList || []}
            onChangeDepartment={setDepartment}
            onExportReport={handleExportExecutiveExcel}
            onRefresh={() => {
              loadAllRealData();
              void loadChartsAndConfig(timeRange, department);
            }}
            isLoading={isLoading || loadingCharts}
          />
          {/* Hero Executive KPI Strip (5-Column DOMATION-style High-Density Strip) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
            {/* Hero Gradient Card: Doanh thu & Tài chính */}
            <button
              type="button"
              data-testid="admin-kpi-revenue-btn"
              onClick={() => setActiveTab('payments')}
              title="Mở Gói cước & Doanh thu VietQR"
              className="w-full text-left bg-gradient-to-br from-[#008689] via-[#007377] to-teal-900 text-white rounded-[20px] p-4 space-y-2 shadow-md hover:shadow-lg hover:brightness-105 transition-all relative overflow-hidden cursor-pointer"
            >
              <div className="flex items-center justify-between text-teal-100 text-[11px] font-bold">
                <span>Doanh thu VietQR</span>
                <CreditCard className="w-4 h-4 text-teal-200" />
              </div>
              <div className="text-2xl font-extrabold leading-none">
                {((chartsData?.interactionSummary?.totalRevenueVnd) ?? 0).toLocaleString('vi-VN')}đ
              </div>
              <div className="text-[11px] text-teal-100/90 flex items-center justify-between pt-1">
                <span>{chartsData?.interactionSummary?.completedOrders ?? 0} đơn hoàn tất</span>
                <span className="px-1.5 py-0.5 rounded bg-white/15 font-mono text-[10px]">
                  {chartsData?.interactionSummary?.pendingOrders ?? 0} chờ
                </span>
              </div>
            </button>

            {/* Card 2: Người dùng & Phiên */}
            <button
              type="button"
              data-testid="admin-kpi-users-btn"
              onClick={() => setActiveTab('users')}
              title="Mở Quản lý Người dùng & Phân quyền"
              className="w-full text-left bg-white border border-[#E5EDF5] hover:border-sky-300 rounded-[20px] p-4 space-y-2 shadow-xs hover:shadow-sm transition-all cursor-pointer"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#142B45]">Người dùng &amp; Phiên</span>
                <Users className="w-4 h-4 text-sky-500" />
              </div>
              <div className="text-2xl font-extrabold text-[#142B45] leading-none">
                {activeDirectoryUsers.length} <span className="text-xs font-semibold text-emerald-600">({chartsData?.interactionSummary?.activeSessions ?? 0} phiên)</span>
              </div>
              <div className="flex items-center gap-1.5 text-[10px] text-[#64748B] truncate">
                <span className="text-[#008F95] font-bold">{lecCount} GV</span>•
                <span className="text-sky-600 font-bold">{hodCount} TBM</span>•
                <span className="text-[#EF4444] font-bold">{adminCount} Admin</span>
              </div>
            </button>

            {/* Card 3: Ngân hàng Đề & Chunks RAG */}
            <button
              type="button"
              data-testid="admin-kpi-exams-btn"
              onClick={() => setActiveTab('exams')}
              title="Mở Quản lý Đề thi & Giáo trình"
              className="w-full text-left bg-white border border-[#E5EDF5] hover:border-amber-300 rounded-[20px] p-4 space-y-2 shadow-xs hover:shadow-sm transition-all cursor-pointer"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#142B45]">Học liệu &amp; Đề thi</span>
                <BookOpen className="w-4 h-4 text-[#F59E0B]" />
              </div>
              <div className="text-2xl font-extrabold text-[#142B45] leading-none">
                {totalExams} Đề <span className="text-xs font-semibold text-slate-500">({totalQuestions} câu)</span>
              </div>
              <p className="text-[10px] text-[#64748B] truncate">
                {totalDocs} giáo trình • {(chartsData?.interactionSummary?.totalChunks ?? 0).toLocaleString('vi-VN')} chunks RAG
              </p>
            </button>

            {/* Card 4: AI & Dịch vụ Microservices */}
            <button
              type="button"
              data-testid="admin-kpi-ai-infra-btn"
              onClick={() => setActiveTab('pipeline_monitor')}
              title="Mở Tiến trình nền & Hạ tầng AI"
              className="w-full text-left bg-white border border-[#E5EDF5] hover:border-emerald-300 rounded-[20px] p-4 space-y-2 shadow-xs hover:shadow-sm transition-all cursor-pointer"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-[#142B45]">Hạ tầng &amp; Tác vụ AI</span>
                <Server className={`w-4 h-4 ${onlineServicesCount === totalServicesCount ? 'text-[#10B981]' : 'text-amber-500'}`} />
              </div>
              <div className={`text-2xl font-extrabold leading-none ${onlineServicesCount === totalServicesCount ? 'text-[#10B981]' : 'text-amber-600'}`}>
                {onlineServicesCount} / {totalServicesCount} <span className="text-xs font-semibold text-slate-500">({chartsData?.interactionSummary?.totalAiJobs ?? 0} jobs)</span>
              </div>
              <p className="text-[10px] text-[#64748B] truncate">
                RAG {chartsData?.interactionSummary?.avgRagLatencyMs ?? 0}ms • {chartsData?.interactionSummary?.totalCopilotMsgs ?? 0} chat Copilot
              </p>
            </button>

            {/* Card 5: Bảo mật & Hỗ trợ CSAT */}
            <button
              type="button"
              data-testid="admin-kpi-security-btn"
              onClick={() => setActiveTab('audit')}
              title="Mở Nhật ký An ninh & Kiểm toán"
              className="w-full text-left bg-white border border-[#E5EDF5] hover:border-purple-300 rounded-[20px] p-4 space-y-2 shadow-xs hover:shadow-sm transition-all cursor-pointer"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-purple-700">An ninh &amp; CSAT</span>
                <Lock className="w-4 h-4 text-purple-500" />
              </div>
              <div className="text-2xl font-extrabold text-purple-700 leading-none">
                {lockedCount} Khóa{' '}
                <span className="text-xs font-semibold text-amber-600">
                  ({(chartsData?.interactionSummary?.feedbacksCount ?? 0) > 0
                    ? `${chartsData?.interactionSummary?.avgCsatStars}★`
                    : 'Chưa có đánh giá'})
                </span>
              </div>
              <p className="text-[10px] text-[#64748B] truncate">
                {auditLogs.length} sự kiện kiểm toán • {chartsData?.interactionSummary?.openTickets ?? 0} ticket mở
              </p>
            </button>
          </div>

          {/* Visual Analytics Grid RIGHT AT TOP (Telemetry Matrix, Trend, Funnel, Heatmap Week/Month/Year, Depts, Top Lists, Change Log) */}
          <AdminExecutiveCharts
            chartsData={chartsData}
            onInspectUserEmailOrId={onInspectUserEmailOrId}
            onNavigateTab={setActiveTab}
            onChangeHeatPeriod={(year, month) => setHeatPeriod({ year, month })}
          />

          {/* Compact Header & Action Notice */}
          <div className="bg-gradient-to-r from-[#eef9fa] via-[#e5f6f8] to-[#daf2f7] rounded-2xl border border-[#cbebf2] px-5 py-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border ${
                onlineServicesCount === totalServicesCount
                  ? 'bg-[#E4F7F7] text-[#007F85] border-[#BCE8E8]'
                  : 'bg-amber-50 text-amber-800 border-amber-200'
              }`}>
                <span className={`w-2 h-2 rounded-full animate-pulse ${onlineServicesCount === totalServicesCount ? 'bg-[#10B981]' : 'bg-amber-500'}`} />
                {onlineServicesCount}/{totalServicesCount} Dịch vụ hoạt động
              </span>
              {onOpenSecretCommand && (
                <button
                  type="button"
                  data-testid="admin-overview-secret-command-btn"
                  onClick={onOpenSecretCommand}
                  className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-slate-900 hover:bg-slate-800 text-emerald-400 border border-emerald-500/50 cursor-pointer"
                >
                  <Terminal className="w-3.5 h-3.5" />
                  <span>Điều khiển từ xa (Agent CLI)</span>
                </button>
              )}
              <span className="text-xs font-bold text-[#142B45]">
                Bảng Điều Khiển Vận Hành Toàn Trường
              </span>
            </div>
            <button
              type="button"
              data-testid="admin-overview-sync-all-btn"
              onClick={loadAllRealData}
              disabled={isLoading}
              className="flex items-center gap-2 px-3.5 py-2 bg-white hover:bg-slate-50 text-[#142B45] font-semibold text-xs rounded-xl border border-slate-200 cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#008F95] ${isLoading ? 'animate-spin' : ''}`} />
              <span>Đồng bộ tất cả</span>
            </button>
          </div>

          {/* Action Notification Toast inside Admin Overview */}
          {actionNotice && (
            <div
              className={`text-xs font-bold px-4 py-3 rounded-2xl flex items-center justify-between shadow-xs animate-in fade-in border ${
                actionNotice.isError
                  ? 'bg-rose-50 border-rose-300 text-rose-800'
                  : 'bg-emerald-50 border-emerald-300 text-emerald-800'
              }`}
            >
              <div className="flex items-center gap-2">
                <Check className={`w-4 h-4 shrink-0 ${actionNotice.isError ? 'text-rose-600' : 'text-emerald-600'}`} />
                <span>{actionNotice.text}</span>
              </div>
              <button
                type="button"
                data-testid="admin-overview-notice-close-btn"
                onClick={() => setActionNotice(null)}
                className={`text-xs font-semibold ${
                  actionNotice.isError ? 'text-rose-600 hover:text-rose-900' : 'text-emerald-600 hover:text-emerald-900'
                }`}
              >
                Đóng
              </button>
            </div>
          )}

          {/* System Master Controls & High-Level Customization (Bảng Điều Khiển Tùy Biến Hệ Thống) */}
          <div className="bg-white border border-[#E5EDF5] rounded-[24px] p-6 sm:p-7 space-y-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)]">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-xl bg-amber-50 text-amber-600 border border-amber-200 flex items-center justify-center shrink-0">
                  <Sliders className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-[#142B45] uppercase tracking-wide">
                    Cài đặt vận hành hệ thống
                  </h3>
                  <p className="text-xs text-slate-500">
                    Thiết lập quyền đăng ký, mô hình AI mặc định và hạn mức tài nguyên.
                  </p>
                </div>
              </div>

              {/* Quick Actions Shortcuts */}
              <div className="flex items-center gap-2 flex-wrap">
                <button
                  type="button"
                  data-testid="admin-overview-goto-exams-btn"
                  onClick={() => setActiveTab('exams')}
                  className="px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
                >
                  <BookOpen className="w-3.5 h-3.5" />
                  <span>Đề thi &amp; Giáo trình</span>
                </button>
                <button
                  type="button"
                  data-testid="admin-overview-goto-users-btn"
                  onClick={() => setActiveTab('users')}
                  className="px-3 py-1.5 rounded-xl bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
                >
                  <Users className="w-3.5 h-3.5" />
                  <span>Người dùng ({activeDirectoryUsers.length})</span>
                </button>
                <button
                  type="button"
                  data-testid="admin-overview-goto-payments-btn"
                  onClick={() => setActiveTab('payments')}
                  className="px-3 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
                >
                  <CreditCard className="w-3.5 h-3.5" />
                  <span>Gói cước &amp; Doanh thu</span>
                </button>
              </div>
            </div>

            {/* Controls Grid */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {/* Control 1: Đăng ký tự do */}
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-800">Cổng đăng ký tài khoản</span>
                    <Globe className="w-4 h-4 text-slate-400" />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    {allowRegistration ? 'Cho phép người dùng tự đăng ký tài khoản' : 'Đang khóa, tài khoản do quản trị viên cấp'}
                  </p>
                </div>
                <button
                  type="button"
                  data-testid="admin-overview-reg-toggle-btn"
                  disabled={savingConfig}
                  onClick={handleToggleRegistration}
                  className={`w-full py-1.5 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer flex items-center justify-center gap-1.5 disabled:opacity-60 ${
                    allowRegistration
                      ? 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-2xs'
                      : 'bg-rose-100 text-rose-800 border border-rose-300'
                  }`}
                >
                  {allowRegistration ? 'Đang mở (Tự do)' : 'Đang khóa (Chỉ mời)'}
                </button>
              </div>

              {/* Control 2: Mô hình AI */}
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-800">Mô hình AI mặc định</span>
                    <Cpu className="w-4 h-4 text-purple-500" />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Động cơ sinh ma trận câu hỏi và đề thi
                  </p>
                </div>
                <select
                  data-testid="admin-overview-ai-model-select"
                  disabled={savingConfig}
                  value={defaultModel}
                  onChange={(e) => handleModelChange(e.target.value)}
                  className="w-full bg-white border border-slate-200 text-slate-800 text-xs font-bold rounded-xl px-2.5 py-1.5 outline-none focus:border-[#008689] cursor-pointer disabled:opacity-60"
                >
                  <option value="gemini-2.5-flash">Gemini 2.5 Flash (Tốc độ cao)</option>
                  <option value="gemini-2.5-pro">Gemini 2.5 Pro (Độ sâu học thuật)</option>
                  <option value="claude-3-5-sonnet">Claude 3.5 Sonnet (Nâng cao)</option>
                  <option value="local-ollama">Ollama Qwen2.5 (Máy chủ nội bộ)</option>
                </select>
              </div>

              {/* Control 3: Hạn mức tệp giáo trình */}
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-800">Hạn mức tải giáo trình</span>
                    <HardDrive className="w-4 h-4 text-teal-600" />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Dung lượng tối đa cho mỗi tệp tài liệu
                  </p>
                </div>
                <div className="grid grid-cols-3 gap-1.5">
                  {[25, 50, 100].map((mb) => (
                    <button
                      key={mb}
                      type="button"
                      data-testid={`admin-overview-upload-${mb}-btn`}
                      disabled={savingConfig}
                      onClick={() => handleUploadLimitChange(mb)}
                      className={`py-1 rounded-lg text-xs font-bold transition-all cursor-pointer disabled:opacity-60 ${
                        maxUploadMb === mb
                          ? 'bg-[#008689] text-white shadow-2xs'
                          : 'bg-white text-slate-700 border border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      {mb}MB
                    </button>
                  ))}
                </div>
              </div>

              {/* Control 4: Giờ cao điểm khảo thí */}
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-800">Chế độ giờ cao điểm</span>
                    <Flame className="w-4 h-4 text-amber-500" />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    {peakExamMode ? 'Ưu tiên tối đa tài nguyên cho kỳ thi' : 'Vận hành tiêu chuẩn'}
                  </p>
                </div>
                <button
                  type="button"
                  data-testid="admin-overview-peak-mode-btn"
                  disabled={savingConfig}
                  onClick={handleTogglePeakMode}
                  className={`w-full py-1.5 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer flex items-center justify-center gap-1.5 disabled:opacity-60 ${
                    peakExamMode
                      ? 'bg-amber-500 hover:bg-amber-600 text-white shadow-2xs animate-pulse'
                      : 'bg-slate-200 text-slate-700 hover:bg-slate-300'
                  }`}
                >
                  <Zap className="w-3.5 h-3.5" />
                  <span>{peakExamMode ? 'Đang bật cao điểm' : 'Bật chế độ cao điểm'}</span>
                </button>
              </div>
            </div>

            {/* Quick Maintenance & Feature Flags Bar */}
            <div className="pt-3 border-t border-slate-100 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-bold text-slate-600 mr-1">Đóng/Mở Phân hệ toàn trường:</span>
                {[
                  { key: 'forum_enabled', label: 'Diễn đàn' },
                  { key: 'qgroup_enabled', label: 'Nhóm Q-Group' },
                  { key: 'payments_enabled', label: 'Thanh toán VietQR' },
                  { key: 'ai_copilot_enabled', label: 'Quanta AI Copilot' },
                  { key: 'qti_export_enabled', label: 'Xuất QTI LMS' },
                ].map((f) => {
                  const enabled = featureFlags[f.key] !== false;
                  return (
                    <button
                      key={f.key}
                      type="button"
                      data-testid={`admin-overview-flag-${f.key}-btn`}
                      onClick={() => handleToggleFeatureFlag(f.key, f.label)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border transition-all cursor-pointer ${
                        enabled
                          ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                          : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
                      }`}
                    >
                      {f.label}: {enabled ? 'BẬT' : 'TẮT'}
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-slate-500">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                  <span>Cấu hình lưu thực tế vào admin.db • Đồng bộ đa dịch vụ</span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    data-testid="admin-overview-clear-cache-btn"
                    disabled={savingConfig}
                    onClick={handleClearSystemCache}
                    className="px-3 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold transition-colors cursor-pointer disabled:opacity-60"
                  >
                    Dọn dẹp bộ nhớ đệm
                  </button>
                  <button
                    type="button"
                    data-testid="admin-overview-pipeline-btn"
                    onClick={() => setActiveTab('pipeline_monitor')}
                    className="px-3 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] font-semibold transition-colors cursor-pointer"
                  >
                    Tiến trình nền
                  </button>
                </div>
              </div>
            </div>
          </div>

          <AdminUploadPolicyPanel
            initialPolicy={uploadPolicy}
            actorEmail={actorEmail}
            onSaved={(nextPolicy) => {
              setUploadPolicy(nextPolicy);
              if (nextPolicy?.tiers?.pro?.max_mb) {
                setMaxUploadMb(nextPolicy.tiers.pro.max_mb);
              }
            }}
          />

          {/* Quick Microservices Overview Grid */}
          <div className="bg-white border border-[#E5EDF5] rounded-[20px] p-6 sm:p-7 space-y-4 shadow-[0_4px_18px_rgba(25,70,100,0.04)]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <div className="w-7 h-7 rounded-lg bg-[#E4F7F7] text-[#008F95] flex items-center justify-center shrink-0">
                  <Server className="w-4 h-4" />
                </div>
                <h3 className="text-xs sm:text-sm font-bold text-[#142B45] uppercase tracking-wide">
                  Trạng thái các dịch vụ hệ thống
                </h3>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#ECFDF5] border border-[#A7F3D0] text-[11px] font-semibold text-[#047857] whitespace-nowrap tabular-nums">
                  <span className="relative flex h-2 w-2 shrink-0">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
                  </span>
                  <span>
                    Thời gian thực{servicesLastUpdated ? ` • ${servicesLastUpdated}` : ''}
                  </span>
                </span>
              </div>
              <button
                type="button"
                data-testid="admin-overview-open-services-btn"
                onClick={() => setActiveTab('services')}
                className="text-xs text-[#008F95] hover:text-[#00777D] hover:underline font-semibold flex items-center gap-1.5 transition-colors cursor-pointer group"
              >
                <span>Kiểm tra chi tiết</span>
                <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {servicesStatus.map((s) => {
                const isHealthy = s.status === 'healthy';
                const isChecking = s.status === 'checking';
                const latencyMs = s.latencyMs ?? 0;
                const dotClass = isHealthy
                  ? 'bg-[#10B981] animate-pulse'
                  : isChecking
                    ? 'bg-amber-400 animate-pulse'
                    : 'bg-rose-500';
                const latencyClass = !isHealthy
                  ? isChecking
                    ? 'text-slate-500 bg-slate-100 border-slate-200'
                    : 'text-rose-700 bg-rose-50 border-rose-200'
                  : latencyMs >= 250
                    ? 'text-rose-700 bg-rose-50 border-rose-200'
                    : latencyMs >= 80
                      ? 'text-amber-700 bg-amber-50 border-amber-200'
                      : 'text-[#047857] bg-[#ECFDF5] border-[#A7F3D0]';
                const latencyLabel = isChecking
                  ? '...'
                  : isHealthy
                    ? `${latencyMs}ms`
                    : 'Offline';

                return (
                  <div
                    key={s.port}
                    data-service-port={s.port}
                    className={`p-3.5 sm:p-4 rounded-2xl border transition-all duration-200 shadow-2xs hover:shadow-xs flex flex-col justify-between hover:-translate-y-0.5 ${
                      !isHealthy && !isChecking
                        ? 'bg-rose-50/40 border-rose-200 hover:border-rose-300 hover:bg-white'
                        : 'bg-[#F7FAFC] border-[#E2EAF2] hover:border-[#008F95]/50 hover:bg-white'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className={`w-2 h-2 rounded-full shrink-0 ${dotClass}`} />
                        <span className="text-xs sm:text-sm font-bold text-[#142B45] truncate">{s.name}</span>
                        <span className="text-xs text-[#91A2B8] font-mono">
                          :{s.port}
                        </span>
                      </div>
                      <span
                        className={`text-[11px] font-mono font-bold px-2 py-0.5 rounded-md border shrink-0 min-w-[60px] text-center tabular-nums transition-colors duration-300 ${latencyClass}`}
                      >
                        {latencyLabel}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#526782] line-clamp-1 mt-1.5 leading-relaxed">{s.role}</p>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Bottom Recent Audit & Security Banner */}
          <div className="bg-gradient-to-r from-[#E3F6F9] via-[#E6F8FA] to-[#C7F0F6] border border-[#BCE8F0] rounded-[22px] p-4 sm:p-5 flex items-center justify-between gap-4 shadow-[0_4px_18px_rgba(0,134,137,0.05)] relative overflow-hidden">
            {/* Ambient Cyan Ripple Glow behind Shield */}
            <div className="absolute -right-6 top-1/2 -translate-y-1/2 w-48 h-48 rounded-full bg-gradient-to-br from-teal-200/50 to-cyan-300/40 blur-md pointer-events-none" />

            <div className="flex items-center gap-3.5 min-w-0 relative z-10">
              <div className="w-10 h-10 rounded-full bg-amber-100/90 text-amber-600 flex items-center justify-center shrink-0 shadow-2xs">
                <Lightbulb className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <h4 className="text-xs sm:text-sm font-bold text-[#142B45] leading-snug truncate">
                  Nhật ký an ninh &amp; kiểm toán gần nhất
                </h4>
                <p className="text-xs text-slate-600 truncate mt-0.5">
                  Hệ thống hoạt động ổn định, ghi nhận đầy đủ lịch sử thao tác.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-3 shrink-0 relative z-10">
              <button
                type="button"
                data-testid="admin-overview-open-audit-btn"
                onClick={() => setActiveTab('audit')}
                className="px-4 py-2 bg-white/95 hover:bg-white text-[#008689] font-semibold text-xs rounded-full border border-[#008689] shadow-2xs transition-all duration-200 hover:-translate-y-0.5 active:translate-y-0 flex items-center gap-1.5 cursor-pointer whitespace-nowrap"
              >
                <span>Toàn bộ nhật ký ({auditLogs.length})</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
              <div className="w-10 h-10 rounded-2xl bg-teal-500/20 text-[#008689] border border-[#008689]/40 flex items-center justify-center shrink-0 shadow-xs">
                <ShieldCheck className="w-5 h-5" />
              </div>
            </div>
          </div>
        </div>

  );
};
