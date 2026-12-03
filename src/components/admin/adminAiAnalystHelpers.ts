import { DashboardChartsData } from './AdminExecutiveCharts';
import { MicroserviceStatus } from './adminTypes';
import { AdminQuantaAction } from '../../services/quantaAdminExecutor';

export interface AiPillarScore {
  id: string;
  name: string;
  score: number;
  summary: string;
}

export interface AiInsightItem {
  severity: 'critical' | 'warning' | 'success' | 'info';
  category?: string;
  title: string;
  detail: string;
  impactMetric?: string;
  recommendedAction: string;
  targetTab?: string;
}

export interface AiActionPlanItem {
  priority: 'P0' | 'P1' | 'P2' | string;
  title: string;
  owner: string;
  expectedImpact: string;
  targetTab?: string;
}

export interface AiAnalystPayload {
  status: string;
  generatedAt: string;
  healthScore: number;
  riskLevel: 'low' | 'medium' | 'high' | 'critical' | string;
  headline: string;
  executiveSummary: string;
  pillarScores: AiPillarScore[];
  insights: AiInsightItem[];
  actionPlan: AiActionPlanItem[];
  suggestedQuestions: string[];
  telemetrySummary?: any;
  aiMeta?: {
    isLlmGenerated: boolean;
    model: string;
    latencyMs: number;
    engineLabel: string;
    needsBackendRestart?: boolean;
  };
}

export interface AiChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  recommendedTab?: string | null;
  followUps?: string[];
  actions?: AdminQuantaAction[];
  model?: string;
  latencyMs?: number;
}

export const TAB_LABEL_MAP: Record<string, string> = {
  overview: 'Tổng quan',
  pipeline_monitor: 'Tiến trình nền',
  users: 'Người dùng',
  tokens: 'Quản lý Token',
  library: 'Thư viện giáo trình',
  services: 'Dịch vụ hệ thống',
  audit: 'Nhật ký kiểm toán',
  exams: 'Đề thi & Giáo trình',
  rbac: 'Phân quyền RBAC',
  payments: 'Gói cước & Doanh thu',
  themes: 'Giao diện lễ hội',
  support: 'Hỗ trợ kỹ thuật',
};

const BLOOM_BENCHMARK: Record<string, number> = {
  'Nhận biết': 40,
  'Thông hiểu': 30,
  'Vận dụng': 20,
  'Vận dụng cao': 10,
};

/**
 * Làm giàu dữ liệu phân tích ở phía Client nếu backend đang chạy bản cũ trước khi restart,
 * đảm bảo Admin vẫn nhận được bảng phân tích đa trụ cột 100% từ số liệu thật.
 */
export function enrichLegacyInsightsPayload(
  raw: any,
  chartsData: DashboardChartsData | null,
  servicesStatus: MicroserviceStatus[]
): AiAnalystPayload {
  if (raw?.aiMeta && Array.isArray(raw?.pillarScores)) {
    return raw as AiAnalystPayload;
  }

  const s = raw?.metricsSnapshot || chartsData?.interactionSummary || {};
  const onlineCount = servicesStatus.filter((sv) => sv.status === 'healthy').length;
  const totalSvc = servicesStatus.length || 9;
  const avgLat = servicesStatus.length
    ? Math.round((servicesStatus.reduce((acc, sv) => acc + (sv.latencyMs ?? 0), 0) / servicesStatus.length) * 10) / 10
    : 0;

  const bloomCounts = chartsData?.bloomCounts || {};
  const bloomTotal = Object.keys(BLOOM_BENCHMARK).reduce((acc, k) => acc + Number(bloomCounts[k] || 0), 0);
  let maxBloomDev = 0;
  const bloomComparison = Object.entries(BLOOM_BENCHMARK).map(([level, targetPct]) => {
    const count = Number(bloomCounts[level] || 0);
    const actualPct = bloomTotal > 0 ? Math.round((count * 1000) / bloomTotal) / 10 : 0;
    const deltaPct = Math.round((actualPct - targetPct) * 10) / 10;
    if (bloomTotal > 0) maxBloomDev = Math.max(maxBloomDev, Math.abs(deltaPct));
    return { level, count, actualPct, targetPct, deltaPct };
  });

  const totalDocs = Number(s.totalDocuments || 0);
  const totalQ = Number(s.totalQuestions || 0);
  const totalExams = Number(s.totalExams || 0);
  const openTickets = Number(s.openTickets || 0);
  const pendingOrders = Number(s.pendingOrders || 0);
  const revenue = Number(s.totalRevenueVnd || 0);

  const infraScore = Math.max(30, Math.min(100, Math.round((onlineCount / Math.max(1, totalSvc)) * 85 + (avgLat <= 50 ? 15 : 6))));
  const acadScore = totalDocs > 0 && totalQ > 0 ? Math.max(40, Math.min(100, 82 - (maxBloomDev > 20 ? 12 : 0))) : 55;
  const finScore = Math.max(30, Math.min(100, 65 + (revenue > 0 ? 15 : 0) - Math.min(15, pendingOrders * 5)));
  const secScore = Math.max(35, Math.min(100, 90 - Math.min(25, openTickets * 8)));
  const healthScore = Math.round(infraScore * 0.3 + acadScore * 0.3 + finScore * 0.2 + secScore * 0.2);

  return {
    status: 'success',
    generatedAt: raw?.generatedAt || new Date().toISOString(),
    healthScore,
    riskLevel: healthScore >= 82 ? 'low' : healthScore >= 65 ? 'medium' : 'high',
    headline: raw?.headline || `Điểm sức khỏe hệ thống đạt ${healthScore}/100 với ${onlineCount}/${totalSvc} microservices hoạt động.`,
    executiveSummary:
      `Tổng hợp từ dữ liệu thực tế: ${onlineCount}/${totalSvc} dịch vụ phản hồi (độ trễ TB ${avgLat}ms), ` +
      `${totalDocs} giáo trình đã sinh ${totalQ} câu hỏi và ${totalExams} đề thi. ` +
      `Doanh thu ghi nhận ${revenue.toLocaleString('vi-VN')}đ (${pendingOrders} đơn chờ duyệt) và ${openTickets} ticket hỗ trợ đang mở.`,
    pillarScores: [
      { id: 'infrastructure', name: 'Hạ tầng & AI', score: infraScore, summary: `${onlineCount}/${totalSvc} service online • TB ${avgLat}ms` },
      { id: 'academic', name: 'Học thuật & Bloom', score: acadScore, summary: `${totalQ} câu • Lệch Bloom ${Math.round(maxBloomDev)}%` },
      { id: 'financial', name: 'Tài chính & Gói', score: finScore, summary: `${revenue.toLocaleString('vi-VN')}đ • ${pendingOrders} đơn chờ` },
      { id: 'security_support', name: 'An ninh & CSKH', score: secScore, summary: `${openTickets} ticket mở` },
    ],
    insights: Array.isArray(raw?.insights) ? raw.insights : [],
    actionPlan: [
      { priority: 'P0', title: openTickets > 0 ? 'Xử lý ticket hỗ trợ đang mở' : 'Theo dõi SLA dịch vụ thời gian thực', owner: 'Admin', expectedImpact: 'Đảm bảo vận hành ổn định', targetTab: openTickets > 0 ? 'support' : 'services' },
      { priority: 'P1', title: 'Cân bằng ma trận câu hỏi Bloom 40-30-20-10', owner: 'Khảo thí', expectedImpact: 'Chuẩn hóa chất lượng đề thi', targetTab: 'exams' },
    ],
    suggestedQuestions: [
      'Khoa nào hoạt động tích cực nhất hiện nay?',
      'Ma trận Bloom đang lệch chuẩn như thế nào?',
      'Doanh thu và tình trạng đơn hàng VietQR ra sao?',
    ],
    telemetrySummary: {
      academic: { bloomComparison, maxBloomDeviationPct: maxBloomDev },
    },
    aiMeta: {
      isLlmGenerated: false,
      model: 'client-enrichment',
      latencyMs: 0,
      engineLabel: 'Cần khởi động lại start_backend.py để bật Gemini 2.5 Flash Analyst',
      needsBackendRestart: true,
    },
  };
}
