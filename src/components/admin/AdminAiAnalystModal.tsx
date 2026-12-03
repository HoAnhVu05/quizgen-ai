import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Info,
  Loader2,
  MousePointerClick,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Target,
  X,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { AdminTimeRange } from './AdminGlobalFilterBar';
import { DashboardChartsData } from './AdminExecutiveCharts';
import { MicroserviceStatus } from './adminTypes';
import {
  AdminQuantaAction,
  executeAdminQuantaActions,
} from '../../services/quantaAdminExecutor';
import { quantaUIDispatcher } from '../../services/quantaUIDispatcher';
import {
  AiAnalystPayload,
  AiChatMessage,
  enrichLegacyInsightsPayload,
  TAB_LABEL_MAP,
} from './adminAiAnalystHelpers';

export interface AdminAiAnalystModalProps {
  isOpen: boolean;
  onClose: () => void;
  timeRange: AdminTimeRange;
  department: string;
  onJumpToTab: (tab: string) => void;
  chartsData?: DashboardChartsData | null;
  servicesStatus?: MicroserviceStatus[];
}

function renderFormattedText(text: string): React.ReactNode {
  return text.split('\n').map((line, lineIdx) => {
    const trimmed = line.trim();
    const isBullet = trimmed.startsWith('- ') || trimmed.startsWith('* ');
    const cleanLine = isBullet ? trimmed.slice(2) : line;
    const parts = cleanLine.split(/(\*\*[^*]+\*\*)/g).map((seg, idx) => {
      if (seg.startsWith('**') && seg.endsWith('**')) {
        return (
          <strong key={idx} className="font-bold text-slate-900">
            {seg.slice(2, -2)}
          </strong>
        );
      }
      return <React.Fragment key={idx}>{seg}</React.Fragment>;
    });
    if (!trimmed) return <div key={lineIdx} className="h-1" />;
    if (isBullet) {
      return (
        <div key={lineIdx} className="flex items-start gap-1.5 pl-0.5">
          <span className="text-[#008689] font-bold mt-0.5">•</span>
          <span className="flex-1">{parts}</span>
        </div>
      );
    }
    return <p key={lineIdx}>{parts}</p>;
  });
}

export const AdminAiAnalystModal: React.FC<AdminAiAnalystModalProps> = ({
  isOpen,
  onClose,
  timeRange,
  department,
  onJumpToTab,
  chartsData = null,
  servicesStatus = [],
}) => {
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState<AiAnalystPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Compact Q&A state (có thể thu gọn để xem báo cáo rộng 100%)
  const [isChatCollapsed, setIsChatCollapsed] = useState(false);
  const [chatMessages, setChatMessages] = useState<AiChatMessage[]>([]);
  const [questionInput, setQuestionInput] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const runAnalysis = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/analytics/ai-insights`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ range: timeRange, department }),
      });
      if (!res.ok) throw new Error('Không thể kết nối máy chủ phân tích AI.');
      const json = await res.json();
      setData(enrichLegacyInsightsPayload(json, chartsData, servicesStatus));
    } catch (e: any) {
      setError(e?.message || 'Lỗi kết nối máy chủ phân tích.');
    } finally {
      setLoading(false);
    }
  }, [timeRange, department, chartsData, servicesStatus]);

  useEffect(() => {
    if (!isOpen) return;
    setChatMessages([]);
    void runAnalysis();
  }, [isOpen, timeRange, department]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages, isAsking]);

  const runQuantaActionsFromModal = useCallback(
    async (actions: AdminQuantaAction[]) => {
      if (!actions || actions.length === 0) return;
      const needsClosingModal = actions.some((a) =>
        ['admin_navigate_tab', 'admin_point_element', 'admin_inspect_user', 'admin_ping_services'].includes(a.type)
      );
      await executeAdminQuantaActions(actions, {
        onBeforeVisualPoint: () => {
          if (needsClosingModal) onClose();
        },
        onShowToast: (type, title, message) => {
          void quantaUIDispatcher.dispatch({
            type: 'SHOW_TOAST',
            payload: { type, title, message },
          });
        },
      });
    },
    [onClose]
  );

  const handleAskAi = async (customQuestion?: string) => {
    const q = (customQuestion ?? questionInput).trim();
    if (!q || isAsking) return;

    const userMsg: AiChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: q,
    };
    const nextHistory = [...chatMessages, userMsg];
    setChatMessages(nextHistory);
    if (!customQuestion) setQuestionInput('');
    setIsAsking(true);

    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/analytics/ai-chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: q,
          range: timeRange,
          department,
          history: nextHistory.slice(-6).map((m) => ({ role: m.role, content: m.content })),
        }),
      });

      if (res.status === 404) {
        setChatMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: 'assistant',
            content:
              'Backend `admin-service` đang chạy bản cũ chưa nạp `/analytics/ai-chat`. Khởi động lại `start_backend.py` để bật hỏi-đáp & Bàn tay ảo Quanta AI trực tiếp.',
            recommendedTab: null,
          },
        ]);
        return;
      }

      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      const actions: AdminQuantaAction[] = Array.isArray(json.actions) ? json.actions : [];

      setChatMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: String(json.answer || 'Không có phản hồi.'),
          recommendedTab: json.recommendedTab || null,
          followUps: Array.isArray(json.followUps) ? json.followUps : [],
          actions,
          model: json.model,
          latencyMs: json.latencyMs,
        },
      ]);

      const autoActions = actions.filter((a) => a.autoExecute !== false);
      if (autoActions.length > 0) {
        await runQuantaActionsFromModal(autoActions);
      }
    } catch (err: any) {
      setChatMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: `Không thể kết nối AI Analyst (${err?.message || 'lỗi mạng'}).`,
        },
      ]);
    } finally {
      setIsAsking(false);
    }
  };

  if (!isOpen) return null;

  const score = data?.healthScore ?? 0;
  const scoreColor =
    score >= 80 ? 'text-emerald-600' : score >= 60 ? 'text-amber-600' : 'text-rose-600';
  const scoreStroke =
    score >= 80 ? '#10B981' : score >= 60 ? '#F59E0B' : '#F43F5E';
  const riskBadge =
    data?.riskLevel === 'low'
      ? { label: 'Rủi ro thấp • Ổn định', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' }
      : data?.riskLevel === 'medium'
        ? { label: 'Cảnh báo nhẹ • Cần theo dõi', cls: 'bg-amber-50 text-amber-700 border-amber-200' }
        : { label: 'Rủi ro cao • Cần xử lý ngay', cls: 'bg-rose-50 text-rose-700 border-rose-200' };

  const bloomList: any[] = data?.telemetrySummary?.academic?.bloomComparison || [];

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/65 backdrop-blur-xs flex items-center justify-center p-3 sm:p-5"
      onClick={onClose}
    >
      <div
        className="bg-[#F8FAFC] rounded-2xl border border-slate-200 shadow-2xl w-full max-w-6xl overflow-hidden flex flex-col max-h-[92vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="px-5 sm:px-6 py-3.5 border-b border-slate-200 bg-gradient-to-r from-[#E6F7F7] via-white to-sky-50 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-gradient-to-br from-[#008689] to-teal-700 text-white shadow-sm">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-sm sm:text-base font-extrabold text-slate-900">
                  Quanta AI — Trung tâm Phân tích &amp; Điều hành
                </h3>
                {data?.aiMeta && (
                  <span
                    className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${
                      data.aiMeta.isLlmGenerated
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-amber-50 text-amber-700 border-amber-200'
                    }`}
                  >
                    <Cpu className="w-3 h-3" />
                    <span>
                      {data.aiMeta.engineLabel}
                      {data.aiMeta.latencyMs ? ` • ${(data.aiMeta.latencyMs / 1000).toFixed(1)}s` : ''}
                    </span>
                  </span>
                )}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Phạm vi: <strong className="text-slate-700">{timeRange}</strong> • Khoa/Bộ môn:{' '}
                <strong className="text-slate-700">{department === 'all' ? 'Toàn trường' : department}</strong>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              data-testid="admin-ai-analyst-toggle-chat-btn"
              onClick={() => setIsChatCollapsed((prev) => !prev)}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
            >
              <Bot className="w-3.5 h-3.5 text-[#008689]" />
              <span>{isChatCollapsed ? 'Mở Hỏi-đáp AI' : 'Thu gọn Chat AI'}</span>
              {isChatCollapsed ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronUp className="w-3.5 h-3.5" />}
            </button>
            <button
              type="button"
              data-testid="admin-ai-analyst-refresh-btn"
              onClick={() => void runAnalysis()}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-xs font-bold text-[#008689] cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              <span>Phân tích lại</span>
            </button>
            <button
              type="button"
              data-testid="admin-ai-analyst-close-btn"
              onClick={onClose}
              className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-5">
          {loading ? (
            <div className="py-16 flex flex-col items-center justify-center gap-3 text-slate-600">
              <div className="relative">
                <Loader2 className="w-10 h-10 animate-spin text-[#008689]" />
                <Sparkles className="w-4 h-4 text-amber-500 absolute -top-1 -right-1 animate-pulse" />
              </div>
              <p className="text-sm font-bold text-slate-800">
                Quanta AI đang tổng hợp dữ liệu 8 CSDL &amp; chẩn đoán bằng Google Gemini...
              </p>
              <p className="text-xs text-slate-500">
                Đang đo 9 microservices, phân tích phễu Bloom 40-30-20-10, doanh thu &amp; an ninh tài khoản
              </p>
            </div>
          ) : error ? (
            <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : data ? (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
              {/* MAIN DIAGNOSTICS: 8 cols (12 cols when compact Q&A collapsed) */}
              <div className={`${isChatCollapsed ? 'lg:col-span-12' : 'lg:col-span-8'} space-y-4`}>
                {/* Health Score + Executive Summary Card */}
                <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-xs space-y-3.5">
                  <div className="flex flex-col sm:flex-row sm:items-center gap-4">
                    <div className="flex items-center gap-3 shrink-0">
                      <div className="relative w-18 h-18 flex items-center justify-center">
                        <svg className="w-18 h-18 -rotate-90" viewBox="0 0 80 80">
                          <circle cx="40" cy="40" r="33" fill="none" stroke="#E2E8F0" strokeWidth="7" />
                          <circle
                            cx="40"
                            cy="40"
                            r="33"
                            fill="none"
                            stroke={scoreStroke}
                            strokeWidth="7"
                            strokeLinecap="round"
                            strokeDasharray={`${Math.round((score / 100) * 207.3)} 207.3`}
                          />
                        </svg>
                        <div className="absolute inset-0 flex flex-col items-center justify-center">
                          <span className={`text-lg font-black leading-none ${scoreColor}`}>{score}</span>
                          <span className="text-[10px] font-bold text-slate-400">/100</span>
                        </div>
                      </div>
                      <div className="sm:hidden">
                        <span className={`inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${riskBadge.cls}`}>
                          {riskBadge.label}
                        </span>
                      </div>
                    </div>

                    <div className="flex-1 space-y-1">
                      <div className="hidden sm:flex items-center justify-between gap-2">
                        <span className={`inline-block px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${riskBadge.cls}`}>
                          {riskBadge.label}
                        </span>
                        <span className="text-[11px] font-mono text-slate-400">
                          {new Date(data.generatedAt).toLocaleTimeString('vi-VN', { hour12: false })}
                        </span>
                      </div>
                      <h4 className="text-sm font-extrabold text-slate-900 leading-snug">{data.headline}</h4>
                      <p className="text-xs text-slate-600 leading-relaxed">{data.executiveSummary}</p>
                    </div>
                  </div>

                  {/* 4 Pillar Scorecards */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2 border-t border-slate-100">
                    {(data.pillarScores || []).map((p) => {
                      const barCls =
                        p.score >= 80 ? 'bg-emerald-500' : p.score >= 60 ? 'bg-amber-500' : 'bg-rose-500';
                      const txtCls =
                        p.score >= 80 ? 'text-emerald-700' : p.score >= 60 ? 'text-amber-700' : 'text-rose-700';
                      return (
                        <div key={p.id} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1">
                          <div className="flex items-center justify-between gap-1">
                            <span className="text-[11px] font-bold text-slate-700 truncate">{p.name}</span>
                            <span className={`text-xs font-black tabular-nums ${txtCls}`}>{p.score}</span>
                          </div>
                          <div className="h-1.5 w-full bg-slate-200 rounded-full overflow-hidden">
                            <div className={`h-full rounded-full ${barCls}`} style={{ width: `${Math.min(100, Math.max(5, p.score))}%` }} />
                          </div>
                          <p className="text-[10px] text-slate-500 line-clamp-2 leading-snug">{p.summary}</p>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Deep Insights */}
                <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-xs space-y-2.5">
                  <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-700 flex items-center gap-1.5">
                    <Activity className="w-4 h-4 text-[#008689]" />
                    <span>Chẩn đoán &amp; Bất thường phát hiện ({data.insights?.length || 0})</span>
                  </h4>

                  <div className="space-y-2">
                    {(data.insights || []).map((item, idx) => {
                      const isCrit = item.severity === 'critical';
                      const isWarn = item.severity === 'warning';
                      const isOk = item.severity === 'success';
                      return (
                        <div
                          key={idx}
                          className={`p-3 rounded-xl border space-y-1 ${
                            isCrit
                              ? 'bg-rose-50/70 border-rose-200'
                              : isWarn
                                ? 'bg-amber-50/70 border-amber-200'
                                : isOk
                                  ? 'bg-emerald-50/70 border-emerald-200'
                                  : 'bg-sky-50/70 border-sky-200'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-start gap-2 min-w-0">
                              {isCrit ? (
                                <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                              ) : isWarn ? (
                                <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                              ) : isOk ? (
                                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                              ) : (
                                <Info className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                              )}
                              <div className="min-w-0">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  {item.category && (
                                    <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-white/80 text-slate-600 border border-slate-200/80">
                                      {item.category}
                                    </span>
                                  )}
                                  {item.impactMetric && (
                                    <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-white text-[#008689] border border-teal-200">
                                      {item.impactMetric}
                                    </span>
                                  )}
                                  <h5 className="text-xs font-bold text-slate-900">{item.title}</h5>
                                </div>
                                <p className="text-xs text-slate-700 mt-0.5 leading-relaxed">{item.detail}</p>
                                <p className="text-[11px] font-semibold text-slate-800 mt-1">
                                  Đề xuất: <span className="font-medium text-slate-700">{item.recommendedAction}</span>
                                </p>
                              </div>
                            </div>

                            {item.targetTab && (
                              <button
                                type="button"
                                data-testid={`admin-ai-insight-jump-${idx}-btn`}
                                onClick={() => {
                                  onJumpToTab(item.targetTab!);
                                  onClose();
                                }}
                                className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-[11px] font-bold text-[#008689] cursor-pointer"
                              >
                                <span>{TAB_LABEL_MAP[item.targetTab] || 'Mở mục'}</span>
                                <ArrowRight className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Bloom Benchmark + Prioritized Action Plan */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs space-y-2.5">
                    <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-700 flex items-center gap-1.5">
                      <Target className="w-4 h-4 text-[#008689]" />
                      <span>Ma trận Bloom vs Chuẩn 40-30-20-10</span>
                    </h4>
                    <div className="space-y-2">
                      {bloomList.map((b) => {
                        const isOver = Math.abs(b.deltaPct) > 15;
                        return (
                          <div key={b.level} className="space-y-1">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="font-bold text-slate-700">{b.level} ({b.count})</span>
                              <span className={`font-mono font-bold ${isOver ? 'text-amber-600' : 'text-emerald-700'}`}>
                                {b.actualPct}% <span className="text-slate-400 font-normal">/ {b.targetPct}%</span>
                              </span>
                            </div>
                            <div className="relative h-2 bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${isOver ? 'bg-amber-500' : 'bg-[#008689]'}`}
                                style={{ width: `${Math.min(100, b.actualPct)}%` }}
                              />
                              <div
                                className="absolute top-0 bottom-0 w-0.5 bg-slate-900/60"
                                style={{ left: `${b.targetPct}%` }}
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs space-y-2.5">
                    <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-700">
                      Kế hoạch hành động đề xuất
                    </h4>
                    <div className="space-y-2">
                      {(data.actionPlan || []).map((act, idx) => (
                        <div key={idx} className="p-2.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[10px] font-black shrink-0 ${
                                  act.priority === 'P0'
                                    ? 'bg-rose-600 text-white'
                                    : act.priority === 'P1'
                                      ? 'bg-amber-500 text-white'
                                      : 'bg-sky-600 text-white'
                                }`}
                              >
                                {act.priority}
                              </span>
                              <span className="text-xs font-bold text-slate-900 truncate">{act.title}</span>
                            </div>
                            {act.targetTab && (
                              <button
                                type="button"
                                data-testid={`admin-ai-plan-jump-${idx}-btn`}
                                onClick={() => {
                                  onJumpToTab(act.targetTab!);
                                  onClose();
                                }}
                                className="text-[10px] font-bold text-[#008689] hover:underline shrink-0 cursor-pointer"
                              >
                                Đi tới →
                              </button>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-500 leading-snug">
                            <strong className="text-slate-700">{act.owner}:</strong> {act.expectedImpact}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>

              {/* COMPACT RIGHT 4 COLS: Hỏi-đáp & Bàn tay ảo Quanta Admin */}
              {!isChatCollapsed && (
                <div className="lg:col-span-4 bg-white rounded-2xl border border-slate-200 shadow-xs flex flex-col h-[370px] lg:sticky lg:top-0 overflow-hidden">
                  <div className="px-3.5 py-2.5 border-b border-slate-100 bg-slate-50/80 flex items-center justify-between">
                    <div className="flex items-center gap-2 min-w-0">
                      <div className="w-6 h-6 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0">
                        <Bot className="w-3.5 h-3.5" />
                      </div>
                      <div className="min-w-0">
                        <h4 className="text-xs font-extrabold text-slate-900 truncate">Quanta Admin AI</h4>
                        <p className="text-[10px] text-slate-500 truncate">Hỏi số liệu hoặc ra lệnh trỏ &amp; xử lý</p>
                      </div>
                    </div>
                  </div>

                  {/* Messages / Quick prompts */}
                  <div className="flex-1 overflow-y-auto p-3 space-y-2 bg-slate-50/40">
                    {chatMessages.length === 0 ? (
                      <div className="space-y-2">
                        <p className="text-[11px] text-slate-600 leading-relaxed bg-teal-50/70 border border-teal-100 rounded-xl p-2.5">
                          Hỏi chỉ số hoặc ra lệnh trực tiếp (vd: <em>&ldquo;Trỏ tới cài đặt giờ cao điểm&rdquo;</em>, <em>&ldquo;Dọn cache&rdquo;</em>, <em>&ldquo;Mở tab Người dùng&rdquo;</em>).
                        </p>
                        <div className="space-y-1">
                          {(data.suggestedQuestions || []).slice(0, 3).map((q, idx) => (
                            <button
                              key={idx}
                              type="button"
                              data-testid={`admin-ai-suggest-${idx}-btn`}
                              onClick={() => void handleAskAi(q)}
                              className="w-full text-left px-2.5 py-1.5 rounded-lg bg-white hover:bg-teal-50/60 border border-slate-200 hover:border-[#008689]/40 text-[11px] font-medium text-slate-700 transition-colors flex items-center justify-between gap-1.5 cursor-pointer"
                            >
                              <span className="line-clamp-2">{q}</span>
                              <ArrowRight className="w-3 h-3 text-[#008689] shrink-0" />
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : (
                      chatMessages.map((msg) => (
                        <div key={msg.id} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}>
                          <div
                            className={`max-w-[94%] rounded-xl px-3 py-2 text-[11px] leading-relaxed space-y-1 ${
                              msg.role === 'user'
                                ? 'bg-[#008689] text-white font-medium rounded-br-xs'
                                : 'bg-white border border-slate-200 text-slate-700 shadow-2xs rounded-bl-xs'
                            }`}
                          >
                            {msg.role === 'user' ? msg.content : renderFormattedText(msg.content)}

                            {msg.role === 'assistant' && msg.actions && msg.actions.length > 0 && (
                              <div className="pt-1 flex flex-wrap gap-1">
                                {msg.actions.map((act, aIdx) => (
                                  <button
                                    key={aIdx}
                                    type="button"
                                    onClick={() => void runQuantaActionsFromModal([act])}
                                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 hover:bg-teal-100 border border-teal-200 text-[#008689] font-bold text-[10px] cursor-pointer"
                                  >
                                    <MousePointerClick className="w-3 h-3" />
                                    <span>{act.label || act.type}</span>
                                  </button>
                                ))}
                              </div>
                            )}

                            {msg.role === 'assistant' && msg.recommendedTab && (!msg.actions || msg.actions.length === 0) && (
                              <div className="pt-1">
                                <button
                                  type="button"
                                  onClick={() => {
                                    onJumpToTab(msg.recommendedTab!);
                                    onClose();
                                  }}
                                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 hover:bg-teal-100 text-[#008689] font-bold text-[10px] cursor-pointer"
                                >
                                  <span>Mở {TAB_LABEL_MAP[msg.recommendedTab] || msg.recommendedTab}</span>
                                  <ArrowRight className="w-3 h-3" />
                                </button>
                              </div>
                            )}
                          </div>
                        </div>
                      ))
                    )}

                    {isAsking && (
                      <div className="flex items-center gap-1.5 text-[11px] text-slate-500 px-1">
                        <Loader2 className="w-3 h-3 animate-spin text-[#008689]" />
                        <span>Quanta AI đang xử lý...</span>
                      </div>
                    )}
                    <div ref={chatEndRef} />
                  </div>

                  {/* Compact Input */}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void handleAskAi();
                    }}
                    className="p-2 border-t border-slate-200 bg-white flex items-center gap-1.5"
                  >
                    <input
                      type="text"
                      data-testid="admin-ai-analyst-chat-input"
                      value={questionInput}
                      onChange={(e) => setQuestionInput(e.target.value)}
                      placeholder="Hỏi AI hoặc ra lệnh (trỏ, khóa, duyệt)..."
                      className="flex-1 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 text-[11px] text-slate-800 focus:outline-none focus:border-[#008689]"
                    />
                    <button
                      type="submit"
                      data-testid="admin-ai-analyst-chat-send-btn"
                      disabled={isAsking || !questionInput.trim()}
                      className="p-1.5 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white disabled:opacity-40 cursor-pointer shrink-0"
                    >
                      <Send className="w-3.5 h-3.5" />
                    </button>
                  </form>
                </div>
              )}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
};
