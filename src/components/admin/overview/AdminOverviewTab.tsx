import React, { useEffect, useState } from 'react';
import writeXlsxFile from 'write-excel-file/browser';
import {
  BookOpen,
  Check,
  CreditCard,
  Lock,
  Server,
  Users,
} from 'lucide-react';
import { buildSheetDataFromRecords } from '../../../utils/paymentExcelHelper';
import { UserProfile, SecurityAuditLog } from '../../../types';
import { MicroserviceStatus, RealOverviewKPIs } from '../adminTypes';
import apiClient, { API_BASE } from '../../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  getCachedSystemConfig,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../../utils/systemConfig';
import { AdminGlobalFilterBar, AdminTimeRange } from '../AdminGlobalFilterBar';
import { AdminExecutiveCharts, DashboardChartsData } from '../AdminExecutiveCharts';
import { AdminActionCenterBar } from './AdminActionCenterBar';
import { AdminSystemControlsCard } from './AdminSystemControlsCard';

export interface AdminOverviewTabProps {
  usersList: UserProfile[];
  servicesStatus: MicroserviceStatus[];
  servicesLastUpdated?: string | null;
  auditLogs: SecurityAuditLog[];
  overviewKpis: RealOverviewKPIs | null;
  quarantinePendingCount?: number;
  isLoading: boolean;
  loadAllRealData: () => void;
  setActiveTab: (tab: any) => void;
  onOpenLibraryPolicy?: () => void;
  onOpenQuarantine?: () => void;
  onOpenSecretCommand?: () => void;
  onInspectUserEmailOrId?: (userIdOrEmail: string) => void;
  actorEmail?: string;
}

export const AdminOverviewTab: React.FC<AdminOverviewTabProps> = ({
  usersList,
  servicesStatus,
  auditLogs,
  overviewKpis,
  quarantinePendingCount = 0,
  isLoading,
  loadAllRealData,
  setActiveTab,
  onOpenLibraryPolicy,
  onOpenQuarantine,
  onOpenSecretCommand,
  onInspectUserEmailOrId,
  actorEmail,
}) => {
  const activeDirectoryUsers = usersList.filter((u) => u.status !== 'deleted');
  const adminCount = overviewKpis?.adminsCount ?? activeDirectoryUsers.filter((u) => u.role === 'admin').length;
  const hodCount = overviewKpis?.hodCount ?? activeDirectoryUsers.filter((u) => u.role === 'head_of_department').length;
  const lecCount = overviewKpis?.lecturerCount ?? activeDirectoryUsers.filter((u) => u.role === 'lecturer').length;
  const stuCount = Math.max(0, activeDirectoryUsers.length - adminCount - hodCount - lecCount);
  const lockedCount = overviewKpis?.lockedUsers ?? activeDirectoryUsers.filter((u) => u.status === 'locked').length;
  const totalDocs = overviewKpis?.totalDocuments ?? 0;
  const totalQuestions = overviewKpis?.totalQuestionBank ?? 0;
  const totalExams = overviewKpis?.totalApprovedExams ?? 0;
  const totalServicesCount = servicesStatus.length;
  const onlineServicesCount = servicesStatus.filter((s) => s.status === 'healthy').length;

  const nowInitial = new Date();
  const [timeRange, setTimeRange] = useState<AdminTimeRange>('30d');
  const [department, setDepartment] = useState<string>('all');
  const [heatPeriod, setHeatPeriod] = useState<{ year: number; month: number }>({
    year: nowInitial.getFullYear(),
    month: nowInitial.getMonth() + 1,
  });
  const [chartsData, setChartsData] = useState<DashboardChartsData | null>(null);
  const [loadingCharts, setLoadingCharts] = useState<boolean>(false);

  const [allowRegistration, setAllowRegistration] = useState<boolean>(() => getCachedSystemConfig().allow_registration);
  const [defaultModel, setDefaultModel] = useState<string>(() => getCachedSystemConfig().default_ai_model);
  const [peakExamMode, setPeakExamMode] = useState<boolean>(() => getCachedSystemConfig().peak_exam_mode);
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
      if (cRes.ok) setChartsData(await cRes.json());
      if (sRes.ok) {
        const sJson = await sRes.json();
        if (sJson?.config) applyServerConfig(sJson.config);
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
      if (data?.config) applyServerConfig(data.config);
      else broadcastSystemConfig(patch);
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
      nextVal ? 'Đã MỞ cổng đăng ký tự do.' : 'Đã KHÓA cổng đăng ký tự do toàn hệ thống.'
    );
  };

  const handleModelChange = (model: string) => {
    setDefaultModel(model);
    broadcastSystemConfig({ default_ai_model: model });
    void persistSystemConfig({ default_ai_model: model }, `Đã đổi mô hình AI mặc định sang: ${model}.`);
  };

  const handleTogglePeakMode = () => {
    const nextVal = !peakExamMode;
    setPeakExamMode(nextVal);
    broadcastSystemConfig({ peak_exam_mode: nextVal });
    void persistSystemConfig(
      { peak_exam_mode: nextVal },
      nextVal ? 'Đã BẬT chế độ Giờ cao điểm Khảo thí.' : 'Đã TẮT chế độ giờ cao điểm, vận hành tiêu chuẩn.'
    );
  };

  const handleToggleFeatureFlag = (flagKey: string, label: string) => {
    const nextFlags = { ...featureFlags, [flagKey]: !(featureFlags[flagKey] !== false) };
    setFeatureFlags(nextFlags);
    broadcastSystemConfig({ feature_flags: nextFlags as any });
    void persistSystemConfig(
      { feature_flags: nextFlags },
      `${nextFlags[flagKey] ? 'Đã BẬT' : 'Đã TẮT'} phân hệ ${label} toàn trường.`
    );
  };

  const handleExportExecutiveExcel = () => {
    const seriesRows: Array<Record<string, string | number>> = (chartsData?.dailySeries || []).map((d) => ({
      'Ngày / Tháng': d.label, 'Tài liệu': d.documents, 'Tác vụ AI': d.aiJobs,
      'Token AI': d.aiTokens, 'Câu hỏi': d.questions, 'Đề thi': d.exams, 'Doanh thu (VNĐ)': d.revenueVnd,
    }));
    const topRows: Array<Record<string, string | number>> = (chartsData?.topUsers || []).map((u, idx) => ({
      'Hạng': idx + 1, 'Họ tên': u.fullName, 'Email': u.email, 'Khoa/Bộ môn': u.department,
      'Gói': u.planTier, 'Tài liệu': u.documents, 'Câu hỏi': u.questions, 'Đề thi': u.exams, 'Token AI': u.aiTokens,
    }));
    void writeXlsxFile([
      { sheet: 'BieuDo_TongQuan', data: seriesRows.length ? buildSheetDataFromRecords(seriesRows) : [[{ value: 'Không có dữ liệu', fontWeight: 'bold' as const }]] },
      { sheet: 'Top_GiangVien', data: topRows.length ? buildSheetDataFromRecords(topRows) : [[{ value: 'Không có dữ liệu', fontWeight: 'bold' as const }]] },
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
        showNotice(data?.message || 'Đã dọn sạch bộ nhớ đệm và đồng bộ lại số liệu.');
      } else {
        showNotice(`Không thể dọn cache từ máy chủ (HTTP ${res.status}).`, true);
      }
    } catch (err: any) {
      showNotice(`Lỗi kết nối khi dọn bộ nhớ đệm: ${err?.message || 'admin-service offline'}`, true);
    } finally {
      setSavingConfig(false);
    }
  };

  const summary = chartsData?.interactionSummary || {};
  const pendingOrders = summary.pendingOrders ?? 0;
  const openTickets = summary.openTickets ?? 0;

  return (
    <div className="space-y-4 sm:space-y-5">
      {/* Tầng 1 — Filter Bar + Dải Việc cần xử lý ngay */}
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

      <AdminActionCenterBar
        quarantinePendingCount={quarantinePendingCount}
        pendingOrders={pendingOrders}
        openTickets={openTickets}
        lockedCount={lockedCount}
        onOpenQuarantine={() => (onOpenQuarantine ? onOpenQuarantine() : setActiveTab('library'))}
        onOpenPayments={() => setActiveTab('payments')}
        onOpenSupport={() => setActiveTab('support')}
        onOpenUsers={() => setActiveTab('users')}
      />

      {actionNotice && (
        <div
          className={`text-xs font-bold px-4 py-2.5 rounded-2xl flex items-center justify-between shadow-sm border ${
            actionNotice.isError ? 'bg-rose-50 border-rose-300 text-rose-800' : 'bg-emerald-50 border-emerald-300 text-emerald-800'
          }`}
        >
          <div className="flex items-center gap-2">
            <Check className={`w-4 h-4 shrink-0 ${actionNotice.isError ? 'text-rose-600' : 'text-emerald-600'}`} />
            <span>{actionNotice.text}</span>
          </div>
          <button type="button" data-testid="admin-overview-notice-close-btn" onClick={() => setActionNotice(null)} className="text-xs font-semibold hover:underline cursor-pointer">
            Đóng
          </button>
        </div>
      )}

      {/* Tầng 2 — Đúng 5 KPI điều hành sạch */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
        <button type="button" data-testid="admin-kpi-revenue-btn" onClick={() => setActiveTab('payments')} title="Mở Gói cước & Doanh thu VietQR" className="w-full text-left bg-gradient-to-br from-[#008689] via-[#007377] to-teal-900 text-white rounded-[20px] p-4 space-y-2 shadow-md hover:shadow-lg hover:brightness-105 transition-all cursor-pointer">
          <div className="flex items-center justify-between text-teal-100 text-[11px] font-bold">
            <span>Doanh thu VietQR</span>
            <CreditCard className="w-4 h-4 text-teal-200" />
          </div>
          <div className="text-2xl font-extrabold leading-none">{(summary.totalRevenueVnd ?? 0).toLocaleString('vi-VN')}đ</div>
          <div className="text-[11px] text-teal-100/90 flex items-center justify-between pt-1">
            <span>{summary.completedOrders ?? 0} hoàn tất</span>
            <span className="px-1.5 py-0.5 rounded bg-white/15 font-mono text-[10px]">{pendingOrders} chờ duyệt</span>
          </div>
        </button>

        <button type="button" data-testid="admin-kpi-users-btn" onClick={() => setActiveTab('users')} title="Mở Quản lý Người dùng" className="w-full text-left bg-white border border-[#E5EDF5] hover:border-sky-300 rounded-[20px] p-4 space-y-2 shadow-sm transition-all cursor-pointer">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#142B45]">Người dùng</span>
            <Users className="w-4 h-4 text-sky-500" />
          </div>
          <div className="text-2xl font-extrabold text-[#142B45] leading-none">
            {activeDirectoryUsers.length} <span className="text-xs font-semibold text-emerald-600">({summary.activeSessions ?? 0} phiên)</span>
          </div>
          <div className="flex items-center gap-1.5 text-[10px] text-[#64748B] truncate">
            <span className="text-[#008F95] font-bold">{lecCount} GV</span>•
            <span className="text-sky-600 font-bold">{hodCount} TBM</span>•
            <span className="text-indigo-600 font-bold">{stuCount} SV</span>
          </div>
        </button>

        <button type="button" data-testid="admin-kpi-exams-btn" onClick={() => setActiveTab('exams')} title="Mở Quản lý Đề thi & Giáo trình" className="w-full text-left bg-white border border-[#E5EDF5] hover:border-amber-300 rounded-[20px] p-4 space-y-2 shadow-sm transition-all cursor-pointer">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#142B45]">Học liệu &amp; Đề thi</span>
            <BookOpen className="w-4 h-4 text-[#F59E0B]" />
          </div>
          <div className="text-2xl font-extrabold text-[#142B45] leading-none">
            {totalExams} Đề <span className="text-xs font-semibold text-slate-500">({totalQuestions} câu)</span>
          </div>
          <p className="text-[10px] text-[#64748B] truncate">
            {totalDocs} giáo trình • {(summary.totalChunks ?? 0).toLocaleString('vi-VN')} chunks RAG
          </p>
        </button>

        <button type="button" data-testid="admin-kpi-ai-infra-btn" onClick={() => setActiveTab('services')} title="Mở Hạ tầng & Tác vụ" className="w-full text-left bg-white border border-[#E5EDF5] hover:border-emerald-300 rounded-[20px] p-4 space-y-2 shadow-sm transition-all cursor-pointer">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-[#142B45]">Sức khỏe hệ thống</span>
            <Server className={`w-4 h-4 ${onlineServicesCount === totalServicesCount ? 'text-[#10B981]' : 'text-amber-500'}`} />
          </div>
          <div className={`text-2xl font-extrabold leading-none ${onlineServicesCount === totalServicesCount ? 'text-[#10B981]' : 'text-amber-600'}`}>
            {onlineServicesCount}/{totalServicesCount} <span className="text-xs font-semibold text-slate-500">sẵn sàng</span>
          </div>
          <p className="text-[10px] text-[#64748B] truncate">
            Độ trễ RAG TB: {summary.avgRagLatencyMs ?? 0}ms
          </p>
        </button>

        <button type="button" data-testid="admin-kpi-security-btn" onClick={() => setActiveTab('audit')} title="Mở Nhật ký An ninh & Kiểm toán" className="w-full text-left bg-white border border-[#E5EDF5] hover:border-purple-300 rounded-[20px] p-4 space-y-2 shadow-sm transition-all cursor-pointer">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-purple-700">An ninh &amp; Hỗ trợ</span>
            <Lock className="w-4 h-4 text-purple-500" />
          </div>
          <div className="text-2xl font-extrabold text-purple-700 leading-none">
            {openTickets} mở{' '}
            <span className="text-xs font-semibold text-amber-600">
              ({(summary.feedbacksCount ?? 0) > 0 ? `${summary.avgCsatStars}★` : 'Chưa đánh giá'})
            </span>
          </div>
          <p className="text-[10px] text-[#64748B] truncate">
            {auditLogs.length} sự kiện kiểm toán • {lockedCount} khóa
          </p>
        </button>
      </div>

      {/* Tầng 3 — Biểu đồ điều hành & Nhật ký gần nhất gọn */}
      <AdminExecutiveCharts
        chartsData={chartsData}
        onInspectUserEmailOrId={onInspectUserEmailOrId}
        onNavigateTab={setActiveTab}
        onChangeHeatPeriod={(year, month) => setHeatPeriod({ year, month })}
      />

      {/* Tầng 4 — Điều khiển vận hành hệ thống */}
      <AdminSystemControlsCard
        allowRegistration={allowRegistration}
        defaultModel={defaultModel}
        peakExamMode={peakExamMode}
        featureFlags={featureFlags}
        uploadPolicy={uploadPolicy}
        savingConfig={savingConfig}
        onToggleRegistration={handleToggleRegistration}
        onModelChange={handleModelChange}
        onOpenLibraryPolicy={() => (onOpenLibraryPolicy ? onOpenLibraryPolicy() : setActiveTab('library'))}
        onTogglePeakMode={handleTogglePeakMode}
        onToggleFeatureFlag={handleToggleFeatureFlag}
        onClearSystemCache={() => void handleClearSystemCache()}
        onOpenSecretCommand={onOpenSecretCommand}
      />
    </div>
  );
};

export default AdminOverviewTab;
