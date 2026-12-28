import React from 'react';
import {
  Activity,
  CheckCircle2,
  Clock,
  Cpu,
  Route,
  ThumbsDown,
  ThumbsUp,
  Wrench,
} from 'lucide-react';
import { AreaTrendChartCard, HorizontalBarChartCard } from '../AdminMiniCharts';
import { ObservatoryOverviewData } from './types';
import {
  ACTIVE_DOMAIN_OPTIONS,
  DOMAIN_LABELS_VI,
  formatCompactTokens,
  formatLatencySec,
} from './quantaLabels';

interface QuantaOverviewPanelProps {
  overview: ObservatoryOverviewData | null;
  includeBackfill: boolean;
  onJumpToIssues: () => void;
  onJumpToFailCategory: (category: string) => void;
}

const DOMAIN_ORDER = new Set(ACTIVE_DOMAIN_OPTIONS.map((d) => d.value));

export const QuantaOverviewPanel: React.FC<QuantaOverviewPanelProps> = ({
  overview,
  includeBackfill,
  onJumpToIssues,
  onJumpToFailCategory,
}) => {
  const k = overview?.kpis;
  const totalTurns = includeBackfill ? k?.totalTurns || 0 : k?.liveTurnsCount ?? k?.totalTurns ?? 0;
  const backfillTurns = k?.backfillTurnsCount || 0;
  const passRate = k?.passRatePct || 0;
  const fallbackAllRate = k?.fallbackAllRatePct || 0;
  const routingEffPct = Math.max(0, Math.min(100, Number((100 - fallbackAllRate).toFixed(1))));
  const upCount = k?.userUpvoteCount || 0;
  const downCount = k?.userDownvoteCount ?? k?.dislikeCount ?? 0;
  const quota429 = k?.quota429Count || 0;

  const trendPoints = (overview?.dailyTrend || []).map((d) => ({
    label: d.date,
    value: d.pass,
    secondaryValue: d.fail + d.suspect,
  }));

  const failureBars = (overview?.failureBreakdown || []).map((f, idx) => ({
    id: f.category,
    label: f.label,
    value: f.count,
    color: idx === 0 ? '#e11d48' : idx < 3 ? '#d97706' : '#64748b',
  }));

  const domainRows = (overview?.domainBreakdown || []).filter((d) => DOMAIN_ORDER.has(d.domain));
  const modelRows = overview?.modelBreakdown || [];
  const routerRows = overview?.routerBreakdown || [];
  const toolRows = overview?.toolHealth || [];

  return (
    <div className="space-y-4">
      {/* Row 1: 4 non-overlapping KPI cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Lượt hội thoại</span>
            <Activity className="w-4 h-4 text-[#008689]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
            {totalTurns.toLocaleString('vi-VN')}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-500">
            <span className="tabular-nums">{formatCompactTokens(k?.totalTokens)} token</span>
            <span className="text-slate-300">·</span>
            <span className="inline-flex items-center gap-1 tabular-nums">
              <ThumbsUp className="w-3 h-3 text-[#008689]" /> {upCount}
              <span className="text-slate-300">/</span>
              <ThumbsDown className="w-3 h-3 text-rose-600" /> {downCount}
            </span>
            {!includeBackfill && backfillTurns > 0 && (
              <span className="text-[10px] text-slate-400">(+{backfillTurns} lịch sử ẩn)</span>
            )}
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Tỉ lệ đạt chuẩn</span>
            <CheckCircle2 className="w-4 h-4 text-[#008689]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-[#008689] tabular-nums">
            {totalTurns > 0 ? `${passRate.toFixed(1)}%` : '—'}
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500 tabular-nums">
            <span className="text-rose-600 font-semibold">{k?.failCount || 0} lỗi</span>
            {' · '}
            <span className="text-amber-600 font-semibold">{k?.suspectCount || 0} nghi ngờ</span>
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Tốc độ phản hồi</span>
            <Clock className="w-4 h-4 text-slate-500" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
            {totalTurns > 0 ? formatLatencySec(k?.p50LatencyMs || k?.avgLatencyMs) : '—'}
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500 tabular-nums">
            Trung vị (P50) · P95: {formatLatencySec(k?.p95LatencyMs)}
          </p>
        </div>

        <button
          type="button"
          data-testid="admin-obs-kpi-issues-btn"
          onClick={onJumpToIssues}
          className="text-left bg-white rounded-2xl border border-slate-200/80 hover:border-[#008689]/60 p-4 transition-colors cursor-pointer"
        >
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Hiệu quả định tuyến</span>
            <Route className="w-4 h-4 text-[#008689]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
            {k?.liveTurnsCount ? `${routingEffPct.toFixed(1)}%` : '—'}
          </div>
          <p className="mt-1.5 text-[11px] text-slate-500 tabular-nums">
            <span className={k?.openIssuesCount ? 'text-rose-600 font-semibold' : 'text-slate-600'}>
              {k?.openIssuesCount || 0} chờ xử lý
            </span>
            {' · '}
            <span className={quota429 > 0 ? 'text-amber-600 font-semibold' : 'text-slate-500'}>
              {quota429} lỗi 429
            </span>
          </p>
        </button>
      </div>

      {/* Compact router mode distribution strip */}
      {routerRows.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-200/80 bg-white text-[11px] text-slate-600">
          <span className="font-bold text-slate-700">Chế độ định tuyến:</span>
          {routerRows.map((rm) => (
            <span
              key={rm.mode}
              className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border border-slate-200 bg-slate-50 tabular-nums"
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  rm.mode === 'fallback_all'
                    ? 'bg-rose-500'
                    : rm.mode === 'lexical_fallback'
                    ? 'bg-amber-500'
                    : 'bg-[#008689]'
                }`}
              />
              <span className="font-semibold text-slate-700">{rm.label}</span>
              <span className="text-slate-500">{rm.pct}% ({rm.count})</span>
            </span>
          ))}
        </div>
      )}

      {/* Row 2: 2-column charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <AreaTrendChartCard
          title="Xu hướng chất lượng theo ngày"
          subtitle="Xanh ngọc: Đạt chuẩn · Đỏ hồng: Lỗi / Nghi ngờ"
          points={trendPoints}
          primaryLabel="Đạt chuẩn"
          secondaryLabel="Lỗi / Nghi ngờ"
          color="#008689"
          secondaryColor="#e11d48"
          emptyText="Chưa có dữ liệu chuỗi ngày trong khung thời gian này"
        />

        <HorizontalBarChartCard
          title="Nguyên nhân lỗi thực tế"
          subtitle="Bấm vào một dòng để lọc ngay nhật ký hội thoại theo lỗi đó"
          data={failureBars}
          valueFormatter={(v) => `${v} ca`}
          onItemClick={(item) => {
            if (item.id) onJumpToFailCategory(item.id);
          }}
          emptyText="Chưa ghi nhận ca lỗi nào trong khung thời gian này"
        />
      </div>

      {/* Row 3: 3-column summary grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Column 1: Model breakdown */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col gap-3">
          <div className="flex items-center gap-2 text-xs font-extrabold text-slate-800">
            <Cpu className="w-4 h-4 text-[#008689]" />
            <span>Hiệu năng theo Model AI</span>
          </div>
          {modelRows.length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">Chưa có lượt gọi AI trực tiếp</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[11px]">
                <thead className="border-b border-slate-100 text-slate-400 font-semibold">
                  <tr>
                    <th className="pb-2 pr-2">Model</th>
                    <th className="pb-2 px-1 text-right">Lượt</th>
                    <th className="pb-2 px-1 text-right">TB (s)</th>
                    <th className="pb-2 pl-1 text-right">Token</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular-nums">
                  {modelRows.map((m) => (
                    <tr key={m.model}>
                      <td className="py-2 pr-2 font-mono font-semibold text-slate-700 truncate max-w-[140px]" title={m.model}>
                        {m.model}
                      </td>
                      <td className="py-2 px-1 text-right text-slate-700">{m.turns}</td>
                      <td className="py-2 px-1 text-right text-slate-700">
                        {m.avgLatencyMs > 0 ? (m.avgLatencyMs / 1000).toFixed(2) : '—'}
                      </td>
                      <td className="py-2 pl-1 text-right text-slate-500">{formatCompactTokens(m.totalTokens)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Column 2: 7 Domains breakdown */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between text-xs font-extrabold text-slate-800">
            <span>Phân bổ 7 Miền nghiệp vụ</span>
            <span className="text-[10px] font-semibold text-slate-400">Đạt / Tổng</span>
          </div>
          {domainRows.length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">Chưa có dữ liệu phân miền</p>
          ) : (
            <div className="space-y-2.5">
              {domainRows.map((d) => {
                const pct = d.passRatePct ?? 0;
                const barColor = d.total === 0 ? 'bg-slate-200' : pct >= 85 ? 'bg-[#008689]' : pct >= 60 ? 'bg-amber-500' : 'bg-rose-500';
                return (
                  <div key={d.domain} className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] gap-2">
                      <span className="font-semibold text-slate-700 truncate">{DOMAIN_LABELS_VI[d.domain] || d.label}</span>
                      <span className="text-slate-500 tabular-nums shrink-0">
                        {d.total > 0 ? `${d.pass}/${d.total} (${pct}%)` : '0 lượt'}
                      </span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100 overflow-hidden">
                      <div className={`h-full rounded-full ${barColor}`} style={{ width: d.total > 0 ? `${Math.max(4, pct)}%` : '0%' }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Column 3: Top tools health */}
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 flex flex-col gap-3">
          <div className="flex items-center gap-2 text-xs font-extrabold text-slate-800">
            <Wrench className="w-4 h-4 text-[#008689]" />
            <span>Top công cụ & Tỉ lệ thành công</span>
          </div>
          {toolRows.length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">Chưa ghi nhận lượt gọi công cụ</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {toolRows.map((t) => {
                const badgeCls =
                  t.successRatePct >= 90
                    ? 'bg-teal-50 text-[#008689] border-teal-200'
                    : t.successRatePct >= 70
                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                    : 'bg-rose-50 text-rose-700 border-rose-200';
                return (
                  <div key={t.tool} className="py-1.5 flex items-center justify-between gap-2 text-[11px]">
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-700 truncate" title={t.labelVi}>{t.labelVi}</div>
                      <div className="text-[10px] text-slate-400 tabular-nums">
                        {t.calls} lượt{t.errors > 0 ? ` · ${t.errors} lỗi` : ''}
                      </div>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold tabular-nums shrink-0 ${badgeCls}`}>
                      {t.successRatePct.toFixed(1)}%
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
