import React from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldCheck,
  ThumbsDown,
  Zap,
} from 'lucide-react';
import {
  AreaTrendChartCard,
  DonutChartCard,
  HorizontalBarChartCard,
  SemiGaugeCard,
} from '../AdminMiniCharts';
import { ObservatoryOverviewData } from './types';

interface QuantaOverviewChartsProps {
  overview: ObservatoryOverviewData | null;
  onJumpToTraces: (verdict?: string) => void;
}

export const QuantaOverviewCharts: React.FC<QuantaOverviewChartsProps> = ({
  overview,
  onJumpToTraces,
}) => {
  const k = overview?.kpis;
  const total = k?.totalTurns || 0;

  const verdictSlices = [
    { label: 'Đạt chuẩn (PASS)', value: k?.passCount || 0, color: '#059669' },
    { label: 'Nghi ngờ (SUSPECT)', value: k?.suspectCount || 0, color: '#d97706' },
    { label: 'Gãy / Lỗi (FAIL)', value: k?.failCount || 0, color: '#e11d48' },
  ].filter((s) => s.value > 0);

  const trendPoints = (overview?.dailyTrend || []).map((d) => ({
    label: d.date,
    value: d.total,
    secondaryValue: d.fail + d.suspect,
  }));

  const failureBars = (overview?.failureBreakdown || []).map((f, idx) => ({
    id: f.category,
    label: f.label,
    value: f.count,
    color: ['#e11d48', '#f97316', '#d97706', '#6366f1', '#0ea5e9'][idx % 5],
  }));

  const domainBars = (overview?.domainBreakdown || []).map((d) => ({
    id: d.domain,
    label: d.label,
    sublabel: d.total > 0 ? `(${d.pass}/${d.total} Đạt)` : '(0 lượt)',
    value: d.passRatePct ?? 0,
    color: (d.passRatePct ?? 0) >= 85 ? '#008689' : (d.passRatePct ?? 0) >= 60 ? '#d97706' : '#e11d48',
  }));

  return (
    <div className="space-y-5">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>Tổng lượt Quanta thực chiến</span>
            <Activity className="w-4 h-4 text-[#008689]" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">{total.toLocaleString('vi-VN')}</div>
          <p className="mt-1 text-[11px] text-slate-500">
            Trong {overview?.windowDays || 14} ngày gần nhất • Ghim Gate: <strong>{k?.frozenCasesCount || 0}</strong> ca
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>Tỉ lệ Đạt chuẩn (Pass Rate)</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-700 tabular-nums">
            {total > 0 ? `${k?.passRatePct || 0}%` : 'Chưa có lượt'}
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Đạt {k?.passCount || 0} • Nghi ngờ {k?.suspectCount || 0} • Gãy {k?.failCount || 0}
          </p>
        </div>

        <div
          role="button"
          tabIndex={0}
          data-testid="admin-obs-kpi-issues-btn"
          onClick={() => onJumpToTraces('ISSUES')}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') onJumpToTraces('ISSUES');
          }}
          className="bg-white rounded-2xl border border-rose-200/80 p-4 shadow-2xs cursor-pointer hover:border-rose-300 transition-colors"
        >
          <div className="flex items-center justify-between text-xs text-rose-700 font-semibold">
            <span>Sự cố / Ca cần kiểm tra</span>
            <AlertTriangle className="w-4 h-4 text-rose-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-rose-600 tabular-nums">{k?.openIssuesCount || 0}</div>
          <p className="mt-1 text-[11px] text-slate-500 flex items-center gap-2">
            <span className="inline-flex items-center gap-1">
              <Zap className="w-3 h-3 text-amber-500" /> Incident: {k?.incidentCount || 0}
            </span>
            <span className="inline-flex items-center gap-1">
              <ThumbsDown className="w-3 h-3 text-rose-500" /> Dislike: {k?.dislikeCount || 0}
            </span>
          </p>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-2xs">
          <div className="flex items-center justify-between text-xs text-slate-500 font-semibold">
            <span>Độ trễ & Token TB/lượt</span>
            <Clock className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-900 tabular-nums">
            {k?.avgLatencyMs ? `${(k.avgLatencyMs / 1000).toFixed(2)}s` : '0s'}
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            P95: {k?.p95LatencyMs ? `${(k.p95LatencyMs / 1000).toFixed(2)}s` : '0s'} • {(k?.avgPromptTokens || 0).toLocaleString('vi-VN')} tok
          </p>
        </div>
      </div>

      {total === 0 && (
        <div className="bg-teal-50/70 border border-teal-200/80 rounded-2xl px-4 py-3 text-xs text-teal-900 flex items-center gap-2.5">
          <ShieldCheck className="w-4 h-4 text-[#008689] shrink-0" />
          <span>
            Hệ thống thu thập hộp đen <strong>Quanta Turn Trace</strong> đã kích hoạt. Ngay khi giảng viên/admin chat với Quanta sau bản nâng cấp này, số liệu Đạt/Gãy và 4 tín hiệu tự chấm sẽ tự động đổ về đây theo thời gian thực.
          </span>
        </div>
      )}

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <SemiGaugeCard
          title="Chỉ số Tin cậy Quanta"
          subtitle="Tổng hợp từ 4 tín hiệu tự chấm"
          percent={total > 0 ? Math.round(k?.passRatePct || 0) : 100}
          displayValue={total > 0 ? `${k?.passRatePct || 0}%` : 'Sẵn sàng'}
          displaySub={total > 0 ? `${k?.passCount}/${total} lượt đạt` : 'Chờ lượt chat mới'}
          footerStats={[
            { label: 'Incident', value: String(k?.incidentCount || 0), tone: 'text-amber-600' },
            { label: 'User 👎', value: String(k?.dislikeCount || 0), tone: 'text-rose-600' },
            { label: 'Gate Pin', value: String(k?.frozenCasesCount || 0), tone: 'text-[#008689]' },
          ]}
        />

        <DonutChartCard
          title="Tỉ trọng Đạt / Nghi ngờ / Gãy"
          subtitle="Phân loại tự động sau mỗi lượt trả lời"
          centerLabel="Tổng lượt"
          centerValue={String(total)}
          data={verdictSlices}
          emptyText="Chưa có lượt chat phát sinh"
        />

        <AreaTrendChartCard
          title="Xu hướng Lượt hỏi & Ca Gãy theo ngày"
          subtitle="Đường xanh: Tổng lượt • Đường tím: Ca lỗi/nghi ngờ"
          points={trendPoints}
          primaryLabel="Tổng lượt"
          secondaryLabel="Gãy/Nghi ngờ"
          color="#008689"
          secondaryColor="#e11d48"
          emptyText="Chưa có dữ liệu chuỗi ngày"
        />
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <HorizontalBarChartCard
          title="Phân rã Nguyên nhân Gãy (Failure Taxonomy)"
          subtitle="Hệ thống tự phân loại lỗi ở khâu Router, UI Map, Tool hay User"
          data={failureBars}
          valueFormatter={(v) => `${v} ca`}
          emptyText="Tuyệt vời — chưa phát sinh ca lỗi nào trong kỳ"
        />

        <HorizontalBarChartCard
          title="Hiệu quả theo 5 Miền Nghiệp vụ (Pass Rate %)"
          subtitle="Theo dõi điểm mạnh/yếu từng miền để ưu tiên vá lỗi"
          data={domainBars}
          valueFormatter={(v) => `${v}%`}
          emptyText="Chưa có dữ liệu phân miền"
        />
      </div>
    </div>
  );
};
